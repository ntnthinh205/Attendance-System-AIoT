# Đặc tả backend

> SRS v1.3 is authoritative. See [SRS_REVIEW.md](SRS_REVIEW.md) for the original review,
> fixed deviations, protocol changes and missing Musts. Planning deferrals below
> do not waive requirements or authorize different ownership boundaries.

## 1. Phạm vi và phân quyền

Thực hiện F10–F13 và phần server của F07–F09. F06/AT06–AT10 chỉ hoàn thành đầy đủ khi có Edge thật. Nguồn: Report §1.9, §2.3–2.4, §3, §4.1.8, §4.3–4.4.

- Employee: đọc attendance của mình, tạo/xem correction của mình, đổi mật khẩu. Không sửa trực tiếp attendance, xem detection/ảnh/audit quản lý hoặc xuất CSV.
- Manager: quyền Employee của bản thân; đọc attendance/detection/Unknown/ảnh còn hạn/audit toàn công ty, duyệt/từ chối, sửa trực tiếp và xuất CSV. Không xóa attendance/detection.
- Kiểm tra account active, Employee active hiện tại và role ở mọi request. Kiểm tra phạm vi trên queryset trước khi truy xuất ID. Employee ID từ trình duyệt không thay thế danh tính trong session.
- Một credential thiết bị riêng chỉ được ingest cho device ID đã cấu hình; không được gọi route web hoặc đọc dữ liệu quản lý.
- Đổi mật khẩu dùng Django auth và validation sẵn có; giữ session hiện tại bằng cơ chế Django, các session cũ bị vô hiệu hóa theo password hash. Không log mật khẩu hoặc token.

## 2. Nhận và lưu detection

API_SPEC là nguồn cho wire format. Validate tại trust boundary: auth, kích thước, JSON schema, timestamp có timezone, finite score và loại điểm; ảnh phải giải mã được là JPEG. Không áp recognition threshold lại ở backend vì AI chạy trên Edge.

Recognized phải có Employee tồn tại và hoạt động tại Detection Time theo khoảng hiệu lực; Unknown phải có Employee null. Nhân viên hiện đã ngừng hoạt động vẫn có thể nhận bản gửi bù hợp lệ trước thời điểm ngừng. Không tự đổi một ID không hợp lệ thành Unknown. Không nhận timestamp tương lai; không tự thay bằng received_at.

Idempotency dựa Detection ID và hash của metadata đã chuẩn hóa cộng hash byte ảnh, không dựa timestamp nhận hay multipart boundary. Metadata chuẩn hóa: trường theo schema, thời điểm về UTC, biểu diễn số nhất quán. Không có trường tùy ý. Ảnh khác byte được coi là nội dung khác, dù nhìn giống nhau.

Luồng lưu:

1. Validate, tính hash; lấy transaction-level advisory lock PostgreSQL theo Detection ID. Trùng khóa advisory do hash chỉ làm chờ, không quyết định dữ liệu trùng.
2. Nếu ID đã commit: hash giống trả ACK cũ; hash khác trả 409. Không ghi ảnh lại hoặc tổng hợp lại, kể cả ảnh cũ đã hết hạn.
3. Bản mới: lưu ảnh bằng khóa server tạo từ Detection ID, ghi file tạm rồi atomic rename cùng filesystem; không lấy filename từ client. Ghi trước khi DB commit. Với ảnh đã hết hạn tại thời điểm nhận, chỉ giữ hash/metadata, không giữ file ảnh.
4. Recognized: khóa Employee, đánh giá hiệu lực tại detected_at; tạo detection và tạo/cập nhật Attendance theo min/max trong ngày. Unknown: chỉ detection.
5. Commit thành công mới trả ACK; exception rollback và phản hồi lỗi không ACK. Nếu commit có thể đã thành công nhưng mất phản hồi, retry tự đối chiếu ID/hash.

File mồ côi sau crash trước commit dùng cùng khóa và được retry thay thế sau kiểm tra hash; không cấp quyền tải nếu chưa có record. Tác vụ vệ sinh bỏ file tạm/orphan quá 24 giờ, có kiểm tra lại dưới cùng khóa Detection ID trước khi xóa. Không xóa ảnh đã được một request khác commit. Không giả định transaction DB bao gồm filesystem.

## 3. Tổng hợp ngày công

Chỉ Recognized hợp lệ. Ngày công = date(detected_at tại UTC+07:00); không dùng received_at.

- `calculated_in = min(detected_at)`; `calculated_out = max(detected_at)`; lưu detection_count.
- Nếu chưa hiệu chỉnh, effective times theo calculated times. Nếu đã hiệu chỉnh thì chỉ cập nhật calculated times/count; giữ effective times.
- Một detection: hai mốc bằng nhau; UI giải thích một lần quan sát.
- Ngày làm việc thứ Hai–thứ Sáu; đi muộn nếu effective_in > 08:30; về sớm ước tính nếu effective_out < 17:30. Đúng mốc không bị gắn nhãn tương ứng. Hai nhãn cùng tồn tại được.
- Không có giờ: sau 17:30 của ngày làm việc mới Vắng; trước đó Chưa ghi nhận. Cuối tuần không giờ là Không phải ngày làm việc. Có giờ cuối tuần vẫn hiển thị nhưng không gắn muộn/về sớm theo lịch ngày thường.
- Trước khi ngày làm việc kết thúc, trạng thái dựa trên giờ đang có mang nhãn Tạm tính. Muộn đã xác định có thể hiển thị, về sớm vẫn được ghi rõ là ước tính/tạm tính.
- Chỉ tạo hàng ngày trong khoảng Employee hoạt động. Với ngày bắt đầu/kết thúc hoạt động giữa ngày, không tự kết luận vắng cả ngày; Manager đối chiếu nếu cần.

Không cần cron tạo Attendance rỗng mỗi ngày. Selector ghép tập Employee/ngày và dữ liệu lưu để hiển thị hàng thiếu và suy ra vắng theo thời điểm truy vấn. CSV/dashboard dùng cùng selector. Ngày thiếu có correction được duyệt sẽ có Attendance với effective times và không bị tính vắng.

## 4. Correction và audit

Tạo correction: Employee từ session; date không tương lai và thuộc ngày có thời gian hoạt động; proposed_in/out cùng ngày, đủ hai mốc, in <= out; reason sau trim dài 1–2000 ký tự. Một Pending mỗi Employee/ngày; constraint chống submit đồng thời. Pending không đổi attendance. Không có chức năng sửa/hủy đề nghị trong đợt này.

Manager xử lý:

1. Khóa Employee → Attendance nếu có → Correction; kiểm tra quyền và Pending; khi approve kiểm tra `expected_version` với Attendance hiện tại (0 nếu chưa có). Reject không yêu cầu Attendance version vì không đổi attendance.
2. Approve: dùng giờ đề xuất hoặc giờ Manager gửi thay thế; giữ đề xuất gốc; lưu giờ đã duyệt trong Correction. Tạo Attendance nếu thiếu, đặt is_corrected, cập nhật giờ hiệu lực và version. Lý do duyệt mặc định từ đề nghị gốc; Manager đổi giờ phải nhập lý do mới.
3. Ghi Audit với before/after, Manager, thời gian server, nguồn correction_approval và lý do. Quyết định correction và audit cùng transaction với Attendance.
4. Reject: bắt buộc decision_reason, lưu Manager/thời gian; không sửa Attendance hoặc tạo audit hiệu chỉnh giả. Thông tin từ chối được truy vết ngay trong Correction.
5. Request đã quyết định hoặc attendance thay đổi từ khi mở form: trả xung đột, không ghi đè. UI tải lại trước khi thử lại.

Sửa trực tiếp dùng cùng service ghi Attendance/Audit, source direct_edit, lý do bắt buộc. Không có thao tác hoàn tác hiệu chỉnh tự động hoặc xóa audit. Muốn sửa lại thì tạo hiệu chỉnh mới và audit mới. Không thêm audit khi người dùng chỉ xem dữ liệu.

## 5. Ảnh và thời hạn

- Private media, Manager-only mỗi lần đọc. Trả `Cache-Control: private, no-store`; không redirect sang URL public có thể dùng lại sau khi hết hạn.
- Tại `now >= detected_at + 30 ngày`, chặn tải bất kể file còn tồn tại; metadata và hash vẫn còn.
- Lập lịch xóa tại deadline, quét phục hồi tối thiểu mỗi phút; command có thể chạy lặp an toàn, log lỗi không chứa ảnh. Khi vận hành cần đo thời điểm xóa thực tế; nếu tác vụ trễ quá deadline thì N18 chưa đạt dù API đã chặn đọc. Không diễn giải chu kỳ quét là được giữ thêm một phút.
- Upload ảnh đã quá hạn: xác thực/hash trong bộ nhớ, không ghi file bền; commit metadata và ACK vẫn được, vì chính sách không cho giữ ảnh đó.
- Sau xóa cập nhật image_deleted_at/clear image_key; không xóa Detection. Lỗi xóa phải được retry và ghi nhận; không báo đã xóa khi thao tác file thất bại.

## 6. CSV, lỗi và vận hành

CSV chỉ Manager, dùng giờ hiệu lực và nhãn từ cùng selector web; đúng from/to/employee. UTF-8, header chính xác trong API_SPEC; nhiều trạng thái nối `; `. Dùng thư viện csv để quote; chống công thức bảng tính ở ô văn bản do người dùng nhập bằng prefix apostrophe khi bắt đầu bằng ký tự công thức nguy hiểm. CSV rỗng chỉ header; ngày sai trả lỗi thay vì export toàn bộ.

Dùng transaction.atomic và select_for_update trên PostgreSQL; khóa cùng thứ tự giữa ingest và correction. Không gọi mạng trong transaction. Với lỗi 5xx chỉ trả thông báo chung và mã đối chiếu; log nội bộ phân biệt auth, schema, ID conflict, storage, DB/server. Không trả traceback production.

Reverse proxy giới hạn body upload 64 KiB và giới hạn tốc độ đăng nhập; backend vẫn kiểm tra payload. Không thêm Redis để làm rate limit prototype. HTTPS, secure session/CSRF và kiểm tra chứng chỉ là tiêu chí deploy, không chỉ cấu hình UI.

Command dự kiến: khởi tạo Employee/account, seed demo tùy chọn, xóa ảnh đến hạn và dọn file orphan. Các command phải báo lỗi rõ, không ghi mật khẩu ra terminal/log và không tự reset dữ liệu đã có.
