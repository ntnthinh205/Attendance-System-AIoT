# Bản thảo hiệu đính báo cáo hệ thống điểm danh AIoT

**Bản lấy ý kiến ngày 13/12/2026 · SRS v1.3 phát hành ngày 27/11/2026**

Bản thảo đối chiếu `docs/Report.tex` với [SRS v1.3](../web/Report.pdf), [các sửa đổi đã được cho phép](REQUIREMENTS_AMENDMENTS.md) và mã nguồn tại `3890c32`. Các số trang bên dưới là số in trên SRS. Các số dòng chỉ vị trí cần sửa trong [bản LaTeX](Report.tex).

## 1. Nhận xét chấm bài

| Mức độ | Vị trí | Nhận xét và cách sửa |
| --- | --- | --- |
| Chặn nộp | Dòng 2, 56, 84, 99–104, 1081, 1326–1328, 1373 | Đầu trang và metadata ghi v1.2, bìa ghi ngày phát hành 13/12/2026, bảng so sánh ghi 17/10/2026. Nội dung còn chọn ESP32-CAM cổ điển. Khôi phục lịch sử phiên bản, ghi SRS v1.3 ngày 27/11/2026 và ghi 13/12/2026 là ngày lập bản thảo. Áp dụng C01 trên bìa, sơ đồ, bảng thuật ngữ, phần cứng, kết luận và nghiệm thu. Xem tờ sửa đổi C01 và trang 33–34, 39–40, 46. |
| Chặn nộp | Dòng 1065–1082, 1103–1189, 1298–1312 | Bỏ phương án Flash 4 MiB, app 3.520 KiB, `face_cache` và dự báo còn trống 885 KiB khỏi mô tả hiện hành. Bảng phân vùng của dự án có app `factory` 8 MiB tại `0x10000` và NVS `hybrid` 2 MiB tại `0x810000`. Tách cấu hình Flash 16 MiB khỏi thông số đo trên bo mạch. Ghi các mô hình có trong mã và cấu hình được dùng để nghiệm thu. Xem C01–C05/C18, N04–N08 và AT01–AT05. |
| Chặn nộp | Dòng 343, 362, 412, 488–531, 577, 940, 1018, 1092, 1418–1419 | Điều kiện đăng nhập, thời hạn phiên và quy trình sửa hồ sơ đang mô tả luồng cũ. Phải thể hiện A1–A4 và sự khác nhau giữa cấu hình MBF và cấu hình mô hình tùy chỉnh. Đồng bộ U002/U007, F03–F05, N03/N16, C10–C12/C16 và AT03–AT04. |
| Dễ mất điểm | Dòng 124–152, 185–191, 246–270, 1276–1295 | Vai trò AI, IoT và Internet đã có nhưng lặp lại và lẫn Wi-Fi, LAN, Internet. Sơ đồ nối thư viện mẫu đến hàng đợi như thể mẫu khuôn mặt tạo bản ghi. Ghi một đoạn phân vai rõ và dẫn tới kịch bản ngắt WAN, giữ LAN. Nêu rõ AI Edge chạy ngoại tuyến sau khi có mô hình và bản sao hợp lệ. Xem U001/U003/U007/U008, F01–F02/F06–F07, N02/N05/N15, C02/C08/C10/C17 và AT06–AT10. |
| Dễ mất điểm | Dòng 352–366, 408–417, 582–591, 750–759 | Đã có đúng ba mục tiêu, nhưng thiếu mốc T rõ và số liệu lặp giữa các hộp mục tiêu. G2 ghi “tối thiểu 20” trong khi mô tả triển khai giới hạn 20 mục. Tập trung các tiêu chí và mốc đo trong một bảng SMART, dẫn chiếu sang AT. |
| Dễ mất điểm | Dòng 368–439, 594–705, 762–875, 1388–1443 | Hình và phần đặc tả đi theo 001, 002, 007, 003, 008, 004, 005, 009, 006. Ma trận lại liệt kê 003, 004, 008 và 005, 006, 009. Đưa chín đặc tả và ma trận ca sử dụng về thứ tự U001–U009. Hình theo mục tiêu giữ nhóm nghiệp vụ và xếp tăng dần trong mỗi nhóm. Dùng chung tên, liên kết và mã giữa hình, tiêu đề, bảng F và AT. |
| Dễ mất điểm | Dòng 369–402, 420–435, 596–605, 764–780, 835–838 | U002 kiểm tra phiên hợp lệ, còn U007 mở phiên hoặc xác thực lại. U005/U006 kiểm tra quyền, còn U009 có luồng truy xuất lịch sử. Mũi tên `«include»` hiện trỏ đến toàn bộ ca, trong khi phần chữ chỉ gọi một nhánh. Biểu diễn phiên/quyền bằng tiền điều kiện và nhánh kiểm tra trên sơ đồ tuần tự. Hình tổng thể thiếu liên kết Manager với U005, và cách vẽ kế thừa vai trò khác hình G3. Gắn liên kết trực tiếp theo trách nhiệm của từng vai trò. |
| Dễ mất điểm | Dòng 242, 536–559, 706–728, 877–899, 1239–1259 | G1 chỉ có luồng quản trị, thiếu luồng nhận diện U001. G2 vẽ hàng đợi tự gửi HTTP, thiếu tác vụ đồng bộ và kho ảnh. G3 gộp từ chối với thiếu quyền và bỏ luồng xuất CSV. Viết lại các sơ đồ tuần tự theo từng tương tác. Hình kiến trúc và hình dữ liệu chuyển thành bản đồ thành phần và bảng thực thể. Giữ các sơ đồ Use Case với đúng tên loại hình. |
| Dễ mất điểm | Dòng 461–469, 493–503, 692–701, 806–815, 1215–1218 | Luồng U001 thiếu cổng lưu theo hiện diện, mất đồng hồ và đầy hàng đợi. U002 gộp máy chủ commit với thiết bị áp dụng bản sao. U004 nói hiển thị vắng mặt dù ca làm có thể chưa kết thúc. U005 cần phân biệt gửi đề nghị, phê duyệt, từ chối và sửa trực tiếp. ASSUMP.3 nhắc lịch ngày lễ nhưng mã áp lịch thứ Hai đến thứ Sáu. Trình bày lịch ngày lễ ngoài phạm vi. |
| Dễ mất điểm | Dòng 952–977, 1266–1295, 1315–1323, 1328, 1407–1429 | “Phụ lục B” không tồn tại trong nguồn hiện tại. Hai ma trận truy vết lặp dữ liệu nhưng bảng cuối thiếu cột C và phần lớn N được ghi chung chung. Dùng Phụ lục A cho ma trận truy vết và Phụ lục B cho các ca nghiệm thu, với nhãn tự động từ N05 và kết luận. Với mỗi ca, ghi F/N/C cụ thể, điều kiện thử và minh chứng. |
| Dễ mất điểm | Dòng 1244–1257, 1266–1273 | Sơ đồ lớp gán `role` cho WebAccount, ghi Employee–Account bắt buộc 1–1 và ghi FaceTemplate 0..1 theo cách dễ hiểu là cấm mẫu lưu trữ. Vai trò nằm ở Employee, liên kết tài khoản có thể trống và một người có thể có mẫu lưu trữ cùng với tối đa một mẫu đang hoạt động. Ghi ánh xạ tên SRS sang các mô hình Django. Thay “ưu tiên JSON” bằng hợp đồng đang dùng và phân biệt giao thức cũ. |
| Trình bày | Dòng 5–33, 77–117, 155–213, 442–874, 1137, 1279, 1447–1458 | Dùng một cách viết cho phiên bản, dấu ngoặc, thuật ngữ và ngày tháng. Đổi “Chương 3” thành liên kết tới mục yêu cầu phi chức năng; cấp tài liệu đang dùng `article`. Rút gọn tiêu đề lặp ở các bảng yêu cầu, đưa chín mã ca vào mục lục hoặc danh mục có liên kết, thống nhất màu đầu bảng U007/U008/U009. Kiểm tra tiêu đề bị tách khỏi hình/bảng, các hình `[H]` cố định và khoảng trắng do `Needspace` 23/30 dòng. Sửa cơ chế neo mục lục trước phần tài liệu tham khảo và chuyển `\end{thebibliography}` xuống dòng riêng. |

### Biên tập tiếng Việt và định dạng

| Đang dùng | Đề xuất |
| --- | --- |
| “board”, “benchmark”, “frame”, “online”, “offline”, “local” rải rác trong câu | “bo mạch”, “đo kiểm”, “khung hình”, “trực tuyến”, “ngoại tuyến”, “cục bộ”. Giữ tên trường, nhãn giao diện và tên kỹ thuật nguyên gốc khi cần đối chiếu. |
| “Detection Record”, “detection”, “record”, “bản ghi nhận diện” | Định nghĩa “bản ghi nhận diện (Detection Record)” lần đầu, rồi dùng “bản ghi nhận diện”. Dùng “bản ghi điểm danh” cho Attendance Record. |
| “confidence/similarity”, “độ tin cậy”, “điểm nhận diện” | “Điểm tương đồng” khi nói về so khớp danh tính, “độ tin cậy phát hiện” khi nói về detector. Tên trường API giữ nguyên. |
| “đăng ký/sửa/xóa” và “Add/Edit/Delete”, “Manager/Admin Portal” | “thêm, sửa và ngừng hoạt động nhân viên”, “cổng người quản lý”. Dùng “Xóa” khi trích đúng nhãn thao tác và giải thích việc giữ lịch sử. |
| “Manager đồng thời có quyền Employee”, “role Manager” | “Tài khoản web liên kết với nhân viên đang hoạt động. Máy chủ kiểm tra vai trò và phạm vi của từng chức năng.” Ghi đường dẫn tự phục vụ và quản lý trong bảng quyền. |
| “giờ ra”, “check-out”, “thời gian ra” | “Giờ ra ước tính” cho giá trị tự động. Ghi rõ trường hợp chỉ có một lần quan sát và giá trị đã hiệu chỉnh. |
| “3.520 KiB”, “2.048 KiB”, “8 h”, “2 s”, “0,5 m” trình bày xen kẽ | Dùng 3 chữ số phân nhóm bằng khoảng trắng kiểu số đo, chẳng hạn “2 048 KiB”; khoảng trắng không ngắt giữa số và đơn vị. Giữ dấu phẩy thập phân và dòng dữ liệu CSV theo định dạng giao thức. |
| “metadata/ảnh”, “schema sai”, “mạng đứt giữa commit Server và cập nhật cache” | “siêu dữ liệu và ảnh”, “dữ liệu sai cấu trúc”, “mất kết nối sau khi máy chủ xác nhận giao dịch và trước khi thiết bị áp dụng bản sao”. |
| “mã board”, “max thời gian”, “indoor normal/low-light được test”, “holiday logic” | “mã bo mạch”, “thời gian lớn nhất”, “điều kiện ánh sáng trong nhà bình thường và yếu”, “quy tắc ngày lễ”. |

Dẫn ISO/IEC/IEEE 29148:2018 như tài liệu tham chiếu tổ chức yêu cầu. Dẫn UML 2.5.1 cho ký pháp. Mục lục, chú thích và ma trận dùng câu tiếng Việt thống nhất. Kiểm tra tên tác giả, dấu tiếng Việt, ngày, ngoặc, đơn vị và chữ bị tràn sau khi dựng PDF. [ISO/IEC/IEEE 29148:2018](https://www.iso.org/standard/72089.html) · [OMG UML 2.5.1](https://www.omg.org/spec/UML/2.5.1)

## 2. Nội dung đề xuất đưa vào báo cáo

### Mục đích đồ án

Xây dựng nguyên mẫu điểm danh cho một công ty có 10–50 nhân viên, dùng một thiết bị ESP32-S3 có camera để ghi nhận sự hiện diện và giảm thao tác tổng hợp thủ công. Thiết bị nhận diện từng người tại khu vực camera và giữ tạm các bản ghi khi mất kết nối. Máy chủ tổng hợp giờ vào và giờ ra ước tính theo thời điểm ghi nhận, cung cấp dữ liệu cho nhân viên tự tra cứu và cho người quản lý kiểm tra, hiệu chỉnh và xuất báo cáo.

### Vai trò của AI, IoT và Internet

| Thành phần | Nhiệm vụ |
| --- | --- |
| **AI tại thiết bị biên** | ESP32-S3 phát hiện khuôn mặt, kiểm tra chất lượng, trích xuất vectơ đặc trưng và so khớp với bản sao thư viện mẫu. Đầu vào hợp lệ cho kết quả nhận diện hoặc “Không xác định”. Đăng ký nhân viên tạo mẫu bằng mô hình đã nạp. Thiết bị vẫn thực hiện các bước AI khi mất kết nối máy chủ. |
| **IoT tại nơi lắp đặt** | Camera và phần mềm nhúng thu ảnh, ghi thời điểm chụp, điều phối chế độ điểm danh và quản trị, lưu hàng đợi có giới hạn và cung cấp giao diện cục bộ qua mạng LAN. Trình xem USB hiển thị ảnh và trạng thái thiết bị. |
| **Internet và máy chủ** | Wi-Fi kết nối thiết bị với mạng tại nơi lắp đặt. Khi dịch vụ ở mạng khác, Internet cung cấp đường truyền để tải bản ghi và ảnh lên máy chủ, đồng bộ thư viện mẫu và truy cập website qua HTTPS. Máy chủ giữ dữ liệu chính và xử lý quy tắc điểm danh. Kiểm thử AT06/AT07 ngắt riêng WAN khi LAN còn hoạt động và đối chiếu mã bản ghi sau khi nối lại. |

### Ba mục tiêu SMART

Mốc T của cả ba mục tiêu là **trước khi ký biên bản nghiệm thu nguyên mẫu**. Thời gian đo tại chỗ, đồng bộ và vận hành liên tục là tiêu chí của các ca AT. Tính khả thi được xác nhận bằng cấu hình đã khóa và phép đo thực tế.

| Mã | Mục tiêu và điều kiện hoàn thành |
| --- | --- |
| **G1 · Nhận diện và quản lý danh tính** | Trước nghiệm thu, trên ESP32-S3 với 50 mẫu hoạt động, đạt ít nhất 90% đúng danh tính trên tối thiểu 500 lượt hợp lệ độc lập của 50 nhân viên, báo riêng ít nhất 100 lượt người chưa đăng ký và đo phản hồi cục bộ tối đa 3 giây trên ít nhất 100 lượt hợp lệ theo N04. Xác minh quản lý nhân viên qua phiên cục bộ gắn thiết bị, xác thực lại khi ngừng hoạt động và áp dụng bản sao đã kiểm tra. Đối chiếu AT01–AT05, gồm chạy liên tục 8 giờ và kiểm tra giới hạn tài nguyên. |
| **G2 · Đồng bộ và tổng hợp điểm danh** | Trước nghiệm thu, ghi nhận ít nhất 100 bản ghi thật kèm ảnh với ACK trong tối đa 5 giây mỗi bản khi mạng đạt điều kiện N05 và không có bản chờ trước bản đang đo. Kiểm tra hàng đợi 20 mục, báo lỗi ở mục thứ 21, đồng bộ đủ 20 mục trong tối đa 120 giây sau phục hồi. Thử gửi lại 100 lần cùng mã và nội dung, chỉ lưu một bản ghi và một ảnh logic. Kiểm tra tổng hợp theo ngày UTC+07:00, dữ liệu đến muộn và bản ghi “Không xác định”. Đối chiếu AT06–AT10. |
| **G3 · Tra cứu, hiệu chỉnh và báo cáo** | Trước nghiệm thu, xác minh quyền của nhân viên và người quản lý, thực hiện ít nhất 20 ca xử lý gồm duyệt, từ chối, sửa trực tiếp và lỗi giao dịch. Mỗi thay đổi điểm danh thành công phải có đầy đủ thông tin kiểm toán. Tệp CSV UTF-8 gồm sáu cột bắt buộc, khớp dữ liệu hiệu lực và bộ lọc. Kiểm tra quyền ảnh và thời hạn lưu tối đa 30 ngày kể từ lúc chụp. Đối chiếu AT11–AT14. |

### Danh mục ca sử dụng và truy vết

Dùng tên trong bảng này cho tiêu đề, chú thích, hình, mục lục và ma trận. Phần đặc tả chi tiết dùng các trường tác nhân, kích hoạt, tiền điều kiện, luồng chính, luồng thay thế hoặc lỗi, hậu điều kiện và mã yêu cầu. Các bước phụ tham chiếu bước chính mà chúng thay thế. Giữ mục G1–G3 để giới thiệu mục tiêu và liên kết tới ca sử dụng. Một ca sử dụng có một bản đặc tả.

| Mã | Tên ca sử dụng | Tác nhân hoặc kích hoạt | Mục tiêu | F | N/C và AT trọng tâm |
| --- | --- | --- | --- | --- | --- |
| U001 | Nhận diện khuôn mặt và ghi nhận sự kiện | Người trước camera | G1 | F01–F02 | N02/N04/N06–N08/N20, C02–C07/C12–C14, AT01–AT02/AT05 |
| U002 | Quản lý nhân viên và dữ liệu khuôn mặt | Người quản lý và người được đăng ký | G1 | F04–F05 | N03/N16, C04–C05/C10–C12/C16, AT03–AT04 |
| U003 | Đồng bộ dữ liệu khi kết nối gián đoạn | Tác vụ đồng bộ có bản ghi chờ | G2 | F06 | N02/N05/N10/N15/N20/N22, C02/C06–C09/C17, AT06–AT08/AT10 |
| U004 | Tổng hợp dữ liệu điểm danh | U008 tiếp nhận bản ghi nhận diện mới hợp lệ | G2 | F08–F09 | N11–N12, C14–C16, AT09/AT12 |
| U005 | Tra cứu và hiệu chỉnh điểm danh trên website | Nhân viên, người quản lý | G3 | F10–F12 | N11/N13–N15/N19/N21, C14–C15/C17, AT11–AT12 |
| U006 | Xuất báo cáo điểm danh | Người quản lý | G3 | F13 | N12–N15, C14–C15/C17, AT13 |
| U007 | Xác thực và mở chế độ quản trị | Người quản lý | G1 | F03 | N03/N13–N16/N22, C02/C11–C12/C17, AT04 |
| U008 | Lưu và kiểm tra bản ghi nhận diện | Máy chủ nhận yêu cầu đồng bộ U003 | G2 | F07 | N05/N09–N12/N17–N18/N22, C08–C09/C14–C16, AT06/AT08–AT10/AT14 |
| U009 | Quản lý lịch sử và quyền truy cập | Nhân viên, người quản lý, theo phạm vi | G3 | F10/F12 | N11/N13–N15/N17–N19/N21, C15–C17, AT11–AT12/AT14 |

**Liên kết trên sơ đồ ca sử dụng.** Vẽ `U003 → U008 «include»` cho một lần đồng bộ hoàn tất. Vẽ `U004 → U008 «extend»` tại điểm “Chấp nhận bản ghi mới” với điều kiện “Đã nhận diện và đủ điều kiện tổng hợp”. Thể hiện U002 yêu cầu phiên U007 hợp lệ và hành vi xác thực lại khi ngừng hoạt động trong đặc tả, sơ đồ tuần tự. Kiểm tra quyền trên mọi yêu cầu của U005/U006/U009. Nối người quản lý trực tiếp với U005, U006, U009 và U002/U007. Hai tác nhân bên ngoài có chung chức năng thì cùng nối đến ca tương ứng. Ghi rõ U003/U004/U008 là các hành vi nền phát sinh bên trong ranh giới hệ thống.

### Bảng thay đổi theo phiên bản

| Phiên bản hoặc sửa đổi | Ngày | Điểm thay đổi | Truy vết |
| --- | --- | --- | --- |
| v1.1 | 11/10/2026 | Chuẩn hóa mục tiêu và cô đọng yêu cầu. Căn cứ lịch sử trong SRS v1.3, trang in 1. | G1–G3, U001–U009, F01–F13, N01–N22 |
| v1.2 | 17/10/2026 | Làm rõ Edge–Server, nguồn dữ liệu, ràng buộc hiện thực và tiêu chí nghiệm thu. Phương án ban đầu dùng ESP32-CAM cổ điển. | C01–C18, AT01–AT14 |
| v1.3 | 27/11/2026 | Chuyển nền tảng nghiệm thu sang ESP32-S3 có camera và PSRAM. Ghi cấu hình thực khi đo. | C01, C18, AT02/AT05 và tờ sửa đổi C01 |
| v1.3-A1.1 | 01/12/2026 | Đường đăng nhập cục bộ bằng tài khoản được cho phép ngày 30/11/2026. Bản A1.1 cập nhật thời gian thử thách đăng nhập ngày 01/12/2026. | U002/U007, F03, N16, AT04 |
| v1.3-A2 | 30/11/2026 | Cho phép thiết lập trước một quản lý cục bộ chưa có mẫu mặt, ngoài thư viện nhận diện và danh sách điểm danh cho đến khi đăng ký hợp lệ. | U002/U007, F03–F05, C04/C10–C11, N13–N16, AT03–AT04 |
| v1.3-A3 | 01/12/2026 | Sửa thời hạn không thao tác từ 180 giây thành 600 giây theo sửa đổi được ghi nhận. Bảng cấu hình phần mềm bên dưới ghi trường hợp mã đang áp 180 giây. | U002/U007, F03–F05, C12, các tham chiếu N03/AT04 |
| v1.3-A4 | 12/12/2026 | Sửa hồ sơ trong phiên hợp lệ và giữ mẫu khuôn mặt hiện có. Thêm mới và đăng ký khuôn mặt lần đầu vẫn cần ảnh hợp lệ. | U002, F04–F05, C10, AT03 |
| Dự thảo hiệu đính | 13/12/2026 | Chuẩn hóa bìa, trình bày SMART, ca sử dụng, sơ đồ tuần tự, truy vết và trạng thái thực hiện. Chờ duyệt. | Hồ sơ tài liệu và đối chiếu mã nguồn |

Dùng hai trường riêng cho ngày phát hành SRS và ngày lập bản thảo. Đồng bộ các trường này giữa bìa, đầu trang, lịch sử và metadata PDF. Giữ ngày truy cập tài liệu tham khảo theo lần truy cập thực tế. Hai dòng v1.1/v1.2 dựa trên lịch sử in trong PDF. Bản nguồn `main (3).tex` được nhắc trong báo cáo không có trong kho để đối chiếu trực tiếp.

## 3. Bản thảo sơ đồ tuần tự UML

Các sơ đồ dưới đây trình bày thông điệp theo thời gian để duyệt nội dung. Bản LaTeX sẽ dùng đường sống, tên thông điệp, mũi tên trả kết quả và khung điều kiện UML. Bản đồ thành phần ở mục phạm vi dùng để xác định vị trí triển khai. Bảng thực thể mô tả dữ liệu và quan hệ.

### G1a · Nhận diện và ghi nhận tại thiết bị — U001

```mermaid
sequenceDiagram
    actor P as Người trước camera
    participant C as Camera
    participant E as ESP32-S3
    participant Q as Hàng đợi PSRAM
    participant L as Giao diện cục bộ
    P->>C: Đi vào vùng quan sát
    C->>E: Khung hình JPEG và thời điểm chụp
    E->>E: Phát hiện và kiểm tra chất lượng
    alt Không có khuôn mặt
        E->>E: Theo dõi khoảng không có khuôn mặt liên tục
    else Nhiều mặt hoặc ảnh không hợp lệ
        E-->>L: Hiển thị trạng thái đầu vào
    else Một khuôn mặt hợp lệ
        E->>E: Trích xuất và so khớp với bản sao đã kiểm tra
        alt Sự kiện mới và thiết bị đang điểm danh
            alt Có giờ hợp lệ, còn chỗ và ảnh vừa giới hạn
                E->>Q: Lưu mã, thời điểm, kết quả và đúng ảnh gốc
                Q-->>E: Đã giữ tạm
                E-->>L: Hiện kết quả và trạng thái chờ gửi
            else Chưa có giờ, hàng đợi đầy hoặc ảnh vượt giới hạn
                E-->>L: Hiện lỗi lưu
            end
        else Hiện diện đã ghi nhận hoặc đang tạm dừng
            E-->>L: Hiện trạng thái hiện tại
        end
    end
```

U001 chỉ cho ghi lại sau ít nhất 2 giây quan sát liên tục không có khuôn mặt hoặc khi nhận được một danh tính hợp lệ khác. Nhiều khuôn mặt, ảnh không hợp lệ và thời gian tạm dừng không được tính là khoảng không có khuôn mặt. Mã hiện tại tạm dừng quét 3 giây sau khi lưu một kết quả đã nhận diện và hiển thị xác nhận riêng. Ghi hiện tượng này ở mục triển khai và bổ sung lượt AT01 rời vùng rồi quay lại sát ngưỡng 2 giây để đo riêng thời gian không có khuôn mặt thực sự quan sát được sau khi quét tiếp. Trạng thái nhận diện, lưu tạm và ACK là ba thời điểm khác nhau.

### G1b · Xác thực và quản lý nhân viên — U002, U007

```mermaid
sequenceDiagram
    actor M as Người quản lý
    participant B as Trình duyệt cục bộ
    participant E as ESP32-S3
    participant A as API thiết bị
    participant D as PostgreSQL
    M->>B: Mở chế độ quản trị
    B->>E: Khởi tạo xác thực
    E->>E: Tạm dừng điểm danh
    E->>A: Yêu cầu thử thách gắn thiết bị
    alt Dùng khuôn mặt
        E->>E: Thu ảnh mới và so khớp quản lý
        E->>A: Gửi bằng chứng so khớp và phiên bản
    else Dùng tài khoản trong cấu hình hỗ trợ
        B->>A: Gửi mật khẩu trực tiếp qua HTTPS
        A-->>B: Mã ủy quyền dùng một lần
        B->>E: Chuyển mã ủy quyền
        E->>A: Đổi mã lấy phiên
    end
    alt Xác thực thành công
        A-->>E: Phiên quản lý gắn thiết bị
        M->>B: Chọn thêm, sửa hoặc ngừng hoạt động
        B->>E: Gửi thao tác
        alt Thêm hoặc đăng ký khuôn mặt lần đầu
            E->>E: Thu mẫu từ khung hình hợp lệ
        else Sửa hồ sơ
            E->>E: Giữ mẫu hiện có
        else Ngừng hoạt động
            E->>A: Xác thực lại đúng người quản lý và phiên bản đích
        end
        E->>A: Gửi thao tác đã được cấp quyền
        A->>D: Kiểm tra và cập nhật bản chính cùng phiên bản thư viện
        alt Giao dịch thành công
            D-->>A: COMMIT
            A-->>E: Đã lưu ở máy chủ
            E->>A: Tải bản sao đã xuất bản
            alt Kiểm tra và áp dụng thành công
                E-->>B: Đã áp dụng trên thiết bị
            else Tải hoặc áp dụng thất bại
                E-->>B: Đã lưu trên máy chủ, thiết bị còn chờ đồng bộ
            end
        else Thao tác bị từ chối hoặc chưa xác định kết quả
            A-->>E: Lỗi hoặc cần thử lại cùng mã thao tác
            E-->>B: Hiện trạng thái tương ứng
        end
        opt Thoát hoặc hết hạn theo cấu hình
            E->>E: Kết thúc phiên và tiếp tục điểm danh
        end
    else Xác thực thất bại
        E-->>B: Báo lỗi, không cấp quyền
    end
```

U002 ghi hậu điều kiện cho từng kết quả. Phiên không hợp lệ hoặc máy chủ không khả dụng ngăn xác nhận thao tác. Lỗi áp dụng sau COMMIT giữ bản sao hợp lệ trước đó. Ngừng hoạt động bảo toàn lịch sử. U007 ghi rõ xác thực khuôn mặt tại thiết bị và thời gian phiên tính từ thao tác hợp lệ cuối cùng. Việc thăm dò trạng thái không gia hạn phiên.

### G2 · Gửi bù và ghi nhận tại máy chủ — U003, U004, U008

```mermaid
sequenceDiagram
    participant Q as Hàng đợi PSRAM
    participant W as Tác vụ đồng bộ Edge
    participant A as API thiết bị
    participant D as PostgreSQL
    participant S as Kho ảnh riêng
    loop Khi còn bản ghi chờ
        W->>Q: Đọc mục đầu và giữ nguyên mã/nội dung
        W->>A: POST siêu dữ liệu và ảnh JPEG qua HTTPS
        alt Không có phản hồi hoặc kết nối không khả dụng
            W->>Q: Giữ mục và chờ thử lại
        else Máy chủ nhận yêu cầu
            A->>D: Khóa mã bản ghi và kiểm tra nội dung cũ
            alt Mã trùng và cùng nội dung
                A-->>W: ACK của bản ghi đã commit
            else Mã trùng khác nội dung hoặc dữ liệu không hợp lệ
                A-->>W: Báo lỗi và giữ mục chờ trên Edge
            else Bản ghi mới hợp lệ
                opt Ảnh còn thời hạn lưu
                    A->>S: Lưu ảnh riêng
                end
                alt Đã hoàn tất xử lý ảnh theo thời hạn
                    A->>D: Ghi bản nhận diện và trạng thái ảnh
                    opt Đã nhận diện và đủ điều kiện tổng hợp
                        A->>D: Cập nhật min/max theo ngày UTC+07:00
                    end
                    alt COMMIT thành công
                        A-->>W: ACK committed kèm đúng mã
                    else Lỗi giao dịch
                        A-->>W: Phản hồi lỗi
                    end
                else Lỗi xử lý ảnh
                    A-->>W: Phản hồi lỗi
                end
            end
            opt ACK committed khớp mã bản ghi chờ
                W->>Q: Bỏ đúng mục đã được xác nhận
            end
        end
    end
```

Tác vụ AI tiếp tục trong khi đồng bộ. Bản ghi “Không xác định” đi vào lịch sử nhận diện. Dữ liệu đến muộn cập nhật giờ tự động và giữ giờ hiệu lực đã hiệu chỉnh. Giá trị đã nhận diện được xét theo bản sao và tình trạng hoạt động tại thời điểm chụp. Máy chủ tính hạn ảnh từ thời điểm chụp. Luồng ảnh hết hạn vẫn giữ siêu dữ liệu theo chính sách lưu trữ.

### G3 · Hiệu chỉnh điểm danh và xuất CSV — U005, U006, U009

```mermaid
sequenceDiagram
    actor E as Nhân viên
    actor M as Người quản lý
    participant W as Website Django
    participant D as PostgreSQL
    E->>W: Gửi đề nghị hiệu chỉnh cho ngày công của mình
    W->>W: Kiểm tra tài khoản, phạm vi và dữ liệu
    alt Đề nghị hợp lệ
        W->>D: Lưu đề nghị chờ xử lý
        D-->>W: COMMIT đề nghị
        W-->>E: Đang chờ xử lý
    else Thiếu quyền, dữ liệu sai hoặc đã có đề nghị chờ
        W-->>E: Trả lỗi tương ứng
    end
    M->>W: Duyệt, từ chối hoặc sửa trực tiếp
    W->>W: Kiểm tra vai trò và phạm vi
    alt Thiếu quyền
        W-->>M: Từ chối truy cập
    else Từ chối đề nghị hợp lệ
        W->>D: Lưu quyết định từ chối và lý do
        D-->>W: COMMIT quyết định
        W-->>M: Đã lưu quyết định
    else Duyệt hoặc sửa trực tiếp
        W->>D: Kiểm tra phiên bản, ghi điểm danh và kiểm toán cùng giao dịch
        alt COMMIT
            D-->>W: Thay đổi đã lưu
            W-->>M: Đã lưu
        else Xung đột hoặc lỗi giao dịch
            D-->>W: Hoàn tác thay đổi trong giao dịch
            W-->>M: Yêu cầu tải lại hoặc báo lỗi
        end
    end
    opt Người quản lý yêu cầu xuất CSV
        M->>W: Yêu cầu CSV với bộ lọc hiện tại
        W->>W: Kiểm tra quyền và bộ lọc
        alt Có quyền và bộ lọc hợp lệ
            W->>D: Đọc bản ghi điểm danh hiệu lực theo phạm vi
            W-->>M: CSV UTF-8
        else Thiếu quyền hoặc bộ lọc không hợp lệ
            W-->>M: Trả lỗi tương ứng
        end
    end
```

U005 mô tả hậu điều kiện của bước gửi, phê duyệt, từ chối và sửa trực tiếp. Từ chối giữ nguyên điểm danh. Bản ghi nhận diện gốc được giữ trong các nhánh. U009 liệt kê lịch sử nhận diện, lịch sử chỉnh sửa và điều kiện đọc ảnh riêng. U006 dùng cùng cách tính, thứ tự cột và dữ liệu hiệu lực như giao diện với cùng bộ lọc. Giữ sáu tên cột theo hợp đồng CSV hiện hành.

## 4. Đối chiếu chương trình và tình trạng nghiệm thu

| Hạng mục | Nội dung đưa vào phần triển khai | Minh chứng và việc còn mở |
| --- | --- | --- |
| C01/C18; AT02/AT05 | ESP32-S3, camera, PSRAM. Cấu hình kho mã đặt Flash 16 MiB, app `factory` 8 MiB, NVS `hybrid` 2 MiB. Ghi phiên bản firmware, camera và Flash/PSRAM thực tế tại buổi đo. | [Cấu hình dự án](../esp32s3-firmware/sdkconfig), [bảng phân vùng](../esp32s3-firmware/partitions.csv), [hồ sơ kiểm chứng](VERIFICATION.md). Đã có bản dựng trước đó và bằng chứng chạy từng phần. Cần đo đồng thời camera, thư viện đủ 50 mẫu, hàng đợi đầy, HTTPS, heap, PSRAM, stack và thời gian chạy 8 giờ trên cấu hình nghiệm thu. |
| F01–F02; N04/N07–N08; C02–C05/C13; AT01–AT02 | Cấu hình được theo dõi chọn MBF_S8_V1. Mã cũng hỗ trợ mô hình tùy chỉnh và chế độ đánh giá. Vectơ đang dùng có 512 chiều, lưu float32 trong thư viện, chấm điểm bằng độ tương đồng trên thiết bị, áp ngưỡng và mức chênh với ứng viên thứ hai. Ghi cả kiểm tra chất lượng và quy tắc hiện diện. | [Mã trích xuất](../esp32s3-firmware/main/face_embedding.cpp), [mã so khớp và hiện diện](../esp32s3-firmware/main/hybrid_match.h), [cấu hình mô hình](../esp32s3-firmware/face_model.json), [thư viện mẫu](../host/gallery/snapshot.py). Native đã thử thuật toán. Việc khóa mô hình, hash, tiền xử lý, ngưỡng, mẫu thử độc lập, ánh sáng và độ trễ thực tế vẫn cần hồ sơ. |
| U002/U007; F03–F05; N03/N16; C10–C12/C16; AT03–AT04 | MBF_S8_V1 hỗ trợ khuôn mặt hoặc tài khoản được máy chủ xác thực và phiên 600 giây. Cấu hình tùy chỉnh vận hành với thư viện có khuôn mặt quản lý, dùng xác thực khuôn mặt và thời hạn 180 giây. Mô tả rõ cả xác thực lại cùng người quản lý để ngừng hoạt động, sửa hồ sơ giữ mẫu và trạng thái áp dụng thư viện độc lập với COMMIT. | [API xác thực](../host/api/app.py), [giao dịch quản trị](../host/api/manager.py), [firmware quản trị](../esp32s3-firmware/main/local_manager.cpp), [kiểm thử tích hợp](../web/attendance/test_pipeline.py). A3 ghi 600 giây còn mã chọn theo mô hình, nên ghi đây là khác biệt nếu chọn mô hình tùy chỉnh để nghiệm thu. Đối chiếu N03/AT04 khi chốt cấu hình. Chưa xác nhận đầy đủ luồng camera và hết hạn phiên trên bo. |
| U003/U004/U008; F06–F09; N02/N05/N09–N12; C06–C09/C13–C15; AT06–AT10 | `POST /api/edge/detections` gửi multipart JSON và JPEG. Hàng đợi mới chứa 20 mục PSRAM, tối đa 512 byte siêu dữ liệu và 32 KiB ảnh mỗi mục, tổng payload tối đa 650 KiB. ACK phải khớp mã và trạng thái `committed`. `GET /v2/gallery` trả bản sao nhị phân có kiểm tra phiên bản và toàn vẹn. Kích thước tối đa theo cấu trúc ở 50 mẫu là 122 284 byte cho MBF512V3 và 122 316 byte cho FACE5124 có mã mô hình. Đây là kích thước dữ liệu truyền. Bản ghi cũ `/v1/events` có đường gửi tương thích và có thể thiếu ảnh. | [Hàng đợi](../esp32s3-firmware/main/detection_queue.h), [tác vụ đồng bộ](../esp32s3-firmware/main/hybrid_recognition.cpp), [hợp đồng API](../host/api/app.py), [ghi dữ liệu và tổng hợp](../host/api/detections.py). Có kiểm thử native và hồ sơ thử PostgreSQL cô lập cho lưu trùng, mất ACK, xung đột và dữ liệu đến muộn. Đồng bộ WAN thật, tải đủ 20 ảnh khi ngắt mạng và thời gian hồi phục chưa có kết quả nghiệm thu đầy đủ. |
| U005/U006/U009; F10–F13; N11/N13–N15/N19/N21; C14–C17; AT11–AT13 | Website thật dùng tài khoản liên kết Employee và kiểm tra quyền từng yêu cầu. Nêu cách nhân viên xem dữ liệu của mình, người quản lý xem lịch sử kể cả “Không xác định”, xử lý đề nghị, sửa có kiểm toán và xuất CSV. Vắng mặt chỉ tính khi ca ngày làm việc đã kết thúc theo giờ địa phương, đủ điều kiện hoạt động và chưa có giờ hợp lệ. | [Quyền](../web/attendance/permissions.py), [đường dẫn thật](../web/config/urls_live.py), [hiệu chỉnh và kiểm toán](../web/attendance/services.py), [tổng hợp](../web/attendance/selectors.py), [CSV](../web/attendance/exports.py). Hồ sơ đã ghi kiểm thử cô lập cho quyền, HTTPS, xuất CSV và hoàn tác. Cần xác nhận cấu hình đích. Bản xem thử chỉ cung cấp minh họa giao diện với dữ liệu mẫu. |
| N15/N17–N18/N20/N22; C17; AT10/AT11/AT14 | HTTPS máy chủ xác minh tên máy và chứng chỉ trong cấu hình triển khai. Giao diện điều khiển nằm trong LAN. Đường dẫn ảnh kiểm tra quyền quản lý và chặn sau hạn từ lúc chụp. Tiến trình dọn ảnh xóa tệp và giữ siêu dữ liệu. Phân biệt lưu tạm, đồng bộ thành công và lỗi. | [Quyền đọc ảnh](../web/attendance/views.py), [dọn ảnh](../web/attendance/retention.py), [bằng chứng thử](VERIFICATION.md). Đã có thử TLS vòng lặp, một lần chạy Edge với thử thách quản trị và ACK dữ liệu cũ, và thử tiến trình dọn ảnh cô lập. Cần thử luồng ảnh từ camera, lỗi và hồi phục HTTPS trên thiết bị, cùng lịch dọn ảnh ở đích triển khai. |

Bảng dữ liệu phía máy chủ liên kết tên SRS với các thực thể `Employee`, `EmployeeActivity`, `FaceTemplate`, `GallerySnapshot`, tài khoản Django, `Event`, `Attendance`, `Correction` và `AuditHistory`. Với bản ghi “Không xác định”, liên kết nhân viên có thể để trống. Điểm danh có khóa theo nhân viên và ngày công, gồm giá trị tính tự động và giá trị hiệu lực. Bảng yêu cầu kỹ thuật ghi tên đường dẫn hiện hành và định dạng thay cho phương án dự kiến. [Mô hình Django](../web/attendance/models.py) · [Mô tả cấu trúc mã](CODEBASE.md)

### Kiểm tra trong lần rà soát này

- Chạy bộ kiểm thử host/native. Trong 36 trường hợp được ghi nhận, 35 đạt và một trường hợp API được bỏ qua vì thiếu PostgreSQL thử nghiệm đã chạy migration. Bộ kiểm thử giao diện xem thử đạt 16/16. Django system check đạt với cả cấu hình thật và cấu hình xem thử. Kiểm tra migration ở chế độ đọc nguồn báo “No changes detected”, kèm cảnh báo không thể kiểm tra lịch sử migration trong PostgreSQL cô lập. Bằng chứng PostgreSQL chi tiết trong bảng là kết quả lịch sử từ hồ sơ dự án.
- Rà soát nguồn LaTeX, nhãn, đối chiếu mã và mục lục. Chưa dựng PDF của `docs/Report.tex` vì môi trường thiếu XeLaTeX. Sau khi duyệt, dựng ít nhất hai lượt và kiểm tra ngắt trang, chữ tràn, độ đọc được của hình, dấu tiếng Việt và liên kết chéo trong PDF.
- Dùng mốc ký nghiệm thu làm mốc SMART vì chưa có ngày trình diễn được cung cấp. Giữ bản thảo ở trạng thái chờ duyệt. Bản nguồn báo cáo và PDF đường cơ sở được giữ nguyên trong lần rà soát này.
