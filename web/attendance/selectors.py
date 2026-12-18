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


def _format_duration(seconds):
    if seconds is None:
        return ''
    if 0 < seconds < 60:
        return f'{seconds} giây'
    hours, minutes = divmod(seconds // 60, 60)
    return f'{hours}g {minutes:02d}p'


def _day_turn_summary(timestamps):
    total = 0
    completed = 0
    for idx in range(0, len(timestamps) - 1, 2):
        delta = int((timestamps[idx + 1] - timestamps[idx]).total_seconds())
        if delta >= 0:
            total += delta
        completed += 1
    return (total if completed else None), completed, (len(timestamps) % 2 == 1)


def row_for_day(employee, day, record=None, now=None, full_active_day=True, stamps=()):
    def clock(value):
        return value.astimezone(LOCAL_TZ).strftime('%H:%M:%S') if value else ''
    start, end = (record.effective_in, record.effective_out) if record else (None, None)
    work_seconds, completed_turns, has_open_turn = _day_turn_summary(stamps)
    return {
        'employee': person(employee), 'date': day, 'date_iso': day.isoformat(),
        'check_in': clock(start), 'check_out': clock(end),
        'calculated_in': clock(record.calculated_in) if record else '',
        'calculated_out': clock(record.calculated_out) if record else '',
        'work_seconds': work_seconds,
        'work_hours': _format_duration(work_seconds),
        'completed_turns': completed_turns,
        'has_open_turn': has_open_turn,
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
    employee_pk_by_code = {employee.employee_id: employee.pk for employee in employees}
    day_stamps = {}
    if employees:
        for identity_id, emp_code, detected_at in (
            Event.objects.filter(result='recognized', attendance_exclusion='', detected_at__gte=start, detected_at__lt=end)
            .filter(Q(identity__in=employees) | Q(employee_id__in=employee_pk_by_code.keys()))
            .order_by('detected_at', 'event_id')
            .values_list('identity_id', 'employee_id', 'detected_at')
        ):
            pk = identity_id if identity_id in periods else employee_pk_by_code.get(emp_code)
            if pk is not None:
                day_stamps.setdefault((pk, detected_at.astimezone(LOCAL_TZ).date()), []).append(detected_at)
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
            rows.append(row_for_day(employee, day, record, now, full, day_stamps.get((employee.pk, day), ())))
        if day == start_day:
            break
        day -= timedelta(days=1)
    return rows


def employee_day_detections(employee, day, now=None):
    now = now or timezone.now()
    start = datetime.combine(day, time.min, LOCAL_TZ)
    end = datetime.combine(day + timedelta(days=1), time.min, LOCAL_TZ)
    items = list(
        Event.objects.filter(result='recognized', attendance_exclusion='', detected_at__gte=start, detected_at__lt=end)
        .filter(Q(identity=employee) | Q(employee_id=employee.employee_id))
        .order_by('detected_at', 'event_id')
    )
    total = len(items)
    records = []
    for index, event in enumerate(items):
        if not event.image_hash:
            image_status = 'missing'
        elif event.image_key and event.image_expires_at and event.image_expires_at > now:
            image_status = 'available'
        else:
            image_status = 'expired'
        if total == 1:
            tag = 'Ghi nhận duy nhất'
        elif index == 0:
            tag = 'Giờ vào đầu tiên'
        elif index == total - 1:
            tag = 'Ghi nhận cuối'
        else:
            tag = 'Nhận diện trong ngày'
        records.append({
            'id': event.event_id,
            'detection_id': event.event_id,
            'at': event.detected_at.astimezone(LOCAL_TZ).strftime('%H:%M:%S'),
            'device_id': event.device_id,
            'score': f'{event.similarity:.4f}',
            'tag': tag,
            'image_status': image_status,
            'image_url': reverse('detection_image', args=[event.event_id]),
        })
    return records


def _scan_info(event, now):
    if event is None:
        return None
    if not event.image_hash:
        image_status = 'missing'
    elif event.image_key and event.image_expires_at and event.image_expires_at > now:
        image_status = 'available'
    else:
        image_status = 'expired'
    return {
        'id': event.event_id,
        'detection_id': event.event_id,
        'at': event.detected_at.astimezone(LOCAL_TZ).strftime('%H:%M:%S'),
        'dt': event.detected_at,
        'device_id': event.device_id,
        'score': f'{event.similarity:.4f}',
        'image_status': image_status,
        'image_url': reverse('detection_image', args=[event.event_id]),
    }


def employee_day_sessions(employee, day, now=None):
    """Pair recognized capture events sequentially (In/Out turns) for one employee and UTC+07:00 day."""
    now = now or timezone.now()
    start = datetime.combine(day, time.min, LOCAL_TZ)
    end = datetime.combine(day + timedelta(days=1), time.min, LOCAL_TZ)
    day_events = list(
        Event.objects.filter(result='recognized', attendance_exclusion='', detected_at__gte=start, detected_at__lt=end)
        .filter(Q(identity=employee) | Q(employee_id=employee.employee_id))
        .order_by('detected_at', 'event_id')
    )

    rows = []
    for turn, idx in enumerate(range(0, len(day_events), 2), start=1):
        in_event = day_events[idx]
        out_event = day_events[idx + 1] if idx + 1 < len(day_events) else None
        in_scan = _scan_info(in_event, now)
        out_scan = _scan_info(out_event, now)
        duration = _format_duration(int((out_event.detected_at - in_event.detected_at).total_seconds())) if out_event else ''
        rows.append({
            'turn': turn,
            'check_in': in_scan['at'],
            'check_out': out_scan['at'] if out_scan else '',
            'duration': duration,
            'open': out_event is None,
            'in_image_url': in_scan['image_url'] if in_scan['image_status'] == 'available' else '',
            'out_image_url': out_scan['image_url'] if (out_scan and out_scan['image_status'] == 'available') else '',
            'in_scan': in_scan,
            'out_scan': out_scan,
            'is_requested': False,
        })
    return rows


def correction_day_sessions(employee, day, proposed_in=None, proposed_out=None, now=None):
    """Return same-day In/Out turns for a correction request, marking turns related to the proposal."""
    turns = employee_day_sessions(employee, day, now=now)
    if not turns or proposed_in is None or proposed_out is None:
        return turns
    matched = False
    for turn in turns:
        t_in = turn['in_scan']['dt']
        t_out = turn['out_scan']['dt'] if turn['out_scan'] else t_in
        if t_in <= proposed_out and t_out >= proposed_in:
            turn['is_requested'] = True
            matched = True
    if not matched:
        closest = min(turns, key=lambda t: abs((t['in_scan']['dt'] - proposed_in).total_seconds()))
        closest['is_requested'] = True
    return sorted(turns, key=lambda t: (not t['is_requested'], t['turn']))
