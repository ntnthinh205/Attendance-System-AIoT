# Attendance Web — Tài liệu thiết kế và triển khai

**Requirements authority:** [Report.pdf](Report.pdf), v1.3. Read the
[review and requirement gaps](docs/SRS_REVIEW.md) and [AGENTS.md](../AGENTS.md).
Employee CRUD belongs only to the local face-authenticated Manager workflow;
canonical Employee/Face Data belongs on the server. Deferrals in older planning
notes are unfinished Musts, not permission to reduce the SRS.

For a beginner-friendly guide to the complete project, use
[SETUP.md](../docs/SETUP.md) and [CODEBASE.md](../docs/CODEBASE.md).
Live/demo settings now share `config/base.py`; live settings no longer inherit
from the demo. Existing web routes, auth, database schema and templates are preserved.

## PostgreSQL và dữ liệu ESP32

ESP32-S3 gửi lượt nhận diện và ảnh đến FastAPI. PostgreSQL lưu sự kiện,
giờ điểm danh, dữ liệu nhân viên và thư viện khuôn mặt chính thức. Django
dùng `config.settings` và tài khoản đã liên kết để hiển thị dữ liệu thật.
Nhân viên xem điểm danh và gửi đề nghị hiệu chỉnh. Quản lý xem lịch sử
nhận diện và ảnh, xử lý hiệu chỉnh có nhật ký và xuất CSV.

Thêm, sửa và ngừng hoạt động nhân viên thực hiện trong chế độ Quản lý
trên bo. Cơ sở dữ liệu mới có thể dùng `faces.json` để nhập mẫu lần đầu.
[Khởi động hệ thống](../README.md) · [Cài đặt lần đầu](../docs/SETUP.md) ·
[Trạng thái kiểm thử và nghiệm thu](../docs/VERIFICATION.md)

## Chạy frontend xem thử

```bash
.venv/bin/python web/manage.py runserver 127.0.0.1:8001 --settings=config.preview_settings
```

Chạy lệnh từ thư mục gốc sau khi cài các gói Python. Bản xem thử dùng
tài khoản `manager` hoặc `employee` với mật khẩu mẫu `demo-attendance`
và chạy độc lập với PostgreSQL. [Đăng nhập bản xem thử](http://127.0.0.1:8001/login/)

## Đọc tài liệu

| Tài liệu | Nội dung |
|---|---|
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Ranh giới hệ thống, công nghệ, luồng dữ liệu, triển khai |
| [DESIGN_REDESIGN](docs/DESIGN_REDESIGN.md) | Audit, hệ giao diện mới và kết quả kiểm tra redesign |
| [FRONTEND_IMPLEMENTATION](docs/FRONTEND_IMPLEMENTATION.md) | Chạy preview, thiết kế, context và kiểm thử frontend |
| [FRONTEND_SPEC](docs/FRONTEND_SPEC.md) | Màn hình, quyền, biểu mẫu và trạng thái giao diện |
| [BACKEND_SPEC](docs/BACKEND_SPEC.md) | Nghiệp vụ, giao dịch, phân quyền, ảnh và tác vụ định kỳ |
| [DATA_MODEL](docs/DATA_MODEL.md) | Thực thể, quan hệ, ràng buộc và dữ liệu lịch sử |
| [API_SPEC](docs/API_SPEC.md) | Route web, form và hợp đồng upload detection |
| [PLAN](PLAN.md) | Phạm vi, thứ tự thực hiện và điều kiện bàn giao |
| [TASKS](TASKS.md) | Checklist có phụ thuộc và điều kiện hoàn thành |
| [TEST_PLAN](docs/TEST_PLAN.md) | Kiểm thử, dữ liệu mẫu và truy vết yêu cầu |

## Quy ước

- Report.pdf là nguồn yêu cầu gốc. Số trang tham chiếu là số in ở chân trang, không phải chỉ số trang của trình đọc PDF.
- Bộ tài liệu này là thiết kế đề xuất cho đợt Web + Backend, không thay thế trạng thái phê duyệt của SRS.
- Tên route, tên trường, stack, phân trang và cách triển khai là quyết định thiết kế; không gán chúng thành yêu cầu bắt buộc của Report.
- Khi có mâu thuẫn, ưu tiên Report và ghi lại quyết định sửa thiết kế. Không âm thầm cắt một yêu cầu Must.
- Phạm vi hoãn được liệt kê trong PLAN; không được dùng kết quả web để tuyên bố đã nghiệm thu toàn bộ G1–G3.

## Quyết định đã chốt

Django 5.2 LTS, Django Templates và PostgreSQL phục vụ giao diện tiếng Việt
cho một công ty, một thiết bị và hai vai trò Nhân viên, Quản lý. Website Django
dùng cổng 8000 theo mặc định. API dành cho ESP32-S3 chạy riêng trên cổng 8766
và dùng chung PostgreSQL với website.

Frontend dùng HTML, CSS và JavaScript do Django phục vụ. ESP32-S3 thực
hiện nhận diện và phục vụ giao diện Quản lý tại chỗ.
