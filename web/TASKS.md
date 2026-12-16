# Checklist triển khai

Các task dưới đây là checklist cho hệ thống đầy đủ; chưa đánh dấu hoàn tất chỉ với frontend mẫu. Đã triển khai phần giao diện và adapter preview của T03/T07-T11, xem docs/FRONTEND_IMPLEMENTATION.md. Đọc [PLAN](PLAN.md) và [README](README.md) trước khi code. Đánh dấu hoàn tất khi đạt điều kiện và ghi minh chứng kiểm thử vào task/PR tương ứng; không đánh dấu công việc hoãn là đã xong.

## M1 — Nền tảng

- [ ] **T01 — Khởi tạo dự án**. Django 5.2 LTS, PostgreSQL, config môi trường, gitignore secret/media/cache, dependency khóa phiên bản và cấu trúc app nhỏ. Hoàn tất khi app check thành công và kết nối PostgreSQL sạch. Phụ thuộc: không.
- [ ] **T02 — Employee và account**. Models/migration Employee, EmployeeActivity và Django User; unique/PROTECT; command khởi tạo nhập mật khẩu an toàn, không reset account đã có. Hoàn tất khi migrate mới được và dữ liệu hiệu lực lịch sử được kiểm tra. Phụ thuộc: T01. Căn cứ: §4.3, C16, N14.
- [ ] **T03 — Auth và phân quyền**. Login/logout/change password, session/CSRF, role Employee, phạm vi Manager và layout chung. Hoàn tất khi test role/IDOR/session/CSRF pass; không lộ hash. Phụ thuộc: T02. Căn cứ: F10, N13–N15, AT11.

## M2 — Dữ liệu và tổng hợp

- [ ] **T04 — Schema nghiệp vụ và selector ngày công**. Detection/Attendance/Correction/Audit, constraints/indexes, hàm trạng thái dùng chung, hàng ngày thiếu và active interval. Hoàn tất khi các ca biên thời gian, một detection, cuối tuần và ngày vắng đúng. Phụ thuộc: T02. Căn cứ: F08–F09, N11–N12, AT09.
- [ ] **T05 — Ingest có idempotency**. Implement API_SPEC, auth thiết bị, validate metadata/JPEG, private file, advisory lock, commit rồi ACK, lỗi nhất quán và orphan cleanup. Hoàn tất khi retry 100 lần và race cùng ID không nhân bản; conflict không ghi đè; lỗi file/DB không ACK. Phụ thuộc: T04. Căn cứ: F07, C08–C09, AT08.
- [ ] **T06 — Quyền ảnh và retention**. Endpoint ảnh Manager-only/no-store, deadline từ detected_at, xóa theo lịch và recovery sweep; metadata/hash còn. Hoàn tất khi kiểm tra trước/đúng/sau hạn và late upload không kéo dài retention; ghi rõ độ trễ xóa nếu chưa đạt deadline. Phụ thuộc: T03, T05. Căn cứ: N17–N18, AT14.

## M3 — Portal và hiệu chỉnh

- [ ] **T07 — Bảng attendance**. Portal cá nhân/quản lý, bộ lọc/phân trang và chi tiết ngày gồm ngày thiếu; nhãn giờ ra ước tính, một lần ghi nhận và tạm tính. Hoàn tất khi scope không thể vượt qua bằng URL/query và dữ liệu khớp selector. Phụ thuộc: T03, T04. Căn cứ: F10, AT09/AT11.
- [ ] **T08 — Correction của Employee**. Form đề nghị và lịch sử Pending/Approved/Rejected; xác thực server, một Pending/ngày; chống giả Employee ID. Hoàn tất khi đề nghị ngày thiếu được và không trực tiếp sửa attendance. Phụ thuộc: T07. Căn cứ: F11, N21, AT11–AT12.
- [ ] **T09 — Duyệt/sửa/audit**. Service khóa và transaction dùng chung; decision Manager, approved times riêng đề xuất, expected_version, sửa trực tiếp và audit history. Hoàn tất khi ít nhất 20 thao tác có kiểm chứng, lỗi audit rollback, race không duyệt hai lần, gửi bù giữ effective times. Phụ thuộc: T05, T08. Căn cứ: F11–F12, C15, N19, AT12.

## M4 — Khai thác và bàn giao

- [ ] **T10 — Dashboard và detection history**. Tổng hợp ngày/Pending; bộ lọc Employee/Unknown, ảnh có quyền, audit trong chi tiết. Hoàn tất khi dashboard khớp bảng và không bịa trạng thái queue Edge. Phụ thuộc: T06, T09. Căn cứ: §1.9.2, U009, AT14.
- [ ] **T11 — CSV và hoàn thiện frontend**. Sáu cột UTF-8, dữ liệu effective, nhãn đồng thời, bộ lọc đúng, quoting/formula safety; kiểm tra empty/error/mobile/keyboard. Hoàn tất khi CSV khớp bảng và các ca AT13 pass. Phụ thuộc: T07, T09.
- [ ] **T12 — Kiểm thử và cấu hình triển khai**. PostgreSQL test suite, transaction/concurrency, migration check, deploy check, HTTPS thực, hướng dẫn chạy, seed demo tùy chọn, lịch tác vụ ảnh và báo cáo nghiệm thu. Hoàn tất khi có minh chứng TEST_PLAN và danh sách chưa đạt rõ ràng. Phụ thuộc: T10, T11. Căn cứ: AT08–AT14 phần web/server.

## Hoãn — Tích hợp hệ thống

- [ ] **I01 — Edge/local/gallery và nghiệm thu đầu cuối**. Chốt embedding/schema snapshot theo model thật; phiên Manager local, CRUD Employee/template, cache version/integrity, offline/retry trên board và điều kiện Internet Phụ lục B. Hoàn tất khi có kết quả AT01–AT14 liên quan trên hệ thống thật. Phụ thuộc: firmware/local từ đợt tích hợp và T12. **Không triển khai trong đợt web hiện tại.**

## Quy tắc thực hiện

Dùng component/helper hiện có khi repo đã hình thành; không tạo abstraction hoặc dependency mới nếu Django/thư viện chuẩn giải quyết được. Mỗi thay đổi nghiệp vụ phải kiểm tra caller web/command/CSV và test liên quan. Không log secret, không commit ảnh thật, không cắt kiểm tra quyền hoặc audit để làm nhanh.
