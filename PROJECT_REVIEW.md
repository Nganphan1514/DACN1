# DACN1 — Review mã nguồn và kế hoạch khắc phục

## 1. Tóm tắt đánh giá chung

**Chưa nên triển khai diện rộng.** Hai rủi ro quan trọng nhất nằm ở luồng camera trên xe và quản lý phương tiện. Máy chủ có thể xác nhận thành công dù chưa lưu được cảnh báo. API xe có kiểm tra vai trò nhưng truy vấn đọc và ghi chưa giới hạn theo tổ chức. Cần kiểm tra hai luồng này trước khi phát hành cho nhiều công ty.

| Mức | Số phát hiện | Trọng tâm |
|---|---:|---|
| 🔴 Critical | 2 | Mất cảnh báo và quyền cập nhật xe |
| 🟠 High | 6 | Phát thông báo, cách ly dữ liệu, tạo hồ sơ và giám sát liên tục |
| 🟡 Medium | 5 | Đồng bộ, phân trang, hiệu năng, AI và kiến trúc |
| 🟢 Low | 1 | Tên module |
| **Tổng** | **14** | Mã vấn đề được đánh lại cho bản hiện tại |

### Phạm vi và độ tin cậy

- Mốc Git `0c5db2b` cùng các thay đổi cục bộ và file chưa commit. DACN1 nhận diện trạng thái tài xế, lưu và phát cảnh báo, quản lý đội xe qua Flask, PostgreSQL, web và Expo. Đã rà theo luồng camera, hàng đợi, API, SQL, phân quyền, giao diện, huấn luyện AI, cấu hình và kiểm thử. Các đường dẫn và số dòng thuộc bản làm việc hiện tại.
- **94/94 test Python** trong 19,94 giây với `venv/Scripts/python.exe -m pytest -p no:cacheprovider -q --tb=short`. **13/13 test mobile** với `npm test` tại `mobile/`. Các test dùng mock như `tests/test_multitenant_rbac_and_hardening.py:31–44` kiểm tra SQL và tham số, chưa chứng minh hành vi của toàn bộ hệ thống trên PostgreSQL thật.
- Báo cáo dựa vào đọc mã theo luồng có chọn mẫu và chạy test sẵn có. Các tác động là tình huống suy ra từ mã. Chưa xác minh chính sách phân quyền cấp hàng, trigger hay cấu hình production, chưa chạy Docker, camera thật, Expo Push thật, đo tải hoặc huấn luyện lại. Mức phân quyền giả định nhiều công ty dùng chung bảng và không có lớp ngoài ứng dụng bù cho điều kiện SQL bị thiếu.
- Quét mẫu chuỗi kết nối có thông tin đăng nhập, JWT và private key trên file Git theo dõi chỉ khớp `.env.example`. Chưa xác nhận lộ khóa thật. Phép quét này không bao phủ mọi định dạng, lịch sử Git hoặc secret trên hạ tầng. `config/app_config.py:17–93` có kiểm tra secret và CORS theo môi trường.

### Điểm mạnh và thay đổi từ lần trước

- `backend/routes/admin_routes.py:102–120,153–193,220–228,287–302` và `backend/routes/report_routes.py:61–87` đã truyền phạm vi cho dashboard, ảnh, cảnh báo, tài xế và báo cáo. `database/mysql_service.py:2115–2118` giữ GPLX khi nhận chuỗi đã che. Không tính lại ba lỗi Critical lần trước ở các đường gọi này.
- `tests/test_multitenant_rbac_and_hardening.py:31–191` có hồi quy cho quyền, GPLX, SSE và kích thước ảnh. `backend/routes/ai_monitor_routes.py:48–67` đã giảm tần suất quét phiên. `mobile/src/screens/MonitorScreen.js:78–94,164–175` truyền địa chỉ máy chủ vào hàng đợi và `mobile/src/services/mobileOutboxService.js:133–164` giữ sự kiện khẩn, hỗ trợ nhiều lô.
- `database/mysql_service.py:3209–3315` phân biệt ghi mới, trùng đúng chủ, trùng khác chủ và lỗi. Đây là cơ sở để thống nhất xử lý cảnh báo trên điện thoại và xe. `README.md:85–90` và `.github/workflows/ci-cd.yml` có hướng dẫn test và các bước kiểm tra tự động.

## 2. Chi tiết các lỗi và vấn đề

### 🔴 Critical

#### C1 · Camera nhận xác nhận thành công khi ghi DB lỗi

**Bằng chứng** — `database/mysql_service.py:3124–3206` (tao_su_kien_canh_bao) bắt exception và trả None. `backend/routes/realtime_routes.py:85–157` (api_internal_alert_event) dùng cùng giá trị này cho trường hợp trùng ID và luôn trả success trong nhánh kết thúc bình thường. `services/realtime_client.py:79–85` coi mọi 2xx là OK. `main.py:219–266` chỉ đưa vào hàng đợi khi RETRY. `services/offline_outbox.py:126–134` xóa bản ghi khi nhận OK.

**Tác động** — Nếu PostgreSQL lỗi trong lúc lưu và route vẫn trả 200, xe sẽ không thử lại. Cảnh báo chưa lưu có thể mất cả bản sao cuối cùng. Việc sửa đồng bộ mobile chưa bao phủ đường gửi này.

**Sửa và kiểm tra** — Áp dụng hợp đồng có trạng thái của luu_su_kien_canh_bao_chi_tiet. Với cảnh báo chưa nhận diện tài xế, cần đối chiếu xe và thiết bị thay vì xem hai ID tài xế rỗng là cùng chủ. Lỗi tạm thời trả 503, xung đột vĩnh viễn chuyển vào danh sách cần xử lý. Chỉ phát thông báo khi tạo mới. Test mất kết nối DB trước commit, mất phản hồi sau commit và gửi lại cùng ID.

#### C2 · Danh sách và cập nhật phương tiện chưa giới hạn theo đội

**Bằng chứng** — `core/ops_rules.py:110–124` cho phép quản lý cấp dưới. `backend/routes/admin_routes.py:321–326,369–400` gọi lay_danh_sach_xe_admin và cap_nhat_xe không truyền phạm vi. `database/mysql_service.py:2171–2255,2277–2310` đọc xe, xác minh tài xế mặc định và cập nhật theo ID. Danh sách xe trả cả tên tài xế mặc định.

**Tác động** — Trong hệ thống dùng chung bảng, quản lý có thể thấy xe ngoài đơn vị, đổi trạng thái bảo trì hoặc gán tài xế ngoài phạm vi. Kiểm tra tồn tại không xác nhận quyền quản lý.

**Sửa và kiểm tra** — Áp dụng build_scope_filter_sql tại `database/org_service.py:25–81` cho danh sách, truy vấn xe hiện tại và UPDATE. Kiểm tra cả tài xế mới trong cùng giao dịch. Chỉ gửi thông báo khi UPDATE trả được ID. Test hai công ty, hai đội cùng công ty, xe chưa gán đội và trường hợp chuyển đội giữa đọc và ghi.

### 🟠 High

#### H1 · Cảnh báo trên xe đã lưu nhưng quản lý đúng đội có thể không nhận được

`backend/routes/realtime_routes.py:110–145` tạo sự kiện không có doi_xe_id, chi_nhanh_id hoặc cong_ty_id. `database/mysql_service.py:3152–3168` có tìm đội khi ghi nhưng hàm cũ chỉ trả ID. `backend/routes/realtime_routes.py:50–73` giới hạn sự kiện thiếu phạm vi cho quản trị hệ thống. `services/expo_push_service.py:68–84` và `database/mysql_service.py:2982–3020` áp dụng quy tắc tương tự cho push.

**Sửa** — Trả phạm vi đã xác định từ bản ghi được lưu, bổ sung đủ ba cấp cho sự kiện như `backend/routes/ai_monitor_routes.py:135–147`. Giữ chính sách từ chối phát rộng khi thiếu phạm vi. Nghiệm thu một cảnh báo từ xe đến đúng quản lý đội, chi nhánh, công ty và không đến công ty khác. Kiểm tra cả SSE lẫn push.

#### H2 · Analytics và PDF vẫn dùng dữ liệu chung

`backend/routes/admin_routes.py:418–421,470–476` gọi lay_admin_analytics không truyền phạm vi. `database/mysql_service.py:2695–2771` đếm toàn bảng và tổng hợp bảng xếp hạng có tên tài xế. Dashboard đã lọc theo tổ chức nên số liệu của cùng người dùng có thể bất nhất giữa các màn hình. API analytics có thể trả tên ngoài tổ chức. Phạm vi tác động lên PDF phụ thuộc trường được đưa vào mẫu.

**Sửa** — Dùng chung truy vấn có phạm vi trước COUNT, GROUP BY và LIMIT cho analytics và PDF. Test dữ liệu hai công ty có số cảnh báo khác nhau, đối chiếu JSON, PDF và dashboard trong cùng khoảng thời gian.

#### H3 · Danh sách thiết bị trả dữ liệu vận hành ngoài phạm vi

`backend/routes/admin_routes.py:205–209` gọi lay_danh_sach_thiet_bi_camera chỉ với timeout. `database/mysql_service.py:3517–3532` lấy tb.*, biển số và tên tài xế, không lọc đội. `backend/static/js/admin-dashboard.js:126–132` dùng kết quả để đếm camera. Người giám sát có thể thấy thiết bị ngoài đơn vị và nhận số camera mất kết nối không đúng.

**Sửa** — Dùng tb.doi_xe_id đã có trong `database/migrations/v3_001_org_rbac_core.sql:86`, chọn rõ cột hiển thị. Tách nhu cầu giám sát hệ thống khỏi truy vấn người dùng. Test thiết bị thiếu đội, thiết bị vừa chuyển xe và hai chi nhánh.

#### H4 · Tạo tài xế và xe có thể để lại dữ liệu thiếu đội hoặc tài khoản mồ côi

`backend/routes/admin_routes.py:238–283,334–367` và `database/mysql_service.py:313–431,525–610` không ghi đội vào các INSERT tạo hồ sơ. `database/migrations/v3_001_org_rbac_core.sql:81–86,111–121` cho phép NULL và có bước cập nhật dữ liệu cũ. Với schema này, bản ghi mới có thể không xuất hiện trong danh sách đã lọc tại `database/mysql_service.py:465–478`. Hai lệnh tạo tài khoản và tài xế chạy riêng với autocommit tại dòng 59, nên nếu lệnh thứ hai lỗi thì tên đăng nhập có thể đã bị chiếm.

**Sửa** — Xác thực đội đích theo người tạo, ghi quan hệ tổ chức trong cùng giao dịch bằng `database/mysql_service.py:127–155`. Dùng chung connection của transaction. Kiểm tra tài xế mặc định khi tạo xe. Test tạo xong đọc lại bằng đúng người tạo và gây lỗi ghi hồ sơ để xác minh rollback cả tài khoản.

#### H5 · Hàng đợi SQLite loại bỏ cảnh báo chưa gửi khi quá giới hạn

`services/offline_outbox.py:23,64–91` đặt giới hạn mặc định 5.000 dòng. Khi vượt ngưỡng, SQL xóa DEAD_LETTER trước rồi xóa theo ID tăng dần, không phân biệt cảnh báo với log đang chờ. `main.py:219–300` sử dụng hàng đợi cho cả hai loại. Khi mất mạng lâu, log mới có thể đẩy cảnh báo cũ ra khỏi hàng đợi.

**Sửa** — Giới hạn log riêng, ưu tiên lưu bền vững cảnh báo chưa xác nhận và báo tình trạng thiếu dung lượng. Test với max_rows nhỏ, một cảnh báo ở đầu rồi nhiều log. Sau kết nối lại phải gửi được cảnh báo đúng một lần.

#### H6 · Timeout mobile kết thúc trước khi đọc xong phản hồi

`mobile/src/config/api.js:100–126` hủy timer trong finally sau fetch rồi mới gọi response.json(). Trên nền tảng trả Response khi mới có header, body chậm có thể vượt quá timeout cấu hình. `mobile/src/screens/MonitorScreen.js:193–215,282` chờ tuần tự từng request nên vòng xử lý frame có thể bị giữ lại dù đã có cơ chế dự phòng.

**Sửa** — Giữ AbortController đến khi đọc xong body. Phân biệt AbortError với JSON sai định dạng. Test bằng response có header ngay và body chậm hơn timeout, xác nhận vòng lặp tiếp tục và bộ đếm lỗi nhận đúng trạng thái. Cần kiểm thử cả Expo web và native vì thời điểm fetch hoàn tất có thể khác nhau.

### 🟡 Medium

#### M1 · Một bản ghi lỗi có thể chặn các lô mobile phía sau

`mobile/src/services/mobileOutboxService.js:164–196` luôn lấy tối đa 100 sự kiện đầu và dừng khi request thất bại. `backend/routes/ai_monitor_routes.py:306–425` kiểm tra lô trước khi lưu. Nếu một bản ghi cũ không còn hợp lệ, server trả lỗi cả lô và lần sau client lại gửi cùng tập dữ liệu. Các sự kiện hợp lệ phía sau có thể bị trì hoãn vô thời hạn.

**Sửa** — Trả chỉ số hoặc ID lỗi ở trường riêng, cách ly bản ghi lỗi vĩnh viễn để đối soát, tiếp tục phần hợp lệ. Không tự xóa bản ghi hoặc bỏ qua lỗi xác thực. Test 101 sự kiện với một bản sai ở vị trí đầu, sau đó thử lỗi mạng tạm thời.

#### M2 · Báo cáo sự cố bị giới hạn ở 200 bản ghi mà không có trang tiếp

`backend/routes/report_routes.py:61–71` không nhận cursor. `database/mysql_service.py:1848–1868` sắp xếp theo ID giảm dần và giới hạn mặc định 200. Đơn vị có lịch sử dài không thể truy xuất bản thứ 201 qua API này, kể cả khi sự cố cũ còn mở.

**Sửa** — Thêm tham số before_id, giới hạn kích thước trang, trả next_cursor và chỉ chọn các cột cần hiển thị thay cho bc.*. Test 201 bản ghi cùng phạm vi và một bản mới được chèn giữa hai lần tải.

#### M3 · Dashboard tải lại nhiều truy vấn ngay cả khi đã nhận SSE

`database/mysql_service.py:1967–2067` thực hiện năm truy vấn đếm và ba lần tải danh sách khi chạy thành công. `backend/static/js/admin-dashboard.js:89–96,313–320` gọi lại mỗi 5 giây và khi nhận sự kiện. Với 12 lần tải trọn vẹn mỗi phút, riêng hàm dashboard tạo khoảng 96 truy vấn mỗi tab, chưa tính API phụ. Đây là phép tính từ mã, chưa phải benchmark.

**Sửa** — Gộp các lần refresh do nhiều SSE gần nhau, tạm dừng tab ẩn, chỉ tải lại phần thay đổi. Đo số query và độ trễ p95 theo cùng phạm vi dữ liệu. Nếu thêm cache phải đưa phạm vi quyền vào khóa.

#### M4 · Chỉ số AI chưa đo khả năng tổng quát sang phiên mới

`model/model_meta.json:1–17` ghi 758 mẫu, StratifiedKFold theo frame và accuracy 96,71%. `ai/train_model.py:116–136,167–169` có chia nhóm nhưng quay về chia frame khi thiếu phiên. Frame gần nhau có thể nằm ở hai tập. Chưa đủ bằng chứng kết luận rò rỉ thực tế. Dùng SessionId từ `ai/collect_dataset.py:159,235`, giữ riêng tài xế khi đủ dữ liệu. Lưu số phiên, recall lớp buồn ngủ, độ trễ và số báo sai mỗi giờ. Không suy diễn accuracy trên thành hiệu quả khi lái thực tế.

#### M5 · Logic cảnh báo bị chia thành hai đường ghi gần trùng nhau

`database/mysql_service.py:3124–3206,3209–3315` lặp khởi tạo schema, tìm đội, chuyến và thêm sự kiện nhưng trả kết quả khác nhau. C1 và H1 là hậu quả cụ thể của khác biệt này. `backend/routes/ai_monitor_routes.py:371–498` và `backend/routes/realtime_routes.py:85–157` cùng quyết định lưu và phát. `backend/routes/admin_routes.py:429–625` còn chứa cả logic dựng PDF. Nhánh chuyến đi có `backend/services/trip_service.py:8–35` nhưng `backend/handlers/trip_handler.py:12–48` vẫn là hàm cấp module, chưa theo yêu cầu lớp riêng của AGENTS.md.

**Sửa** — Ưu tiên thống nhất hợp đồng ghi tại mục 3. Chuyển DDL sang migration có kiểm tra khi deploy, tách bộ dựng PDF khỏi route. Duy trì test tương thích HTTP cho cả xe và mobile trong quá trình chuyển đổi.

### 🟢 Low

#### L1 · Tên module database không khớp driver

`database/mysql_service.py:6–26` dùng psycopg2 và DATABASE_URL. Tên module có thể khiến người mới cấu hình nhầm. Khi tách M5, chuyển dần sang repository theo nghiệp vụ, giữ import tương thích trong giai đoạn chuyển đổi và ghi rõ PostgreSQL ở phần cài đặt của `README.md`.

## 3. Đề xuất cải thiện kiến trúc và tính năng

### Thống nhất lưu, xác nhận và phát cảnh báo — C1, H1, M5

Tại `backend/routes/realtime_routes.py:85–157` và `backend/routes/ai_monitor_routes.py:371–498`, dùng Route → Handler → Service → Repository. Route chỉ gọi handler. Tạo lớp riêng và truyền dependency qua __init__ của Python. Handler ánh xạ HTTP. Service quyết định lưu, xác nhận và phạm vi. Repository trả kết quả có trạng thái cùng ID và đội. Với yêu cầu bảo đảm gửi sau khi tiến trình dừng, ghi yêu cầu phát thông báo cùng transaction rồi để worker xử lý theo event_id.

Ví dụ dưới đây minh họa thay đổi hợp đồng, chưa áp dụng vào mã nguồn.

**Trước** — rút gọn từ `backend/routes/realtime_routes.py:110–157`

```python
inserted_id = tao_su_kien_canh_bao(**payload)
return jsonify({"success": True, "duplicate": inserted_id is None})
```

**Sau** — ví dụ ánh xạ kết quả ở handler sau khi service đã xác minh chủ sở hữu. HTTP 422 phù hợp nhánh DEAD_LETTER của `services/realtime_client.py:79–83`. Cần bảo đảm cả đường gửi trực tiếp cũng lưu thông tin lỗi vĩnh viễn để đối soát.

```python
result = self.service.record_alert(payload)
status = result["status"]
if status == "duplicate_other_owner":
    return jsonify(success=False, event_id=event_id), 422
if status not in {"created", "duplicate_same_owner"}:
    return jsonify(success=False, event_id=event_id), 503
return jsonify(success=True, event_id=event_id,
               duplicate=status == "duplicate_same_owner"), 200
```

### Làm rõ quyền toàn hệ thống và phạm vi bị thiếu — C2, H2–H4

`database/mysql_service.py:456–463` trả điều kiện 1=1 khi thiếu scope. `database/org_service.py:25–37` cũng trả điều kiện này cho giá trị sai kiểu. Với API người dùng, yêu cầu tham số scope bắt buộc và từ chối phạm vi không hợp lệ. Tách tác vụ hệ thống có chủ đích khỏi truy vấn phục vụ request. Không thay đổi đồng loạt trước khi rà các caller nội bộ.

**Trước** — `backend/routes/admin_routes.py:323–324`

```python
data = lay_danh_sach_xe_admin()
```

**Sau** — minh họa phần repository, chỉ dùng cột cần cho danh sách tối thiểu

```python
def list_vehicles(self, *, scope):
    if not isinstance(scope, dict) or not scope.get("vai_tro"):
        raise PermissionError()
    where, params = build_scope_filter_sql(scope, doi_xe_col="x.doi_xe_id")
    return self.db.fetch_all(
        f"SELECT x.id, x.bien_so, x.trang_thai FROM xe x WHERE {where} ORDER BY x.id DESC",
        tuple(params),
    )
```

Handler lấy phạm vi từ phiên qua get_current_scope như `backend/routes/admin_routes.py:220–223`. Dùng điều kiện tương đương trực tiếp trong UPDATE và kiểm tra RETURNING id để tránh khoảng trống giữa đọc và ghi.

### Theo dõi chất lượng đồng bộ — H5, H6, M1

Ở `mobile/src/screens/MonitorScreen.js:85–100,422–430` và `backend/static/js/admin-dashboard.js:126–132`, hiển thị tuổi cảnh báo chờ lâu nhất, số lần gửi thất bại và thời điểm AI trả kết quả gần nhất. Tận dụng `mobile/src/services/mobileOutboxService.js:110` và bộ đếm tại `services/offline_outbox.py:94–103`. Phân biệt máy chủ còn kết nối với việc cảnh báo đã lưu thành công.

## 4. Checklist hành động

Mã mỗi mục trỏ tới vị trí, nguyên nhân và ca kiểm thử ở mục 2.

- [ ] **C1** Mô phỏng lỗi DB, mất phản hồi sau commit và gửi trùng. Kiểm tra cả SQLite trên xe và PostgreSQL.
- [ ] **C2** Kiểm thử đọc, sửa, gán tài xế và đổi trạng thái bảo trì giữa hai đội. Xác nhận không có thông báo ngoài quyền.
- [ ] **H1** Gửi sự kiện từ luồng camera xe và kiểm tra đúng người nhận trên SSE, push.
- [ ] **H2, H3** Đối chiếu analytics, PDF và thiết bị trên hai công ty có dữ liệu khác nhau.
- [ ] **H4** Xác minh tạo mới đúng đội, đọc lại được và rollback tài khoản khi tạo hồ sơ thất bại.
- [ ] **H5** Đổ đầy SQLite bằng log và kiểm tra cảnh báo chưa xác nhận vẫn còn.
- [ ] **H6, M1** Thử body chậm, lỗi vĩnh viễn xen dữ liệu hợp lệ và kết nối lại trên Expo.
- [ ] **M2, M3** Kiểm tra phân trang hơn 200 báo cáo, đo query và p95 khi nhiều tab mở.
- [ ] **M4** Đánh giá mô hình bằng phiên và tài xế độc lập, công bố recall và số báo sai mỗi giờ.
- [ ] **M5, L1** Hợp nhất đường ghi, tách lớp, chuyển DDL và chuẩn hóa tên module.
- [ ] **Trước phát hành** Chạy lại các bước trong `.github/workflows/ci-cd.yml`, bổ sung test PostgreSQL cô lập, kiểm tra camera và thiết bị thật với hai tổ chức thử nghiệm.
