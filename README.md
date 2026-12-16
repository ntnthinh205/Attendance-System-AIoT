# Hệ thống điểm danh AIoT

ESP32-S3 nhận diện khuôn mặt tại thiết bị và gửi kết quả đến API. PostgreSQL
lưu dữ liệu nhân viên và điểm danh. Nhân viên tra cứu và gửi đề nghị hiệu chỉnh
trên website. Quản lý duyệt đề nghị và xuất CSV trên web, đồng thời quản lý nhân
viên tại thiết bị sau khi xác thực bằng khuôn mặt hoặc tài khoản Quản lý.

## Khởi động sau khi đã cài đặt

Nếu đây là lần đầu dùng dự án trên máy này, hãy hoàn tất cấu hình, cơ sở dữ
liệu và thiết lập thiết bị theo [Hướng dẫn cài đặt lần đầu](docs/SETUP.md).

**1. Khởi động PostgreSQL.** Mở cửa sổ dòng lệnh tại thư mục gốc của dự án
và chờ lệnh sau hoàn tất.

```bash
docker compose --env-file .env up -d --wait postgres
```

Nếu vừa cập nhật mã nguồn có migration mới, áp dụng migration theo
[phần cập nhật cơ sở dữ liệu](docs/SETUP.md#4-start-the-database-and-apply-schema-changes)
trước khi khởi động dịch vụ. Khi chạy lại cùng phiên bản, có thể chuyển
ngay sang bước 2.

**2. Chạy API, website và tiến trình xóa ảnh hết hạn.** Chạy lần lượt từng
lệnh trong ba cửa sổ riêng tại thư mục gốc. Giữ các cửa sổ mở. Nếu dịch vụ
đã chạy, dùng phiên hiện có.

```bash
./run-local.sh api
./run-local.sh web
./run-local.sh retention
```

**3. Mở website và bật ESP32-S3 khi cần điểm danh.** Mở [trang kiểm tra API](https://127.0.0.1:8766/health),
xem trường `status` có giá trị `ok`, rồi mở [trang đăng nhập](https://127.0.0.1:8000/login/) bằng
tài khoản đã liên kết. Để nhận lượt điểm danh, cấp nguồn cho ESP32-S3 đã nạp
firmware và chờ thiết bị kết nối Wi-Fi, đồng bộ giờ. Mở IP nội bộ của
ESP32-S3 để xem camera, trạng thái điểm danh và vào chế độ Quản lý ngay trên
thiết bị. Không cần chạy trình xem USB.

**4. Mở trình xem USB nếu cần kiểm tra thiết bị qua cáp.** Kết nối
USB, tìm cổng và thay `/dev/ttyACM0` bằng cổng vừa tìm được.

```bash
.venv/bin/python -m serial.tools.list_ports
./run-local.sh viewer --port /dev/ttyACM0
```

Lệnh mở [trang USB nội bộ](http://127.0.0.1:8765/) cho cả điểm danh và chế độ
Quản lý. Camera truyền qua USB; yêu cầu Quản lý vẫn được ESP32-S3 xử lý qua
mạng nội bộ. Có thể xem camera khi bo chưa có Wi-Fi, nhưng các nút Quản lý sẽ
chờ kết nối. Muốn dùng tùy chọn đăng nhập Quản lý bằng mật khẩu để gỡ lỗi,
mở trang thiết bị trực tiếp.
Khi cần xem chỉ số AI an toàn, mở `http://127.0.0.1:8765/?debug=1`.
Khung này hiện thời gian inference, số chiều và norm L2; không hiển thị vector khuôn mặt.
[Kiểm tra lần chạy đầu tiên](docs/SETUP.md#kiem-tra-lan-chay-dau)

**Trình diễn điểm danh và Quản lý.** Dừng trình xem đang mở rồi chạy
lệnh sau với cổng USB của bo. Một khuôn mặt trong khung sẽ hiện xác nhận
điểm danh hoặc mở phiên Quản lý trong trình duyệt. Xác nhận trên màn hình
không tạo bản ghi điểm danh.

```bash
./run-local.sh viewer --port /dev/ttyACM0 --test-manager
```

[Cách trình diễn và mở Quản lý thật](docs/SETUP.md#thu-che-do-quan-ly)

**Dừng hệ thống.** Nếu thiết bị còn lượt chờ đồng bộ, giữ thiết bị và API
hoạt động cho đến khi hàng đợi về 0. Sau đó bấm Ctrl+C trong từng cửa sổ
dịch vụ và chạy `docker compose stop postgres` để dừng PostgreSQL.

## HTTPS khi đổi mạng Wi-Fi hoặc IP máy chủ

Trang kiểm tra trên `127.0.0.1` có thể hoạt động trong khi ESP32-S3 vẫn
trỏ đến IP LAN cũ. Dùng cùng một IP LAN ổn định trong `server_url` của
thiết bị và trong SAN của chứng chỉ máy chủ. Nếu bo còn lượt chờ, khôi phục
kết nối với API ở địa chỉ cũ để đồng bộ hết trước khi nạp lại ứng dụng.
[Cấp lại chứng chỉ bằng CA hiện có và cập nhật thiết bị](docs/HTTPS.md#doi-ip-lan)

## Cập nhật firmware

Mỗi lần chạy lại với cùng firmware và cấu hình, chỉ cần cấp nguồn cho bo.
Biên dịch và nạp lại khi firmware hoặc cấu hình nhúng thay đổi, chẳng hạn
Wi-Fi, URL API hoặc CA. Trình xem USB và chế độ thử chạy trên máy tính.
[Quy trình cập nhật ESP32-S3](docs/SETUP.md#6-build-the-esp32-s3-firmware)

Dự án sử dụng một firmware trong `esp32s3-firmware/`. SRS v1.3 xác định ESP32-S3
là thiết bị nghiệm thu. Một số luồng đã kiểm tra trên bo thật. Các phép đo
độ chính xác, thời gian và độ bền còn cần thực hiện.
[Đặc tả](web/Report.pdf) · [Kế hoạch nghiệm thu](docs/ACCEPTANCE_PLAN.md) ·
[Kết quả kiểm thử](docs/VERIFICATION.md) · [Cấu trúc mã nguồn](docs/CODEBASE.md)

[Ảnh giao diện](docs/ui-review/index.html) · [Sơ đồ luồng theo SRS](docs/srs-screen-review/index.html#flows)
