"""Disposable frontend preview adapter. Replace with authenticated DB views for production.

shortcut: single-process in-memory sessions and synthetic data, replace when implementing backend.
"""
import csv
import calendar
from datetime import date, timedelta
from functools import wraps

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST, require_http_methods

from .fixtures import TODAY, EMPLOYEES, employee, attendance_rows, initial_corrections
from .forms import CorrectionForm, DateRangeForm, DecisionForm, EditForm, PasswordForm, PreviewLoginForm


def require_actor(manager=False):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if not request.session.get("actor"):
                return redirect(reverse("login") + "?next=" + request.get_full_path())
            if manager and request.session["actor"] != "manager":
                return page(request, "error.html", {"title": "Không có quyền truy cập", "error_message": "Tài khoản nhân viên không được truy cập khu vực quản lý.", "error_code": "403"}, status=403)
            return view(request, *args, **kwargs)
        return wrapped
    return decorator


def records(request):
    return request.session.get("corrections", initial_corrections())


def all_rows(request, start, end):
    return attendance_rows(start, end, request.session.get("edits", {}), records(request))


def page(request, template, context=None, status=200):
    actor = request.session.get("actor")
    data = {"actor": actor, "is_manager": actor == "manager", "person": EMPLOYEES[0 if actor == "manager" else 1],
        "today": TODAY, "pending_count": sum(c["status"] == "Pending" for c in records(request)),
        "employees": EMPLOYEES, "section": "", "title": "Điểm danh"}
    data.update(context or {})
    return render(request, "frontend/" + template, data, status=status)


def paginate(request, items):
    return Paginator(items, 25).get_page(request.GET.get("page", 1))


def date_range(request, allow_employee=True):
    params = {"from_date": request.GET.get("from", TODAY.replace(day=1).isoformat()),
        "to_date": request.GET.get("to", TODAY.isoformat()), "employee_id": request.GET.get("employee_id", "") if allow_employee else ""}
    form = DateRangeForm(params)
    if not form.is_valid():
        return form, []
    data = form.cleaned_data
    rows = all_rows(request, data["from_date"], data["to_date"])
    if allow_employee and data["employee_id"]:
        rows = [r for r in rows if r["employee"]["id"] == data["employee_id"]]
    if not allow_employee:
        actor_id = EMPLOYEES[0 if request.session["actor"] == "manager" else 1]["id"]
        rows = [r for r in rows if r["employee"]["id"] == actor_id]
    return form, rows


def get_row(request, employee_id, work_date):
    if not employee(employee_id):
        raise Http404
    try:
        day = date.fromisoformat(work_date)
    except ValueError:
        raise Http404
    if day > TODAY or day.year < 2026:
        raise Http404
    return next(r for r in all_rows(request, day, day) if r["employee"]["id"] == employee_id)


def home(request):
    if not request.session.get("actor"):
        return redirect("login")
    return redirect("dashboard" if request.session["actor"] == "manager" else "my_attendance")


@require_http_methods(["GET", "POST"])
def login(request):
    form = PreviewLoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        # Preview identity selection, never a substitute for Django authentication.
        request.session.cycle_key()
        request.session["actor"] = form.cleaned_data["username"]
        destination = request.GET.get("next", "")
        if destination and url_has_allowed_host_and_scheme(destination, allowed_hosts={request.get_host()}):
            return redirect(destination)
        return redirect("home")
    return page(request, "login.html", {"form": form, "title": "Đăng nhập"})


@require_POST
def logout(request):
    request.session.flush()
    return redirect("login")


@require_actor()
@require_http_methods(["GET", "POST"])
def password(request):
    form = PasswordForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        messages.info(request, "Biểu mẫu hợp lệ. Bản xem thử không thay đổi mật khẩu.")
    return page(request, "password.html", {"form": form, "section": "password", "title": "Đổi mật khẩu"})


@require_actor(manager=True)
def dashboard(request):
    try:
        selected = date.fromisoformat(request.GET.get("date", TODAY.isoformat()))
        if selected > TODAY or selected.year < 2026:
            raise ValueError
    except ValueError:
        return page(request, "error.html", {"title": "Ngày không hợp lệ", "error_message": "Vui lòng chọn ngày từ năm 2026 đến hôm nay.", "error_code": "400"}, status=400)
    rows = all_rows(request, selected, selected)
    metrics = [
        {"label": "Đã ghi nhận", "value": sum(bool(r["check_in"]) for r in rows), "icon": "users", "note": "Nhân viên có giờ điểm danh"},
        {"label": "Đi muộn", "value": sum("Đi muộn" in r["statuses"] for r in rows), "icon": "clock", "note": "Giờ vào sau 08:30"},
        {"label": "Về sớm ước tính", "value": sum("Về sớm ước tính" in r["statuses"] for r in rows), "icon": "calendar-check", "note": "Ghi nhận cuối trước 17:30"},
        {"label": "Vắng mặt", "value": sum("Vắng mặt" in r["statuses"] for r in rows), "icon": "calendar", "note": "Theo mốc dữ liệu mẫu 18:10"},
    ]
    return page(request, "dashboard.html", {"title": "Tổng quan điểm danh", "section": "dashboard", "selected": selected,
        "rows": rows[:6], "metrics": metrics, "queue": [dict(c, employee=employee(c["employee_id"])) for c in records(request) if c["status"] == "Pending"][:3]})


@require_actor()
def attendance(request):
    manager_view = request.path.startswith("/manager/")
    if not manager_view:
        return personal_calendar(request)
    if request.session["actor"] != "manager":
        return page(request, "error.html", {"title": "Không có quyền truy cập", "error_message": "Chỉ quản lý được xem điểm danh toàn công ty.", "error_code": "403"}, status=403)
    form, rows = date_range(request, manager_view)
    return page(request, "attendance.html", {"title": "Điểm danh nhân viên" if manager_view else "Điểm danh của tôi", "section": "attendance" if manager_view else "my_attendance",
        "filter_form": form, "page_obj": paginate(request, rows), "manager_view": manager_view,
        "summary": {"total": len(rows), "corrected": sum(r["corrected"] for r in rows), "late": sum("Đi muộn" in r["statuses"] for r in rows)}})


def personal_calendar(request):
    month_value = request.GET.get("month", TODAY.strftime("%Y-%m"))
    try:
        if len(month_value) != 7 or month_value[4] != "-":
            raise ValueError
        first = date.fromisoformat(month_value + "-01")
        if first.year < 2026 or first > TODAY.replace(day=1):
            raise ValueError
    except ValueError:
        return page(request, "error.html", {"title": "Tháng không hợp lệ", "error_message": "Vui lòng chọn tháng từ tháng 01/2026 đến tháng hiện tại.", "error_code": "400"}, status=400)
    last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
    person_id = EMPLOYEES[0 if request.session["actor"] == "manager" else 1]["id"]
    own_requests = sorted([c for c in records(request) if c["employee_id"] == person_id], key=lambda c: (c["created_at"], c["id"]), reverse=True)
    rows = {r["date_iso"]: r for r in all_rows(request, first, last) if r["employee"]["id"] == person_id}
    weeks = []
    counts = {"recorded": 0, "pending": 0, "approved": 0}
    for week in calendar.Calendar(firstweekday=0).monthdatescalendar(first.year, first.month):
        cells = []
        for day in week:
            in_month = day.month == first.month
            row = rows.get(day.isoformat()) if in_month else None
            matching = [c for c in own_requests if c["work_date"] == day.isoformat()] if in_month else []
            # A new pending request takes priority over an earlier approved correction.
            correction = next((c for c in matching if c["status"] == "Pending"), None)
            correction = correction or next((c for c in matching if c["status"] == "Approved"), None)
            correction = correction or next(iter(matching), None)
            state = correction["status"].lower() if correction else "normal"
            if not in_month or day > TODAY:
                state = "outside" if not in_month else "future"
            if in_month:
                counts["recorded"] += bool(row and row["check_in"])
                counts["pending"] += state == "pending"
                counts["approved"] += state == "approved"
            if correction:
                url = reverse("my_corrections") + "?status=" + correction["status"]
            else:
                url = reverse("correction_new") + "?date=" + day.isoformat()
            cells.append({"date": day, "date_iso": day.isoformat(), "in_month": in_month, "is_today": day == TODAY,
                "future": day > TODAY, "weekend": day.weekday() >= 5, "row": row, "state": state,
                "request": correction, "url": url, "start": row["check_in"][:5] if row and row["check_in"] else "",
                "end": row["check_out"][:5] if row and row["check_out"] else ""})
        weeks.append(cells)
    previous = first - timedelta(days=1)
    following = last + timedelta(days=1)
    return page(request, "calendar.html", {"title": "Điểm danh của tôi", "section": "my_attendance", "month": first,
        "month_value": month_value, "max_month": TODAY.strftime("%Y-%m"), "weeks": weeks, "counts": counts,
        "previous_month": previous.strftime("%Y-%m") if previous.year >= 2026 else "",
        "next_month": following.strftime("%Y-%m") if following <= TODAY else ""})


@require_actor(manager=True)
def detail(request, employee_id, work_date):
    row = get_row(request, employee_id, work_date)
    form = EditForm(initial={"effective_in": row["check_in"], "effective_out": row["check_out"], "expected_version": row["version"]})
    return detail_page(request, row, form)


def detail_page(request, row, form, status=200):
    audits = request.session.get("audits", {}).get(row["key"], [])
    if row["corrected"] and not audits:
        audits = [{"manager": EMPLOYEES[0]["name"], "reason": "Đã đối chiếu theo yêu cầu hiệu chỉnh mẫu.", "old_in": row["calculated_in"], "old_out": row["calculated_out"], "new_in": row["check_in"], "new_out": row["check_out"], "source": "Duyệt yêu cầu mẫu", "at": "18:10"}]
    times = []
    if row["calculated_in"]:
        times.append(row["calculated_in"])
    if row["calculated_out"] and row["calculated_out"] != row["calculated_in"]:
        times.append(row["calculated_out"])
    sessions = []
    for turn, idx in enumerate(range(0, len(times), 2), start=1):
        out_at = times[idx + 1] if idx + 1 < len(times) else ""
        sessions.append({"turn": turn, "check_in": times[idx], "check_out": out_at, "open": not out_at, "in_image_url": "", "out_image_url": ""})
    return page(request, "detail.html", {"title": "Chi tiết điểm danh", "section": "attendance", "row": row, "form": form, "audits": audits, "sessions": sessions}, status=status)


def save_edit(request, row, start, end, reason, source):
    edits = request.session.get("edits", {})
    edits[row["key"]] = {"in": start, "out": end, "version": row["version"] + 1}
    audits = request.session.get("audits", {})
    audits.setdefault(row["key"], []).insert(0, {"manager": EMPLOYEES[0]["name"], "reason": reason, "old_in": row["check_in"], "old_out": row["check_out"], "new_in": start, "new_out": end, "source": source, "at": "Phiên xem thử"})
    request.session["edits"] = edits
    request.session["audits"] = audits


@require_actor(manager=True)
@require_POST
def edit(request, employee_id, work_date):
    row = get_row(request, employee_id, work_date)
    form = EditForm(request.POST)
    if form.is_valid():
        if form.cleaned_data["expected_version"] != row["version"]:
            form.add_error(None, "Dữ liệu đã thay đổi. Vui lòng tải lại trang trước khi chỉnh sửa.")
            return detail_page(request, row, form, status=409)
        data = form.cleaned_data
        save_edit(request, row, data["effective_in"].isoformat(), data["effective_out"].isoformat(), data["reason"], "Sửa trực tiếp")
        messages.success(request, "Đã cập nhật giờ và lịch sử trong phiên xem thử.")
        return redirect(row["detail_url"])
    return detail_page(request, row, form)


@require_actor()
def corrections(request):
    manager_view = request.path.startswith("/manager/")
    if manager_view and request.session["actor"] != "manager":
        return page(request, "error.html", {"title": "Không có quyền truy cập", "error_message": "Chỉ quản lý được xử lý đề nghị.", "error_code": "403"}, status=403)
    selected = request.GET.get("status", "Pending" if manager_view else "")
    selected_employee = request.GET.get("employee_id", "") if manager_view else ""
    valid_filter = selected in ("", "Pending", "Approved", "Rejected") and (not selected_employee or employee(selected_employee))
    items = []
    if valid_filter:
        for item in reversed(records(request)):
            if not manager_view and item["employee_id"] != EMPLOYEES[0 if request.session["actor"] == "manager" else 1]["id"]:
                continue
            if (selected and item["status"] != selected) or (selected_employee and item["employee_id"] != selected_employee):
                continue
            items.append(dict(item, employee=employee(item["employee_id"]), date=date.fromisoformat(item["work_date"])))
        items.sort(key=lambda c: (c["created_at"], c["id"]), reverse=True)
    return page(request, "corrections.html", {"title": "Yêu cầu hiệu chỉnh" if manager_view else "Yêu cầu của tôi", "section": "corrections" if manager_view else "my_corrections",
        "manager_view": manager_view, "selected_status": selected, "selected_employee": selected_employee, "invalid_filter": not valid_filter, "page_obj": paginate(request, items)})


@require_actor()
@require_http_methods(["GET", "POST"])
def correction_new(request):
    form = CorrectionForm(request.POST or None, initial={"work_date": request.GET.get("date", (TODAY - timedelta(days=1)).isoformat())})
    actor_id = EMPLOYEES[0 if request.session["actor"] == "manager" else 1]["id"]
    if request.method == "POST" and form.is_valid():
        items = records(request)
        data = form.cleaned_data
        day = data["work_date"].isoformat()
        if any(c["status"] == "Pending" and c["work_date"] == day and c["employee_id"] == actor_id for c in items):
            form.add_error("work_date", "Bạn đã có yêu cầu đang chờ cho ngày này.")
        else:
            items.append({"id": max([c["id"] for c in items], default=0) + 1, "employee_id": actor_id, "work_date": day,
                "proposed_in": data["proposed_in"].isoformat(), "proposed_out": data["proposed_out"].isoformat(), "reason": data["reason"],
                "status": "Pending", "created_at": TODAY.isoformat(), "manager": "", "decision_reason": "", "approved_in": "", "approved_out": ""})
            request.session["corrections"] = items
            messages.success(request, "Đã ghi nhận yêu cầu mẫu. Bạn có thể chuyển sang vai trò quản lý để thử phê duyệt.")
            return redirect("my_corrections")
    return page(request, "correction_form.html", {"title": "Đề nghị hiệu chỉnh", "section": "my_corrections", "form": form})


def get_correction(request, record_id):
    result = next((c for c in records(request) if c["id"] == record_id), None)
    if result is None:
        raise Http404
    return result


def correction_page(request, item, form=None, status=200):
    row = get_row(request, item["employee_id"], item["work_date"])
    form = form or DecisionForm(initial={"action": "approve", "approved_in": item["proposed_in"], "approved_out": item["proposed_out"], "decision_reason": item["reason"], "expected_version": row["version"]})
    times = []
    if row["calculated_in"]:
        times.append(row["calculated_in"])
    if row["calculated_out"] and row["calculated_out"] != row["calculated_in"]:
        times.append(row["calculated_out"])
    detections = []
    for index, at in enumerate(times):
        tag = "Ghi nhận duy nhất" if len(times) == 1 else ("Giờ vào đầu tiên" if index == 0 else "Ghi nhận cuối")
        detections.append({
            "id": index + 1,
            "detection_id": f'cam01-{row["date_iso"].replace("-", "")}-{row["employee"]["id"]}-{at.replace(":", "")}',
            "at": at,
            "device_id": "cam01",
            "score": "0.9100",
            "tag": tag,
            "image_status": "preview",
            "image_url": reverse("detection_image", args=[index + 1]),
        })
    sessions = []
    for turn, idx in enumerate(range(0, len(detections), 2), start=1):
        in_scan = detections[idx]
        out_scan = detections[idx + 1] if idx + 1 < len(detections) else None
        sessions.append({
            "turn": turn,
            "check_in": in_scan["at"],
            "check_out": out_scan["at"] if out_scan else "",
            "duration": "",
            "open": out_scan is None,
            "in_scan": in_scan,
            "out_scan": out_scan,
            "is_requested": turn == 1,
        })
    return page(request, "correction_detail.html", {"title": "Xử lý yêu cầu hiệu chỉnh", "section": "corrections", "item": dict(item, employee=employee(item["employee_id"]), date=date.fromisoformat(item["work_date"])), "row": row, "form": form, "detections": detections, "sessions": sessions}, status=status)


@require_actor(manager=True)
def correction_detail(request, record_id):
    return correction_page(request, get_correction(request, record_id))


@require_actor(manager=True)
@require_POST
def decision(request, record_id):
    item = get_correction(request, record_id)
    form = DecisionForm(request.POST)
    if item["status"] != "Pending":
        form.is_valid()
        form.add_error(None, "Yêu cầu đã được xử lý. Vui lòng tải lại để xem kết quả.")
        return correction_page(request, item, form, status=409)
    if form.is_valid():
        data = form.cleaned_data
        row = get_row(request, item["employee_id"], item["work_date"])
        if data["action"] == "approve":
            if data["expected_version"] != row["version"]:
                form.add_error(None, "Điểm danh đã thay đổi. Vui lòng tải lại trước khi duyệt.")
                return correction_page(request, item, form, status=409)
            start = data["approved_in"].isoformat() if data["approved_in"] else item["proposed_in"]
            end = data["approved_out"].isoformat() if data["approved_out"] else item["proposed_out"]
            if (start, end) != (item["proposed_in"], item["proposed_out"]) and not data["decision_reason"]:
                form.add_error("decision_reason", "Vui lòng nêu lý do khi thay đổi giờ đề xuất.")
                return correction_page(request, item, form)
            save_edit(request, row, start, end, data["decision_reason"] or item["reason"], "Duyệt yêu cầu")
            item.update(status="Approved", approved_in=start, approved_out=end)
        else:
            item["status"] = "Rejected"
        item.update(manager=EMPLOYEES[0]["name"], decision_reason=data["decision_reason"] or item["reason"])
        request.session["corrections"] = [item if c["id"] == record_id else c for c in records(request)]
        messages.success(request, "Đã xử lý yêu cầu trong phiên xem thử.")
        return redirect("correction_detail", record_id=record_id)
    return correction_page(request, item, form)


@require_actor(manager=True)
def detections(request):
    form, rows = date_range(request)
    result = request.GET.get("result", "")
    items = []
    filter_error = ""
    if result not in ("", "Recognized", "Unknown") or (result == "Unknown" and request.GET.get("employee_id")):
        filter_error = "Bộ lọc Không xác định không kết hợp với một nhân viên cụ thể."
    elif form.is_valid():
        serial = 1
        for row in rows:
            if row["calculated_in"] and result != "Unknown":
                for at in set([row["calculated_in"], row["calculated_out"]]):
                    items.append({"id": serial, "employee": row["employee"], "date": row["date"], "at": at,
                        "detection_id": f'cam01-{row["date_iso"].replace("-", "")}-{row["employee"]["id"]}-{at.replace(":", "")}', "score": "0.91", "result": "Recognized"})
                    serial += 1
        if result != "Recognized" and not request.GET.get("employee_id"):
            for offset in range(4):
                day = TODAY - timedelta(days=offset)
                if form.cleaned_data["from_date"] <= day <= form.cleaned_data["to_date"]:
                    items.append({"id": 900 + offset, "employee": None, "date": day, "at": "10:18:32", "detection_id": f'cam01-{day.isoformat()}-unknown', "score": "0.42", "result": "Unknown"})
    items.sort(key=lambda d: (d["date"], d["at"], d["detection_id"]), reverse=True)
    return page(request, "detections.html", {"title": "Lịch sử nhận diện", "section": "detections", "filter_form": form, "selected_result": result, "filter_error": filter_error, "page_obj": paginate(request, items)})


@require_actor(manager=True)
def image(request, record_id):
    return page(request, "error.html", {"title": "Không có ảnh trong bản xem thử", "error_message": "Dữ liệu mẫu không kèm ảnh khuôn mặt. Backend sẽ kiểm tra quyền và hạn 30 ngày trước khi phục vụ ảnh thật.", "error_code": "Ảnh mẫu"}, status=404)


@require_actor(manager=True)
def export_csv(request):
    form, rows = date_range(request)
    if not form.is_valid():
        return page(request, "error.html", {"title": "Không thể xuất báo cáo", "error_message": "Khoảng ngày hoặc nhân viên không hợp lệ. Vui lòng kiểm tra bộ lọc.", "error_code": "400"}, status=400)
    response = HttpResponse(content_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="attendance-preview.csv"', "Cache-Control": "private, no-store"})
    writer = csv.writer(response)
    writer.writerow(["Employee ID", "Name", "Date", "Check-in", "Check-out", "Status"])
    for row in rows:
        writer.writerow([row["employee"]["id"], row["employee"]["name"], row["date_iso"], row["check_in"], row["check_out"], "; ".join(row["statuses"])])
    return response
