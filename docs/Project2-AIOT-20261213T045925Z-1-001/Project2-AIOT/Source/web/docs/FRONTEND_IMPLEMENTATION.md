# Frontend đã triển khai

Tài liệu này mô tả preview dữ liệu mẫu. Luồng dữ liệu ESP32/PostgreSQL và Django auth thật
chạy riêng bằng `config.settings`; xem [hướng dẫn tại root](../../docs/SETUP.md).

## Chạy local

Yêu cầu Python 3.12+ (đã kiểm tra bằng Python 3.13). Không cần Node.js hoặc PostgreSQL cho **bản xem thử frontend**.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py runserver 127.0.0.1:8000 --settings=config.preview_settings
```

Mở http://127.0.0.1:8000, dùng tài khoản mẫu manager hoặc employee, mật khẩu demo-attendance. Đây là mô phỏng đăng nhập, không phải xác thực thật. Có thể đổi vai qua sidebar để thử xử lý yêu cầu trong cùng phiên. Đăng xuất hoặc khởi động lại server làm mất dữ liệu phiên.

`config/preview_settings.py` và `frontend/preview.py` chỉ phục vụ phát triển local. Không dùng cấu hình này để deploy hoặc lưu dữ liệu thật: chưa có Django auth thật, PostgreSQL, migration, API Edge hoặc giao dịch dữ liệu thật.

## Phần có thể kiểm tra

- Dashboard ngày, bộ lọc và bảng attendance, phân trang, trạng thái đồng thời, một lần ghi nhận và giờ ra ước tính.
- Portal cá nhân; tạo correction, kiểm tra giờ/ngày/lý do và trùng Pending; xem kết quả.
- Manager duyệt/từ chối hoặc đổi giờ; sửa trực tiếp; xem lịch sử trong phiên; form phát hiện version cũ.
- Lịch sử Recognized/Unknown, lọc kết quả, dialog loading/lỗi ảnh; tải CSV theo bộ lọc.
- Form đổi mật khẩu và lỗi xác nhận. Form không thay đổi mật khẩu, không nên nhập mật khẩu thật.
- Responsive, menu mobile có quản lý focus, theme theo hệ thống hoặc nút đổi theme; form vẫn submit khi tắt JavaScript.

Dữ liệu là synthetic; mốc báo cáo mẫu là 18:10 của ngày hiện tại để minh họa trạng thái sau giờ làm. Không có ảnh khuôn mặt thật; endpoint ảnh cố ý trả trạng thái không có ảnh. Giới hạn lọc 366 ngày chỉ là giới hạn preview, không thêm vào yêu cầu backend gốc.

## Điểm nối backend

Giữ các template trong `frontend/templates/frontend`, CSS/JS/assets trong `frontend/static/frontend`, cùng tên form theo API_SPEC. Các route tương ứng spec đã có trong `config/urls.py`.

Khi triển khai backend, thay preview views và fixtures bằng Django auth/models/services/selectors đúng BACKEND_SPEC. Không tái sử dụng mô phỏng đăng nhập hoặc lưu audit trong session cho production. Bản xem thử không chứng minh transaction/concurrency, retention, credential thiết bị hoặc phân quyền production.

Context chung: `actor`, `is_manager`, `person` (name/role/id), `today`, `section`, `title`, `pending_count`, `employees` và messages Django. Actor trong bản thật phải suy ra từ tài khoản đã xác thực, không đọc từ tham số trình duyệt.

Bảng attendance nhận row gồm `employee`, `date/date_iso`, `check_in/check_out` có hiệu lực, `calculated_in/calculated_out`, `statuses` dạng danh sách, `corrected`, `single`, `version` và `detail_url`. `page_obj` là Django Page. Form sửa/duyệt giữ hidden expected_version.

Context correction dùng `item` hoặc `page_obj`, gồm đề xuất gốc, approved times riêng, reason/status/decision_reason/manager. Khi nối backend bổ sung thời điểm quyết định thật, đừng dùng nhãn thời gian mẫu.

## Thiết kế

Custom product UI bằng native CSS, không giả danh Fluent/Carbon hoặc cài framework chỉ để làm lại các bảng nhỏ. `$design-taste-frontend` được áp dụng có chọn lọc vì skill tự xác định dashboard/data table nằm ngoài phạm vi marketing của nó.

Bản redesign: DESIGN_VARIANCE 5, MOTION_INTENSITY 4, VISUAL_DENSITY 5. Plus Jakarta Sans variable self-hosted; nền bạc lạnh, accent cobalt; màu cảnh báo/lỗi/thành công chỉ cho trạng thái. Panel có outer shell 25px/inner core 20px, input 12px, nút pill. CSS variables thống nhất light/dark; panel entry và phản hồi CTA dùng transform/opacity/custom cubic-bezier, tôn trọng reduced motion. Icon là Phosphor Light từ nguồn chính thức; giấy phép đi kèm assets. Xem DESIGN_REDESIGN.md cho audit và quyết định.

Không có landing hero, ảnh trang trí, chart, nút notification, màn hình HR hoặc CRUD nhân viên. Các quy tắc marketing không liên quan trong skill được coi là không áp dụng, không dùng chúng để thay đổi cấu trúc nghiệp vụ đã chốt.

## Kiểm tra

```bash
.venv/bin/python manage.py check --settings=config.preview_settings
.venv/bin/python manage.py test frontend --settings=config.preview_settings
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m playwright install chromium
# Giữ server preview đang chạy trong terminal khác:
.venv/bin/python scripts/check_frontend.py
```

Nếu máy đã có Chromium, có thể đặt `CHROMIUM_EXECUTABLE` trỏ đến executable đó. `PREVIEW_URL` đổi địa chỉ local server. Browser test lưu ảnh ở `.test-artifacts/` (gitignored), kiểm tra route, thao tác mẫu, theme, viewport, menu, quyền xem thử và form khi tắt JavaScript.

Các test này chỉ là kiểm thử frontend/adapter mẫu. Kế hoạch nghiệm thu server và hệ thống thật vẫn ở TEST_PLAN; không đánh dấu AT08-AT14 đã đạt chỉ vì preview test pass.

## Kết quả kiểm tra trước redesign (26/10/2026)

- Django system check: không có lỗi; 13 frontend/preview tests passed.
- Playwright Chromium: các route desktop/mobile không tràn viewport; tạo correction, quyết định Manager, sửa trực tiếp/audit mẫu, tải CSV, dialog lỗi ảnh, hai theme, menu/focus, Employee 403 và form không JavaScript đều passed. Không có JavaScript page error hoặc static asset lỗi trong luồng kiểm tra.
- Lighthouse mobile trên development server local: login Performance 99 / Accessibility 100 / Best Practices 100, LCP 1.8 giây; dashboard 99 / 100 / 100, LCP 2.0 giây. Đây là số đo lab local, không phải cam kết Core Web Vitals thực tế hoặc nghiệm thu N04/N05.
- Các asset Be Vietnam Pro/Tabler của bản trước đã được thay bằng Plus Jakarta Sans/Phosphor Light trong redesign; ứng dụng vẫn không gọi CDN khi chạy.
- Screenshot và JSON Lighthouse được lưu trong `.test-artifacts/`, không đưa vào git. Backend/DB, TLS triển khai, lưu audit bền vững và ESP32 chưa được kiểm thử hoặc triển khai.

## Kết quả sau redesign

- Django system check và 13 kiểm thử frontend/preview pass.
- Browser test: tất cả route, gửi correction, quyết định Manager, sửa/audit mẫu, CSV, dialog ảnh, theme, menu/focus, Employee 403 và no-JavaScript form pass. Không có lỗi JavaScript hoặc static asset thiếu trong luồng đã kiểm tra.
- Kiểm tra thêm chiều rộng 1280, 1024, 768 và 375px không tràn viewport; bảng cuộn nội bộ trên mobile, có gợi ý thao tác.
- login: Performance 100, Accessibility 100, Best Practices 100; LCP lab 1.5 s.
- dashboard: Performance 99, Accessibility 100, Best Practices 100; LCP lab 2.0 s.
- Đã sửa các màu sát ngưỡng contrast được Lighthouse phát hiện. Điểm Lighthouse chỉ là đo lab trên development server, không thay thế đánh giá thẩm mỹ hoặc nghiệm thu hệ thống thật.
- Chưa thay đổi backend, database, API Edge hoặc luồng xác thực thật; vẫn là preview dữ liệu mẫu.

## Cập nhật lịch điểm danh cá nhân

Theo yêu cầu giao diện mới, `/me/attendance/` dùng lịch tháng thay bảng/phân trang; query `month=YYYY-MM`, mặc định tháng hiện tại. Nút tháng trước/sau, tháng này và chọn tháng hoạt động bằng GET, không phụ thuộc JavaScript. Bảng quản lý vẫn giữ bộ lọc khoảng ngày và phân trang.

Mỗi ngày hiện giờ có hiệu lực HH:mm-HH:mm; giờ ra vẫn là ước tính, không phải xác nhận rời văn phòng. Pending tô vàng, Approved tô xanh lá và có nhãn/icon tương ứng. Pending mới ưu tiên hơn Approved cũ; nếu không Pending, giữ màu xanh khi có hiệu chỉnh đã duyệt. Rejected không tự thành vàng/xanh. Ngày tương lai không có giờ giả hoặc liên kết đề nghị; ô ngoài tháng được làm mờ.

Bấm ngày bình thường để đề nghị hiệu chỉnh đúng ngày; ngày có request mở danh sách yêu cầu cá nhân theo trạng thái. Trên mobile giữ bảy cột, hai mốc giờ xếp dọc và dùng icon cùng chú thích trạng thái để vừa màn hình. Chỉ lấy dữ liệu của tài khoản hiện tại, bỏ qua Employee ID từ query. Preview bổ sung một ngày Approved mẫu cho tài khoản employee để xem màu xanh.

Kiểm tra cập nhật lịch: 16 Django tests pass (gồm năm nhuận, biên tháng, màu pending/approved, quyền cá nhân và ngày tương lai). Browser kiểm tra chuyển tháng, mở yêu cầu và viewport 375/390px không tràn ngang.
