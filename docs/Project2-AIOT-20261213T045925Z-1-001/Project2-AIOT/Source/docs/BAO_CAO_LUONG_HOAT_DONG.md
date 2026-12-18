# Luồng hoạt động của hệ thống điểm danh AIoT

Thiết bị tại chỗ (Edge) nhận diện khuôn mặt. Máy chủ lưu dữ liệu chính thức và tổng hợp điểm danh. Website phục vụ tra cứu, hiệu chỉnh và xuất báo cáo.

## 1. Nhận diện tại thiết bị

Camera theo dõi khu vực điểm danh. Khi có đúng một khuôn mặt đạt chất lượng, Edge trích xuất đặc trưng và so khớp với thư viện đã đồng bộ. Giao diện hiển thị tên nhân viên hoặc trạng thái **Không xác định (Unknown)**. Nếu ảnh mờ hoặc có nhiều khuôn mặt, hệ thống yêu cầu thử lại. Mỗi lần hiện diện liên tục chỉ tạo một sự kiện. Thiết bị ghi nhận lại sau ít nhất hai giây liên tục không có mặt hoặc khi nhận diện được một danh tính hợp lệ khác.

## 2. Lưu và đồng bộ khi mất mạng

Bản ghi gồm mã sự kiện, thời điểm chụp, kết quả nhận diện và ảnh JPEG. Edge tiếp tục nhận diện khi mất mạng và giữ tối đa 20 bản ghi chờ trong PSRAM. Khi hàng đợi đầy, thiết bị báo lỗi lưu và giữ nguyên các bản ghi đang chờ. Khi kết nối phục hồi, Edge gửi lại bằng mã ban đầu và chỉ bỏ bản ghi sau khi nhận xác nhận lưu thành công từ máy chủ (ACK).

Máy chủ giữ kết quả Unknown trong lịch sử nhận diện. Với các lượt nhận diện hợp lệ của nhân viên, máy chủ tính giờ vào từ lượt sớm nhất và giờ ra ước tính từ lượt muộn nhất theo ngày chụp (UTC+07:00). Dữ liệu gửi bù vẫn được dùng để tính lại các mốc tự động, đồng thời giữ nguyên giờ hiệu chỉnh đã được duyệt.

## 3. Quản lý nhân viên tại chỗ

Quản lý mở **Manager Mode** bằng xác thực khuôn mặt tại Edge hoặc tài khoản/mật khẩu Quản lý được kiểm tra qua HTTPS. Khi có kết nối máy chủ, quản lý có thể thêm, cập nhật hoặc ngừng hoạt động nhân viên. Thêm nhân viên cần chụp khuôn mặt hợp lệ. Sửa tên hoặc vai trò giữ nguyên mẫu khuôn mặt hiện có theo amendment A4. Ngừng hoạt động cần xác nhận và xác thực lại bằng cùng Quản lý. Máy chủ lưu thay đổi chính thức, sau đó Edge kiểm tra và áp dụng phiên bản thư viện khuôn mặt mới. Điểm danh tạm dừng trong lúc xác thực, đăng ký khuôn mặt và sử dụng Manager Mode. Thiết bị trở lại chế độ điểm danh khi quản lý thoát hoặc sau 10 phút không thao tác theo amendment A3.

Từ trình xem USB, trang xác thực Quản lý mở trong cùng thẻ và hiển thị hình camera trực tiếp. Nút **Thoát về điểm danh** đưa người dùng về camera. Tùy chọn `--test-manager` trình diễn giao diện Quản lý trong thẻ trình duyệt khi phát hiện một khuôn mặt. ESP32-S3 vẫn điểm danh bằng thư viện hiện có. [Hướng dẫn chạy chế độ thử](SETUP.md#thu-che-do-quan-ly)

## 4. Tra cứu và hiệu chỉnh trên website

- **Nhân viên** xem điểm danh của mình, gửi giờ đề xuất kèm lý do và theo dõi kết quả xử lý.
- **Quản lý** xem điểm danh và lịch sử nhận diện, gồm các lượt Unknown. Quản lý có thể duyệt, điều chỉnh giờ đề xuất, từ chối yêu cầu, sửa trực tiếp hoặc xuất CSV theo khoảng ngày. Mỗi thay đổi điểm danh thành công lưu cùng lịch sử kiểm toán, gồm người sửa, thời điểm, lý do và giá trị trước và sau.

**Tình trạng kiểm chứng.** Luồng web đã được kiểm tra với dữ liệu mẫu. Firmware ESP32-S3 đã biên dịch thành công. SRS v1.3 xác định ESP32-S3 là thiết bị nghiệm thu. Người dùng xác nhận hệ thống đã chạy thành công trên ESP32-S3. Các phép đo và kiểm tra vật lý sẽ thực hiện sau.

[Đặc tả SRS v1.3](../web/Report.pdf) · [Ảnh giao diện và sơ đồ luồng](srs-screen-review/index.html)
