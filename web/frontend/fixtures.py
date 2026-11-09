"""Synthetic UI examples only. No employee, photo or clock here is production data."""
from datetime import timedelta
from django.utils import timezone

TODAY = timezone.localdate()
NAMES = ["Lê Hoàng Nam", "Nguyễn Minh Anh", "Trần Khánh Linh", "Phạm Đức Huy", "Võ Ngọc Mai", "Đặng Quốc Bảo", "Bùi Thu Hà", "Đỗ Minh Khang", "Hồ Phương Thảo", "Ngô Gia Hân", "Lý Tuấn Kiệt", "Dương Hải Yến"]
EMPLOYEES = [{"id": f"NV{i + 1:03}", "name": name, "role": "Manager" if i == 0 else "Employee"} for i, name in enumerate(NAMES)]


def employee(employee_id):
    return next((e for e in EMPLOYEES if e["id"] == employee_id), None)


def initial_corrections():
    records = []
    reasons = ["Camera chưa ghi nhận lúc tôi đến. Tôi có mặt lúc 08:20.", "Giờ ghi nhận cuối chưa phản ánh buổi làm việc đến 17:45.", "Tôi làm việc tại văn phòng nhưng chưa có bản ghi buổi sáng.", "Nhờ kiểm tra lại mốc giờ vào sau khi thiết bị được kết nối lại."]
    for i in range(7):
        person = EMPLOYEES[(i + 1) % len(EMPLOYEES)]
        records.append({"id": i + 1, "employee_id": person["id"], "work_date": (TODAY - timedelta(days=i // 3 + 1)).isoformat(),
            "proposed_in": "08:20:00", "proposed_out": "17:45:00", "reason": reasons[i % 4],
            "status": "Pending" if i < 4 else ("Approved" if i < 6 else "Rejected"),
            "created_at": (TODAY - timedelta(days=i // 3)).isoformat(),
            "manager": "" if i < 4 else EMPLOYEES[0]["name"],
            "decision_reason": "" if i < 4 else ("Đã đối chiếu và phê duyệt thời gian đề nghị." if i < 6 else "Chưa đủ thông tin đối chiếu, vui lòng bổ sung lý do."),
            "approved_in": "08:20:00" if 4 <= i < 6 else "", "approved_out": "17:45:00" if 4 <= i < 6 else ""})
    records.append({**records[4], "id": 8, "employee_id": "NV002", "work_date": (TODAY - timedelta(days=4)).isoformat(),
        "created_at": (TODAY - timedelta(days=3)).isoformat(), "reason": "Đã đối chiếu và phê duyệt mốc giờ làm việc trong dữ liệu mẫu."})
    return records


def status_for(day, start, end):
    if not start:
        return ["Không phải ngày làm việc"] if day.weekday() > 4 else ["Vắng mặt"]
    if day.weekday() > 4:
        return ["Ghi nhận cuối tuần"]
    labels = []
    if start > "08:30:00":
        labels.append("Đi muộn")
    if end < "17:30:00":
        labels.append("Về sớm ước tính")
    return labels or ["Đúng giờ"]


def attendance_rows(start, end, edits, corrections):
    records = []
    for offset in range((end - start).days + 1):
        day = end - timedelta(days=offset)
        if day > TODAY or day.year < 2026:
            continue
        for index, person in enumerate(EMPLOYEES):
            pattern = (index + day.day) % 9
            check_in = ["08:16:24", "08:25:08", "08:42:16", "08:19:35", "08:27:41", "08:35:12", "08:22:05", "", "09:12:33"][pattern]
            check_out = ["17:42:10", "17:38:42", "17:46:18", "17:12:09", "17:35:06", "17:18:22", "17:40:15", "", "09:12:33"][pattern]
            if day.weekday() > 4:
                check_in = check_out = ""
            original_in, original_out = check_in, check_out
            key = f'{person["id"]}:{day.isoformat()}'
            approved = next((c for c in reversed(corrections) if c["employee_id"] == person["id"] and c["work_date"] == day.isoformat() and c["status"] == "Approved"), None)
            if approved:
                check_in, check_out = approved["approved_in"], approved["approved_out"]
            edit = edits.get(key)
            if edit:
                check_in, check_out = edit["in"], edit["out"]
            corrected = bool(edit or approved)
            records.append({"employee": person, "date": day, "date_iso": day.isoformat(), "check_in": check_in, "check_out": check_out,
                "calculated_in": original_in, "calculated_out": original_out,
                "statuses": status_for(day, check_in, check_out), "corrected": corrected,
                "single": bool(original_in and original_in == original_out), "version": edit["version"] if edit else (2 if approved else 1),
                "detail_url": f'/manager/attendance/{person["id"]}/{day.isoformat()}/', "key": key})
    return records
