from django import forms
from .fixtures import TODAY, EMPLOYEES

class DateRangeForm(forms.Form):
    from_date = forms.DateField(label="Từ ngày", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    to_date = forms.DateField(label="Đến ngày", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    employee_id = forms.ChoiceField(label="Nhân viên", required=False,
        choices=[("", "Tất cả nhân viên")] + [(e["id"], e["name"]) for e in EMPLOYEES])

    def clean(self):
        data = super().clean()
        if data.get("from_date") and data.get("to_date") and data["from_date"] > data["to_date"]:
            self.add_error("to_date", "Ngày kết thúc phải bằng hoặc sau ngày bắt đầu.")
        if data.get("from_date") and data.get("to_date") and (data["to_date"] - data["from_date"]).days > 366:
            self.add_error("to_date", "Bản xem thử hỗ trợ tối đa 366 ngày mỗi lần.")
        return data

class CorrectionForm(forms.Form):
    work_date = forms.DateField(label="Ngày cần hiệu chỉnh", widget=forms.DateInput(attrs={"type": "date", "max": TODAY.isoformat()}, format="%Y-%m-%d"))
    proposed_in = forms.TimeField(label="Giờ vào đề xuất", widget=forms.TimeInput(attrs={"type": "time", "step": "1"}, format="%H:%M:%S"))
    proposed_out = forms.TimeField(label="Giờ ra đề xuất", widget=forms.TimeInput(attrs={"type": "time", "step": "1"}, format="%H:%M:%S"))
    reason = forms.CharField(label="Lý do hiệu chỉnh", max_length=2000, widget=forms.Textarea(attrs={"rows": 4, "placeholder": "Mô tả thời gian thực tế và lý do cần điều chỉnh"}))

    def clean_work_date(self):
        value = self.cleaned_data["work_date"]
        if value > TODAY:
            raise forms.ValidationError("Không thể đề nghị cho ngày trong tương lai.")
        if value.year < 2026:
            raise forms.ValidationError("Dữ liệu xem thử bắt đầu từ năm 2026.")
        return value

    def clean(self):
        data = super().clean()
        if data.get("proposed_in") and data.get("proposed_out") and data["proposed_in"] > data["proposed_out"]:
            self.add_error("proposed_out", "Giờ ra phải bằng hoặc sau giờ vào.")
        return data

class EditForm(forms.Form):
    effective_in = forms.TimeField(label="Giờ vào có hiệu lực", widget=forms.TimeInput(attrs={"type": "time", "step": "1"}, format="%H:%M:%S"))
    effective_out = forms.TimeField(label="Giờ ra có hiệu lực", widget=forms.TimeInput(attrs={"type": "time", "step": "1"}, format="%H:%M:%S"))
    reason = forms.CharField(label="Lý do chỉnh sửa", max_length=2000, widget=forms.Textarea(attrs={"rows": 3}))
    expected_version = forms.IntegerField(widget=forms.HiddenInput(), min_value=0)

    def clean(self):
        data = super().clean()
        if data.get("effective_in") and data.get("effective_out") and data["effective_in"] > data["effective_out"]:
            self.add_error("effective_out", "Giờ ra phải bằng hoặc sau giờ vào.")
        return data

class DecisionForm(forms.Form):
    action = forms.ChoiceField(label="Quyết định", choices=[("approve", "Phê duyệt"), ("reject", "Từ chối")])
    approved_in = forms.TimeField(label="Giờ vào phê duyệt", required=False, widget=forms.TimeInput(attrs={"type": "time", "step": "1"}, format="%H:%M:%S"))
    approved_out = forms.TimeField(label="Giờ ra phê duyệt", required=False, widget=forms.TimeInput(attrs={"type": "time", "step": "1"}, format="%H:%M:%S"))
    decision_reason = forms.CharField(label="Lý do quyết định", required=False, max_length=2000, widget=forms.Textarea(attrs={"rows": 3}))
    expected_version = forms.IntegerField(widget=forms.HiddenInput(), required=False, min_value=0)

    def clean(self):
        data = super().clean()
        if data.get("action") == "reject":
            if not data.get("decision_reason"):
                self.add_error("decision_reason", "Vui lòng nêu lý do từ chối.")
        else:
            if data.get("expected_version") is None:
                self.add_error(None, "Thiếu phiên bản dữ liệu. Vui lòng tải lại trang.")
            start, end = data.get("approved_in"), data.get("approved_out")
            if bool(start) != bool(end):
                self.add_error("approved_out", "Nhập đủ cả hai mốc giờ hoặc để trống cả hai.")
            elif start and end and start > end:
                self.add_error("approved_out", "Giờ ra phải bằng hoặc sau giờ vào.")
        return data

class PreviewLoginForm(forms.Form):
    username = forms.CharField(label="Tên đăng nhập", widget=forms.TextInput(attrs={"autocomplete": "username"}))
    password = forms.CharField(label="Mật khẩu", widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    def clean(self):
        data = super().clean()
        if data.get("username") and data.get("password"):
            if data["username"] not in ("manager", "employee") or data["password"] != "demo-attendance":
                raise forms.ValidationError("Tên đăng nhập hoặc mật khẩu mẫu không đúng.")
        return data

class PasswordForm(forms.Form):
    old_password = forms.CharField(label="Mật khẩu hiện tại", widget=forms.PasswordInput())
    new_password1 = forms.CharField(label="Mật khẩu mới", min_length=10, widget=forms.PasswordInput())
    new_password2 = forms.CharField(label="Nhập lại mật khẩu mới", widget=forms.PasswordInput())

    def clean(self):
        data = super().clean()
        if data.get("new_password1") != data.get("new_password2"):
            self.add_error("new_password2", "Mật khẩu xác nhận chưa khớp.")
        return data
