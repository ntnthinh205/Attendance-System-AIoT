"""Date/identity filters shared by the live attendance page and CSV."""
from datetime import datetime

from django import forms
from django.utils import timezone

from .selectors import LOCAL_TZ


class EventFilter(forms.Form):
    from_date = forms.DateField(label='Từ ngày', widget=forms.DateInput(attrs={'type': 'date'}))
    to_date = forms.DateField(label='Đến ngày', widget=forms.DateInput(attrs={'type': 'date'}))
    employee_id = forms.CharField(label='Employee ID', required=False, max_length=128)

    def clean(self):
        data = super().clean()
        start, end = data.get('from_date'), data.get('to_date')
        if start and end and (end < start or (end - start).days > 366):
            raise forms.ValidationError('Khoảng ngày phải hợp lệ và không quá 366 ngày.')
        if end and end >= datetime.max.date():
            raise forms.ValidationError('Ngày kết thúc không hợp lệ.')
        return data


def event_filter(query):
    today = timezone.localdate(timezone=LOCAL_TZ)
    return EventFilter({
        'from_date': query.get('from', today.replace(day=1).isoformat()),
        'to_date': query.get('to', today.isoformat()),
        'employee_id': query.get('employee_id', ''),
    })
