# AGENTS.md — HƯỚNG DẪN BẮT BUỘC CHO AGENT (CHỈ CHỈNH SỬA GIAO DIỆN)

> **TRẠNG THÁI DỰ ÁN HIỆN TẠI:**
> Toàn bộ tính năng **Frontend, Backend, Database, Realtime (SSE/Push) và AI Camera** của hệ thống **DACN1 (Sleep Alert)** đã hoàn thiện, kết nối thành công, kiểm thử đạt chuẩn và vận hành ổn định.
> Giai đoạn hiện tại **CHỈ LÀM ĐẸP & HIỆN ĐẠI HÓA GIAO DIỆN (UI/UX REDESIGN)** — không phát triển thêm nghiệp vụ, không sửa logic, không chạm vào Backend/AI/Database.

---

## 1. QUY TẮC TỐI THƯỢNG (KHÔNG NGOẠI LỆ)

1. **TUYỆT ĐỐI CHỈ CHỈNH SỬA GIAO DIỆN (UI/Visuals):**
   - Chỉ được phép thay đổi: màu sắc, theme/design tokens, typography, spacing, border, shadow, layout (Flex/Grid/responsive), icon, SVG, trạng thái hover/focus/active, animation/transition, skeleton/empty/loading visual, và bố cục trình bày JSX/HTML/CSS.
2. **TUYỆT ĐỐI KHÔNG THAY ĐỔI BẤT KỲ THỨ GÌ KHÁC:**
   - **KHÔNG** sửa logic nghiệp vụ, luồng dữ liệu, tính toán, validation, điều kiện phân quyền (RBAC), xử lý lỗi, retry/polling/SSE, camera/AI, GPS, hoặc bất kỳ API call nào.
   - **KHÔNG** sửa bất kỳ tệp Python Backend, AI, Database, Services, Tests, Scripts hay cấu hình triển khai nào.
   - **KHÔNG** thêm thư viện mới vào `requirements.txt`, `requirements-web.txt` hoặc `mobile/package.json` trừ khi người dùng yêu cầu rõ ràng bằng văn bản.
   - **KHÔNG** sửa các file kiểm thử (`tests/*.py`, `mobile/src/__tests__/*.test.mjs`) để "làm cho test pass".
3. **KHI CÓ XUNG ĐỘT HOẶC YÊU CẦU VƯỢT PHẠM VI:**
   - Nếu một yêu cầu đòi hỏi đổi endpoint API, thêm trường DB, thay đổi JSON payload, đổi trạng thái nghiệp vụ, hoặc sửa Python/AI/Service -> **DỪNG LẠI NGAY**, thông báo rõ cho người dùng rằng yêu cầu vượt ra ngoài phạm vi chỉ sửa giao diện trong `AGENTS.md`, và chờ xác nhận.

---

## 2. KIẾN TRÚC HỆ THỐNG & PHÂN VÙNG THƯ MỤC

Hệ thống gồm 2 giao diện người dùng (Web + Mobile) kết nối về Backend Flask & AI Camera:

- **Web Frontend (Flask Jinja2 + CSS + JS):**
  - `backend/static/css/design-system.css` — Design System CSS (`ds-*`, `sa-*`, `v4-*`, biến `:root`).
  - `backend/static/js/` — `sleep-alert-theme.js`, `ui-kit.js`, `admin-navigation.js`, `admin-dashboard.js`, `login.js`.
  - `backend/templates/` — `auth/login.html`, `privacy.html`, `shared/` (`admin_navigation.html`, `driver_navigation.html`), `admin/` (7 trang), `driver/` (8 trang).
- **Mobile Frontend (Expo React Native SDK 58):**
  - `mobile/App.js` — Điều hướng Bottom Tab (`Tab.Navigator`) theo vai trò.
  - `mobile/src/theme/tokens.js` — Design tokens (`COLORS`, `RADIUS`, `TABULAR_NUMS`).
  - `mobile/src/components/` — `BottomSheet.js`, `NearbyRestStopsCard.js`, `SkeletonCard.js`, `SlideToConfirm.js`, `ToastBanner.js`.
  - `mobile/src/screens/` — 12 màn hình (`LoginScreen.js`, `DashboardScreen.js`, `SchedulesScreen.js`, `ViolationsScreen.js`, `ReportsScreen.js`, `NotificationsScreen.js`, `ProfileScreen.js`, `MonitorScreen.js`, `FaceRecognizeScreen.js`, `FaceRegisterScreen.js`, `AdminDriversScreen.js`, `AdminOpsScreen.js`).
  - `mobile/src/config/`, `mobile/src/context/`, `mobile/src/services/`, `mobile/src/utils/`, `mobile/src/__tests__/` — **Tầng logic/kết nối/test của Mobile (CẤM SỬA)**.
- **Backend / AI / DB / Infra (CẤM SỬA):**
  - `main.py`, `ai/`, `alerts/`, `backend/app.py`, `backend/middleware/`, `backend/routes/`, `config/`, `core/`, `database/`, `detection/`, `face_auth/`, `model/`, `scripts/`, `services/`, `tests/`, `Dockerfile`, `docker-compose.yml`, `.env*`, `*.bat`, `requirements*.txt`.

---

## 3. DANH SÁCH ĐƯỢC PHÉP & BỊ CẤM CHỈNH SỬA

### 3.1. Các tệp ĐƯỢC PHÉP chỉnh sửa (chỉ phần giao diện)

| Nhóm | Đường dẫn | Quy tắc cụ thể |
| :--- | :--- | :--- |
| **Web CSS & Theme** | `backend/static/css/design-system.css` | Được thiết kế lại biến màu, typography, layout, card, table, badge, button, drawer, toast, responsive, animation. |
| **Web Theme JS** | `backend/static/js/sleep-alert-theme.js` | Chỉ chỉnh bảng màu/font trong `window.tailwind.config`. Không thêm logic nghiệp vụ hoặc DOM fetch. |
| **Web UI Kit** | `backend/static/js/ui-kit.js` | Chỉ chỉnh HTML markup/class tạo giao diện của `openDrawer`, `confirmAction`, `openLightbox`, `showDialog`, `skeletonRows`. **GIỮ NGUYÊN** chữ ký hàm `UI.*`, `escHtml`, `hasPerm`, giá trị trả về Promise và selector/action callback. |
| **Web Nav JS** | `backend/static/js/admin-navigation.js` | Chỉ chỉnh nếu cần hiệu ứng/class UI menu. **GIỮ NGUYÊN** ID (`sidebar`, `navToggle`, `navClose`, `scrim`), key `sleep-alert:sidebar-collapsed`, `aria-expanded` và logic focus/responsive. |
| **Web Templates** | `backend/templates/auth/login.html`<br>`backend/templates/privacy.html`<br>`backend/templates/shared/*.html`<br>`backend/templates/admin/*.html`<br>`backend/templates/driver/*.html` | Chỉ chỉnh cấu trúc HTML trình bày, class CSS/Tailwind, SVG/icon, văn bản nhãn hiển thị (không đổi ý nghĩa cảnh báo/nghiệp vụ), spacing, responsive. **KHÔNG ĐƯỢC** sửa code trong thẻ `<script>...</script>` nội tuyến (ngoại trừ class CSS trong template string nếu cần đồng bộ với CSS mới — nhưng ưu tiên giữ nguyên class và style lại class đó). |
| **Mobile Theme** | `mobile/src/theme/tokens.js` | Được chỉnh bảng màu `COLORS`, `RADIUS`, hoặc bổ sung token giao diện (`SPACING`, `TYPOGRAPHY`, `SHADOWS`) miễn giữ tương thích ngược các key đang dùng. |
| **Mobile UI Components** | `mobile/src/components/BottomSheet.js`<br>`mobile/src/components/SkeletonCard.js`<br>`mobile/src/components/ToastBanner.js`<br>`mobile/src/components/SlideToConfirm.js`<br>`mobile/src/components/NearbyRestStopsCard.js` | Chỉ chỉnh `StyleSheet`, màu sắc, layout, icon, hiệu ứng visual. **GIỮ NGUYÊN** tên props, callback (`onClose`, `onConfirm`, v.v.), và logic kéo/ngưỡng kích hoạt của `SlideToConfirm` hay fetch của `NearbyRestStopsCard`. |
| **Mobile Screens & Tab Shell** | `mobile/App.js`<br>`mobile/src/screens/*.js` | Chỉ chỉnh `StyleSheet`, thuộc tính styling, `Icon`, khoảng cách, card/section layout trong JSX `return (...)`. **GIỮ NGUYÊN** toàn bộ hooks (`useState`, `useEffect`, `useCallback`, `useRef`), `apiRequest`, `useAuth`, tên route/tab (`Cabin`, `Lịch trình`, `An toàn`, `Điều hành`, `Đội ngũ`, `Lịch & Sự cố`, `Cá nhân`), logic GPS/Speech/Camera/Permission. |

### 3.2. Các tệp TUYỆT ĐỐI CẤM SỬA (Read-Only)

- **Toàn bộ Python & Hệ thống:** `main.py`, `ai/**`, `alerts/**`, `backend/app.py`, `backend/middleware/**`, `backend/routes/**`, `config/**`, `core/**`, `database/**`, `detection/**`, `face_auth/**`, `model/**`, `scripts/**`, `services/**`, `tests/**`, `pytest.ini`, `Dockerfile`, `docker-compose.yml`, `.env*`, `.github/**`, `*.bat`, `requirements*.txt`.
- **Web Logic JS:** `backend/static/js/login.js`, `backend/static/js/admin-dashboard.js` (trừ trường hợp bất khả kháng phải đổi tên class CSS render động trong string HTML, và nếu có thì TUYỆT ĐỐI không chạm logic `fetch`, `EventSource`, `setMetric`, `STATUS`, `imageUrl`).
- **Mobile Logic & Config:** `mobile/src/config/api.js`, `mobile/src/context/AuthContext.js`, `mobile/src/services/locationService.js`, `mobile/src/services/pushNotifications.js`, `mobile/src/utils/scheduleChecklistRules.js`, `mobile/src/__tests__/**`, `mobile/package.json`, `mobile/package-lock.json`, `mobile/app.json`, `mobile/babel.config.js`, `mobile/eas.json`.

---

## 4. HỢP ĐỒNG BẮT BUỘC PHẢI BẢO TOÀN KHI SỬA GIAO DIỆN

### 4.1. Hợp đồng Web (HTML / Jinja2 / JS Hooks)

Khi thiết kế lại bất kỳ file `.html` nào trong `backend/templates/`, **BẮT BUỘC** giữ nguyên 100%:

1. **Tất cả biểu thức Jinja2 & biến context từ Flask:**
   - Giữ nguyên mọi `{{ ... }}`, `{% if ... %}`, `{% for ... %}`, `{% set ... %}`, `{% include ... %}`.
   - Không xóa hoặc đổi tên các biến như `can_monitor`, `can_update_alerts`, `can_dispatch`, `can_manage_fleet`, `staff_workspace`, `workspace_role`, `operation_tabs`, `operations_nav`, `tai_xe_id`, `data`, `camera`, `schedules`, `profile`, `face_status`, v.v.
2. **Tất cả `id`, `name`, `data-*`, và `aria-*` mà JS đang bám vào:**
   - Ví dụ trên `auth/login.html` (`login.js`): `loginForm`, `username`, `password`, `togglePassword`, `loginBtn`, `message`.
   - Ví dụ trên `shared/admin_navigation.html` (`admin-navigation.js`): `sidebar`, `navToggle`, `navClose`, `scrim`, `sidebarPendingBadge`.
   - Ví dụ trên `admin/dashboard.html` (`admin-dashboard.js`): `data-monitor`, `data-update-alerts`, `data-sync`, `data-sync-text`, `tong_tai_xe`, `xe_dang_hoat_dong`, `tong_xe`, `canh_bao_hom_nay`, `camera_online`, `camera_total`, `camera_hint`, `bao_cao_chua_xu_ly`, `xe_live`, `device_status_list`, `alert_status_filter`, `alert_lifecycle_list`.
   - Ví dụ trên `admin/operations.html`: `data-operation-tab`, `tab-{{ key }}`, `cnt-{{ key }}`, `panel-ai`, `panel-appeals`, `panel-trips`, `panel-requests`, `panel-org`, `aiMasterList`, `aiDetailPane`, `appealsList`, `tripsList`, `requestsList`, `branchesList`, `fleetsList`, `auditList`.
   - Ví dụ trên `admin/analytics.html`: `tong_canh_bao`, `tong_buon_ngu`, `tong_met_moi`, `tong_bao_cao_su_co`, `sleepChart`, `reportChart`, `top_tai_xe`, `reportTypes`.
   - Ví dụ trên `driver/schedules.html`: `cameraBanner`, `activeTripBox`, `activeTripId`, `activeTripRoute`, `activeTripMeta`.
   - Ví dụ trên `driver/register_face.html`: `video`, `status`, `captureFace()`.
   - **Nguyên tắc chung:** Trước khi sửa bất kỳ template nào, đọc toàn bộ thẻ `<script>` của trang đó và file JS liên kết để lập danh sách mọi `getElementById`, `querySelector`, `dataset`, `onclick`, `onchange`, `onsubmit`, `href`, `action`, `name`. Tuyệt đối không xóa hoặc đổi tên bất kỳ hook nào trong danh sách đó.
3. **Tất cả URL & Event handlers:**
   - Không đổi `href`, `action`, `onclick="..."`, `onchange="..."`, `onsubmit="..."`.
   - Không đổi `fetch(...)` URL, query params (`?tai_xe_id=...`), hoặc request/response handling.
4. **Quy tắc tương phản & Trạng thái an toàn (Safety-First UI):**
   - Các mức cảnh báo (`TINH TAO`, `MAT TAP TRUNG`, `MET MOI`, `BUON NGU`, `NGUOI LA`, `SAI XE`, `OFFLINE`) phải luôn có **biểu tượng/ký hiệu + nhãn chữ đi kèm màu sắc**, không bao giờ chỉ phân biệt bằng màu đơn thuần.

### 4.2. Hợp đồng Mobile (Expo React Native)

Khi thiết kế lại bất kỳ file nào trong `mobile/`:
1. **Không đổi** logic `AuthContext.hasPermission(...)` và điều kiện ẩn/hiện nút theo quyền (ví dụ quyền quét CCCD, đăng ký khuôn mặt, xử lý sự cố).
2. **Không đổi** tên Tab Routes trong `mobile/App.js` (`Cabin`, `Lịch trình`, `An toàn`, `Điều hành`, `Đội ngũ`, `Lịch & Sự cố`, `Cá nhân`) và điều kiện phân nhánh `isDriver`.
3. **Không đổi** bất kỳ `apiRequest(...)` call, state hook, side effect GPS/Camera/Notifications/Speech nào.
4. Nếu chỉnh `tokens.js`, **giữ nguyên** tất cả tên key hiện có trong `COLORS`, `RADIUS`, `TABULAR_NUMS` để mọi screen không bị `undefined` style.
5. Đảm bảo kích thước vùng chạm tối thiểu (`>= 44-48dp` cho nút hành động, giữ nguyên chiều cao công thái học của `SlideToConfirm`), hỗ trợ `SafeAreaView` / `useSafeAreaInsets` và `tabular-nums` cho các chỉ số số học/thời gian.

---

## 5. QUY TRÌNH LÀM VIỆC BẮT BUỘC CỦA AGENT

Mỗi khi nhận yêu cầu chỉnh sửa giao diện trên một hoặc nhiều màn hình, Agent phải thực hiện đúng 5 bước sau:

1. **Khảo sát trước khi sửa:**
   - Đọc đầy đủ file UI mục tiêu và file CSS/JS/Component liên quan.
   - Xác định rõ tất cả DOM IDs, JS hooks, Jinja2 blocks (Web) hoặc state/props/callbacks (Mobile) cần bảo toàn.
2. **Lập phạm vi thay đổi tối thiểu:**
   - Chỉ lên kế hoạch sửa phần trình bày (layout, styling, tokens, visual components).
   - Tránh xung đột giữa Tailwind CDN (`sleep-alert-theme.js`) và `design-system.css` (nếu một trang dùng cả hai, ưu tiên dùng biến CSS hoặc class nhất quán thay vì viết CSS đè bừa bãi bằng `!important`).
3. **Thực hiện chỉnh sửa đúng phạm vi:**
   - Không tái cấu trúc logic JavaScript/React không liên quan.
   - Không để lại CSS thừa, inline style lộn xộn hoặc comment rác.
4. **Kiểm tra không hồi quy (Verification) sau khi sửa:**
   - Kiểm tra `git diff` để chắc chắn **0 dòng thay đổi** trong các thư mục/tệp bị cấm ở Mục 3.2.
   - Chạy bộ test hiện có (trên Windows PowerShell) để xác nhận không phá vỡ bất kỳ hợp đồng nào:
     - Backend & toàn hệ thống: `.\venv\Scripts\python.exe -m pytest -q --tb=short`
     - Mobile unit tests: `cd mobile; npm test`
   - Nếu sửa template HTML/Jinja2, kiểm tra không có lỗi cú pháp Jinja2 hoặc mất thẻ đóng HTML/JS hook.
5. **Báo cáo trung thực:**
   - Chỉ liệt kê những file giao diện đã sửa, các thay đổi trực quan đã thực hiện, và kết quả chạy kiểm tra thực tế sau lần sửa cuối cùng.
