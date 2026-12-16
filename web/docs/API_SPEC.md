# Hợp đồng giao tiếp web và Edge

> SRS v1.3 is authoritative. See [SRS_REVIEW.md](SRS_REVIEW.md) for the original review,
> fixed deviations, protocol changes and missing Musts. Planning deferrals below
> do not waive requirements or authorize different ownership boundaries.

Luồng thử nghiệm hiện có dùng `/v1/gallery` (MBF512V2) và `/v1/events`; `/v1/recognize` trả 410 theo C02,
lưu PostgreSQL và đọc qua Django. Nó chưa triển khai endpoint multipart/JPEG bên dưới.
Xem [hợp đồng firmware hiện tại](../../esp32s3-firmware/HYBRID.md#api-server-mẫu)
và [hướng dẫn chạy](../../docs/SETUP.md).

## 1. Quy ước chung

Đây là quyết định thiết kế dựa trên Report §4.4; SRS không quy định sẵn các URL/tên trường dưới đây. Website dùng HTML/form server-rendered; chỉ API Edge trả JSON. Không xây REST API lặp lại toàn bộ portal.

- Web: session cookie, CSRF cho mọi POST; form `application/x-www-form-urlencoded`. GET không thay đổi dữ liệu nghiệp vụ.
- Ngày: `YYYY-MM-DD`; giờ form `HH:mm:ss` (chấp nhận `HH:mm`, chuẩn hóa giây 00); timestamp Edge ISO 8601 có offset, chuẩn hóa UTC khi lưu.
- Khoảng ngày inclusive, from <= to. Mặc định đầu tháng → hôm nay; employee_id chỉ dùng cho Manager.
- Phân trang web `page`, 25 hàng; filter sai hiển thị lỗi, không chạy truy vấn không lọc thay thế.
- Web: POST thành công redirect 303; form sai 200 kèm lỗi; thiếu quyền 403; đối tượng ngoài phạm vi/không tồn tại 404; version/request conflict 409 kèm trang tải lại. Chưa đăng nhập chuyển login với `next` chỉ chấp nhận URL nội bộ.

## 2. Route web và form

| Method / URL | Input chính | Kết quả / quyền |
|---|---|---|
| GET/POST `/login/` | username, password | Django auth; lỗi chung |
| POST `/logout/` | csrf token | Đóng session |
| GET/POST `/password/change/` | old_password, new_password1, new_password2 | Đã đăng nhập |
| GET `/me/attendance/` | month (YYYY-MM) | Lịch tháng của session Employee |
| GET `/me/corrections/` | status, page | Requests của session Employee |
| GET/POST `/me/corrections/new/` | work_date, proposed_in, proposed_out, reason | Tạo Pending cho bản thân |
| GET `/manager/` | date | Dashboard ngày; Manager |
| GET `/manager/attendance/` | from, to, employee_id, page | Manager |
| GET `/manager/attendance/<employee_id>/<date>/` | — | Chi tiết, kể cả ngày chưa có Attendance |
| POST `/manager/attendance/<employee_id>/<date>/edit/` | effective_in, effective_out, reason, expected_version | Sửa trực tiếp + audit |
| GET `/manager/corrections/` | status, employee_id, page | Mặc định Pending |
| GET `/manager/corrections/<id>/` | — | Chi tiết và Attendance version |
| POST `/manager/corrections/<id>/decision/` | action, approved_in, approved_out, decision_reason, expected_version | action approve/reject; Manager |
| GET `/manager/detections/` | from, to, employee_id hoặc result=Unknown, page | Lịch sử; Manager |
| GET `/manager/detections/<id>/image/` | — | FileResponse JPEG; Manager; chưa hết hạn |
| GET `/manager/attendance/export.csv` | from, to, employee_id | CSV; Manager |

Định danh `<id>` detection trên route web là ID nội bộ; Detection ID opaque vẫn hiển thị để đối chiếu. Không đưa khóa file/kho ảnh vào route hoặc input.

Form decision: approve không có giờ thay thế dùng proposed times; nếu có phải có đủ cả hai. decision_reason của approve mặc định lý do gốc, nhưng Manager đổi giờ phải nhập lý do mới. reject bắt buộc decision_reason. expected_version bắt buộc khi sửa/duyệt, reject không cần vì không đổi Attendance; action chỉ nhận giá trị trong bảng.

Query result/employee không tương thích (ví dụ Unknown kèm employee_id) trả lỗi bộ lọc. Dữ liệu ngoài phạm vi Employee không được lộ qua ID đoán, message hoặc HTML ẩn.

Ảnh hết hạn: 410 cho Manager có quyền, 404 nếu không có metadata; Employee bị 403 trước kiểm tra ảnh. Không trả image path. File response có `Cache-Control: private, no-store`.

## 3. Upload detection — triển khai đợt này

`POST /api/edge/detections` (không có slash cuối, không redirect POST).

Header: `Authorization: Bearer <device-token>`; chỉ HTTPS trên môi trường tích hợp/deploy. Lưu hash credential trong cấu hình, so sánh an toàn; không log header. Token ánh xạ một EDGE_DEVICE_ID; device_id payload phải khớp.

Body multipart:

| Part | Kiểu | Giới hạn |
|---|---|---|
| metadata | Chuỗi JSON UTF-8 | Tối đa 512 byte sau decode part; không tính multipart framing |
| image | JPEG nhị phân | 1–32768 byte; bắt buộc cả với Unknown và retry |

Metadata chính xác các trường sau, không cho trường tùy ý:

```json
{
  "detection_id": "cam01-boot7f31-42",
  "device_id": "cam01",
  "detected_at": "2026-10-26T08:35:12+07:00",
  "employee_id": "NV001",
  "result": "Recognized",
  "score_type": "similarity",
  "score": 0.91
}
```

- detection_id: chuỗi ASCII `[A-Za-z0-9_-]`, 1–96 ký tự; Edge cấp một lần và giữ nguyên qua retry, đủ duy nhất qua reboot.
- device_id: đúng ID thiết bị cấu hình; employee_id: tối đa 32 ký tự hoặc null. Backend không dùng các giá trị này làm đường dẫn file.
- result chỉ `Recognized`/`Unknown`; Unknown có employee_id null. No-face/multiple-faces/ảnh chất lượng không đạt không phải sự kiện hợp lệ để gửi endpoint này.
- score_type chỉ `similarity`/`distance`; score là số hữu hạn, không phải boolean; distance không âm. Không tự áp range 0..1 cho mọi similarity hoặc coi score là xác suất.
- detected_at có offset; không nhận giờ tương lai. Thiết bị chưa có giờ hợp lệ phải báo chưa sẵn sàng ở local thay vì dùng giờ giả.
- Multipart bắt buộc đúng một metadata và một image; ảnh kiểm tra định dạng thật, không chỉ MIME/đuôi file. Giới hạn request tổng tại proxy/app: 64 KiB.

Thành công bản mới trả 201; retry đã commit cùng nội dung trả 200, cùng ACK:

```json
{"detection_id":"cam01-boot7f31-42","status":"committed"}
```

ACK chỉ trả sau commit; không có `accepted/pending` được coi là Synced. Không đưa token, template hoặc thông tin attendance của người khác trong ACK.

Lỗi JSON thống nhất:

```json
{"error":{"code":"id_conflict","message":"Detection ID đã tồn tại với nội dung khác."}}
```

| HTTP | code | Hành vi thiết bị |
|---|---|---|
| 400 | invalid_payload | Giữ bản chờ; ghi lỗi terminal để xử lý, không retry dồn dập |
| 401 | invalid_device_credentials | Kiểm tra credential; không bỏ queue |
| 403 | device_mismatch | Kiểm tra device ID; không bỏ queue |
| 409 | id_conflict | Không ghi đè server; giữ bản chờ và báo lỗi |
| 413 | payload_too_large | Không ACK; sửa payload/cấu hình |
| 415 | unsupported_media_type | Sai multipart/JPEG; không ACK |
| 500/503 | server_error | Giữ queue, retry có backoff và cùng ID |

Nếu proxy trả trang lỗi thay JSON hoặc response bị cắt, Edge coi là chưa ACK. Chỉ 200/201 với đúng Detection ID và status committed mới được bỏ queue. Timeout/DNS/TLS là lỗi kết nối, không phải bằng chứng server chưa commit.

## 4. CSV

Header chính xác: `Employee ID,Name,Date,Check-in,Check-out,Status`.

Encoding UTF-8; dùng csv writer, ngày YYYY-MM-DD, giờ HH:mm:ss theo UTC+07:00; không có giờ là ô trống. Status dùng nhãn tiếng Việt giống web, nhiều nhãn nối `; `, bao gồm Tạm tính nếu áp dụng. Hai mốc là effective times. Filename server tạo `attendance-<from>-<to>.csv`; không nội suy tên nhân viên vào header HTTP. Response attachment, `Cache-Control: private, no-store`. CSV rỗng chỉ có header.

## 5. Hợp đồng Edge hoãn

Không có endpoint công khai cho CRUD Employee/FaceTemplate hoặc tạo phiên Manager local. Manager xác thực trên Edge hoặc bằng tài khoản/mật khẩu theo amendment A1; phiên gắn thiết bị hết hạn sau 10 phút không hoạt động theo amendment A3; Delete xác thực lại. Snapshot tối đa 128 KiB, có version/checksum/model version và áp dụng nguyên bản; ngừng hoạt động Employee không mất lịch sử; server commit và Edge apply là hai trạng thái riêng.

Không triển khai endpoint CRUD chỉ với token ingest để lách xác thực Manager. Định dạng embedding và schema snapshot sẽ được chốt sau benchmark mô hình thực, không phát minh giá trị placeholder trong đợt web.
