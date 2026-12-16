# Kiến trúc hệ thống

> SRS v1.3 is authoritative. See [SRS_REVIEW.md](SRS_REVIEW.md) for the original review,
> fixed deviations, protocol changes and missing Musts. Planning deferrals below
> do not waive requirements or authorize different ownership boundaries.

Hiện đã có luồng thử nghiệm firmware ESP32 hiện tại → FastAPI → PostgreSQL → Django web,
với đăng nhập staff và trang chỉ đọc sự kiện/tổng hợp ngày. Xem [hướng dẫn chạy](../../docs/SETUP.md).
Các mục bên dưới mô tả kiến trúc đích; chưa coi workflow Correction/Audit, Employee lifecycle,
ingest ảnh hoặc credential gắn device là đã triển khai trong luồng thử nghiệm.

## 1. Căn cứ và phạm vi

Nguồn: Report §1.7–1.9, §2.3–2.4, §3, §4.1.8 và §4.3–4.6. Đợt này thực hiện web G3 và phần server của G2 cần cho website. Không hiện thực firmware, AI hoặc Local Control Interface.

| Thành phần | Trách nhiệm | Trạng thái phạm vi |
|---|---|---|
| ESP32-S3 | Nhận diện, cấp Detection ID, giữ queue, retry và gallery local | Phụ thuộc bên ngoài đợt web |
| Local Control Interface | Phản hồi nhận diện, Manager Mode, Add/Edit/Delete Employee | Hoãn |
| Django Web/API | Đăng nhập, quyền, ingest detection, tổng hợp, correction, audit, CSV | Làm đợt này |
| PostgreSQL | Dữ liệu chính và giao dịch nghiệp vụ | Làm đợt này |
| Kho ảnh riêng | JPEG detection, kiểm soát hạn truy cập và xóa | Làm đợt này |
| Backend Employee/template/gallery | Server source of truth và đồng bộ gallery cho Edge | Chỉ ghi ranh giới, hoãn triển khai |

```mermaid
flowchart LR
    Camera[Camera] --> Edge[ESP32-S3: AI + gallery + queue]
    Local[Local UI trong LAN] <--> Edge
    Edge -->|HTTPS: detection + JPEG| App[Django Web và API]
    Browser[Employee / Manager] -->|HTTPS: HTML và form| App
    App --> DB[(PostgreSQL)]
    App --> Images[Kho ảnh riêng]
    Timer[Tác vụ hết hạn ảnh] --> Images
    Timer --> DB
    App -. employee/template/gallery: hoãn .-> Edge
```

Không công khai database hoặc kho ảnh ra Internet. Local UI chỉ ở LAN. Website không truy cập camera để nhận diện.

## 2. Stack và tổ chức code dự kiến

- Python tương thích Django 5.2 LTS; khóa phiên bản dependency khi triển khai.
- Django: auth, session, CSRF, form, ORM, migration, test runner. PostgreSQL dùng cùng loại database ở dev/test/deploy để kiểm thử khóa và transaction thật.
- Django Templates, CSS và JavaScript nhỏ cho xác nhận thao tác/loading; không cần Node build hoặc framework frontend.
- Gunicorn sau reverse proxy HTTPS; ảnh lưu private trên volume server. Không cần object storage cho prototype này.
- Một Django app nghiệp vụ `attendance`: models/forms/views/services/selectors/tests; chỉ tách file khi kích thước thực tế cần. Không tạo repository pattern hoặc generic service framework.
- Service dùng chung cho ingest, tổng hợp và hiệu chỉnh; web view và command không tự sao chép quy tắc tính công.
- Django auth lưu mật khẩu; vai trò nghiệp vụ lấy từ Employee. `is_staff`/`is_superuser` không tự động là Manager nghiệp vụ. Không mở Django admin làm portal quản lý Employee.

## 3. Luồng xử lý

### Detection → attendance

1. Edge gửi metadata và JPEG qua HTTPS bằng credential thiết bị riêng.
2. Backend xác thực, kiểm tra payload, ảnh, ID và Employee hợp lệ tại thời điểm sự kiện.
3. Khóa theo Detection ID; bản retry đã commit không tạo dữ liệu mới.
4. Lưu ảnh private bằng khóa gắn Detection ID; mở giao dịch, lưu detection và tổng hợp ngày công.
5. Commit thành công mới ACK. Mất ACK thì gửi lại cùng ID.

Unknown giữ metadata/ảnh nhưng không tạo attendance. Không đồng nhất thời điểm nhận trên server với thời điểm detection.

### Correction → effective attendance + audit

1. Employee gửi đề nghị cho ngày của mình; server lưu Pending.
2. Manager mở đề nghị cùng attendance hiện hành và dữ liệu nhận diện đối chiếu.
3. Duyệt hoặc sửa trực tiếp: khóa Employee, Attendance và Correction liên quan; kiểm tra phiên bản; ghi giờ hiệu lực, audit và quyết định trong cùng transaction.
4. Ghi audit lỗi thì rollback toàn bộ. Từ chối chỉ đổi Correction, không đổi Attendance.
5. UI chỉ báo thành công sau commit; detection gốc không thay đổi.

### Ảnh hết hạn

`expires_at = detected_at + 30 ngày`. Mọi lần tải ảnh kiểm tra quyền và hạn ngay tại backend. Tác vụ xóa được lập lịch theo deadline; có lượt quét bù để xử lý lần chạy thất bại. Không gia hạn theo thời điểm upload. Chi tiết và điều kiện nghiệm thu tại BACKEND_SPEC.

## 4. Triển khai và vận hành tối thiểu

- Cấu hình từ môi trường: `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, kết nối PostgreSQL, `PRIVATE_MEDIA_ROOT`, `EDGE_DEVICE_ID`, `EDGE_TOKEN_HASH`.
- Production tắt DEBUG, dùng HTTPS hợp lệ, cookie Secure/HttpOnly/SameSite; chỉ tin header HTTPS từ reverse proxy do nhóm kiểm soát.
- Local dev có thể dùng HTTP loopback, nhưng không dùng kết quả đó nghiệm thu N15.
- Khởi tạo schema bằng migration; bootstrap Manager đầu tiên/account bằng quy trình triển khai có nhập mật khẩu an toàn; Employee CRUD vận hành chỉ qua local Manager Mode. Dữ liệu demo là tùy chọn, không tự nạp production.
- Log request/Detection ID, nhóm lỗi, thời gian và kết quả; không log body upload, password, token, embedding hoặc ảnh.
- Chạy `check`, test PostgreSQL, migration check và `check --deploy` với cấu hình deploy trước bàn giao. Giám sát tối thiểu qua log lỗi ứng dụng, ingest và tác vụ xóa ảnh; chưa xây dashboard giám sát riêng.
- Nếu web lỗi, Edge tiếp tục theo cơ chế queue của firmware; website không cam kết có dữ liệu chưa đồng bộ.

## 5. Quyết định và giới hạn

PostgreSQL phù hợp dữ liệu liên kết, unique key và giao dịch attendance/audit. Chỉ dùng một DB; không thêm MongoDB cho detection. File ảnh không thuộc transaction PostgreSQL: phải xử lý retry/orphan riêng, không tuyên bố DB rollback tự xóa ảnh.

Một công ty, mọi Manager quản lý toàn bộ Employee; chưa có phòng ban hoặc phạm vi tùy biến. Offline của Edge không đồng nghĩa website offline. Chưa cam kết benchmark hiệu năng, tính khả dụng hoặc đạt N01–N07 trước khi đo trên hệ thống thật.
