# YÊU CẦU NÂNG CẤP & ĐỒNG BỘ GIAO DIỆN HỆ THỐNG (UI/UX REDESIGN REQUIREMENTS)

> **Phạm vi tài liệu:** Chỉ đặc tả các yêu cầu chỉnh sửa **giao diện người dùng (UI/UX)** cho Web (Admin + Tài xế) và Mobile App (Expo) của hệ thống **DACN1 (Sleep Alert)**.
> **Ràng buộc cốt lõi:** Mọi tính năng FE, BE, Database, Realtime và AI đã hoàn thiện và chạy đạt; toàn bộ yêu cầu dưới đây **CHỈ thay đổi lớp hiển thị & trải nghiệm thị giác**, không làm thay đổi logic nghiệp vụ, API contract hay dữ liệu.
> Xem quy định ranh giới sửa đổi tại [AGENTS.md](AGENTS.md).

---

## 1. Bối cảnh & Vấn đề giao diện hiện tại

Qua rà soát mã nguồn thực tế (`backend/templates/`, `backend/static/`, `mobile/src/`), hệ thống hiện có các vấn đề giao diện cần xử lý:

1. **Web đang pha trộn 2 hệ thống style chưa đồng nhất:**
   - Một số trang (`auth/login.html`, `admin/dashboard.html`) viết bằng CSS thuần (`ds-*`, `sa-*` trong `backend/static/css/design-system.css`) theo bảng màu Forest/Sage (`#14211B`, `#1C2E26`, `#A4C3A2`, `#5D7B6F`).
   - Các trang còn lại (`admin/operations.html`, `admin/drivers.html`, `admin/vehicles.html`, `admin/scheduler.html`, `admin/reports.html`, `admin/analytics.html`, và 8 trang `driver/*.html`) nạp thêm **Tailwind CDN** + `sleep-alert-theme.js` (override màu `slate/blue/cyan/sky`) + lớp `.v4-body` / `.v4-surface` / `.sa-workspace`.
   - Hệ quả: độ bo góc, shadow, khoảng cách, kiểu bảng, nút bấm, header, và kích thước chữ chưa đồng bộ giữa các trang Admin và giữa Web Admin với Web Tài xế.
2. **Web và Mobile đang lệch ngôn ngữ thiết kế:**
   - Web đang dùng tông xanh rừng (Forest/Sage) pha trộn màu từ V4 cũ, trong khi Mobile (`mobile/src/theme/tokens.js`) đang dùng tông Dark Automotive (`#090D16` / `#111827` / `#0EA5E9`).
   - Cần thống nhất một bộ nhận diện thị giác (Design Language) hiện đại, sắc nét, có hệ phân cấp bề mặt (surface elevation) rõ ràng và đồng bộ giữa Web và Mobile.
3. **Trải nghiệm bảng biểu, bộ lọc, modal/drawer và mobile viewport trên Web:**
   - Một số trang Admin nhiều dữ liệu (`drivers.html`, `vehicles.html`, `scheduler.html`, `reports.html`) có mật độ thông tin dày, form dài, cần tinh chỉnh visual hierarchy, filter bar gọn gàng và responsive tốt hơn trên laptop nhỏ / tablet / mobile.
4. **Mobile App (`mobile/`):**
   - Cấu trúc 4 tab công thái học đã chuẩn, nhưng cần trau chuốt lại card elevation, typography scale, spacing, trạng thái nhấn (pressed/disabled), biểu tượng, empty/skeleton states và tính đồng bộ thị giác giữa các màn hình Tài xế, Camera AI và Quản trị.

---

## 2. Yêu cầu tổng quát (Functional & Non-Functional UI Requirements)

### REQ-UI-01: Thống nhất Design System & Bộ nhận diện thị giác (Web + Mobile)
- **REQ-UI-01.1 (Color System):** Chuẩn hóa một bảng màu chủ đạo hiện đại, chuyên nghiệp cho hệ thống giám sát đội xe & an toàn giao thông (có độ tương phản đạt tối thiểu WCAG AA cho chữ nội dung trên nền tối/sáng), phân tách rõ 4 tầng:
  - Canvas background, Surface cấp 1 (Card/Panel), Surface cấp 2 (Elevated/Input/Header), Border tinh tế (`subtle` / `elevated`).
  - Màu ngữ nghĩa bất biến cho an toàn giao thông: `Safe/Tỉnh táo`, `Caution/Mệt mỏi`, `Danger/Buồn ngủ & Người lạ & Sai xe`, `Info/Đang xử lý`.
- **REQ-UI-01.2 (Typography & Numbers):** Thống nhất thang kích thước chữ (Display, Page Title, Section Title, Card Title, Body, Caption, Badge), chiều cao dòng dễ đọc tiếng Việt có dấu, và áp dụng `tabular-nums` cho toàn bộ số liệu KPI, giờ chạy, tọa độ, biển số, risk score.
- **REQ-UI-01.3 (Safety Accessibility):** Mọi trạng thái cảnh báo AI, sức khỏe camera và trạng thái lịch/chuyến **bắt buộc hiển thị đồng thời màu sắc + biểu tượng + nhãn chữ rõ ràng**, không chỉ dùng màu đơn lẻ.
- **REQ-UI-01.4 (Motion & Reduced Motion):** Chuyển động mượt nhẹ (hover, drawer slide, modal, tab indicator, skeleton shimmer) và tôn trọng `prefers-reduced-motion: reduce` trên Web.

### REQ-UI-02: Chuẩn hóa Điều hướng & Khung trang Web (`shared/`)
- **REQ-UI-02.1 (Admin Shell & Sidebar):** `backend/templates/shared/admin_navigation.html` và CSS tương ứng phải đảm bảo:
  - Desktop: Sidebar cố định/thu gọn mượt (`ds-nav-collapsed`), phân nhóm rõ ràng (`Giám sát`, `Quản trị/Đội xe`, `Báo cáo`), highlight chính xác trang hiện tại (`aria-current="page"`), badge đếm việc chờ xử lý (`#sidebarPendingBadge`) dễ nhìn.
  - Mobile/Tablet (`<= 960px`): Topbar cố định rõ ràng, drawer trượt mượt có scrim mờ nền, nút đóng/mở dễ bấm.
- **REQ-UI-02.2 (Driver Bottom Navigation):** `backend/templates/shared/driver_navigation.html` hiển thị gọn gàng trên màn hình điện thoại (không bị tràn chữ 5 mục), có khoảng đệm đáy an toàn (`padding-bottom` cho các trang `sa-driver-page` để nội dung cuối trang không bị thanh nav che khuất), trạng thái active rõ ràng.

### REQ-UI-03: Giao diện Đăng nhập & Công khai trên Web
- **REQ-UI-03.1 (`auth/login.html`):** Giao diện đăng nhập hiện đại, cân đối 2 cột trên desktop và 1 cột gọn trên mobile; khu vực nhận diện thương hiệu **Sleep Alert** hài hòa với card form; input có icon/focus ring đẹp, nút Hiện/Ẩn mật khẩu (`#togglePassword`) gọn gàng, thông báo lỗi (`#message`) rõ nét; giữ nguyên toàn bộ ID cho `login.js`.
- **REQ-UI-03.2 (`privacy.html`):** Trình bày trang chính sách quyền riêng tư sạch sẽ, dễ đọc (`max-width` văn bản tối ưu ~65–75ch), đồng bộ theme với hệ thống.

### REQ-UI-04: Giao diện 7 trang Web Quản trị (`backend/templates/admin/`)
- **REQ-UI-04.1 (`dashboard.html`):**
  - Hero header + chỉ báo trạng thái đồng bộ realtime (`[data-sync]`) sắc nét.
  - Hàng thẻ KPI (`ds-stats`) cân đối, không bị chênh lệch thị giác quá gắt giữa các thẻ màu khác nhau; giữ nguyên toàn bộ ID số liệu (`#tong_tai_xe`, `#xe_dang_hoat_dong`, `#tong_xe`, `#canh_bao_hom_nay`, `#camera_online`, `#camera_total`, `#bao_cao_chua_xu_ly`).
  - Bảng `Xe đang chạy` (`#xe_live`), danh sách `Kết nối camera` (`#device_status_list`), và `Xử lý cảnh báo` (`#alert_lifecycle_list`) trình bày gọn, dễ quét nhanh trên desktop lẫn mobile.
- **REQ-UI-04.2 (`operations.html`):**
  - Top Command Bar và thanh Tab (`[data-operation-tab]`) hiện đại, responsive khi màn hình hẹp.
  - Bố cục Master–Detail Triage Inbox (`#panel-ai`: `#aiMasterList` / `#aiDetailPane`) phân tách trực quan, scroll độc lập mượt mà; các tab `#panel-appeals`, `#panel-trips`, `#panel-requests`, `#panel-org` đồng bộ card/badge/button style.
- **REQ-UI-04.3 (`drivers.html`, `vehicles.html`, `scheduler.html`, `reports.html`):**
  - Đồng nhất thiết kế thanh tìm kiếm/lọc, nút hành động chính/phụ, bảng dữ liệu, card danh sách, và form trong drawer/modal.
  - Đảm bảo không vỡ layout trên màn hình `1280px` và `375px`, giữ nguyên toàn bộ ID, `name`, `onclick`, và logic AJAX hiện tại.
- **REQ-UI-04.4 (`analytics.html`):**
  - Đồng bộ KPI cards, bảng `#top_tai_xe`, danh sách `#reportTypes`, và tinh chỉnh màu lưới/nhãn/tooltip của Chart.js (`#sleepChart`, `#reportChart`) cho khớp với bảng màu nền tối của hệ thống.
- **REQ-UI-04.5 (`ui-kit.js`):**
  - Chuẩn hóa giao diện Drawer (`openDrawer`), Confirm Action (`confirmAction`), Lightbox (`openLightbox`), và Dialog (`sa-dialog`) sử dụng đúng token màu/bo góc của Design System mới, không bị lệch tông giữa các trang.

### REQ-UI-05: Giao diện 8 trang Web Tài xế (`backend/templates/driver/`)
- **REQ-UI-05.1:** Đồng bộ khung container mobile-first (`max-w-md` hoặc responsive card hợp lý trên desktop), khoảng đệm đáy không bị `sa-driver-nav` che mất nút bấm cuối trang.
- **REQ-UI-05.2:** Trang `dashboard.html` hiển thị trạng thái camera cabin (`#ai-status-card`), ca chạy hiện tại, và các lối tắt nhanh trực quan, độ tương phản cao.
- **REQ-UI-05.3:** Trang `schedules.html` & `history.html` hiển thị Mini Stepper 3 bước, card chuyến đang chạy (`#activeTripBox`), lịch phân công, và lịch sử chuyến gọn gàng, số liệu `tabular-nums`.
- **REQ-UI-05.4:** Trang `violations.html`, `reports.html`, `notifications.html` có thẻ mức độ rõ ràng, thumbnail/lightbox bằng chứng mượt, trạng thái trống/đang tải đẹp.
- **REQ-UI-05.5:** Trang `profile.html` & `register_face.html` trình bày thông tin tài xế sạch sẽ; khung camera quét khuôn mặt (`#video`, radar scan overlay, `#status`, nút chụp) hiện đại, rõ hướng dẫn trực quan.

### REQ-UI-06: Giao diện Mobile App (`mobile/`)
- **REQ-UI-06.1 (Tokens & Navigation):** Tinh chỉnh `mobile/src/theme/tokens.js` và thanh Bottom Tab trong `mobile/App.js` (màu active/inactive, viền trên, padding safe area, icon sắc nét), đồng bộ tinh thần thiết kế với Web.
- **REQ-UI-06.2 (Shared Components):** Nâng cấp trực quan `BottomSheet.js`, `SlideToConfirm.js`, `ToastBanner.js`, `SkeletonCard.js`, `NearbyRestStopsCard.js` (spacing, typography, border, handle kéo sheet, phản hồi thị giác khi trượt/chạm) nhưng giữ nguyên API props và gesture behavior.
- **REQ-UI-06.3 (12 Screens):** Chuẩn hóa visual layout, header, section spacing, card hierarchy, nút bấm (`>= 48dp`), trạng thái loading/empty/error cho toàn bộ 12 màn hình trong `mobile/src/screens/`, giữ nguyên hoàn toàn state, API requests và phân quyền RBAC.

### REQ-UI-07: Ràng buộc bất biến & Nghiệm thu (Non-Regression)
- **REQ-UI-07.1:** 0 thay đổi đối với Backend Python, AI Camera, Database, Services, Authentication, RBAC và API payloads.
- **REQ-UI-07.2:** Toàn bộ test tự động hiện có (`.\venv\Scripts\python.exe -m pytest -q --tb=short` và `cd mobile; npm test`) phải tiếp tục đạt **100%** sau khi hoàn tất chỉnh sửa giao diện.
- **REQ-UI-07.3:** Mọi luồng tương tác FE (đăng nhập, chuyển tab, mở drawer/sheet, lọc dữ liệu, xem ảnh lightbox, chụp ảnh đăng ký mặt, gửi form) hoạt động bình thường như trước khi redesign.
