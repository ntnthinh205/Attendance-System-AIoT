# Mô hình dữ liệu

> SRS v1.3 is authoritative. See [SRS_REVIEW.md](SRS_REVIEW.md) for the original review,
> fixed deviations, protocol changes and missing Musts. Planning deferrals below
> do not waive requirements or authorize different ownership boundaries.

## Schema thử nghiệm hiện có

`attendance.Event` đã có migration cho bảng `hybrid_events`: event_id (PK), device_id,
employee_id gốc từ firmware, employee_name tại lúc nhận (nếu có trong faces.json), result (recognized/unknown), source, event_type nullable,
similarity, gallery_revision, detected_at nullable, received_at và payload JSON gốc đã canonicalize.
Ngày công được tổng hợp bằng min/max theo múi giờ Asia/Ho_Chi_Minh; không tạo giờ từ received_at.
Event chưa có giờ hợp lệ vẫn được lưu nhưng không tham gia tổng hợp.
event_type giữ nguyên `check_in`/`check_out` nếu firmware gửi; bản cũ không có trường này vẫn hợp lệ.
Đăng nhập dùng Django User/session trong cùng PostgreSQL; bản thử nghiệm chỉ cho staff truy cập.
Schema này phục vụ kiểm tra firmware hiện tại, chưa triển khai Employee/Correction/Audit bên dưới.
Xem [hướng dẫn chạy](../../docs/SETUP.md).

## 1. Quy ước

Nguồn: Report §4.3, hình 9, C09/C14–C16. Đây là thiết kế logic để viết Django models, chưa phải schema đã migrate.

PostgreSQL; timestamp có timezone lưu theo UTC, ngày công suy ra tại Asia/Ho_Chi_Minh. Dùng Django User cho credential; không tự viết password hashing. Role chỉ có một nguồn ở Employee; WebAccount lấy role qua quan hệ, không giữ hai cột role độc lập dễ lệch.

ID nội bộ dùng khóa số Django; Employee ID là chuỗi unique, tối đa 32 ký tự; Detection ID là chuỗi opaque unique tối đa 96 ký tự. Không tái sử dụng Employee ID sau ngừng hoạt động.

## 2. Thực thể đợt web

| Entity | Trường chính | Ràng buộc |
|---|---|---|
| Employee | employee_id, name, role, user, version | employee_id unique; user OneToOne; role Employee/Manager |
| EmployeeActivity | employee, valid_from, valid_to nullable | Khoảng hiệu lực `[from,to)`, không chồng nhau; giữ lịch sử hoạt động |
| WebAccount | Django User: username, password hash, is_active | username unique; Employee ngừng hoạt động bị khóa đăng nhập |
| DetectionRecord | detection_id, device_id, employee nullable, detected_at, received_at, result, score_type, score, content_hash, image_hash, image_key nullable, image_expires_at, image_deleted_at nullable | Recognized có Employee; Unknown có Employee null; bất biến dữ liệu sự kiện |
| AttendanceRecord | employee, work_date, calculated_in/out nullable, effective_in/out nullable, detection_count, is_corrected, version | unique(employee, work_date); mỗi cặp giờ đều có đủ hai mốc hoặc cùng null; in <= out |
| CorrectionRequest | employee, work_date, proposed_in/out, reason, status, created_at, manager nullable, decided_at nullable, decision_reason, approved_in/out nullable | Pending/Approved/Rejected; tối đa một Pending mỗi Employee/ngày bằng partial unique constraint |
| AuditHistory | attendance, manager, old_value, new_value, edited_at, source, reason, correction nullable | Không mở API sửa/xóa; source `direct_edit` hoặc `correction_approval` |

`EmployeeActivity` là quyết định thiết kế nhỏ để đáp ứng đánh giá bản ghi gửi muộn theo trạng thái tại thời điểm sự kiện. Không xây màn hình lịch sử nhân sự. Trong đợt này command khởi tạo một khoảng hiệu lực; đợt local sau chịu trách nhiệm cập nhật khoảng và version đúng cách.

Attendance không lưu một enum trạng thái duy nhất: các nhãn được suy ra từ effective times, ngày công và lịch cố định. Cùng hàm suy ra nhãn được dùng cho web/dashboard/CSV. Trạng thái request lưu độc lập trong CorrectionRequest.

`old_value/new_value` là JSON snapshot các giờ hiệu lực, trạng thái suy ra tại lần sửa và cờ hiệu chỉnh; không chứa ảnh/embedding/password. Bổ sung định danh Employee/ngày trong snapshot nếu cần đọc audit độc lập. Không sửa đề xuất gốc khi Manager quyết định giờ khác.

## 3. Quan hệ và bảo toàn lịch sử

```mermaid
erDiagram
    Employee ||--|| WebAccount : has
    Employee ||--|{ EmployeeActivity : active_during
    Employee o|--o{ DetectionRecord : recognized_as
    Employee ||--o{ AttendanceRecord : owns
    Employee ||--o{ CorrectionRequest : requests
    AttendanceRecord ||--o{ AuditHistory : records
    CorrectionRequest o|--o{ AuditHistory : approved_by
```

Correction tham chiếu Employee/ngày, không bắt buộc FK Attendance: người dùng có thể đề nghị ngày chưa có bản ghi. Khi duyệt mới tạo Attendance nếu thiếu. Manager trong Correction/Audit là FK Employee có role được kiểm tra lúc thao tác.

Dùng PROTECT/RESTRICT cho dữ liệu còn tham chiếu. Không hard delete Employee, Attendance, Detection, Correction hoặc Audit qua web. Employee ngừng hoạt động không làm mất bản ghi cũ. Không coi xóa ảnh hết hạn là sửa nội dung detection; chỉ cập nhật trường vòng đời ảnh, giữ hash để đối chiếu retry.

Server chỉ lưu detection đã commit, không giả lập trạng thái queue chưa nhận của Edge. `sync_status` ở server được biểu diễn là committed; Pending/Error thuộc Edge và không suy ra từ việc không thấy record.

## 4. Chỉ mục và cập nhật

- Unique: username, employee_id, detection_id, (employee, work_date), một Pending correction mỗi Employee/ngày.
- Index: detection(employee, detected_at), detection(result, detected_at), correction(status, created_at), audit(attendance, edited_at), image_expires_at.
- Mọi thay đổi một Employee/ngày khóa Employee trước rồi Attendance, rồi Correction để tránh khóa khác thứ tự. Khóa Employee giải quyết cả trường hợp Attendance chưa tồn tại.
- `Attendance.version` tăng mỗi lần trạng thái lưu của attendance thay đổi, kể cả cập nhật tính tự động do detection; form Manager gửi version đã xem. Không có attendance dùng version 0.
- Kiểm tra check-in/check-out, role/result/status bằng model/form và constraint phù hợp. Ràng buộc không chồng EmployeeActivity phải được bảo vệ trong cùng đường ghi có khóa Employee.

## 5. FaceTemplate — chỉ hợp đồng hoãn

Toàn hệ thống cần Employee → FaceTemplate gồm embedding, model_version, template_version và gallery snapshot có version/checksum theo C04/C05/C10. Không tạo bảng giả hoặc dữ liệu embedding giả cho web. Đợt tích hợp phải bổ sung migration, định dạng vector, schema snapshot và xác thực Manager local sau khi chốt cấu hình mô hình trên ESP32.

Không dùng ảnh JPEG detection làm thư viện embedding. Việc chưa có FaceTemplate trong migration đợt web là yêu cầu bắt buộc chưa hoàn thành, không phải hoàn thành source of truth Face Data.
