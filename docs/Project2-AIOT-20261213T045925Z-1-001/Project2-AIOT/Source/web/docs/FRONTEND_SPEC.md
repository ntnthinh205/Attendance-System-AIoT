# Đặc tả frontend

## 1. Nguyên tắc

Nguồn: Report §1.9, U005/U006/U009, F10–F13, N17–N21. Dùng Django Templates và form server-rendered; không yêu cầu REST API riêng cho từng màn hình. Ngôn ngữ tiếng Việt; ngày hiển thị `DD/MM/YYYY`, giờ `HH:mm:ss`, múi giờ UTC+07:00. Giá trị gửi theo hợp đồng API_SPEC.

Giao diện tập trung bảng dữ liệu, không landing page hoặc biểu đồ trang trí. Điều hướng theo quyền; server vẫn kiểm tra quyền dù nút đã ẩn. Manager có cả khu vực cá nhân và quản lý. Dùng label, focus rõ, thao tác bằng bàn phím; bảng dài có cuộn ngang trên màn hình nhỏ; không dùng màu làm dấu hiệu duy nhất.

## 2. Danh sách màn hình

| Route | Quyền | Nội dung và hành động |
|---|---|---|
| `/login/` | Chưa đăng nhập | Username/password; lỗi chung không tiết lộ tài khoản tồn tại |
| `/password/change/` | Employee, Manager | Mật khẩu hiện tại, mật khẩu mới, xác nhận |
| `/me/attendance/` | Employee, Manager | Lịch tháng bản thân; giờ vào-ra từng ô ngày; màu trạng thái hiệu chỉnh |
| `/me/corrections/` | Employee, Manager | Đề nghị của mình, trạng thái và quyết định Manager |
| `/me/corrections/new/` | Employee, Manager | Chọn ngày, giờ vào/ra đề xuất, lý do |
| `/manager/` | Manager | Chọn ngày; tổng người có ghi nhận, đi muộn, về sớm ước tính, vắng đã kết luận; số yêu cầu Pending |
| `/manager/attendance/` | Manager | Bảng theo ngày/nhân viên, xem chi tiết, xuất CSV |
| `/manager/attendance/<employee_id>/<date>/` | Manager | Dữ liệu tự động/hiệu lực, detection cùng ngày, audit; sửa trực tiếp |
| `/manager/corrections/` | Manager | Lọc Pending/Approved/Rejected và nhân viên |
| `/manager/corrections/<id>/` | Manager | Trước/đề xuất, lý do; duyệt, điều chỉnh giờ rồi duyệt hoặc từ chối |
| `/manager/detections/` | Manager | Lọc khoảng ngày, Employee hoặc Unknown; xem ảnh còn hạn |

Đăng xuất bằng POST có CSRF. Trang gốc chuyển đến dashboard Manager hoặc attendance cá nhân theo vai trò. Chi tiết attendance cho Employee không phải route quản lý; dùng dữ liệu trong bảng cá nhân và form correction.

## 3. Bảng và quy tắc hiển thị

### Attendance

Cột: ngày, mã/tên nhân viên (chỉ bảng quản lý), giờ vào, **Giờ ra ước tính**, trạng thái, nguồn tự động/đã hiệu chỉnh, thao tác. Khi đã hiệu chỉnh, chi tiết phân biệt giờ tự động và giờ có hiệu lực. CSV dùng giờ có hiệu lực.

- Một detection: hai mốc bằng nhau và nhãn “Chỉ có một lần ghi nhận”. Nếu đã hiệu chỉnh, nhãn mô tả dữ liệu gốc, không phủ nhận giờ Manager đã sửa.
- Đi muộn và về sớm có thể cùng xuất hiện; không ép thành một enum loại trừ nhau.
- Trong ngày đang diễn ra: ghi “Tạm tính”; nếu chưa có detection thì “Chưa ghi nhận”, chưa gọi là vắng.
- Cuối tuần không có detection: “Không phải ngày làm việc”; có detection vẫn hiển thị giờ, không suy diễn đi muộn/về sớm theo lịch ngày thường.
- Chỉ sau 17:30 ngày làm việc mới kết luận vắng nếu không có detection/correction hợp lệ.
- Không có giờ dùng dấu “—”, không dùng `00:00` thay thế.

### Correction

Cột: ngày công, giờ đề xuất, lý do, trạng thái, người xử lý/thời gian và quyết định nếu có. Giữ nguyên đề xuất gốc khi Manager duyệt giờ khác; hiển thị cả đề xuất và giờ đã duyệt.

Form tạo không nhận Employee ID tự nhập. Cho chọn ngày thiếu attendance nhưng thuộc thời gian Employee hoạt động, không chọn ngày tương lai. Ngày công không cho đổi khi Manager xử lý. Lý do bắt buộc; giờ vào không sau giờ ra. Một yêu cầu Pending cho mỗi Employee/ngày là mặc định thiết kế, không phải yêu cầu mới từ SRS; khi bị từ chối có thể gửi yêu cầu mới.

### Detection và ảnh

Hiển thị Detection ID, Employee/Unknown, Detection Time, điểm và loại điểm, thời điểm server nhận. Không diễn giải similarity thành phần trăm chính xác. Ảnh mở theo yêu cầu, không tải toàn bộ thumbnail tự động. Hết hạn hiển thị “Ảnh đã hết hạn”; metadata vẫn xem được. Không hiển thị nút sửa/xóa detection.

Dashboard chỉ tổng hợp cùng dữ liệu/quy tắc của bảng. Các nhóm muộn/về sớm có thể giao nhau, không cộng các thẻ thành tổng nhân viên. Không hiển thị trạng thái queue Edge hoặc Pending upload như thể server quan sát được.

## 4. Form, lỗi và phân trang

- Bộ lọc ngày mặc định đầu tháng đến hôm nay; dashboard mặc định hôm nay. `from <= to`; sai thì giữ giá trị, hiển thị lỗi, không âm thầm đổi ngày.
- Danh sách 25 dòng/trang. Thứ tự cố định: attendance ngày giảm dần rồi Employee ID; correction thời điểm tạo giảm dần rồi ID; detection thời điểm phát sinh giảm dần rồi ID. Giữ bộ lọc khi đổi trang.
- Hiển thị lỗi tại trường và thông báo chung. Khi submit, vô hiệu hóa nút kèm trạng thái đang gửi; JS chỉ tăng trải nghiệm, form vẫn hoạt động khi tắt JS.
- Sau POST thành công dùng redirect để tránh submit lại khi refresh. Không thông báo thành công trước commit.
- Form duyệt/sửa có `expected_version`; dữ liệu đổi hoặc request đã xử lý thì báo xung đột và liên kết tải lại. Không tự ghi đè.
- Lỗi mạng/server giữ dữ liệu người dùng còn trong form khi có thể; không khẳng định đã lưu. Nếu mất phản hồi, tải lại trạng thái trước khi gửi lại.
- Trang rỗng giải thích không có dữ liệu và vẫn giữ bộ lọc. CSV rỗng tải file có header.
- 403: không có quyền; 404: bản ghi ngoài phạm vi/không tồn tại; session hết hạn chuyển đăng nhập và quay lại URL nội bộ an toàn.

## 5. Ngoài phạm vi frontend

Không có quản lý nhân viên/Face Data, camera live, nhận diện bằng webcam, Manager Mode, quản lý thiết bị, lương, phòng ban, lịch ca, notification, PDF/Excel hoặc biểu đồ phân tích. Không tạo UI giả cho chức năng hoãn.

Điều kiện nghiệm thu frontend và truy vết nằm tại [TEST_PLAN](TEST_PLAN.md).

## Cập nhật lịch điểm danh cá nhân

Theo yêu cầu giao diện mới, `/me/attendance/` dùng lịch tháng thay bảng/phân trang; query `month=YYYY-MM`, mặc định tháng hiện tại. Nút tháng trước/sau, tháng này và chọn tháng hoạt động bằng GET, không phụ thuộc JavaScript. Bảng quản lý vẫn giữ bộ lọc khoảng ngày và phân trang.

Mỗi ngày hiện giờ có hiệu lực HH:mm-HH:mm; giờ ra vẫn là ước tính, không phải xác nhận rời văn phòng. Pending tô vàng, Approved tô xanh lá và có nhãn/icon tương ứng. Pending mới ưu tiên hơn Approved cũ; nếu không Pending, giữ màu xanh khi có hiệu chỉnh đã duyệt. Rejected không tự thành vàng/xanh. Ngày tương lai không có giờ giả hoặc liên kết đề nghị; ô ngoài tháng được làm mờ.

Bấm ngày bình thường để đề nghị hiệu chỉnh đúng ngày; ngày có request mở danh sách yêu cầu cá nhân theo trạng thái. Trên mobile giữ bảy cột, hai mốc giờ xếp dọc và dùng icon cùng chú thích trạng thái để vừa màn hình. Chỉ lấy dữ liệu của tài khoản hiện tại, bỏ qua Employee ID từ query. Preview bổ sung một ngày Approved mẫu cho tài khoản employee để xem màu xanh.
