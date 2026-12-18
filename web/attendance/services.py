"""Attendance changes and audit share one PostgreSQL transaction and lock order."""
from datetime import date, datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import Attendance, AuditHistory, Correction, Employee, EmployeeActivity
from .selectors import LOCAL_TZ, attendance_labels


class AttendanceConflict(ValidationError):
    pass


def _lock_people(actor, target):
    people = {person.pk: person for person in Employee.objects.select_for_update().filter(
        pk__in=sorted({actor.pk, target.pk})).order_by('pk')}
    current = people.get(actor.pk)
    if current is None or not current.is_active:
        raise PermissionDenied('Tài khoản hoặc nhân viên không còn hoạt động.')
    user_id = current.user_id
    if current.role == Employee.Role.MANAGER:
        user_id = getattr(getattr(current, 'manager_account', None), 'user_id', None)
    if not get_user_model().objects.filter(pk=user_id, is_active=True).exists():
        raise PermissionDenied('Tài khoản hoặc nhân viên không còn hoạt động.')
    if target.pk not in people:
        raise ValidationError('Nhân viên không tồn tại.')
    return current, people[target.pk]


def _validate_day(employee, day):
    if type(day) is not date or day > timezone.localdate(timezone=LOCAL_TZ) or day >= date.max:
        raise ValidationError('Ngày công không hợp lệ hoặc ở tương lai.')
    start = datetime.combine(day, time.min, LOCAL_TZ)
    end = start + timedelta(days=1)
    if not EmployeeActivity.objects.filter(employee=employee, valid_from__lt=end).filter(
            Q(valid_to__isnull=True) | Q(valid_to__gt=start)).exists():
        raise ValidationError('Ngày này nằm ngoài thời gian hoạt động của nhân viên.')


def _times(day, start, end):
    if not isinstance(start, datetime) or not isinstance(end, datetime) or not timezone.is_aware(start) or not timezone.is_aware(end):
        raise ValidationError('Cần đủ hai mốc giờ có múi giờ.')
    if start.astimezone(LOCAL_TZ).date() != day or end.astimezone(LOCAL_TZ).date() != day or start > end:
        raise ValidationError('Hai mốc phải cùng ngày công và giờ vào không sau giờ ra.')


def _reason(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 2000 or '\0' in value:
        raise ValidationError('Cần lý do dài 1–2000 ký tự.')
    return value.strip()


def _snapshot(employee, day, attendance):
    start, end = (attendance.effective_in, attendance.effective_out) if attendance else (None, None)
    midnight = datetime.combine(day, time.min, LOCAL_TZ)
    full = EmployeeActivity.objects.filter(employee=employee, valid_from__lte=midnight).filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=midnight + timedelta(days=1))).exists()
    return {'employee_id': employee.employee_id, 'work_date': day.isoformat(),
            'effective_in': start.isoformat() if start else None, 'effective_out': end.isoformat() if end else None,
            'is_corrected': bool(attendance and attendance.is_corrected),
            'version': attendance.version if attendance else 0,
            'statuses': attendance_labels(day, start, end, timezone.now(), full)}


def _apply_edit(manager, employee, day, attendance, start, end, reason, source, correction=None):
    before = _snapshot(employee, day, attendance)
    if attendance is None:
        attendance = Attendance(employee=employee, work_date=day)
    else:
        attendance.version += 1
    attendance.effective_in, attendance.effective_out, attendance.is_corrected = start, end, True
    attendance.save()
    AuditHistory.objects.create(attendance=attendance, manager=manager, old_value=before,
                                new_value=_snapshot(employee, day, attendance), source=source,
                                reason=reason, correction=correction)
    return attendance


@transaction.atomic
def submit_correction(actor, day, start, end, reason):
    actor, employee = _lock_people(actor, actor)
    _validate_day(employee, day)
    _times(day, start, end)
    reason = _reason(reason)
    if Correction.objects.filter(employee=employee, work_date=day, status='pending').exists():
        raise AttendanceConflict('Đã có yêu cầu đang chờ cho ngày này.')
    return Correction.objects.create(employee=employee, work_date=day, proposed_in=start,
                                     proposed_out=end, reason=reason)


@transaction.atomic
def direct_edit(actor, employee, day, start, end, reason, expected_version):
    if type(expected_version) is not int or expected_version < 0:
        raise ValidationError('Phiên bản điểm danh không hợp lệ.')
    actor, employee = _lock_people(actor, employee)
    if actor.role != Employee.Role.MANAGER:
        raise PermissionDenied('Chỉ Manager được hiệu chỉnh trực tiếp.')
    _validate_day(employee, day)
    _times(day, start, end)
    reason = _reason(reason)
    attendance = Attendance.objects.select_for_update().filter(employee=employee, work_date=day).first()
    if expected_version != (attendance.version if attendance else 0):
        raise AttendanceConflict('Điểm danh đã thay đổi. Tải lại trước khi sửa.')
    return _apply_edit(actor, employee, day, attendance, start, end, reason, 'direct_edit')


@transaction.atomic
def decide_correction(actor, correction_id, action, expected_version, start=None, end=None, reason=''):
    proposal = Correction.objects.select_related('employee').get(pk=correction_id)
    actor, employee = _lock_people(actor, proposal.employee)
    if actor.role != Employee.Role.MANAGER:
        raise PermissionDenied('Chỉ Manager được xử lý yêu cầu.')
    attendance = Attendance.objects.select_for_update().filter(employee=employee, work_date=proposal.work_date).first()
    correction = Correction.objects.select_for_update().get(pk=correction_id)
    if correction.status != Correction.Status.PENDING:
        raise AttendanceConflict('Yêu cầu đã được xử lý. Tải lại để xem kết quả.')
    if action == 'reject':
        correction.status = Correction.Status.REJECTED
        correction.decision_reason = _reason(reason)
    elif action == 'approve':
        if type(expected_version) is not int or expected_version < 0:
            raise ValidationError('Phiên bản điểm danh không hợp lệ.')
        if expected_version != (attendance.version if attendance else 0):
            raise AttendanceConflict('Điểm danh đã thay đổi. Tải lại trước khi duyệt.')
        _validate_day(employee, correction.work_date)
        if (start is None) != (end is None):
            raise ValidationError('Cần đủ hai mốc giờ.')
        start = start if start is not None else correction.proposed_in
        end = end if end is not None else correction.proposed_out
        _times(correction.work_date, start, end)
        changed = (start, end) != (correction.proposed_in, correction.proposed_out)
        if changed and (not isinstance(reason, str) or reason.strip() == correction.reason.strip()):
            raise ValidationError('Cần nêu lý do mới khi thay đổi giờ đề xuất.')
        approved_reason = _reason(reason) if changed or reason else correction.reason
        _apply_edit(actor, employee, correction.work_date, attendance, start, end, approved_reason,
                    'correction_approval', correction)
        correction.status = Correction.Status.APPROVED
        correction.approved_in, correction.approved_out = start, end
        correction.decision_reason = approved_reason
    else:
        raise ValidationError('Quyết định không hợp lệ.')
    correction.manager, correction.decided_at = actor, timezone.now()
    correction.save(update_fields=['status', 'approved_in', 'approved_out', 'decision_reason', 'manager', 'decided_at'])
    return correction
