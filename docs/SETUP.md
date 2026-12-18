# Cài đặt hệ thống điểm danh AIoT lần đầu

Thực hiện các bước theo thứ tự tại thư mục gốc có `run-local.sh`. Sau khi
cài xong, dùng [README](../README.md) cho mỗi lần khởi động. Nếu chỉ muốn
xem website bằng dữ liệu mẫu, mở [phần chạy bản xem thử](#ban-xem-thu).
Nếu đã có ESP32-S3 chạy được và chỉ muốn thử thao tác Quản lý, có thể đi
thẳng đến [chế độ thử qua USB](#thu-che-do-quan-ly).
Bạn có thể chuẩn bị máy chủ và biên dịch firmware trước khi kết nối ESP32-S3.

## 1. Chuẩn bị môi trường

Máy cài mới cần Python 3.12 trở lên, mô-đun `venv`, Docker và Docker Compose.
Biên dịch firmware cần ESP-IDF 6.1 cùng bộ công cụ ESP32-S3. Kiểm thử C++ cần
trình biên dịch hỗ trợ C++17.

```bash
cd /path/to/Attendance-System-AIoT
python3 -m venv .venv                 # Chỉ tạo lần đầu
.venv/bin/python -m pip install -r requirements.txt
test -e .env || cp .env.example .env
```

Thay `/path/to/Attendance-System-AIoT` bằng đường dẫn trên máy của bạn. Khi
cập nhật hệ thống đang dùng, giữ các tệp `.env`, `edge_config.json`,
`faces.json`, chứng chỉ và dữ liệu PostgreSQL hiện có.

## 2. Cấu hình PostgreSQL và website

Chỉnh `.env` ở thư mục gốc. Giá trị bắt đầu bằng `YOUR_` là chỗ điền, cần
thay bằng thông tin của hệ thống.

```dotenv
POSTGRES_DB=attendance
POSTGRES_USER=attendance
POSTGRES_PASSWORD=YOUR_DATABASE_PASSWORD
POSTGRES_PORT=55432
DATABASE_URL=postgresql://attendance:YOUR_DATABASE_PASSWORD@127.0.0.1:55432/attendance
DJANGO_SECRET_KEY=YOUR_RANDOM_DJANGO_SECRET
DJANGO_DEBUG=0
EDGE_DEVICE_ID=YOUR_BOARD_WIFI_MAC_WITHOUT_COLONS
TLS_CERT_FILE=var/tls/server.crt
TLS_KEY_FILE=var/tls/server.key
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,YOUR_STABLE_LAN_IP
```

Tạo khóa bí mật Django cho môi trường mới bằng lệnh sau.

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Mật khẩu trong `DATABASE_URL` phải khớp mật khẩu thật của PostgreSQL. Mã hóa
các ký tự đặc biệt theo cú pháp URL khi điền vào chuỗi kết nối. Với cơ sở dữ
liệu đã khởi tạo, việc đổi `POSTGRES_PASSWORD` trong `.env` không đặt lại mật
khẩu trong PostgreSQL. Nếu đổi cổng, cập nhật cả `POSTGRES_PORT` và
`DATABASE_URL`.

`run-local.sh` tự đọc `.env`. Django và FastAPI dùng chung `DATABASE_URL`.
Docker mở cổng PostgreSQL trên `127.0.0.1` và lưu dữ liệu trong một volume.
Đặt trước IP LAN ổn định cho máy chạy API. Sau khi tạo môi trường Python,
chuẩn bị chứng chỉ HTTPS và thêm CA vào danh sách tin cậy của trình duyệt.
Dùng cùng IP LAN khi tạo chứng chỉ và khi điền `server_url` ở bước 3.
[Hướng dẫn HTTPS](HTTPS.md)

## 3. Cấu hình thiết bị và API

Tạo tệp cấu hình thiết bị từ mẫu nếu chưa có.

```bash
test -e esp32s3-firmware/edge_config.json || cp esp32s3-firmware/edge_config.example.json esp32s3-firmware/edge_config.json
```

Chỉnh tệp riêng `esp32s3-firmware/edge_config.json` theo mẫu sau.

```json
{
  "wifi_ssid": "YOUR_2.4_GHZ_WIFI",
  "wifi_password": "YOUR_WIFI_PASSWORD",
  "server_url": "https://YOUR_STABLE_LAN_IP:8766",
  "server_ca_path": "../var/tls/ca.crt",
  "allow_http_development": false,
  "device_name": "Cửa chính",
  "api_token": "YOUR_SHARED_DEVICE_API_TOKEN",
  "threshold": 0.5,
  "match_margin": 0.05
}
```

Dùng `hostname -I` để xem địa chỉ của máy chạy API. Trong `server_url`,
điền địa chỉ LAN mà ESP32-S3 có thể truy cập. Giữ `127.0.0.1` cho kết nối
PostgreSQL và các trang chỉ mở trên chính máy tính. `0.0.0.0` là địa chỉ
API lắng nghe, còn thiết bị kết nối qua IP LAN cụ thể. Có thể đặt IP cố
định cho máy chủ bằng tính năng cấp phát DHCP theo địa chỉ MAC trên bộ định tuyến.

Trong `.env`, đặt `EDGE_DEVICE_ID` bằng địa chỉ MAC Wi-Fi của ESP32-S3,
viết thường và bỏ dấu hai chấm. API dùng mã này khi nhận ảnh điểm danh
và khi xử lý các thao tác Quản lý tại chỗ.
`device_name` là tên hiển thị tùy chọn trong `edge_config.json`, mặc định là
`ESP32-S3`. Trang `/admin` lấy mã từ bo đang điều khiển. Tên mới có hiệu lực
sau khi biên dịch và nạp firmware.

Giữ token đang dùng nếu kết nối lại thiết bị đã nạp firmware. Với cấu hình
mới, tạo token ngẫu nhiên và dùng cùng một giá trị khi chạy API và biên dịch
firmware. Wi-Fi, URL và token được nhúng lúc biên dịch. Sau khi đổi các giá
trị này, cần biên dịch và nạp lại ứng dụng để thiết bị dùng cấu hình mới.

SRS yêu cầu xác minh chứng chỉ HTTPS cho kết nối thiết bị với máy chủ và
kết nối web. Giữ trang điều khiển tại chỗ và trình xem camera trong mạng
nội bộ. Thư viện khuôn mặt hiện có được nhập từ `faces.json` một lần.
Quản lý nhân viên mới qua trang Quản lý tại thiết bị, sau khi xác thực
khuôn mặt. Trình xem USB chỉ hiển thị hình ảnh và kết quả nhận diện.

<a id="4-start-the-database-and-apply-schema-changes"></a>

## 4. Khởi động cơ sở dữ liệu và thiết lập Quản lý

Với cơ sở dữ liệu đang dùng, sao lưu trước khi áp dụng migration mới.

```bash
docker compose --env-file .env up -d --wait postgres
./run-local.sh manage migrate
./run-local.sh manage check
```

Nếu cơ sở dữ liệu đã có nhân viên và Quản lý, chuyển sang bước biên dịch
khi cần cập nhật firmware, hoặc chạy các dịch vụ theo README.

Với cơ sở dữ liệu mới dùng cho điểm danh thật, cần một thư viện khuôn
mặt hợp lệ đã có mẫu của người sẽ làm Quản lý đầu tiên. Đặt thư viện
đã được cấp quyền sử dụng tại `esp32s3-firmware/faces.json` rồi nhập một lần.

```bash
./run-local.sh manage import_face_gallery
```

Một kho mã mới và cơ sở dữ liệu trống chưa cung cấp mẫu khuôn mặt ban đầu.
Chuẩn bị thư viện hợp lệ trước khi làm tiếp bước thiết lập Quản lý.

Chọn **một** cách liên kết tài khoản với nhân viên đã nhập. Nếu nhân viên
đã có tài khoản đang hoạt động, chạy lệnh sau và thay hai giá trị mẫu.

```bash
./run-local.sh manage bootstrap_manager --employee-id ENROLLED_EMPLOYEE_ID --username EXISTING_USERNAME
```

Nếu cần tạo tài khoản mới, dùng lệnh sau. Lệnh sẽ hỏi mật khẩu trực tiếp.

```bash
./run-local.sh manage bootstrap_manager --employee-id CHOSEN_EMPLOYEE_ID --username boss --create-user
```

Để đăng nhập quản trị bằng mật khẩu, tạo tài khoản riêng tại máy chủ:

```bash
./run-local.sh manage bootstrap_local_admin
```

Lệnh hỏi mật khẩu và tạo tài khoản quản trị `admin` độc lập với hồ sơ nhân
viên. Dùng `--generate-password` nếu muốn tạo mật khẩu ngẫu nhiên. Nếu tên
`admin` đang thuộc một nhân viên đã đăng ký khuôn mặt, dùng
`--username edge-admin` để cấp tài khoản riêng. Migration 0010 chuyển tài khoản
`admin` của hồ sơ tạm `initial-manager` chưa từng có mẫu mặt sang quyền quản trị
độc lập, giữ nguyên mật khẩu và bảo toàn hồ sơ lịch sử.

Thay mã mẫu bằng mã nhân viên đã nhập ở bước trên. `boss` là tên đăng nhập
ví dụ do bạn chọn. Nếu thấy `Employee matching query does not exist`, kiểm
tra việc nhập thư viện, mã nhân viên và cơ sở dữ liệu đang kết nối. Tài
khoản mới và liên kết Quản lý được lưu trong cùng
một giao dịch. Website cấp quyền dựa trên vai trò của nhân viên đang
hoạt động đã liên kết với tài khoản.

<a id="6-build-the-esp32-s3-firmware"></a>

## 5. Xuất thư viện, biên dịch và nạp firmware ESP32-S3

Nếu ESP32-S3 đã được nạp đúng phiên bản và cấu hình hiện tại, chuyển sang bước 6.

Nếu kho mã từng có thư mục `esp32s3-test/`, kiểm tra các tệp riêng
`edge_config.json`, `faces.json` và `gallery_snapshot.bin` đã nằm trong
`esp32s3-firmware/`. Giữ nội dung và quyền truy cập khi di chuyển các tệp
còn sót lại. Bộ nhớ đệm ESP-IDF chứa đường dẫn tuyệt đối. Giữ các bản sao
firmware đã lưu riêng và để lệnh biên dịch tạo lại bộ nhớ đệm trong
`esp32s3-firmware/build/` nếu đường dẫn dự án đã đổi.

Cài bộ công cụ một lần nếu chưa có `.tools/esp-idf/` và môi trường tương ứng.

```bash
mkdir -p .tools
git clone --depth 1 --branch v6.1 --recurse-submodules --shallow-submodules \
  https://github.com/espressif/esp-idf.git .tools/esp-idf
IDF_TOOLS_PATH="$PWD/.tools/espressif" .tools/esp-idf/install.sh esp32s3
```

Sau khi thiết lập Quản lý, xuất thư viện từ PostgreSQL, rồi biên dịch.
Hai lệnh này có thể chạy khi chưa kết nối ESP32-S3.

```bash
./run-local.sh manage export_gallery
./run-local.sh firmware build
```

`run-local.sh` tự kích hoạt môi trường Python của ESP-IDF 6.1 nếu chỉ tìm
thấy một môi trường phù hợp. Nếu có nhiều môi trường, gán
`IDF_PYTHON_ENV_PATH` cho đường dẫn muốn dùng.

Lệnh biên dịch gọi `esp32s3-firmware/tools/prepare_hybrid.py` để tạo cấu hình
và thư viện nhúng từ `gallery_snapshot.bin` trong thư mục dự án firmware.
Tệp này được xuất từ PostgreSQL bằng `export_gallery`. Khi tệp bị thiếu,
hỏng hoặc không tương thích, lệnh biên dịch sẽ báo lỗi để bạn kiểm tra lại
thư viện đã xuất khi bật nhận diện điểm danh.

#### Switch the face embedding model

Edit [face_model.json](../esp32s3-firmware/face_model.json). Set `artifact` to the
ESP32-S3 EDL2 file, relative to that configuration file, and copy its SHA-256
from the training run's `model.json`. The hash determines the model version.
Set `threshold` and `margin` using validation captures for that model.
Supported artifacts use the existing aligned BGR input (INT8 112×112×3) and
INT8 512-value output. Set `artifact` to `null` to select the bundled
`MBF_S8_V1` and its existing policy from `edge_config.json`.

The checked-in profile selects the larger model from a local training run with
`evaluation_only: true`. A fresh checkout needs that local artifact or
`artifact: null` to use the bundled model. In evaluation mode the firmware
runs detection and embedding on the board and
shows camera diagnostics. It keeps attendance and Manager actions disabled
and can still upload previously queued events. The server continues serving
the bundled model's gallery in evaluation mode.

```bash
./run-local.sh firmware -B build-model-evaluation build
./run-local.sh firmware -B build-model-evaluation -p /dev/ttyACM0 app-flash
```

Use `app-flash` for a board already running the project's partition layout.
Drain all pending events before rebooting, as described below. When the
board boots, the serial log shows the selected model version and tensor
readiness. Keep this local build private because it contains the device's
existing private configuration.

Apply the Django migration before starting the updated API or provisioning
custom templates. For attendance cutover, verify the new model on the board and provision a
complete canonical roster of fresh templates for that model, including a
face-authenticated Manager. This evaluation build cannot migrate the existing
roster or turn existing embeddings into new ones. Archive the previous
templates and retain Employee IDs and attendance history. Once compatible
templates are available and board validation is complete, set
`evaluation_only` to `false`, run `export_gallery`, and rebuild.
Restart the API at cutover so it uses the same configuration. The export and
build reject incompatible galleries and the device also checks model version,
policy, and checksum before using a cache.

The model selection covers U001/F01 and gallery/Manager compatibility under
U002/U007, C02, C04–C05, C10–C12 and N16. The ESP32-S3 acceptance measurements
under C01/C18, N01/N04/N06/N07, AT02 and AT05 require hardware.

#### Capture an initial embedding over USB

The standalone firmware uses the model selected in `face_model.json` and the
same camera quality checks as the regular firmware. It sends one embedding
to the capture tool over the board's USB Serial/JTAG port. It has no website,
attendance, Manager session, or database operations. The resulting JSON is a
private biometric file for your later setup, with the model version and 512
normalized values. Creating the file does not activate a Manager account.

Drain pending attendance before rebooting an active device. Stop the USB
viewer or serial monitor and replace `/dev/ttyACM0` with the board's port.
Use `app-flash` if the board already uses this project's partition layout.
Build, flash, and capture from the repository root.

```bash
./run-local.sh firmware -B build-initial-enrollment -D INITIAL_ENROLLMENT=ON build
./run-local.sh firmware -B build-initial-enrollment -p /dev/ttyACM0 app-flash
.venv/bin/python -m host.gallery.capture_initial --port /dev/ttyACM0 --preview
```

The browser page shows a mirrored USB camera feed on localhost only. Face the
camera alone from about 0.5 m, align your eyes with the guide, and select
**Capture embedding**. Keep the terminal open while using the preview; press
Ctrl+C when done. Omit `--preview` for terminal-only capture, or add
`--no-browser` to open the printed preview URL yourself. The
tool saves `var/initial-manager.embedding.json` with owner-only permissions.
Use `--output` to choose another path. Existing files are preserved. Keep the
file private and flash the regular firmware again when you finish. The tool
reuses U001/F01 capture and inference under C02, checks for one valid face
under C03, and preserves the configured model and vector format under C04–C05.
On-board latency and recognition accuracy under N04/N07 require hardware
verification.

Khi cần nạp, kết nối thiết bị và tìm cổng bằng
`.venv/bin/python -m serial.tools.list_ports`. Thay `/dev/ttyACM0` trong lệnh
bằng cổng tìm được. Nếu Ubuntu từ chối quyền truy cập, có thể cấp quyền cho
đúng cổng bằng `sudo setfacl -m u:"$USER":rw /dev/ttyACM0`. Đóng chương trình
đang dùng cổng trước khi nạp. Firmware này dùng cấu hình Flash 16 MiB và
camera, PSRAM theo cấu hình của dự án. Kiểm tra bo mạch tương thích.

Với **thiết bị mới, có thể ghi bảng phân vùng và không có dữ liệu cần giữ**,
nạp bộ firmware của dự án.

```bash
./run-local.sh firmware -p /dev/ttyACM0 flash
```

Với **thiết bị đang dùng bảng phân vùng tương thích của dự án**, kiểm tra
hàng đợi đã về 0 trước khi nạp riêng ứng dụng. ESP32-S3 khởi động lại khi
nạp, nên các lượt JPEG và dữ liệu đang chờ trong PSRAM sẽ mất nếu còn tồn.
Đóng trình xem để giải phóng cổng USB sau khi đã kiểm tra hàng đợi.

```bash
./run-local.sh firmware -p /dev/ttyACM0 app-flash
```

Lệnh `app-flash` giữ bảng phân vùng và NVS. Thiết bị dùng firmware cũ cần
ứng dụng tương thích với giao thức V3. Bản ghi NVS cũ được gửi qua API
cũ, giữ nguyên nội dung và thời điểm nếu đã có. Các phép đo nghiệm thu
phần cứng thực hiện trên ESP32-S3 thật.

<a id="kiem-tra-lan-chay-dau"></a>

## 6. Kiểm tra lần chạy đầu tiên

Chạy theo [quy trình khởi động trong README](../README.md).

1. Kiểm tra API trả HTTP 200 ở `/health` và đăng nhập được bằng tài khoản
   Quản lý đã thiết lập.
2. Mở IP nội bộ của ESP32-S3 và kiểm tra hình ảnh đang cập nhật. Trình xem
   USB chỉ là tùy chọn khi cần kiểm tra qua cáp.
3. Đứng trước camera với khuôn mặt đã đăng ký. ESP32-S3 nhận diện tại chỗ.
   Nếu trang thiết bị báo chưa có giờ chính xác, đợi thiết bị
   đồng bộ giờ trước khi lưu lượt điểm danh mới.
4. Kiểm tra thông báo lưu trên thiết bị và chờ đồng bộ. Thiết bị giữ ảnh
   JPEG và dữ liệu lượt nhận diện trong hàng đợi PSRAM. Khi hàng đợi đầy,
   thiết bị báo lỗi lưu và giữ các bản ghi đang chờ.
5. Khi có mạng, thiết bị chỉ bỏ một bản ghi khỏi hàng đợi sau khi máy chủ
   xác nhận đã lưu bản ghi đó (ACK). Đăng nhập vai trò Quản lý và đối chiếu
   mã lượt nhận diện cùng ảnh trong lịch sử. Trình xem USB vẫn có thể nhận
   hình khi Wi-Fi, địa chỉ API hoặc token thiết bị chưa đúng.
6. Kiểm tra giờ vào và giờ ra ước tính theo ngày chụp. Lượt không xác định
   và bản ghi cũ chưa có giờ chụp chỉ xuất hiện trong lịch sử nhận diện.

Khi trình xem USB chạy trên máy tính, mở `http://127.0.0.1:8765/admin` để
quản lý nhân viên. Trang `http://127.0.0.1:8765/` hiển thị điểm danh. Cần kết
nối USB và Wi-Fi để trình xem tìm bo và chuyển tiếp thao tác. Trình duyệt
gửi mật khẩu quản trị thẳng tới địa chỉ HTTPS trong `edge_config.json`.
Cũng có thể quản lý trực tiếp tại `http://<IP-ESP32>/admin` trên mạng nội bộ.
Chọn ESP32 trong **Thiết bị**, rồi nhập tài khoản và mật khẩu quản trị. Trình
duyệt cần tin cậy CA của API HTTPS. Khi thêm nhân viên, chọn **Bắt đầu quét
khuôn mặt** sau khi căn mặt theo khung hướng dẫn trên hình camera trực tiếp.
Hình camera trong form **Thêm nhân viên** tự ẩn khi thiết bị nhận mẫu khuôn mặt.
Khi sửa hồ sơ đã có mẫu, chọn **Lưu nhân viên** để giữ mẫu hiện tại.
Ngừng hoạt động cần phiên quản trị đang mở và xác nhận đúng nhân viên cùng
phiên bản đang xem. Danh sách chỉ hiển thị hồ sơ nhân viên.
Trang hiển thị tên và mã của bo nhận thay đổi khi thêm hoặc sửa. Khi ngừng
hoạt động, chọn nhân viên trong danh sách và kiểm tra cả mã nhân viên lẫn mã
thiết bị trong hộp xác nhận.

Trang gốc của thiết bị và trình xem USB dùng để xem điểm danh. Điểm danh
tạm dừng khi xác thực, đăng ký khuôn mặt và trong phiên quản trị. Bấm
**Đăng xuất** trên trang `/admin` để tiếp tục, hoặc đợi phiên hết hạn
sau 10 phút không thao tác với mô hình mặc định.

Sau khi dữ liệu nhân viên thay đổi, firmware kiểm tra phiên bản thay đổi
mỗi 3 giây khi mạng phản hồi bình thường. Nếu máy chủ đã lưu nhưng thiết bị
chưa áp dụng thư viện, dùng **Đồng bộ lại thiết bị**. Lượt nhận diện từ dữ liệu
cũ của nhân viên ngừng hoạt động chỉ vào lịch sử. Khi lưu bị lỗi hoặc quá
thời gian, thiết bị giữ sự kiện để gửi lại. Nhật ký tiếp nhận riêng của API
nằm tại `PRIVATE_MEDIA_ROOT/edge-receipts.jsonl` (mặc định là
`var/private-media/edge-receipts.jsonl`). Giới hạn quyền đọc cho người vận hành
được phép và xoay vòng tệp theo chính sách lưu trữ của hệ thống.

Khi bảo trì cơ sở dữ liệu trực tiếp, cập nhật `attendance_employee.is_active`
thành `FALSE` để gỡ nhân viên khỏi thư viện điểm danh và giữ hồ sơ lịch sử.
Trigger phát thay đổi sau khi giao dịch commit. Lệnh `DELETE` hợp lệ cũng
phát thay đổi. PostgreSQL bảo vệ các hồ sơ còn được tham chiếu.

[Giao thức Quản lý tại chỗ](LOCAL_MANAGER_PROTOCOL.md)

<a id="thu-che-do-quan-ly"></a>

### Trình diễn điểm danh và Quản lý với camera USB

Dùng firmware, thư viện khuôn mặt, API, website và PostgreSQL đang chạy.
Dừng trình xem hiện tại, rồi mở bằng cổng USB của bo.

```bash
./run-local.sh viewer --port /dev/ttyACM0 --test-manager
```

[Camera điểm danh](http://127.0.0.1:8765/) hiển thị **Điểm danh thành công**
và tên người điểm danh, kèm đếm ngược trong khoảng 3 giây trước khi quét lại.
Khi dùng `--test-manager`, truyền `--demo-name "Tên của bạn"` để đặt tên
hiển thị. Xác nhận và tạm dừng ở chế độ này chỉ áp dụng cho trình xem.
Khi chạy bình thường, ESP32-S3 tạm dừng quét điểm danh sau khi lưu lượt và
tiếp tục hiển thị video. Trạng thái đồng bộ hiển thị riêng.
Mở `http://127.0.0.1:8765/manager-preview`, chọn thiết bị mẫu, rồi
đưa một khuôn mặt vào khung để mở giao diện Quản lý trong trình duyệt.
Thay đổi nhân viên trong phiên này chỉ tồn tại trong thẻ và sẽ đặt lại khi
tải trang. Trong lúc đó, bo vẫn tiếp tục nhận diện và điểm danh bằng thư viện
hiện có. Bấm **Đăng xuất** để kết thúc phiên thử. Trang điểm danh ở `/`.

Để thay đổi hồ sơ nhân viên thật, chạy trình xem USB ở chế độ thường rồi mở
`http://127.0.0.1:8765/admin` và xác thực.

<a id="ban-xem-thu"></a>

## 7. Kiểm thử và chạy bản xem thử

Cài các gói kiểm thử khi cần, sau đó chạy các bộ kiểm thử sau.

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -s tests -v
./run-local.sh manage test attendance
.venv/bin/python web/manage.py test frontend --settings=config.preview_settings
./run-local.sh manage makemigrations --check --dry-run
```

Django dùng cơ sở dữ liệu thử riêng. Tài khoản PostgreSQL phải có quyền
tạo cơ sở dữ liệu này. Kiểm thử API dùng PostgreSQL trong bộ kiểm thử Python
cần `TEST_DATABASE_URL` trỏ tới cơ sở dữ liệu thử đã chạy migration. Nếu
thiếu cấu hình đó, bộ kiểm thử sẽ bỏ qua ca cần PostgreSQL. Các ca kiểm
thử đặt dưới `esp32s3-firmware/tests` chuyển tiếp đến bộ chung ở `tests/`.

Để xem thử website với dữ liệu mẫu khi chưa có PostgreSQL hoặc thiết bị,
chạy lệnh sau.

```bash
.venv/bin/python web/manage.py runserver 127.0.0.1:8001 --settings=config.preview_settings
```

Đăng nhập bằng `manager` hoặc `employee` với mật khẩu demo
`demo-attendance`. Thao tác trong chế độ xem thử chỉ thay đổi dữ liệu mẫu.
[Trang đăng nhập xem thử](http://127.0.0.1:8001/login/)

## 8. Xử lý lỗi khi cài đặt

Khi cổng đang được sử dụng, kiểm tra tiến trình bằng `ss -ltnp`. Khi làm
việc với PostgreSQL đã chứa dữ liệu, giữ volume hiện có.

| Hiện tượng | Kiểm tra |
|---|---|
| API thoát ngay khi chạy | PostgreSQL đã khởi động, `DATABASE_URL` đúng và migration đã chạy |
| Trình xem mở nhưng không có hình | Cổng USB, quyền truy cập, dây cáp và ứng dụng khác đang dùng cổng |
| Trang `/admin` chưa kết nối được thiết bị | Kiểm tra Wi-Fi của ESP32-S3 và kết nối từ máy chạy trình xem đến bo |
| Màn hình Quản lý vẫn cũ hoặc thoát không về camera | Kiểm tra phiên bản firmware và trình xem đang chạy. Mở lại trang `/admin` |
| Có hình nhưng không gửi được sự kiện | IP và token đã nhúng, Wi-Fi, đồng hồ và số bản ghi đang chờ |
| Website không có điểm danh | API và web dùng chung cơ sở dữ liệu, bộ lọc ngày chụp, kết quả nhận diện và xác nhận lưu |
| Không tải được thư viện khuôn mặt | Nhân viên và mẫu trong PostgreSQL, tệp V3 đã xuất và cấu hình so khớp |
| Không đăng nhập được | Tài khoản và nhân viên liên kết đang hoạt động, vai trò đúng, tài khoản demo dùng đúng chế độ |
| Lỗi TLS | Kiểm tra đồng hồ ESP32-S3, CA, SAN và phiên bản firmware theo [hướng dẫn HTTPS](HTTPS.md#loi-dong-bo-https) |
| Thiếu môi trường ESP-IDF | Cài bộ công cụ hoặc chọn đúng `IDF_PYTHON_ENV_PATH` |

[Kết quả kiểm thử](VERIFICATION.md) · [Kế hoạch nghiệm thu](ACCEPTANCE_PLAN.md)
