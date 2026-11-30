"""Read-only summaries shared by the live page and CSV export (C14, F08–F09)."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count, Max, Min, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.urls import reverse

from .models import Attendance, Employee, EmployeeActivity, Event

LOCAL_TZ = ZoneInfo('Asia/Ho_Chi_Minh')


def filtered_events(data):
    start = datetime.combine(data['from_date'], time.min, LOCAL_TZ)
    end = datetime.combine(data['to_date'] + timedelta(days=1), time.min, LOCAL_TZ)
    events = Event.objects.filter(Q(detected_at__gte=start, detected_at__lt=end) |
                                  Q(detected_at__isnull=True, received_at__gte=start, received_at__lt=end))
    if data['employee_id']:
        events = events.filter(employee_id=data['employee_id'])
    return events


def observation_labels(first, last, now):
    first, last, now = (value.astimezone(LOCAL_TZ) for value in (first, last, now))
    if first.weekday() >= 5:
        return ['Không phải ngày làm việc']
    labels = []
    if first.time() > time(8, 30):
        labels.append('Đi muộn')
    if last.time() < time(17, 30):
        labels.append('Về sớm ước tính')
    if now < datetime.combine(first.date(), time(17, 30), LOCAL_TZ):
        labels.append('Tạm tính')
    return labels or ['Đúng giờ']


def daily_attendance(events):
    return (events.filter(detected_at__isnull=False, result='recognized')
            .annotate(work_date=TruncDate('detected_at', tzinfo=LOCAL_TZ))
            .values('employee_id', 'work_date')
            .annotate(first_seen=Min('detected_at'), last_seen=Max('detected_at'),
                      count=Count('event_id'), employee_name=Max('employee_name'))
            .order_by('-work_date', 'employee_id'))


def label_rows(rows):
    now = timezone.now()
    for row in rows:
        row['labels'] = observation_labels(row['first_seen'], row['last_seen'], now)
        yield row


def attendance_labels(day, start, end, now, full_active_day=True):
    now = now.astimezone(LOCAL_TZ)
    if day.weekday() >= 5:
        return ['Không phải ngày làm việc']
    deadline = datetime.combine(day, time(17, 30), LOCAL_TZ)
    if start is None or end is None:
        if full_active_day and now > deadline:
            return ['Vắng mặt']
        return ['Chưa ghi nhận']
    return observation_labels(start, end, now)


def person(employee):
    return {'id': employee.employee_id, 'name': employee.name, 'role': employee.get_role_display()}


def row_for_day(employee, day, record=None, now=None, full_active_day=True):
    def clock(value):
        return value.astimezone(LOCAL_TZ).strftime('%H:%M:%S') if value else ''
    start, end = (record.effective_in, record.effective_out) if record else (None, None)
    return {
        'employee': person(employee), 'date': day, 'date_iso': day.isoformat(),
        'check_in': clock(start), 'check_out': clock(end),
        'calculated_in': clock(record.calculated_in) if record else '',
        'calculated_out': clock(record.calculated_out) if record else '',
        'statuses': attendance_labels(day, start, end, now or timezone.now(), full_active_day),
        'corrected': bool(record and record.is_corrected),
        'single': bool(record and record.detection_count == 1), 'count': record.detection_count if record else 0,
        'version': record.version if record else 0,
        'partial_activity': not full_active_day,
        'detail_url': reverse('attendance_detail', args=[employee.employee_id, day.isoformat()]),
    }


def canonical_attendance(data, actor, manager=False):
    employees = (Employee.objects.filter(recognition_enabled=True).order_by('employee_id') if manager else
                 Employee.objects.filter(pk=actor.pk, recognition_enabled=True))
    if data['employee_id']:
        employees = employees.filter(employee_id=data['employee_id'])
    employees = list(employees)
    start_day, end_day = data['from_date'], data['to_date']
    start = datetime.combine(start_day, time.min, LOCAL_TZ)
    end = datetime.combine(end_day + timedelta(days=1), time.min, LOCAL_TZ)
    periods = {employee.pk: [] for employee in employees}
    for period in EmployeeActivity.objects.filter(employee__in=employees, valid_from__lt=end).filter(
            Q(valid_to__isnull=True) | Q(valid_to__gt=start)):
        periods[period.employee_id].append((period.valid_from, period.valid_to))
    records = {(record.employee_id, record.work_date): record for record in
               Attendance.objects.filter(employee__in=employees, work_date__range=(start_day, end_day))}
    rows, now = [], timezone.now()
    day = end_day
    while day >= start_day:
        first = datetime.combine(day, time.min, LOCAL_TZ)
        following = first + timedelta(days=1)
        for employee in employees:
            intervals = periods[employee.pk]
            active = any(begin < following and (finish is None or finish > first) for begin, finish in intervals)
            record = records.get((employee.pk, day))
            if not active and record is None:
                continue
            full = any(begin <= first and (finish is None or finish >= following) for begin, finish in intervals)
            rows.append(row_for_day(employee, day, record, now, full))
        if day == start_day:
            break
        day -= timedelta(days=1)
    return rows
