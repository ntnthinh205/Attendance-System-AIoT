# Redesign giao diện điểm danh

## Audit trước thay đổi

Bản cũ: Be Vietnam Pro; nền #f7f9f8/sidebar #f0f4f1, accent #246349; panel 10px/control 6px; bảng và nhãn chỉ 9-12px; thanh header sát cạnh, thẻ ngày và strip metric chiếm nhiều chiều cao. Các lớp nền/viền có độ tương phản thấp, chưa phân biệt rõ thao tác chính và thông tin phụ. Dials cũ 3/2/5.

Giữ wordmark/mark Điểm danh, URL, tên điều hướng, thứ tự/tên trường form, quyền Employee/Manager và toàn bộ hành vi. Đây là preview nội bộ chưa có SEO/analytics công khai; không thay URL hoặc tự thêm tính năng HR.

## Hướng mới

Soft Structuralism, bố cục dashboard bất đối xứng: dữ liệu chính chiếm phần lớn chiều rộng, danh sách cần xử lý ở cột phụ. Dials DESIGN_VARIANCE 5, MOTION_INTENSITY 4, VISUAL_DENSITY 5.

Nền bạc lạnh, surface sáng, cobalt làm accent duy nhất; xanh/amber/đỏ chỉ diễn đạt trạng thái nghiệp vụ. Plus Jakarta Sans self-hosted có tiếng Việt; Phosphor Light từ nguồn chính thức, giữ nguyên tên file icon để không phá caller. Chữ nội dung/bảng 14px, label 12-13px, heading 28-32px.

Panel dùng nền, shadow khuếch tán và bezel nhẹ thay đường viền xám đồng loạt. Main panel 22px, outer shell 28px, input 12px, button pill; avatar tròn. Toolbar tách khỏi cạnh trên. Bảng có hàng 68px, cột giờ tabular, status có nhãn rõ và cuộn nội bộ trên mobile.

Áp dụng high-end-visual-design và design-taste-frontend có ngữ cảnh: không biến dashboard thành landing page với padding 96px, hero ảnh trang trí, scroll hijack hoặc animation liên tục. Chuyển động chỉ để phân cấp panel, đổi state, phản hồi CTA; dùng transform/opacity và custom cubic-bezier, tắt khi reduced motion. Giữ theme sáng/tối cùng hệ token.

## Kiểm tra bắt buộc

Desktop 1440/1280, mobile 390/375; light/dark; tất cả route/form và luồng browser test cũ; button/form contrast; không tràn ngang viewport, không mất nút submit, menu giữ focus, form không JavaScript vẫn hoạt động. Ghi kết quả mới sau khi thực hiện, không dùng Lighthouse bản cũ để kết luận chất lượng visual.

## Kết quả sau redesign

- Django system check và 13 kiểm thử frontend/preview pass.
- Browser test: tất cả route, gửi correction, quyết định Manager, sửa/audit mẫu, CSV, dialog ảnh, theme, menu/focus, Employee 403 và no-JavaScript form pass. Không có lỗi JavaScript hoặc static asset thiếu trong luồng đã kiểm tra.
- Kiểm tra thêm chiều rộng 1280, 1024, 768 và 375px không tràn viewport; bảng cuộn nội bộ trên mobile, có gợi ý thao tác.
- login: Performance 100, Accessibility 100, Best Practices 100; LCP lab 1.5 s.
- dashboard: Performance 99, Accessibility 100, Best Practices 100; LCP lab 2.0 s.
- Đã sửa các màu sát ngưỡng contrast được Lighthouse phát hiện. Điểm Lighthouse chỉ là đo lab trên development server, không thay thế đánh giá thẩm mỹ hoặc nghiệm thu hệ thống thật.
- Chưa thay đổi backend, database, API Edge hoặc luồng xác thực thật; vẫn là preview dữ liệu mẫu.
