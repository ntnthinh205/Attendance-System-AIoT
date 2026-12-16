# Kế hoạch kiểm thử và truy vết

> SRS v1.3 is authoritative. See [SRS_REVIEW.md](SRS_REVIEW.md) for the original review,
> fixed deviations, protocol changes and missing Musts. Planning deferrals below
> do not waive requirements or authorize different ownership boundaries.

Luồng thử nghiệm PostgreSQL hiện có được kiểm tra riêng trong `attendance/tests.py`:
ingest firmware, ACK sau commit, retry đồng thời, ID conflict, lỗi DB, thời gian chưa đồng bộ,
tổng hợp theo ngày UTC+07:00, phân quyền và bộ lọc web. Đây không phải nghiệm thu toàn bộ các AT bên dưới.

## 1. Phạm vi minh chứng

Nguồn: Phụ lục B Report.pdf, trang 48–51. Dưới đây là kế hoạch nghiệm thu hệ thống, **chưa có kết quả nghiệm thu backend/Edge**. Đã có kiểm thử frontend/adapter mẫu trong frontend/tests.py và scripts/check_frontend.py; kết quả này không thay thế các AT bên dưới. Unit/integration test server không thay thế benchmark ESP32 hoặc nghiệm thu TLS/Internet thật.

Dùng PostgreSQL cho test; TransactionTestCase hoặc cơ chế tương đương dùng kết nối độc lập cho khóa/race. Không chỉ dùng SQLite hoặc một transaction bao toàn bộ test để suy ra tính đúng của select_for_update.

Dữ liệu thử gồm hai Manager, hai Employee có role khác nhau, một Employee đã ngừng hoạt động và khoảng hiệu lực; ngày thường/thứ Bảy/qua nửa đêm; Recognized/Unknown; JPEG tổng hợp không phải khuôn mặt thật; đồng hồ cố định cho ca retention và kết luận vắng.

## 2. Ma trận truy vết

| Yêu cầu | Phần thực hiện | Kiểm thử / minh chứng |
|---|---|---|
| F07, N09, C08–C09 | Ingest + unique + hash + ACK | AT08: retry 100 lần, conflict và crash/mất ACK |
| F08–F09, N12, C14 | Selector ngày công/min-max | AT09: ngày phát sinh, biên giờ, weekend, vắng |
| F10, N13–N15 | Auth/scope/HTTPS | AT11: quyền server, password, session, TLS |
| F11–F12, N11/N19/N21, C15 | Correction/direct edit/audit | AT12: tối thiểu 20 thao tác, rollback, race, late detection |
| F13 | CSV | AT13: sáu trường, UTF-8, filter, nhãn đồng thời |
| N17–N18 | Endpoint ảnh + retention | AT11/AT14: Manager-only, 30 ngày, late upload |
| N22 | Log server ingest | AT10/AT14 phần server: lỗi phân loại, không lộ dữ liệu |
| F06, N02/N05/N10 | Edge queue và đồng bộ | AT06–AT10: hoãn kết luận đầu cuối đến I01 |
| F01–F05, N01–N04/N06–N08/N16/N20 | AI/firmware/local | AT01–AT05 và phần local AT14: ngoài đợt web |

## 3. Nhóm ca kiểm thử bắt buộc

### Quyền và tài khoản — AT11

- Employee A không đọc attendance/correction của B bằng URL, query hoặc form giả mạo; không duyệt/sửa/export; bị chặn tải ảnh trực tiếp.
- Manager truy cập toàn công ty và vẫn có portal cá nhân; tài khoản không role Manager không được cấp quyền chỉ vì is_staff.
- Account/Employee ngừng hoạt động không đăng nhập/dùng session cũ; mật khẩu lưu hash, không có trong HTML/JSON/log.
- Login sai dùng thông báo chung; logout qua POST; POST thiếu/sai CSRF bị chặn; next không chuyển sang domain ngoài.
- Đổi mật khẩu kiểm tra mật khẩu cũ/xác nhận/chính sách; giữ session hiện tại, session cũ khác không tiếp tục dùng mật khẩu hash cũ.
- TLS hợp lệ trên môi trường deploy; chứng chỉ sai phải bị client từ chối. Không đánh dấu đạt khi chỉ chạy localhost HTTP.

### Ingest và tính công — AT08/AT09

- JSON hỏng, thiếu/thừa trường, timestamp thiếu offset/tương lai, result/employee không khớp, finite score, metadata >512 byte, JPEG >32 KiB/giả MIME đều không ACK.
- Token sai/device sai không ghi DB/file; không lộ token trong log.
- Một detection tạo min=max; nhiều record sai thứ tự vẫn min/max đúng; 23:59:59 và 00:00:00 theo UTC+07 thuộc hai ngày khác nhau; received_at không đổi ngày công.
- 08:30/17:30 không muộn/sớm; 08:30:01/17:29:59 gắn đúng nhãn; muộn+sớm cùng tồn tại; ngày đang diễn ra có Tạm tính.
- Sau 17:30 ngày thường không detection/correction thì vắng; trước đó chưa ghi nhận; cuối tuần không tự vắng. Không tạo ngày vắng ngoài thời gian hoạt động hoặc cho ngày vào/ngừng giữa ngày như cả ngày.
- Unknown không attendance; Employee hiện inactive nhưng sự kiện lúc active vẫn hợp lệ; sự kiện ngoài khoảng bị từ chối.
- Retry 100 lần cùng ID/nội dung: một detection, một ảnh logic, count không tăng; ID khác nội dung trả 409 và giữ bản gốc.
- Hai kết nối gửi cùng ID đồng thời không nhân bản; hai ID khác nhau cùng ngày không mất min/max/count.
- Lỗi ghi file, lỗi DB và lỗi commit không ACK thành công; mất ACK sau commit retry trả ACK cũ. Orphan cleanup không xóa ảnh đang commit.

### Hiệu chỉnh — AT12

Thực hiện ít nhất 20 thao tác có kết quả đối chiếu: 6 approve (gồm ngày thiếu và Manager đổi giờ), 4 reject, 6 direct edit, 4 thao tác bị ép lỗi audit/giao dịch. Thao tác lỗi phải không lưu sửa một phần; từng thao tác thành công có audit đủ before/after/Manager/time/reason/source.

Kiểm tra thêm:

- Một Pending/Employee/ngày, kể cả submit đồng thời; được gửi lại sau Rejected.
- Thiếu reason, giờ đảo, thiếu một giờ, ngày tương lai/ngoài hiệu lực bị chặn.
- Reject không đổi attendance; Manager không được xóa/sửa đề xuất gốc; approved times lưu riêng.
- Hai Manager cùng duyệt chỉ một người thành công; version cũ trả conflict. Trường hợp Attendance chưa tồn tại cũng được khóa đúng.
- Ingest đồng thời direct edit/approve không làm mất override hoặc audit; detection gửi bù chỉ đổi calculated times.
- Detection gốc không thay đổi sau mọi hiệu chỉnh; không có API delete attendance/audit.

### CSV và giao diện — AT13

Sáu cột đúng thứ tự; tên tiếng Việt UTF-8; tên chứa dấu phẩy/quote/xuống dòng được quote; văn bản bắt đầu ký tự công thức được escape an toàn. Dữ liệu đúng effective times/filter/phạm vi và thống nhất status với web; kết quả rỗng chỉ header; khoảng ngày sai trả lỗi.

Kiểm tra login/đổi mật khẩu/tra cứu/submit/duyệt/export bằng bàn phím, màn hình nhỏ, tắt JS; pagination giữ filter; loading không báo lưu sớm; lỗi/empty rõ; một detection có nhãn giải thích; dashboard không cộng nhóm trạng thái giao nhau thành tổng.

### Ảnh và log — AT14

Ảnh ngay trước hạn được Manager đọc, tại/sau hạn bị chặn; Employee không thể đọc ở mọi thời điểm; response no-store. Upload muộn quá 30 ngày không giữ ảnh mới; metadata/hash còn, retry không hồi sinh ảnh. Tác vụ xóa lặp an toàn, lỗi file được log/retry; đo deletion time và ghi nhận không đạt nếu vượt deadline. Kiểm tra log/response không chứa ảnh, password/hash, token hoặc embedding.

## 4. Nghiệm thu tích hợp hoãn

AT06/AT07/AT10 cần board và mạng thật: ít nhất 100 record online max ACK <=5 giây; phục hồi queue 20 record trong 120 giây theo điều kiện mạng Phụ lục B; mất WAN vẫn LAN/local/AI hoạt động; truy cập web từ mạng khác LAN. Kiểm tra queue mục 21, không xóa trước ACK, lỗi TLS/DNS/server không chặn nhận diện. Không gán các chỉ tiêu này cho tốc độ tải trang web.

AT01–AT05, Manager local hết hạn 10 phút theo amendment A3, gallery/cache và AI latency/accuracy/RAM phải có minh chứng firmware. Không dùng mock hoặc laptop thay board để kết luận đạt.

## 5. Biên bản và cổng bàn giao

Mỗi lần chạy ghi commit/version, môi trường PostgreSQL/app, cấu hình timezone, dữ liệu thử, lệnh chạy, expected/actual và liên kết log đã loại bí mật. Kết quả chia rõ Passed/Failed/Not run/Deferred. Đối chiếu AT trong Report, không chỉ đếm test xanh.

Trước bàn giao: system check, migration drift check, toàn bộ test liên quan trên PostgreSQL, deploy check với cấu hình production và kiểm tra HTTPS/media/tác vụ ảnh trên môi trường triển khai. Đã có script kiểm tra frontend mẫu; command nghiệp vụ và cổng nghiệm thu production sẽ được bổ sung ở đợt backend.
