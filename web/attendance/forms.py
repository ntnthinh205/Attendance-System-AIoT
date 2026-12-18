"""Date/identity filters shared by the live attendance page and CSV."""
from datetime import datetime

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.utils import timezone

from .selectors import LOCAL_TZ
from .models import Employee
from .permissions import account_identities


class EmployeeAuthenticationForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not account_identities(user).exists():
            raise forms.ValidationError('Tài khoản chưa liên kết với nhân viên đang hoạt động.', code='inactive')


class EventFilter(forms.Form):
    from_date = forms.DateField(label='Từ ngày', widget=forms.DateInput(attrs={'type': 'date'}))
    to_date = forms.DateField(label='Đến ngày', widget=forms.DateInput(attrs={'type': 'date'}))
    employee_id = forms.CharField(label='Mã nhân viên', required=False, max_length=128)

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


class CorrectionForm(forms.Form):
    work_date = forms.DateField(label='Ngày cần hiệu chỉnh', widget=forms.DateInput(attrs={'type': 'date'}))
    proposed_in = forms.TimeField(label='Giờ vào đề xuất', widget=forms.TimeInput(attrs={'type': 'time', 'step': '1'}, format='%H:%M:%S'))
    proposed_out = forms.TimeField(label='Giờ ra đề xuất', widget=forms.TimeInput(attrs={'type': 'time', 'step': '1'}, format='%H:%M:%S'))
    reason = forms.CharField(label='Lý do', max_length=2000, widget=forms.Textarea(attrs={'rows': 4}))

    def clean_work_date(self):
        value = self.cleaned_data['work_date']
        if value > timezone.localdate(timezone=LOCAL_TZ):
            raise forms.ValidationError('Không thể đề nghị cho ngày trong tương lai.')
        return value

    def clean(self):
        data = super().clean()
        if data.get('proposed_in') and data.get('proposed_out') and data['proposed_in'] > data['proposed_out']:
            self.add_error('proposed_out', 'Giờ ra phải bằng hoặc sau giờ vào.')
        return data


class EditForm(forms.Form):
    effective_in = forms.TimeField(label='Giờ vào có hiệu lực', widget=forms.TimeInput(attrs={'type': 'time', 'step': '1'}, format='%H:%M:%S'))
    effective_out = forms.TimeField(label='Giờ ra có hiệu lực', widget=forms.TimeInput(attrs={'type': 'time', 'step': '1'}, format='%H:%M:%S'))
    reason = forms.CharField(label='Lý do chỉnh sửa', max_length=2000, widget=forms.Textarea(attrs={'rows': 3}))
    expected_version = forms.IntegerField(min_value=0, widget=forms.HiddenInput())

    def clean(self):
        data = super().clean()
        if data.get('effective_in') and data.get('effective_out') and data['effective_in'] > data['effective_out']:
            self.add_error('effective_out', 'Giờ ra phải bằng hoặc sau giờ vào.')
        return data


class DecisionForm(forms.Form):
    action = forms.ChoiceField(label='Quyết định', choices=[('approve', 'Phê duyệt'), ('reject', 'Từ chối')])
    approved_in = forms.TimeField(label='Giờ vào phê duyệt', required=False,
                                 widget=forms.TimeInput(attrs={'type': 'time', 'step': '1'}, format='%H:%M:%S'))
    approved_out = forms.TimeField(label='Giờ ra phê duyệt', required=False,
                                  widget=forms.TimeInput(attrs={'type': 'time', 'step': '1'}, format='%H:%M:%S'))
    decision_reason = forms.CharField(label='Lý do quyết định', required=False, max_length=2000,
                                     widget=forms.Textarea(attrs={'rows': 3}))
    expected_version = forms.IntegerField(min_value=0, required=False, widget=forms.HiddenInput())

    def clean(self):
        data = super().clean()
        if data.get('action') == 'approve' and data.get('expected_version') is None:
            self.add_error('expected_version', 'Cần phiên bản điểm danh đã xem trước khi duyệt.')
        if data.get('action') == 'reject' and not data.get('decision_reason'):
            self.add_error('decision_reason', 'Cần nêu lý do từ chối.')
        if bool(data.get('approved_in')) != bool(data.get('approved_out')):
            self.add_error(None, 'Cần cung cấp đủ hai mốc giờ hoặc giữ nguyên đề xuất.')
        if data.get('approved_in') and data.get('approved_out') and data['approved_in'] > data['approved_out']:
            self.add_error('approved_out', 'Giờ ra phải bằng hoặc sau giờ vào.')
        return data
