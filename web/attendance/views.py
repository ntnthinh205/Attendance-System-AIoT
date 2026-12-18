from datetime import date, datetime
import hashlib
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import update_session_auth_hash
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from host.media import image_path
from .exports import attendance_csv
from .forms import CorrectionForm, DecisionForm, EditForm, event_filter
from .models import Attendance, Correction, Employee, Event
from .permissions import actor_employee
from .selectors import LOCAL_TZ, canonical_attendance, correction_day_sessions, employee_day_detections, employee_day_sessions, filtered_events, person
from .services import AttendanceConflict, decide_correction, direct_edit, submit_correction


def _context(actor):
    manager = actor.role == Employee.Role.MANAGER
    people = Employee.objects.filter(recognition_enabled=True).order_by('employee_id') if manager else [actor]
    pending = Correction.objects.filter(status='pending')
    if not manager:
        pending = pending.filter(employee=actor)
    return {'live_mode': True, 'is_manager': manager, 'person': person(actor),
            'today': timezone.localdate(timezone=LOCAL_TZ), 'employees': [person(e) for e in people],
            'pending_count': pending.count()}


def _page(request, actor, template, values, status=200):
    return render(request, template, {**_context(actor), **values}, status=status)


def _redirect(name, *args):
    response = HttpResponseRedirect(reverse(name, args=args))
    response.status_code = 303
    return response


def _clock(value):
    return value.astimezone(LOCAL_TZ).strftime('%H:%M:%S') if value else ''


def _date(value):
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError) as exc:
        raise Http404 from exc


def _row(actor, employee_id, day):
    employee = get_object_or_404(Employee, employee_id=employee_id)
    rows = canonical_attendance({'from_date': day, 'to_date': day, 'employee_id': employee_id}, actor, manager=True)
    if not rows:
        raise Http404
    return employee, rows[0]


@never_cache
@login_required
@require_GET
def home(request):
    actor = actor_employee(request)
    return _redirect('dashboard' if actor.role == Employee.Role.MANAGER else 'my_attendance')


@never_cache
@login_required
@require_GET
def index(request):
    manager_scope = request.path.startswith('/manager/')
    actor = actor_employee(request, manager=manager_scope)
    detections = request.path.endswith('/detections/')
    form = event_filter(request.GET)
    if not manager_scope and request.GET.get('employee_id') not in (None, '', actor.employee_id):
        raise PermissionDenied('Chỉ được tra cứu điểm danh của bản thân.')
    events, rows = Event.objects.none(), []
    export_url = ''
    if form.is_valid():
        data = form.cleaned_data
        if detections:
            events = filtered_events(data)
        else:
            if not manager_scope:
                data['employee_id'] = actor.employee_id
            rows = canonical_attendance(data, actor, manager=manager_scope)
            if manager_scope:
                query = urlencode({'from': data['from_date'].isoformat(), 'to': data['to_date'].isoformat(),
                                   'employee_id': data['employee_id']})
                export_url = f"{reverse('export_csv')}?{query}"
    section = 'detections' if detections else 'attendance' if manager_scope else 'my_attendance'
    if request.path == '/manager/':
        section = 'dashboard'
    page = Paginator(events if detections else rows, 25).get_page(request.GET.get('page'))
    return _page(request, actor, 'attendance/index.html', {
        'manager_view': manager_scope, 'section': section,
        'title': 'Lịch sử nhận diện' if detections else 'Điểm danh nhân viên' if manager_scope else 'Điểm danh của tôi',
        'filter_form': form, 'page_obj': page, 'now': timezone.now(), 'export_url': export_url,
        'unsynced_count': events.filter(detected_at__isnull=True).count(),
    }, status=200 if form.is_valid() else 400)


@never_cache
@login_required
@require_GET
def export_csv(request):
    actor = actor_employee(request, manager=True)
    form = event_filter(request.GET)
    if not form.is_valid():
        return index(request)
    data = form.cleaned_data
    return attendance_csv(canonical_attendance(data, actor, manager=True), data['from_date'], data['to_date'])


def _detail_page(request, actor, employee, row, form, status=200):
    attendance = Attendance.objects.filter(employee=employee, work_date=row['date']).first()
    audits = []
    if attendance:
        for entry in attendance.audit.select_related('manager').order_by('-edited_at', '-pk'):
            audits.append({'manager': entry.manager.name, 'source': entry.source, 'reason': entry.reason,
                           'old_in': entry.old_value.get('effective_in'), 'old_out': entry.old_value.get('effective_out'),
                           'new_in': entry.new_value.get('effective_in'), 'new_out': entry.new_value.get('effective_out'),
                           'at': timezone.localtime(entry.edited_at, LOCAL_TZ)})
    sessions = employee_day_sessions(employee, row['date'])
    return _page(request, actor, 'frontend/detail.html', {'title': 'Chi tiết điểm danh', 'section': 'attendance',
                  'row': row, 'form': form, 'audits': audits, 'sessions': sessions}, status)


@never_cache
@login_required
@require_GET
def detail(request, employee_id, work_date):
    actor = actor_employee(request, manager=True)
    employee, row = _row(actor, employee_id, _date(work_date))
    form = EditForm(initial={'effective_in': row['check_in'], 'effective_out': row['check_out'],
                             'expected_version': row['version']})
    return _detail_page(request, actor, employee, row, form)


@never_cache
@login_required
@require_POST
def edit(request, employee_id, work_date):
    actor = actor_employee(request, manager=True)
    employee, row = _row(actor, employee_id, _date(work_date))
    form, status = EditForm(request.POST), 200
    if form.is_valid():
        data = form.cleaned_data
        try:
            direct_edit(actor, employee, row['date'], datetime.combine(row['date'], data['effective_in'], LOCAL_TZ),
                        datetime.combine(row['date'], data['effective_out'], LOCAL_TZ), data['reason'], data['expected_version'])
        except AttendanceConflict as exc:
            form.add_error(None, exc)
            status = 409
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, 'Đã lưu hiệu chỉnh và lịch sử kiểm toán.')
            return _redirect('attendance_detail', employee_id, work_date)
    return _detail_page(request, actor, employee, row, form, status)


def _correction_item(item):
    return {'id': item.pk, 'employee': person(item.employee), 'date': item.work_date,
            'proposed_in': _clock(item.proposed_in), 'proposed_out': _clock(item.proposed_out),
            'reason': item.reason, 'status': item.status.title(), 'decision_reason': item.decision_reason,
            'manager': item.manager.name if item.manager_id else '',
            'approved_in': _clock(item.approved_in), 'approved_out': _clock(item.approved_out)}


@never_cache
@login_required
@require_GET
def corrections(request):
    manager_scope = request.path.startswith('/manager/')
    actor = actor_employee(request, manager=manager_scope)
    status_filter = request.GET.get('status', 'Pending' if manager_scope else '')
    selected = request.GET.get('employee_id', '')
    if not manager_scope and selected not in ('', actor.employee_id):
        raise PermissionDenied('Chỉ được xem yêu cầu của bản thân.')
    valid = status_filter in ('', 'Pending', 'Approved', 'Rejected')
    items = Correction.objects.select_related('employee', 'manager').all()
    if not manager_scope:
        items = items.filter(employee=actor)
    if status_filter:
        items = items.filter(status=status_filter.lower())
    if selected:
        valid = valid and Employee.objects.filter(employee_id=selected, recognition_enabled=True).exists()
        items = items.filter(employee__employee_id=selected)
    page = Paginator(items.order_by('-created_at', '-pk') if valid else items.none(), 25).get_page(request.GET.get('page'))
    page.object_list = [_correction_item(item) for item in page.object_list]
    return _page(request, actor, 'frontend/corrections.html', {
        'title': 'Yêu cầu hiệu chỉnh' if manager_scope else 'Yêu cầu của tôi',
        'section': 'corrections' if manager_scope else 'my_corrections', 'manager_view': manager_scope,
        'selected_status': status_filter, 'selected_employee': selected, 'invalid_filter': not valid, 'page_obj': page,
    }, 200 if valid else 400)


@never_cache
@login_required
@require_http_methods(['GET', 'POST'])
def correction_new(request):
    actor = actor_employee(request)
    form = CorrectionForm(request.POST if request.method == 'POST' else None,
                          initial={'work_date': request.GET.get('date', timezone.localdate(timezone=LOCAL_TZ).isoformat())})
    status = 200
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        try:
            submit_correction(actor, data['work_date'], datetime.combine(data['work_date'], data['proposed_in'], LOCAL_TZ),
                              datetime.combine(data['work_date'], data['proposed_out'], LOCAL_TZ), data['reason'])
        except AttendanceConflict as exc:
            form.add_error(None, exc)
            status = 409
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, 'Đã ghi nhận yêu cầu. Điểm danh chỉ thay đổi sau khi được duyệt.')
            return _redirect('my_corrections')
    return _page(request, actor, 'frontend/correction_form.html', {'title': 'Đề nghị hiệu chỉnh',
                  'section': 'my_corrections', 'form': form}, status)


def _correction_page(request, actor, proposal, form=None, status=200):
    employee, row = _row(actor, proposal.employee.employee_id, proposal.work_date)
    if form is None:
        form = DecisionForm(initial={'action': 'approve', 'approved_in': _clock(proposal.proposed_in),
                                     'approved_out': _clock(proposal.proposed_out), 'decision_reason': proposal.reason,
                                     'expected_version': row['version']})
    detections = employee_day_detections(employee, proposal.work_date)
    sessions = correction_day_sessions(employee, proposal.work_date, proposal.proposed_in, proposal.proposed_out)
    return _page(request, actor, 'frontend/correction_detail.html', {'title': 'Xử lý yêu cầu hiệu chỉnh',
                  'section': 'corrections', 'item': _correction_item(proposal), 'row': row, 'form': form,
                  'detections': detections, 'sessions': sessions}, status)


@never_cache
@login_required
@require_GET
def correction_detail(request, record_id):
    actor = actor_employee(request, manager=True)
    proposal = get_object_or_404(Correction.objects.select_related('employee', 'manager'), pk=record_id)
    return _correction_page(request, actor, proposal)


@never_cache
@login_required
@require_POST
def decision(request, record_id):
    actor = actor_employee(request, manager=True)
    proposal = get_object_or_404(Correction.objects.select_related('employee', 'manager'), pk=record_id)
    form, status = DecisionForm(request.POST), 200
    if form.is_valid():
        data, day = form.cleaned_data, proposal.work_date
        start = datetime.combine(day, data['approved_in'], LOCAL_TZ) if data['approved_in'] else None
        end = datetime.combine(day, data['approved_out'], LOCAL_TZ) if data['approved_out'] else None
        try:
            decide_correction(actor, proposal.pk, data['action'], data['expected_version'], start, end, data['decision_reason'])
        except AttendanceConflict as exc:
            form.add_error(None, exc)
            status = 409
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, 'Đã lưu quyết định và các thay đổi liên quan.')
            return _redirect('correction_detail', proposal.pk)
    proposal.refresh_from_db()
    return _correction_page(request, actor, proposal, form, status)


@never_cache
@login_required
@require_GET
def detection_image(request, record_id):
    actor_employee(request, manager=True)
    event = get_object_or_404(Event, pk=record_id)
    if not event.image_hash:
        raise Http404
    if event.image_expires_at is None or event.image_expires_at <= timezone.now() or not event.image_key:
        return HttpResponse('Ảnh đã hết thời hạn lưu trữ.', status=410)
    try:
        with image_path(settings.PRIVATE_MEDIA_ROOT, event.image_key).open('rb') as stream:
            data = stream.read(32769)
    except (OSError, ValueError):
        return HttpResponse('Ảnh tạm thời không khả dụng.', status=503)
    if len(data) > 32768 or hashlib.sha256(data).hexdigest() != event.image_hash:
        return HttpResponse('Ảnh tạm thời không khả dụng.', status=503)
    if event.image_expires_at <= timezone.now():
        return HttpResponse('Ảnh đã hết thời hạn lưu trữ.', status=410)
    return HttpResponse(data, content_type='image/jpeg', headers={'Cache-Control': 'private, no-store',
                       'X-Content-Type-Options': 'nosniff', 'Content-Disposition': 'inline; filename="detection.jpg"'})


@never_cache
@login_required
@require_http_methods(['GET', 'POST'])
def password(request):
    actor = actor_employee(request)
    form = PasswordChangeForm(request.user, request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, 'Đã đổi mật khẩu.')
        return _redirect('password')
    return _page(request, actor, 'frontend/password.html', {'title': 'Đổi mật khẩu', 'section': 'password', 'form': form})
