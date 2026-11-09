# Kế hoạch triển khai Attendance Web

## 1. Mục tiêu và trạng thái

Xây website hai vai trò đúng Report.pdf SRS v1.2; ưu tiên U005/U006/U009, F10–F13, phần backend F07–F09. Hiện đã có frontend Django Templates cùng preview dữ liệu mẫu; backend PostgreSQL và Edge chưa triển khai. Bộ spec không phải biên bản đạt nghiệm thu.

Kết quả đợt này: một ứng dụng Django Templates + PostgreSQL, nhận detection qua HTTPS, tra cứu attendance, đề nghị/duyệt/sửa với audit, ảnh Manager-only tối đa 30 ngày, CSV UTF-8.

## 2. Phạm vi

| Làm ngay | Hoãn tích hợp Edge | Không làm trong phiên bản này |
|---|---|---|
| Account/login/logout/đổi password | Firmware và đo AI trên ESP32-CAM | HR, lương, phòng ban, chức danh |
| Portal Employee và Manager | Local Control Interface/Manager Mode | Nhiều camera, multi-face, anti-spoofing |
| Ingest detection + ảnh + idempotency | CRUD Employee/FaceTemplate qua local | Notification/email, PDF/Excel |
| Tổng hợp min/max và trạng thái | Đồng bộ gallery/version/cache | Ca linh hoạt, lịch nghỉ lễ nâng cao |
| Correction, sửa trực tiếp, audit | Queue/retry thật trên board | SPA, microservices, Redis/Celery |
| Detection/Unknown history, CSV | Benchmark AT01–AT07 phần thiết bị | Backup/DR production và web offline |

Hoãn không đồng nghĩa xóa khỏi SRS. Website vẫn cần dữ liệu Employee/account được khởi tạo bằng command để phát triển; đây không thay thế luồng enrollment cuối cùng.

## 3. Các mốc thực hiện

### M1 — Nền tảng và quyền

Khởi tạo Django/PostgreSQL, migration Employee/account/activity, session, CSRF, role scope, command khởi tạo, layout và đăng nhập/đổi mật khẩu. Đạt khi hai vai trò dùng được auth và kiểm thử truy cập trái quyền bị chặn ở server. Tasks T01–T03.

### M2 — Nguồn dữ liệu và tính công

Thực hiện schema còn lại, ingest multipart, private media, hash/idempotency, selector ngày công và ảnh hết hạn. Đạt khi cùng ID gửi lại 100 lần chỉ một record/ảnh logic, min/max đúng với bản đến muộn, Unknown không tạo công và ảnh được bảo vệ. Tasks T04–T06.

### M3 — Portal và hiệu chỉnh

Tra cứu cá nhân/quản lý, form đề nghị, duyệt/từ chối, sửa trực tiếp, audit và kiểm soát version. Đạt khi rollback được lỗi audit, không duyệt hai lần và detection gửi bù không ghi đè hiệu chỉnh. Tasks T07–T09.

### M4 — Khai thác và bàn giao

Dashboard gọn, detection/audit history, CSV, hoàn thiện empty/error/mobile/accessibility, kiểm thử và cấu hình deploy HTTPS. Đạt khi AT11–AT14 phần web/server có minh chứng; AT08/AT09 phần server qua kiểm thử. Tasks T10–T12.

### M5 — Cổng nghiệm thu tích hợp sau này

Chỉ bắt đầu khi có firmware/local và hợp đồng gallery thực: nối enrollment/account với dữ liệu server; nhận detection thật; chạy online/offline/retry từ mạng khác LAN; đối chiếu thời gian ACK. Chưa nằm trong đợt triển khai web. Task I01 theo dõi, không chặn bàn giao prototype web nhưng chặn tuyên bố hoàn thành toàn hệ thống.

## 4. Điều kiện bàn giao

- Chạy ứng dụng từ repo theo hướng dẫn, migrate PostgreSQL sạch và tạo account an toàn; không chứa secret/dữ liệu khuôn mặt thật trong git.
- Dùng được các màn hình FRONTEND_SPEC và hợp đồng API_SPEC; không có nút trỏ tới chức năng hoãn.
- Test dùng PostgreSQL, gồm transaction/concurrency; có kết quả rõ của các ca trong TEST_PLAN, tối thiểu 20 thao tác hiệu chỉnh.
- HTTPS hợp lệ, deploy check, private media và tác vụ xóa ảnh được kiểm chứng trên môi trường triển khai; đo riêng mức tuân thủ deadline xóa ảnh.
- Ghi lại phần đạt/chưa đạt, lệnh chạy/test, cấu hình môi trường và giới hạn tích hợp. Không đánh dấu checkbox chỉ vì đã viết code mà chưa qua tiêu chí.

## 5. Giả định và thay đổi

Một công ty, một Edge; Manager quản lý toàn bộ nhân viên; ngôn ngữ Việt; UTC+07:00; lịch thứ Hai–thứ Sáu 08:30–17:30. Stack đã chốt, không mở lựa chọn PostgreSQL/MongoDB trong khi triển khai.

Thay đổi sau này phải chỉ ra yêu cầu bị ảnh hưởng và cập nhật đồng thời spec/API/model/tasks/tests liên quan. Không thêm màn hình quản trị nhân viên trên web hoặc chuyển nhận diện sang server để xử lý thiếu firmware.
