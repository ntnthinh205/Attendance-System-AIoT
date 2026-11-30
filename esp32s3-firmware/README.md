# Firmware điểm danh ESP32-S3

Camera chụp ảnh, sau đó ESP32-S3 phát hiện một khuôn mặt, kiểm tra chất
lượng, trích xuất đặc trưng MBF_S8_V1 và so khớp trên bo. Bo gửi các lượt
nhận diện qua HTTPS và giữ lượt chưa được xác nhận trong hàng đợi PSRAM.

- `main/camera_stream.c` chụp JPEG và cấp hình cho trình xem USB và trang Quản lý.
- `main/face_embedding.cpp` phát hiện, kiểm tra chất lượng và trích xuất đặc trưng.
- `main/hybrid_match.h` so khớp và quyết định khi nào ghi lượt mới.
- `main/hybrid_recognition.cpp` giữ hàng đợi và đồng bộ qua tác vụ riêng.
- `main/local_manager.cpp` và `main/local_manager.html` phục vụ chế độ Quản lý tại bo.
- `partitions.csv` quy định bảng phân vùng ESP32-S3.

## Chạy và cập nhật

Làm theo [hướng dẫn cài lần đầu và cập nhật firmware](../docs/SETUP.md#6-build-the-esp32-s3-firmware).
Sau khi đã nạp đúng phiên bản, dùng [README ở thư mục gốc](../README.md)
để khởi động hệ thống. Chờ hàng đợi về 0 trước khi nạp hoặc khởi động lại bo.

Trang Quản lý chạy trên IP nội bộ của ESP32-S3. Quản lý xác thực với hình
camera trực tiếp trước khi thêm, sửa hoặc ngừng hoạt động nhân viên. Máy
chủ lưu dữ liệu nhân viên và phân phối thư viện V3 cho thiết bị. Giữ trang
Quản lý trong mạng nội bộ. [Giao thức Quản lý](../docs/LOCAL_MANAGER_PROTOCOL.md)

Trình xem USB chạy trên máy tính ở cổng 8765 mặc định. Trang camera hiển
thị hình và trạng thái. Các thay đổi nhân viên thật thực hiện trên trang
của bo sau khi xác thực. Dùng [chế độ thử USB](../docs/SETUP.md#thu-che-do-quan-ly)
khi cần thao tác với dữ liệu mẫu.

Mã Python chính nằm trong `../host/`. Các tệp Python trong thư mục này giữ
tương thích với lệnh cũ. [Cấu trúc mã nguồn](../docs/CODEBASE.md) ·
[Kết quả kiểm thử và phần cần đo trên bo thật](../docs/VERIFICATION.md)
