# KẾ HOẠCH CÔNG VIỆC NÂNG CẤP GIAO DIỆN HỆ THỐNG (UI/UX REDESIGN TASKS)

> **Quy tắc thực hiện:** Tuân thủ nghiêm ngặt [AGENTS.md](../AGENTS.md) và [requirements.md](requirements.md).
> **Nguyên tắc vàng:** Chỉ chỉnh sửa giao diện (CSS, tokens, layout, JSX/HTML visual markup, icons, animation). **Tuyệt đối không sửa logic, API, database, AI hay test.**

---

## Giai đoạn 0 — Chuẩn bị & Khóa ranh giới an toàn
- [x] **T0.1 — Chạy kiểm thử baseline trước khi sửa UI:**
  - Chạy `.\venv\Scripts\python.exe -m pytest -q --tb=short` và `cd mobile; npm test` để ghi nhận toàn bộ test pass trước khi bắt đầu.
  - Baseline ngày 17/12/2026 đạt **70/70 ca Python** và **4/4 ca Mobile**. Đã cài `pytest` từ danh sách phụ thuộc hiện có vào `venv`. Phiên chạy Python đặt `PYTHON_DOTENV_DISABLED=1` và bỏ `DATABASE_URL` để cô lập khỏi cấu hình cơ sở dữ liệu dùng chung. Mobile có cảnh báo Node `MODULE_TYPELESS_PACKAGE_JSON`.
- [x] **T0.2 — Chốt Design Direction & Bảng màu thống nhất (Web + Mobile):**
  - Quyết định 1 bảng màu thống nhất cho toàn hệ thống (hoặc đồng bộ `design-system.css` + `sleep-alert-theme.js` trên Web với `mobile/src/theme/tokens.js` trên Mobile) để loại bỏ tình trạng lệch tông giữa trang dùng `ds-*` thuần, trang dùng Tailwind CDN và Mobile App.
  - Chốt bộ typography (font stack, kích thước tiêu đề, body, badge), radius scale, shadow/border tokens, và bộ icon nhất quán (`Material Icons Round` / SVG trên Web, `Ionicons` trên Mobile).
- [x] **T0.3 — Kiểm kê xung đột CSS hiện tại trên Web:**
  - Rà soát điểm giao nhau giữa `.ds-*`, `.sa-*`, `.v4-*` trong `backend/static/css/design-system.css` và các class Tailwind CDN trong `backend/templates/` để tránh vỡ layout khi chỉnh sửa.

### Đặc tả UI áp dụng từ Giai đoạn 1

Chọn nền tối xanh than và điểm nhấn xanh trời, lấy ba tầng bề mặt hiện tại của Mobile làm chuẩn cho Web và Mobile.

| Vai trò | Giá trị |
| --- | --- |
| Nền trang / thẻ và panel / input và bề mặt nổi | `#090D16` / `#111827` / `#1A2234` |
| Chữ chính / chữ phụ / chú thích | `#F8FAFC` / `#CBD5E1` / `#94A3B8` |
| Viền trang trí / viền bề mặt nổi / viền nhận diện ô nhập | Trắng 7% / trắng 12% / `#64748B` |
| Thương hiệu, liên kết, focus | `#0EA5E9`; dùng chữ `#090D16` trên nền thương hiệu |
| Nút nền xanh có chữ trắng / hover | `#0369A1` / `#075985` |
| Tỉnh táo / mất tập trung, mệt mỏi / buồn ngủ, người lạ, sai xe / đang xử lý / ngoại tuyến | `#34D399` / `#FBBF24` / `#F87171` / `#7DD3FC` / `#94A3B8` |

- Giữ cùng mã màu cho các vai trò tương ứng trong CSS, Tailwind và Mobile. Ánh xạ `slate-950/900/800` theo ba tầng nền và `slate-200/400` theo chữ phụ và chú thích. Dùng `blue-600/700` cho nút chữ trắng và trạng thái hover, `sky-500` cho điểm nhấn. Giữ các key Mobile hiện có khi áp dụng bảng màu.
- Cặp chữ/nền đã tính trên màu đặc. Chữ chú thích trên bề mặt nổi đạt 6,19:1, chữ trắng trên nút xanh đạt 5,93:1, chữ tối trên nền thương hiệu đạt 7,01:1. Màu cảnh báo dùng cho chữ trên bề mặt nổi đạt từ 5,74:1. Kiểm tra lại từng cặp khi áp dụng lớp phủ, alpha hoặc gradient.
- Web dùng `system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif`. Mobile dùng font hệ điều hành và giữ tùy chỉnh cỡ chữ. Thang cỡ chữ và chiều cao dòng (rem quy đổi từ px trên Web với gốc 16 px, sp trên Mobile) gồm display 36/44, tiêu đề trang 28/36, tiêu đề mục 22/30, tiêu đề thẻ 18/26, body 16/24, chú thích 14/20, badge 12/18. Áp dụng `tabular-nums` cho số liệu, thời gian, tọa độ, biển số và điểm rủi ro.
- Bo góc 8 cho phần tử nhỏ, 14 cho nút/ô nhập, 20 cho thẻ, 28 cho drawer/sheet, 999 cho pill (px trên Web, dp trên Mobile). Thẻ phân tầng bằng mặt nền và viền. Dùng hai mức bóng Web `0 4px 12px rgb(0 0 0 / .20)` và `0 16px 40px rgb(0 0 0 / .36)` cho bề mặt nổi và lớp phủ. Mobile dùng bóng đen tương ứng với elevation 2/8 trên Android, bán kính 6/16 và độ mờ 0.20/0.36 trên iOS.
- Web dùng Material Icons Round và SVG cho logo hoặc biểu tượng riêng. Mobile dùng Ionicons. Dùng cùng ý nghĩa biểu tượng giữa hai nền tảng (dấu kiểm, cảnh báo, dấu lỗi, thông tin, mất kết nối). Mỗi trạng thái đi kèm nhãn chữ, biểu tượng và màu. Nút hành động Mobile có vùng chạm tối thiểu 48 dp và giữ safe area.

### Kiểm kê CSS Web

Trong 17 trang, `auth/login.html` và `admin/dashboard.html` chỉ dùng CSS chung. 15 trang còn lại dùng CSS chung và Tailwind CDN. Sáu template có thêm bản HTML cũ nằm trong comment, nên chỉ tính phần markup đang hoạt động khi rà soát cascade.

| Điểm giao nhau | Cách xử lý khi áp dụng thiết kế |
| --- | --- |
| **Nền và font.** `body.sa-workspace` ghi đè nền/font của `body.v4-body`; `.sa-workspace` gán lại token V4 sang Forest/Sage. Các trang `.ds-body` đọc họ token `--sa-*`; utility `bg-slate-*` lấy màu từ bảng Tailwind riêng. | Đồng bộ token cho cả ba họ class và Tailwind trước khi đổi bố cục. Kiểm tra Admin Operations (dùng cả ba họ class), hai trang CSS thuần, Driver Schedules và Privacy. |
| **Màu utility và ghi đè cục bộ.** `.sa-page-heading`, `.sa-metrics` và `.sa-operations-header` đặt lại nền/chữ, kể cả một số `text-emerald-*`, `text-red-*` và `text-blue-*`. Màu cứng trong class như `bg-[#14211b]` (Operations) và `bg-[#161f30]` (drawer trong UI Kit) đi ngoài bảng màu Tailwind. | Rà riêng chữ và liên kết trên từng header, thẻ KPI, drawer và phần tử dựng động. Đồng bộ cả `theme-color` trong template. |
| **Viền và focus.** `.v4-surface` và `.v4-elevated` đặt toàn bộ `border`, cùng thuộc tính mà `border-emerald-500/40` và `hover:border-sky-500/40` dùng ở Driver Schedules. `.ds-body :focus-visible`, `.sa-workspace :focus-visible` và `.ds-input:focus` cũng cùng tác động lên focus. | Giữ một quy tắc cho từng thuộc tính cùng ngữ cảnh. Xác minh viền trạng thái thực tế và vòng focus khi điều hướng bàn phím. |
| **Bố cục responsive.** Ở ≤960 px, `.sa-admin-content > main` đặt padding ngang cạnh `p-5`/`p-6`; `.sa-operations-header` đặt `top: 56px` cạnh `top-0`. Driver dùng `.sa-driver-page` với đệm đáy và thanh điều hướng cố định. Bảng `.ds-table` chuyển sang dạng thẻ ở ≤720 px. | Kiểm tra quanh ngưỡng 960/961 và 720/721 px, tránh trùng khoảng đệm, kiểm tra hàng cuối của trang Driver và giữ `data-label` trên bảng. |
| **Reset, ẩn/hiện và chuyển động.** Tailwind Preflight có ở các trang CDN. `hidden` điều khiển panel tab Operations và thẻ chuyến đang chạy ở Driver Schedules. Quy tắc reduced motion hiện chỉ bao phủ hậu duệ của `.ds-body`, bỏ sót các trang Driver và hiệu ứng `.scanner-line` ở màn hình đăng ký khuôn mặt. | Giữ trạng thái `hidden` do JS điều khiển, kiểm tra heading/form ở cả hai nhóm trang và mở rộng reduced motion cho các màn hình liên quan. |

### Phạm vi triển khai

- Giai đoạn 0 ghi baseline, đặc tả và kiểm kê tại đây. Áp dụng token và sửa giao diện trong các giai đoạn tương ứng.
- Dùng danh sách cho phép ở [AGENTS.md](../AGENTS.md) để rà từng diff. Với Web, đối chiếu Jinja, thuộc tính DOM, URL và event handler. Với Mobile, đối chiếu route, props/callback, quyền và hook. Chạy lại hai bộ test sau các thay đổi giao diện.

---

## Giai đoạn 1 — Design System & Thành phần dùng chung trên Web
- [x] **T1.1 — Chuẩn hóa `backend/static/css/design-system.css`:**
  - Tái cấu trúc biến CSS `:root` (nền, bề mặt 3 tầng, viền, chữ, màu thương hiệu, màu cảnh báo `safe`/`caution`/`danger`/`info`).
  - Chuẩn hóa hệ thống component CSS: `.ds-card`, `.ds-stat`, `.ds-btn`, `.ds-input`, `.ds-select`, `.ds-badge`, `.ds-table` (desktop table + mobile card view), `.ds-item`, `.ds-toast`, `.ds-skeleton`, `.sa-dialog`.
  - Bổ sung padding đáy hợp lý cho `.sa-driver-page` để nội dung không bị thanh bottom nav che mất.
  - Đảm bảo `@media (prefers-reduced-motion: reduce)` hoạt động đầy đủ.
- [x] **T1.2 — Đồng bộ `backend/static/js/sleep-alert-theme.js`:**
  - Cập nhật object màu `window.tailwind.config` khớp 100% với bảng màu trong `design-system.css` để các trang có Tailwind CDN hiển thị đồng bộ hoàn toàn.
- [x] **T1.3 — Nâng cấp giao diện component trong `backend/static/js/ui-kit.js`:**
  - Làm đẹp giao diện `UI.openDrawer` (panel mượt, header/footer rõ ràng, scrollbar gọn), `UI.confirmAction` (chip lý do nhanh, phân cấp nút rõ), `UI.openLightbox` (hiển thị ảnh bằng chứng sắc nét, nút đóng dễ bấm), và `showDialog` (`dialog.sa-dialog`).
  - **Ràng buộc:** Giữ nguyên tên hàm, tham số, giá trị Promise trả về và `UI.hasPerm`.
- [x] **T1.4 — Nâng cấp thanh điều hướng dùng chung:**
  - `backend/templates/shared/admin_navigation.html` & `backend/static/js/admin-navigation.js`: Tinh chỉnh layout sidebar (nhóm menu, icon SVG/nhãn, trạng thái active `aria-current="page"`, badge `#sidebarPendingBadge`, chế độ thu gọn desktop và drawer mobile). **Giữ nguyên** ID `sidebar`, `navToggle`, `navClose`, `scrim`.
  - `backend/templates/shared/driver_navigation.html`: Tinh chỉnh thanh điều hướng đáy (spacing 5 mục, icon + label căn giữa gọn, indicator active rõ, hiệu ứng blur/glass đẹp trên mobile).

---

## Giai đoạn 2 — Giao diện Đăng nhập & Trang công khai Web
- [x] **T2.1 — Thiết kế lại `backend/templates/auth/login.html`:**
  - Làm mới bố cục 2 cột desktop / 1 cột mobile, phần giới thiệu **Sleep Alert** hiện đại, card đăng nhập nổi bật, input focus state rõ, nút hiện/ẩn mật khẩu (`#togglePassword`) tinh tế, hiển thị lỗi (`#message`) rõ ràng.
  - **Ràng buộc:** Giữ nguyên toàn bộ ID (`loginForm`, `username`, `password`, `togglePassword`, `loginBtn`, `message`) cho `backend/static/js/login.js`.
- [x] **T2.2 — Làm đẹp `backend/templates/privacy.html`:**
  - Đồng bộ header, card nội dung, typography và khả năng đọc trên cả desktop và mobile.

**Kiểm tra Giai đoạn 2 (17/12/2026).** Python đạt **70/70 ca**, Mobile đạt **4/4 ca**. Kiểm tra trên Chrome ở các chiều rộng 320, 375, 768, 1280 và 1440 px xác nhận hai trang không tràn ngang, biểu mẫu có vòng focus, nút Hiện/Ẩn mật khẩu hoạt động và lỗi hiển thị khi gửi biểu mẫu trống. Đã đối chiếu biểu thức Jinja2 và các thuộc tính mà `login.js` sử dụng.

---

## Giai đoạn 3 — Giao diện Web Quản trị (7 trang trong `backend/templates/admin/`)
- [x] **T3.1 — `backend/templates/admin/dashboard.html`:**
  - Làm mới phần Hero + badge trạng thái realtime (`[data-sync]`), khu vực `Công việc chính` (`sa-work-start`), 4 thẻ KPI (`ds-stats`) cân đối tương phản, bảng `Xe đang chạy` (`#xe_live`), thẻ `Kết nối camera` (`#device_status_list`), và danh sách `Xử lý cảnh báo` (`#alert_lifecycle_list`).
  - **Ràng buộc:** Giữ nguyên toàn bộ `data-monitor`, `data-update-alerts`, các ID số liệu/container để `admin-dashboard.js` chạy chính xác.
  - Kiểm tra ngày 17/12/2026 đạt **70/70 ca Python** và **4/4 ca Mobile**. Trên Chrome với dữ liệu mô phỏng, bố cục đạt ở 9 chiều rộng từ 320 đến 1440 px. Đã kiểm tra bảng xe, trạng thái camera, bộ lọc cảnh báo, thông báo SSE, mất đồng bộ và hiển thị theo quyền. Các biểu thức Jinja2, URL và hook hiện có được giữ nguyên.
- [x] **T3.2 — `backend/templates/admin/operations.html`:**
  - Làm đẹp Top Command Bar sticky, thanh tab vận hành (`[data-operation-tab]`, `#cnt-*`), bố cục Master–Detail 2 cột (`#aiMasterList` / `#aiDetailPane`), và các tab `#panel-appeals`, `#panel-trips`, `#panel-requests`, `#panel-org`.
  - Kiểm tra hiển thị badge đếm, nút hành động và cuộn độc lập trên màn hình desktop `1280px`/`1440px` và mobile.
  - Kiểm tra ngày 17/12/2026 đạt **70/70 ca Python** và **4/4 ca Mobile**. Chrome với dữ liệu mô phỏng đạt ở 320, 375, 768, 960, 961, 1280 và 1440 px. Đã xác nhận thanh lệnh cố định khi cuộn, badge đếm, chuyển tab, cuộn độc lập hai khung AI trên desktop, nút thao tác theo quyền, phóng ảnh bằng chứng và mở chi tiết nhật ký. Các biểu thức Jinja2 và hook hiện có được giữ nguyên. Trong script nội tuyến chỉ đổi class trình bày.
- [x] **T3.3 — `backend/templates/admin/drivers.html`:**
  - Chuẩn hóa header, bộ lọc tìm kiếm, thẻ/bảng danh sách tài xế, hiển thị trạng thái dữ liệu khuôn mặt & phân quyền, và styling các modal/drawer thao tác.
  - **Phạm vi đã duyệt:** Kết nối trạng thái vào lượt đọc danh sách. Giữ nguyên các thao tác tạo, sửa, đăng ký khuôn mặt và phân công.
  - [x] Đã cập nhật tiêu đề, KPI, tìm kiếm, thẻ hồ sơ, trạng thái làm việc, chỉ báo quyền xem và modal thêm tài xế.
  - [x] Thẻ tài xế hiển thị **Đã đăng ký** hoặc **Chưa đăng ký**. API chỉ bổ sung trạng thái khi trang yêu cầu và tài khoản có quyền `drivers:register_face` trong phạm vi tổ chức của tài xế. Phản hồi chỉ bổ sung trạng thái đăng ký, tra cứu từ các mẫu đang hoạt động.
- [x] **T3.4 — `backend/templates/admin/vehicles.html`:**
  - Chuẩn hóa danh sách xe, thẻ trạng thái xe/thiết bị camera, bộ lọc và modal tạo/sửa xe.
  - [x] Đã cập nhật tiêu đề, KPI, tìm kiếm, thẻ trạng thái xe, trường cập nhật xe và modal thêm xe.
  - [x] Thẻ xe hiển thị số camera **Ổn định**, **Suy giảm** và **Mất kết nối** theo từng xe. API chỉ bổ sung thống kê khi trang yêu cầu và áp dụng nhóm quyền của `GET /api/admin/devices`. Dùng cùng nguồn và cách phân loại với Dashboard.
- [x] **T3.5 — `backend/templates/admin/scheduler.html`:**
  - Làm đẹp giao diện điều phối lịch chạy, thẻ lịch, bộ lọc ngày/trạng thái, biểu mẫu tạo/sửa lịch, giữ nguyên toàn bộ ID & event bindings.
  - Tìm theo ngày hoặc trạng thái qua ô tìm kiếm có sẵn. Đã kiểm tra với ngày `2026-12-17` và trạng thái `Đã hủy`.
- [x] **T3.6 — `backend/templates/admin/reports.html`:**
  - Chuẩn hóa giao diện danh sách báo cáo sự cố từ tài xế, bộ lọc trạng thái, thẻ chi tiết và nút xử lý.
- [x] **T3.7 — `backend/templates/admin/analytics.html`:**
  - Làm mới 4 KPI cards (`#tong_canh_bao`, `#tong_buon_ngu`, `#tong_met_moi`, `#tong_bao_cao_su_co`), bảng `#top_tai_xe`, danh sách `#reportTypes`, nút xuất PDF (`/api/admin/export-pdf`).
  - Cập nhật cấu hình **màu sắc/lưới/font hiển thị** (chỉ visual options) cho `#sleepChart` và `#reportChart` hài hòa với theme mới.

**Kiểm tra T3.3–T3.7 ngày 17/12/2026.** Python đạt **70/70 ca**, Mobile đạt **4/4 ca**. Chrome với dữ liệu mô phỏng đạt trên cả năm trang ở 320, 375, 768, 1280 và 1440 px. Đã kiểm tra tìm kiếm, lọc trạng thái, mở/đóng modal thêm, quyền xem, biểu đồ và liên kết PDF. Các ID, biểu thức Jinja2, URL và trình xử lý sự kiện hiện có được giữ nguyên.

**Kiểm tra sau khi kết nối dữ liệu T3.3–T3.4 ngày 17/12/2026.** Python đạt **70/70 ca**, Mobile đạt **4/4 ca**. Kiểm tra API với dữ liệu mô phỏng bao phủ sáu vai trò, phạm vi tài xế, nhiều camera trên một xe, lỗi nguồn dữ liệu và phản hồi danh sách mặc định. Chrome đạt ở 7 chiều rộng từ 320 đến 1440 px cho cả hai trang, gồm trạng thái hiển thị theo quyền, tìm kiếm và modal thêm.

---

## Giai đoạn 4 — Giao diện Web Tài xế (8 trang trong `backend/templates/driver/`)
- [x] **T4.1 — `backend/templates/driver/dashboard.html`:**
  - Tối ưu giao diện Cabin Web: banner trạng thái camera (`#ai-status-card`), thẻ ca chạy hiện tại, nút hành động nhanh, tương phản cao trong điều kiện thiếu sáng.
  - Áp dụng bảng màu nền tối đã chốt, biểu tượng và nhãn riêng cho bốn trạng thái camera, số dạng `tabular-nums` cho biển số và giờ xuất phát. Trên màn hình rộng, hai nút thao tác nằm cạnh thẻ ca chạy. Trên màn hình hẹp, các khối xếp dọc.
  - Kiểm tra ngày 17/12/2026 đạt **70/70 ca Python** và **4/4 ca Mobile**. Chrome với dữ liệu mô phỏng đạt 45 lượt kiểm tra ở 9 chiều rộng từ 320 đến 1440 px. Đã kiểm tra trạng thái camera, dữ liệu trống và chuỗi dài, độ tương phản chữ, focus bàn phím, vùng chạm và khả năng cuộn tới các nút phía trên thanh điều hướng đáy. Đã đối chiếu các biểu thức Jinja2, ID, URL và script hiện có.
- [x] **T4.2 — `backend/templates/driver/schedules.html` & `backend/templates/driver/history.html`:**
  - Làm đẹp `#cameraBanner`, `#activeTripBox`, Mini Stepper 3 bước (`Xác nhận → Checklist → Khởi hành`), danh sách thẻ lịch chạy, nút mở Drawer Checklist 6 mục, và bảng/danh sách lịch sử chạy.
  - [x] Đã cập nhật giao diện hai trang theo bộ thiết kế nền tối. Trang Lịch sử có thẻ thống kê, bộ lọc và thẻ phiên lái với số dạng `tabular-nums`. Đã đối chiếu biểu thức Jinja2, ID, URL và handler. Script nội tuyến chỉ đổi class trình bày.
  - [x] Kiểm tra ngày 17/12/2026 đạt **70/70 ca Python** và **4/4 ca Mobile**. Chrome với dữ liệu mô phỏng đạt ở 7 chiều rộng từ 320 đến 1440 px. Đã kiểm tra cảnh báo camera, chuyến đang chạy, vùng bấm, focus bàn phím, Drawer Checklist 6 mục, phản hồi ✓/! trên stepper và bộ lọc lịch sử.
  - [x] Trang Lịch sử nạp UI Kit dùng chung để hàm `UI.escHtml` hiện có chạy khi API trả về phiên lái. Đã kiểm tra lại template trên Chrome với API mô phỏng: UI Kit tải một lần từ chính trang, cả bốn phiên hiển thị, bộ đếm và toàn bộ bộ lọc hoạt động. Sau lần sửa này, responsive vẫn đạt ở 7 chiều rộng từ 320 đến 1440 px, Python đạt **70/70 ca** và Mobile đạt **4/4 ca**.
- [x] **T4.3 — `backend/templates/driver/violations.html` & `backend/templates/driver/reports.html`:**
  - Tinh chỉnh thẻ vi phạm AI, ảnh bằng chứng bấm mở Lightbox, timeline trạng thái khiếu nại, và form gửi báo cáo sự cố.
  - Áp dụng giao diện nền tối cho ba tab An toàn, giữ toàn khung ảnh trong ảnh thu nhỏ và làm rõ ba mốc khiếu nại bằng nhãn, viền và màu. Trang Báo cáo dùng bố cục một cột trên màn hình hẹp và đặt biểu mẫu cạnh lịch sử trên màn hình rộng.
  - Kiểm tra ngày 17/12/2026 đạt **70/70 ca Python** và **4/4 ca Mobile**. Chrome với dữ liệu mô phỏng đạt ở 7 chiều rộng từ 320 đến 1440 px. Đã kiểm tra mở và đóng Lightbox, gửi khiếu nại, lọc lịch sử, gửi báo cáo và trạng thái tải, trống, thành công, lỗi. Biểu thức Jinja2, hook, URL, payload và các điều kiện hiện có được giữ nguyên. Script nội tuyến chỉ đổi class trình bày.
- [x] **T4.4 — `backend/templates/driver/notifications.html`:**
  - Làm mới danh sách thông báo (phân biệt rõ đã đọc / chưa đọc bằng màu + biểu tượng + nhãn), empty state sạch sẽ.
  - Thông báo chưa đọc có nhãn, biểu tượng phong bì mới và viền xanh. Thông báo đã đọc có nhãn và biểu tượng phong bì mở. Bộ đếm, thời gian và trạng thái hộp thư trống dùng chung bộ thiết kế của các trang tài xế.
  - Kiểm tra ngày 17/12/2026 đạt **70/70 ca Python** và **4/4 ca Mobile**. Chrome với dữ liệu mô phỏng đạt ở 7 chiều rộng từ 320 đến 1440 px, gồm hộp thư trống, nội dung dài, thao tác chạm và bàn phím để đánh dấu đã đọc. Đã xác nhận nút tạm khóa khi gửi, mỗi thao tác gửi một yêu cầu và bộ đếm cập nhật sau khi tải lại. Giữ nguyên toàn bộ biểu thức Jinja2, hook và script.
- [x] **T4.5 — `backend/templates/driver/profile.html`:**
  - Sắp xếp lại card thông tin hồ sơ tài xế, badge trạng thái khuôn mặt/tài khoản, lối tắt cập nhật thông tin & đăng ký khuôn mặt.
  - [x] Hoàn thành bố cục hồ sơ, phương tiện và biểu mẫu theo bộ thiết kế nền tối. Trạng thái làm việc dùng nhãn, biểu tượng và màu từ dữ liệu hồ sơ hiện có. Đã thêm lối tắt đến biểu mẫu, phản hồi lưu từ kết quả sẵn có và lối tắt đăng ký khuôn mặt cho phiên có quyền `drivers:register_face`.
  - [x] Kiểm tra ngày 17/12/2026 đạt **70/70 ca Python** và **4/4 ca Mobile**. Chrome với dữ liệu mô phỏng đạt ở 8 chiều rộng từ 320 đến 1440 px. Đã kiểm tra hồ sơ thiếu dữ liệu, chuỗi dài, focus bàn phím, quyền hiển thị lối tắt, lưu thành công/thất bại và đăng xuất. Các biểu thức Jinja2, hook, URL và script hiện có được giữ nguyên.
  - [x] Đã nối trạng thái tài khoản liên kết và trạng thái đăng ký khuôn mặt vào trang Hồ sơ khi mở trang và sau khi lưu. Badge tài khoản phân biệt **Hoạt động**, **Đã khóa**, **Chưa liên kết**. Badge khuôn mặt dựa trên việc tài xế có mẫu đang hoạt động. Giữ nguyên quyền mở và cập nhật hồ sơ, kiểm tra phạm vi tổ chức trước khi hiển thị hai trạng thái và dùng nhãn trung tính khi dữ liệu không có hoặc ngoài phạm vi.
  - [x] Sau khi nối dữ liệu, Python đạt **70/70 ca**, Mobile đạt **4/4 ca**. Chrome với dữ liệu mô phỏng đạt ở 8 chiều rộng từ 320 đến 1440 px. Đã kiểm tra tài khoản bị khóa hoặc chưa liên kết, khuôn mặt chưa đăng ký, lỗi nguồn dữ liệu, hồ sơ hoặc tài khoản ngoài phạm vi, và hai trạng thái sau khi lưu thành công hoặc thất bại.
- [x] **T4.6 — `backend/templates/driver/register_face.html`:**
  - Nâng cấp khung camera (`#video`), khung căn chỉnh khuôn mặt & hiệu ứng quét radar, hộp trạng thái (`#status`), nút chụp (`captureFace()`) dễ thao tác bằng 1 tay trên điện thoại.
  - Đồng bộ khung xem trước, viền căn mặt và bảng trạng thái với giao diện nền tối. Nút quét cao tối thiểu 56 px và rộng hết bảng điều khiển. Hiệu ứng quét hỗ trợ chế độ giảm chuyển động.
  - Kiểm tra ngày 17/12/2026 đạt **70/70 ca Python** và **4/4 ca Mobile**. Chrome với luồng camera và API mô phỏng đạt ở 8 kích thước màn hình, từ 320 đến 1440 px và có chế độ xoay ngang. Đã kiểm tra quyền camera bị từ chối, ba mẫu JPEG, tiến độ, kết quả thành công/thất bại và chuyển về Hồ sơ. Các biểu thức Jinja2, hook và toàn bộ script camera được giữ nguyên.

---

## Giai đoạn 5 — Design Tokens & Components dùng chung trên Mobile (`mobile/`)
- [x] **T5.1 — Cập nhật `mobile/src/theme/tokens.js`:**
  - Đồng bộ màu nền, chữ và trạng thái với Web. Giữ toàn bộ key hiện có và bổ sung token bo góc nhỏ, khoảng cách và kiểu chữ dùng chung. Các nút và nhãn có chữ trắng dùng nền đậm để bảo đảm tương phản.
- [x] **T5.2 — Cập nhật Navigation Shell trong `mobile/App.js`:**
  - Làm rõ tab đang chọn bằng nền nhấn và biểu tượng đặc. Chuẩn hóa nhãn, vùng chạm tối thiểu 48 dp và khoảng đệm theo safe area đáy. Giữ nguyên tên route và phân nhánh `isDriver`.
- [x] **T5.3 — Làm đẹp 5 UI Components trong `mobile/src/components/`:**
  - `BottomSheet.js` có thanh nắm, nền phủ và tiêu đề rõ hơn, giữ bo góc `RADIUS.sheet` và tăng vùng chạm nút đóng lên 48 dp.
  - `SlideToConfirm.js` có rãnh trượt, nút kéo và mũi tên chỉ hướng rõ hơn. Nhãn có thể xuống hai dòng. Giữ ngưỡng kéo và callback `onConfirm`.
  - `ToastBanner.js` dùng biểu tượng, viền và màu tương ứng cho thành công, cảnh báo và lỗi. Đồng bộ bóng đổ và bo góc.
  - `SkeletonCard.js` giữ nền thẻ ổn định, làm chậm nhịp chuyển độ mờ của các khối mô phỏng biểu tượng, tiêu đề và nội dung.
  - `NearbyRestStopsCard.js` làm rõ tên trạm, loại điểm dừng và khoảng cách. Nút GPS và Chỉ đường có vùng chạm tối thiểu 48 dp. Giữ nguyên props, callback và luồng GPS/bản đồ.

**Kiểm tra Giai đoạn 5 (17/12/2026).** Python đạt **70/70 ca**, Mobile đạt **4/4 ca**. Expo xuất bundle Web và Android thành công. Chrome với dữ liệu mô phỏng xác nhận đủ bốn tab của mỗi vai trò ở bốn kích thước, gồm safe area đáy 34 px. Đã kiểm tra đóng và cuộn sheet, kéo dưới và trên ngưỡng, ba loại toast, khung chờ tải, làm mới GPS và tọa độ chỉ đường. Chưa kiểm tra trực tiếp trên thiết bị Android hoặc iOS.

---

## Giai đoạn 6 — Giao diện 12 Màn hình Mobile (`mobile/src/screens/`)
- [x] **T6.1 — Nhóm Xác thực & Cá nhân:**
  - `LoginScreen.js`: Nâng cấp hero logo/thương hiệu, input username/password, nút cấu hình Server URL + sheet kiểm tra kết nối.
  - `ProfileScreen.js`: Làm đẹp avatar/header hồ sơ, danh sách thông tin tài khoản, nút đăng xuất qua `BottomSheet`.
- [x] **T6.2 — Nhóm Tài xế (Driver Flow):**
  - `DashboardScreen.js`: Trau chuốt Cabin Header (nút Thông báo + Báo sự cố SOS), thẻ trạng thái Camera & Khuôn mặt, nút mở AI Cam dự phòng, `NearbyRestStopsCard`, và banner cảnh báo buồn ngủ.
  - `SchedulesScreen.js`: Làm đẹp card chuyến đang chạy, `SlideToConfirm` khởi hành/kết thúc, Mini Stepper 3 bước, và giao diện Drawer/Sheet Checklist 6 mục / Đổi lịch.
  - `ViolationsScreen.js`: Làm đẹp danh sách vi phạm, modal/lightbox ảnh bằng chứng, sheet gửi khiếu nại & timeline trạng thái.
  - `ReportsScreen.js` & `NotificationsScreen.js`: Đồng bộ card, badge trạng thái, form gửi báo cáo, empty & skeleton states.
- [x] **T6.3 — Nhóm Camera AI (Full-screen Flows):**
  - `MonitorScreen.js`: Làm đẹp HUD giám sát AI trên camera điện thoại (chỉ số EAR/MAR/trạng thái rõ nét, không che mặt).
  - `FaceRecognizeScreen.js` & `FaceRegisterScreen.js`: Làm đẹp khung hướng dẫn khuôn mặt/CCCD, progress indicator thu thập mẫu, nút điều khiển rõ ràng trong điều kiện ánh sáng cabin.
- [x] **T6.4 — Nhóm Quản trị trên Mobile:**
  - `AdminDriversScreen.js` & `AdminOpsScreen.js`: Làm đẹp thẻ tài xế, thẻ điều hành/xử lý sự cố, bộ lọc nhanh, giữ nguyên hoàn toàn kiểm tra `AuthContext.hasPermission()`.

**Kiểm tra Giai đoạn 6 (17/12/2026).** Đã đối chiếu thay đổi trên 12 màn hình và hai component dùng chung. Các hook, callback, quyền truy cập, cấu hình camera và ngưỡng kéo được giữ nguyên. Đã kiểm tra các trạng thái camera, quét CCCD và nút quản trị theo quyền bằng dữ liệu mô phỏng. Expo xuất bundle Android thành công. Báo cáo và Thông báo vẫn truy cập từ Cabin qua bảng trượt theo điều hướng hiện có. Chưa kiểm tra trực tiếp trên thiết bị Android hoặc iOS.

---

## Giai đoạn 7 — Kiểm thử Hồi quy & Nghiệm thu Giao diện
- [ ] **T7.1 — Kiểm tra phạm vi thay đổi (`git diff`):**
  - Xác nhận không có thay đổi nào trong `backend/routes/`, `backend/middleware/`, `database/`, `core/`, `detection/`, `face_auth/`, `alerts/`, `services/`, `tests/`, `main.py`, `mobile/src/config/`, `mobile/src/context/`, `mobile/src/services/`, `mobile/src/utils/`.
  - Phần triển khai Giai đoạn 6 chỉ sửa 12 màn hình và hai component giao diện Mobile. So với `origin/main`, nhánh vẫn có thay đổi trong `backend/routes/admin_routes.py`, `backend/routes/dashboard_routes.py` và `database/mysql_service.py` từ commit `b4b7d2b`. Tiêu chí trên toàn nhánh chưa đạt.
- [x] **T7.2 — Chạy lại toàn bộ test tự động:**
  - `.\venv\Scripts\python.exe -m pytest -q --tb=short` → phải đạt 100%.
  - `cd mobile; npm test` → phải đạt 100%.
  - Chạy lại ngày 17/12/2026 sau khi hoàn tất Giai đoạn 6. Python đạt **70/70 ca**, Mobile đạt **4/4 ca**. Phiên chạy Python đặt `PYTHON_DOTENV_DISABLED=1` và bỏ `DATABASE_URL` như khi chạy kiểm thử baseline.
- [x] **T7.3 — Kiểm tra trực quan & Responsive thực tế:**
  - Web: Mở bằng `run_web.bat`, kiểm tra các trang Auth, Admin (7 trang), Driver (8 trang) ở các kích thước `375px` (Mobile), `768px` (Tablet), `1280px` và `1440px` (Desktop). Kiểm tra Console trình duyệt không phát sinh lỗi JS (`ReferenceError`, `null.addEventListener`, v.v.).
  - Mobile: Mở bằng `run_expo.bat`, kiểm tra luồng đăng nhập Admin & Tài xế, điều hướng 4 tab, các BottomSheet, Lightbox và không bị lệch Safe Area.

  **Kết quả Web ngày 17/12/2026.** Chạy `run_web.bat` và kiểm tra bằng Chrome ở `375×812`, `768×1024`, `1280×800` và `1440×900` CSS px. Đã mở, chụp và đối chiếu bố cục của 17 giao diện ở cả bốn kích thước (68 lượt). Phạm vi gồm Đăng nhập, Quyền riêng tư, 7 trang Admin và 8 giao diện Driver. Với Đăng ký khuôn mặt, tài khoản Tài xế bị chuyển về Đăng nhập theo quyền hiện có. Giao diện được kiểm tra qua `/admin/drivers/<id>/register-face` bằng tài khoản Admin.

  - Không có trang nào tràn ngang toàn trang. Sidebar Admin mở bằng nút Điều hướng và đóng bằng `Escape` ở 375/768 px, hiển thị cố định ở 1280/1440 px. Thanh điều hướng Driver nằm dưới ở cả bốn kích thước. Tại 375 px, dải tab Vận hành cuộn ngang trong vùng riêng, hàng đợi AI và chi tiết xếp dọc sau khi API trả dữ liệu.
  - Nút hiện/ẩn mật khẩu, thông báo khi gửi form trống và focus ô tên đăng nhập hoạt động ở cả bốn kích thước. Cả hai vai trò đăng nhập và được chuyển đến trang tương ứng. Không ghi nhận `ReferenceError`, `TypeError` hay ngoại lệ JavaScript chưa được xử lý trong các lượt quan sát. Console có cảnh báo Tailwind CDN và một lượt báo 404 khi tải favicon. Một lần đăng nhập Admin trong lượt kiểm tra bổ sung trả HTTP 503, lần thử lại thành công.
  - Tại 1440 px, một lượt tải trang Quản lý tài xế và trang Đăng nhập sau chuyển hướng hiển thị giao diện cũ. Lượt kiểm tra lại hiển thị đúng giao diện hiện tại và danh sách tài xế tải thành công. Chưa xác định nguyên nhân của khác biệt giữa hai lượt.
  - Kiểm tra cú pháp Jinja2 đạt 19/19 template. Bộ test hiện có chạy cùng phiên đạt 70/70 ca Python và 4/4 ca Mobile. Phiên Python dùng `PYTHON_DOTENV_DISABLED=1` và bỏ `DATABASE_URL` như ở T7.2.

  **Kết quả Mobile ngày 17/12/2026.** Chạy `run_expo.bat` và mở bản native bằng Expo Go 58.0.7 trên máy ảo MuMu Android 12. Ở `375×812 dp`, đã đăng nhập cả Admin lẫn Tài xế vào Flask cục bộ, chuyển đủ bốn tab ở mỗi vai trò và xác nhận nội dung đúng với tab đã chọn. Đã mở và đóng các BottomSheet cấu hình máy chủ, đổi địa chỉ máy chủ trong Cá nhân, xác nhận đăng xuất, Thông báo và Báo cáo sự cố nhanh. Thao tác kiểm tra máy chủ báo kết nối thành công.

  - Dữ liệu thật của tài khoản Tài xế chưa có vi phạm chính thức. Đã dùng vi phạm và ảnh mẫu qua máy chủ mô phỏng cục bộ để mở và đóng Lightbox, đồng thời kiểm tra bảng Gửi khiếu nại ở `375×812 dp` và `450×800 dp`. Ảnh hiển thị đầy đủ và giữ tỷ lệ. Với lịch và sự cố mẫu ở 450 dp, đã mở và đóng Checklist, cả hai chế độ Đổi lịch/đổi xe và Từ chối lịch, cùng bảng Xử lý sự cố của Admin. Các biểu mẫu được kiểm tra đến bước mở, hiển thị và đóng.
  - Trong lượt kiểm tra ban đầu ở 450 dp với hai lịch mô phỏng, mép dưới của dải bộ lọc Lịch trình bị cắt nhẹ. Kết quả sau khi sửa được ghi bên dưới.
  - Tại các màn hình đã kiểm tra, thanh trạng thái không che tiêu đề, nhãn bốn tab ở 375 dp đọc được, nút đóng và hành động của các bảng ngắn nằm trong vùng hiển thị. Máy ảo báo vùng khuyết bằng 0 kể cả khi bật mô phỏng, nên kết quả Safe Area chỉ áp dụng cho cấu hình Android đã kiểm tra. Chưa xác nhận trên thiết bị thật hoặc iOS.

  **Kiểm tra lại sau khi sửa dải bộ lọc và đổi font ngày 17/12/2026.** Dải lọc Lịch trình giữ chiều cao tối thiểu 48 dp khi danh sách bên dưới chiếm nhiều chỗ. Chữ dùng Inter đóng gói cùng Web và Mobile. Tiêu đề, nội dung, nhãn điều khiển và trạng thái được chọn có cỡ chữ và độ đậm riêng.

  - Trên máy ảo Android 12 với hai lịch mô phỏng, đo được cả bốn nút cao 48 dp ở `375×812 dp` và `450×800 dp`. Viền dưới các nút hiển thị đầy đủ và tách khỏi thẻ lịch. Ở 375 dp, vuốt ngang để thấy trọn nút Lịch sử. Ở 450 dp, cả bốn nút nằm trọn trong một hàng. Đã chuyển qua cả bốn bộ lọc, xác nhận danh sách hoặc trạng thái trống tương ứng và mở/đóng Checklist ở cả hai kích thước.
  - Chrome xác nhận tiêu đề dùng Inter Variable trên Đăng nhập, Quản lý tài xế và Lịch chạy ở 375, 450 và 1440 CSS px. Không có tràn ngang toàn trang hoặc ngoại lệ JavaScript chưa được xử lý trong chín lượt này. Expo xuất bundle Android thành công và có kèm tệp Inter.
  - Kiểm thử hồi quy đạt 70/70 ca Python và 4/4 ca Mobile. Đối chiếu diff xác nhận các hook nghiệp vụ, API call và trình xử lý sự kiện hiện có được bảo toàn.
