# Cấu hình HTTPS cho hệ thống điểm danh

Theo N15, C17 và AT10–AT11 trong SRS, API thiết bị và website dùng TLS trực
tiếp qua Uvicorn. Kiểm tra chứng chỉ trên máy tính trước, sau đó kiểm tra
kết nối thực tế giữa ESP32-S3 và máy chủ khi nghiệm thu.

## 1. Chuẩn bị chứng chỉ

Khi triển khai qua Internet, dùng chứng chỉ máy chủ do một CA được tin cậy
công khai cấp. Khi phát triển trong LAN, đặt IP ổn định cho máy chạy API rồi
tạo CA và chứng chỉ phát triển. Thay `YOUR_STABLE_LAN_IP` bằng IP của máy đó.

```bash
.venv/bin/python -m host.dev_tls --host YOUR_STABLE_LAN_IP
```

Lệnh cần OpenSSL và tự thêm `localhost`, `127.0.0.1` vào danh sách tên
hoặc địa chỉ hợp lệ của chứng chỉ (SAN). Có thể lặp lại `--host` để thêm
tên DNS. Lệnh giữ nguyên thư mục chứng chỉ đã tồn tại và lưu tệp mới trong
`var/tls/` theo mặc định. Bạn tự thêm CA vào danh sách tin cậy trên các
máy cần truy cập.

Giữ riêng `ca.key` và `server.key`. Chỉ gửi chứng chỉ CA công khai
`ca.crt` cho các máy bạn quản lý. Chứng chỉ phát triển của máy chủ có hạn
90 ngày và CA có hạn 365 ngày. Gia hạn trước khi hết hạn. Nếu thay CA,
cập nhật CA trên thiết bị và các máy truy cập.

## 2. Cấu hình máy chủ và ESP32-S3

Điền đường dẫn chứng chỉ vào `.env` ở thư mục gốc. Giữ các giá trị hiện
có của cơ sở dữ liệu, thiết bị và khóa bí mật Django.

```dotenv
TLS_CERT_FILE=var/tls/server.crt
TLS_KEY_FILE=var/tls/server.key
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,YOUR_STABLE_LAN_IP
```

Trong `esp32s3-firmware/edge_config.json`, giữ Wi-Fi, token và thiết lập
so khớp. Chỉnh các trường kết nối sau trong tệp JSON hiện có.

```json
"server_url": "https://YOUR_STABLE_LAN_IP:8766",
"server_ca_path": "../var/tls/ca.crt",
"allow_http_development": false
```

`server_ca_path` là đường dẫn tương đối tính từ tệp cấu hình thiết bị.
Có thể để trống khi chứng chỉ máy chủ thuộc chuỗi tin cậy trong bộ CA
công khai của ESP-IDF. Khi dùng CA riêng, chỉ nhúng chứng chỉ CA công khai.
Firmware xác minh chuỗi chứng chỉ và tên máy hoặc IP trong URL. Nếu IP
máy chủ đổi, cập nhật SAN của chứng chỉ và biên dịch lại firmware với URL mới.

Khi ESP32-S3 khởi động và nhận IP qua Wi-Fi, thiết bị dùng SNTP để đồng bộ
giờ. Cho phép thiết bị truy cập `pool.ntp.org` để kiểm tra hạn chứng chỉ
trước khi gửi yêu cầu HTTPS. Trong lúc chờ giờ, camera vẫn có thể nhận
diện và báo rằng lượt mới chưa thể lưu. Các bản ghi đang chờ vẫn được giữ.

## 3. Khởi động và kiểm tra

Sau khi chạy migration, thiết lập Quản lý ban đầu nếu cần và xuất thư viện
khuôn mặt, biên dịch firmware. Chạy từng dịch vụ sau trong một cửa sổ dòng
lệnh riêng. [Hướng dẫn cài đặt](SETUP.md)

```bash
./run-local.sh api
./run-local.sh web
./run-local.sh retention
```

Website chỉ lắng nghe trên máy đang chạy theo mặc định. Để truy cập
trong LAN, chạy `./run-local.sh web --host 0.0.0.0` và cấu hình IP hoặc
tên DNS mà trình duyệt dùng trong chứng chỉ và `DJANGO_ALLOWED_HOSTS`.
Khi chạy HTTPS, Django bật cookie phiên và CSRF dạng Secure. Ảnh nhận
diện riêng tư được phục vụ qua trang yêu cầu quyền Quản lý. Giữ tiến trình
xóa ảnh hết hạn chạy cùng các dịch vụ.

Kiểm tra chứng chỉ bằng CA tin cậy.

```bash
curl --cacert var/tls/ca.crt https://127.0.0.1:8766/health
curl --cacert var/tls/ca.crt -I https://127.0.0.1:8000/login/
```

Sau khi thêm `ca.crt` vào danh sách tin cậy của trình duyệt hoặc hệ điều
hành, mở trang đăng nhập. Khi sai tên máy, chứng chỉ hết hạn hoặc CA
chưa được tin cậy, trình duyệt phải từ chối kết nối. Nghiệm thu WAN cần
kiểm tra đường truyền qua các mạng theo SRS.
Đăng nhập tài khoản Quản lý tại giao diện thiết bị cũng gửi mật khẩu trực
tiếp từ trình duyệt đến Device API qua HTTPS; trình duyệt phải tin cậy CA
được cấu hình. Mật khẩu không đi qua endpoint HTTP cục bộ của ESP32.
[Trang đăng nhập](https://127.0.0.1:8000/login/)

<a id="loi-dong-bo-https"></a>

## 4. Khi có hình nhưng báo lỗi đồng bộ HTTPS

1. Kiểm tra bo đã có Wi-Fi và đã đồng bộ giờ. Hình ảnh qua USB vẫn có thể
   cập nhật khi ESP32-S3 chưa truy cập được API.
2. Kiểm tra API từ máy có thể truy cập cùng địa chỉ mà ESP32-S3 dùng. Thay
   `YOUR_STABLE_LAN_IP` bằng IP trong `server_url`.

   ```bash
   curl --cacert var/tls/ca.crt https://YOUR_STABLE_LAN_IP:8766/health
   openssl x509 -in var/tls/server.crt -noout -dates -ext subjectAltName
   ```

3. Nếu nhật ký USB có lỗi cấp phát `mbedtls_ssl_setup` mã `-0x008D`,
   kiểm tra phiên bản firmware. Cấu hình hiện tại cấp phát bộ đệm mbedTLS
   trong PSRAM và giữ xác minh chứng chỉ. Nếu cần cập nhật, làm theo
   [quy trình nạp firmware](SETUP.md#6-build-the-esp32-s3-firmware) sau khi
   hàng đợi đã về 0. Nếu hàng đợi chưa xả được, giữ bo hoạt động để giữ các
   lượt trong PSRAM và tiếp tục kiểm tra kết nối.

<a id="doi-ip-lan"></a>

## 5. Cấp lại chứng chỉ khi IP LAN thay đổi

1. Dùng `ip -4 -br address` để tìm IP của máy chạy API trên cùng mạng với
   ESP32-S3. Nếu trình xem còn báo lượt chờ, giữ bo hoạt động. Khôi phục
   kết nối với API ở IP cũ nếu có thể và chờ hàng đợi về 0 trước khi nạp
   ứng dụng. Lượt chưa gửi nằm trong PSRAM và sẽ mất khi bo khởi động lại.
2. Nếu còn CA và khóa hiện có trong `var/tls/`, dùng chúng để ký lại chứng
   chỉ máy chủ. Thay `192.168.83.122` bằng IP LAN hiện tại. Lệnh tạo chứng
   chỉ trong thư mục mới và giữ chứng chỉ đang dùng để có thể quay lại.

   ```bash
   (
     set -eu
     lan_ip=192.168.83.122
     umask 077
     mkdir var/tls-next
     openssl req -new -key var/tls/server.key \
       -subj '/CN=Attendance development server' -out var/tls-next/server.csr
     cat > var/tls-next/server.ext <<EOF
   basicConstraints=critical,CA:FALSE
   keyUsage=critical,digitalSignature
   extendedKeyUsage=serverAuth
   subjectAltName=DNS:localhost,IP:127.0.0.1,IP:${lan_ip}
   EOF
     openssl x509 -req -in var/tls-next/server.csr \
       -CA var/tls/ca.crt -CAkey var/tls/ca.key \
       -set_serial "0x$(openssl rand -hex 16)" -days 90 -sha256 \
       -extfile var/tls-next/server.ext -out var/tls-next/server.crt
     openssl verify -CAfile var/tls/ca.crt -purpose sslserver \
       -verify_ip "$lan_ip" var/tls-next/server.crt
   )
   ```

   Nếu thư mục `var/tls-next` đã tồn tại, chọn tên thư mục mới trong lệnh
   và dùng cùng đường dẫn khi chỉnh `.env`. Nếu không còn khóa CA, tạo bộ
   chứng chỉ mới theo mục 1 với `--output` trỏ đến thư mục mới, sau đó cập
   nhật CA trên thiết bị và trình duyệt.
3. Đặt `TLS_CERT_FILE=var/tls-next/server.crt` trong `.env`, giữ
   `TLS_KEY_FILE=var/tls/server.key` khi dùng lệnh ký lại ở trên và khởi động
   lại API. Khởi động lại website nếu nó dùng cùng cấu hình TLS. Kiểm tra
   API qua IP LAN mới bằng CA hiện có.

   ```bash
   curl --cacert var/tls/ca.crt https://192.168.83.122:8766/health
   ```

4. Trong `esp32s3-firmware/edge_config.json`, đổi `server_url` sang
   `https://192.168.83.122:8766`. Giữ `server_ca_path` là
   `../var/tls/ca.crt` nếu đã giữ CA cũ. Biên dịch và nạp ứng dụng sau khi
   đã đồng bộ hết lượt chờ, rồi thử lại chế độ Quản lý.
   [Quy trình nạp firmware](SETUP.md#6-build-the-esp32-s3-firmware)

## 6. HTTP trong môi trường phát triển

Chỉ dùng tùy chọn `--allow-http` khi cần chạy thử qua HTTP và cả
`TLS_CERT_FILE` lẫn `TLS_KEY_FILE` đều chưa được đặt. Để biên dịch firmware
kết nối HTTP, cấu hình thiết bị cũng cần `allow_http_development: true`.
Các tùy chọn này vẫn giữ xác minh chứng chỉ đối với kết nối HTTPS.
Trình xem USB và trang điều khiển nội bộ dùng địa chỉ riêng. Các phép
kiểm nghiệm thu Edge–Server và website phải chạy qua HTTPS.
