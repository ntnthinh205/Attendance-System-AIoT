from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .exports import attendance_csv
from .forms import event_filter
from .models import Event
from .selectors import LOCAL_TZ, daily_attendance, filtered_events, label_rows


@never_cache
@login_required
@require_GET
def index(request):
    if not request.user.is_active or not request.user.is_staff:
        raise PermissionDenied
    today = timezone.localdate(timezone=LOCAL_TZ)
    form = event_filter(request.GET)
    events = Event.objects.none()
    attendance = []
    if form.is_valid():
        data = form.cleaned_data
        events = filtered_events(data)
        attendance = daily_attendance(events)
    section = 'detections' if request.path.endswith('/detections/') else 'attendance'
    if request.path == '/manager/':
        section = 'dashboard'
    items = attendance if section != 'detections' else events
    page = Paginator(items, 25).get_page(request.GET.get('page'))
    if section != 'detections':
        page.object_list = list(label_rows(page.object_list))
    return render(request, 'attendance/index.html', {
        'live_mode': True, 'is_manager': True, 'section': section,
        'title': 'Lịch sử nhận diện' if section == 'detections' else 'Điểm danh từ ESP32',
        'person': {'name': request.user.get_full_name() or request.user.username, 'role': 'Manager'},
        'today': today, 'employees': Event.objects.filter(result='recognized').order_by().values('employee_id').distinct(),
        'filter_form': form, 'page_obj': page,
        'event_count': events.count(), 'unsynced_count': events.filter(detected_at__isnull=True).count(),
    }, status=200 if form.is_valid() else 400)


@never_cache
@login_required
@require_GET
def export_csv(request):
    if not request.user.is_active or not request.user.is_staff:
        raise PermissionDenied
    form = event_filter(request.GET)
    if not form.is_valid():
        return index(request)
    data = form.cleaned_data
    return attendance_csv(daily_attendance(filtered_events(data)), data['from_date'], data['to_date'])
