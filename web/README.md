# Attendance Web — Tài liệu thiết kế và triển khai

**Requirements authority:** [Report.pdf](Report.pdf), v1.2 Approved. Read the
[review and requirement gaps](docs/SRS_REVIEW.md) and [AGENTS.md](../AGENTS.md).
Employee CRUD belongs only to the local face-authenticated Manager workflow;
canonical Employee/Face Data belongs on the server. Deferrals in older planning
notes are unfinished Musts, not permission to reduce the SRS.

For a beginner-friendly guide to the complete project, use
[SETUP.md](../docs/SETUP.md) and [CODEBASE.md](../docs/CODEBASE.md).
Live/demo settings now share `config/base.py`; live settings no longer inherit
from the demo. Existing web routes, auth, database schema and templates are preserved.

## PostgreSQL và dữ liệu ESP32

Đã có luồng thử nghiệm **ESP32 → FastAPI → PostgreSQL → Django web**.
Xem [hướng dẫn chạy tại root](../docs/SETUP.md).
`manage.py` mặc định dùng `config.settings` với PostgreSQL và Django auth thật;
các trang manager hiển thị sự kiện đã commit và tổng hợp giờ đầu/cuối theo ngày.
Đây chưa phải toàn bộ backend trong các đặc tả: chưa có workflow hiệu chỉnh/audit,
vòng đời Employee hoặc ingest ảnh. Đã bổ sung Unknown history, trạng thái quan sát và CSV cho luồng thật. `faces.json` vẫn là nguồn gallery tạm thời; viewer không còn cho ghi đăng ký thiếu xác thực.
Phần preview và checklist thiết kế bên dưới giữ độc lập với luồng dữ liệu thật.

Website hỗ trợ hệ thống điểm danh AIoT cho công ty 10–50 nhân viên, dựa trên [Report.pdf](Report.pdf), SRS v1.2 Approved ngày 17/10/2026.

**Trạng thái:** đã có frontend Django Templates, preview dữ liệu mẫu và luồng thử nghiệm sự kiện ESP32/PostgreSQL ở trên. Chưa triển khai đầy đủ backend trong các đặc tả hoặc kiểm thử nghiệm thu hệ thống; các checklist nghiệp vụ vẫn giữ chưa hoàn thành.

## Chạy frontend xem thử

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py runserver 127.0.0.1:8000 --settings=config.preview_settings
```

Mở http://127.0.0.1:8000 và dùng tài khoản mẫu manager hoặc employee, mật khẩu demo-attendance. Bản xem thử không cần database; đây không phải cấu hình production. Xem [hướng dẫn frontend](docs/FRONTEND_IMPLEMENTATION.md) để kiểm tra và nối backend.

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

Django 5.2 LTS + Django Templates + PostgreSQL; giao diện tiếng Việt; một công ty, một Edge, hai vai trò Employee/Manager. Website và API cùng origin. Không dùng MongoDB, SPA, Redis, Celery hoặc microservices trong đợt này.

Frontend ở đây là HTML/CSS/JavaScript do Django phục vụ, không phải một dịch vụ React riêng. Nhận diện chính chạy trên ESP32-CAM. CRUD Employee/Face Data và Manager Mode thuộc giao diện local, hoãn sang đợt tích hợp Edge.
