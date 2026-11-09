"""Read-only summaries shared by the live page and CSV export (C14, F08–F09)."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count, Max, Min, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import Event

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
