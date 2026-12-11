# Báo cáo lỗi kiểm thử DACN1

Ngày kiểm thử **11/12/2026**. Kiểm tra trên máy Windows bằng Python trong `venv`, Flask test client, Expo CLI và Docker Compose. Các ca API bổ sung dùng dữ liệu mẫu. Các ca cần tài khoản dùng danh tính kiểm thử và giả lập kiểm tra trạng thái tài khoản. Lần chạy lại tắt tải `.env` để tránh sử dụng cơ sở dữ liệu dùng chung.

## Kết quả tổng quan

| Hạng mục | Kết quả |
| --- | --- |
| Bộ pytest hiện có | Lần đầu 49/49 đạt trong 57,05 giây, có 14 cảnh báo liên quan độ dài khóa JWT. Lần chạy lại với cấu hình cô lập 49/49 đạt trong 18,53 giây. |
| Flask smoke test | `/` trả 302, `/login` và `/privacy` trả 200, đường dẫn không tồn tại trả 404, API chuyến đi của quản trị trả 401 khi thiếu xác thực. |
| Kiểm tra tĩnh | Python `compileall`, kiểm tra cú pháp JavaScript tĩnh và biên dịch 19 mẫu Jinja đều đạt. `pip check` không phát hiện xung đột thư viện. |
| Docker Compose | `docker compose config --quiet` đạt. Docker cục bộ chỉ có image Web của dự án tại thời điểm kiểm tra. |
| Expo Android | Xuất bundle JavaScript thành công. Xuất bundle Hermes thành công khi chạy ngoài sandbox. |
| Expo iOS | Xuất bundle Hermes thành công. |
| Expo Web | Xuất bundle thất bại do thiếu thư viện. |

## Các lỗi và vấn đề đã ghi nhận

### DACN1-01 — API trả HTTP 500 khi JSON sai kiểu

**Mức độ đề xuất** Trung bình. **Trạng thái** Đã tái hiện trong cả hai lần kiểm tra.

**Cách tái hiện** Gửi yêu cầu với `Content-Type: application/json` và nội dung `["sample"]`. Với hai API chuyến đi, dùng danh tính tài xế hợp lệ có liên kết hồ sơ trong ca kiểm thử.

| API | Thực tế | Mong đợi |
| --- | --- | --- |
| `POST /api/auth/login` | HTTP 500 | HTTP 400 kèm thông báo JSON phải là object. |
| `POST /api/driver/trips/start` | HTTP 500 | HTTP 400 trước khi gọi nghiệp vụ bắt đầu chuyến. |
| `POST /api/driver/trips/1/complete` | HTTP 500 | HTTP 400 trước khi gọi nghiệp vụ kết thúc chuyến. |

**Nguyên nhân** Flask giải mã mảng JSON thành `list`. Mã trong cả ba hàm gọi `.get()` ngay sau `request.get_json(silent=True) or {}`. Mảng có phần tử đi qua biểu thức này và gây `AttributeError`.

**Ảnh hưởng** Client nhận lỗi máy chủ khi gửi payload sai kiểu. Client khó xác định trường hợp nào cần sửa dữ liệu gửi lên.

**Hướng sửa và kiểm tra lại** Kiểm tra kiểu dữ liệu đã giải mã trước khi đọc trường. Giữ hành vi đã quy định cho request không có body ở các API cho phép bỏ trống. Thử object hợp lệ, mảng rỗng và có phần tử, chuỗi JSON, số, JSON sai cú pháp và request không có body.

[API đăng nhập](../backend/routes/auth_routes.py#L22) · [API bắt đầu chuyến](../backend/routes/trip_routes.py#L43) · [API kết thúc chuyến](../backend/routes/trip_routes.py#L69)

### DACN1-02 — Bộ lọc lịch sử camera thiếu kiểm tra tham số

**Mức độ đề xuất** Trung bình. **Trạng thái** Đã tái hiện trong cả hai lần kiểm tra.

**Cách tái hiện** Gọi `GET /api/admin/devices/test/connection-logs` với danh tính quản lý. Trong ca kiểm thử cô lập, hàm đọc lịch sử được giả lập trả về danh sách rỗng.

| Tham số | Thực tế | Mong đợi |
| --- | --- | --- |
| Bỏ trống cả hai tham số | HTTP 200 | HTTP 200 với giới hạn mặc định. |
| `?limit=abc` | HTTP 500 | HTTP 400 kèm thông báo `limit` sai kiểu. |
| `?chuyen_thuc_te_id=abc` | HTTP 500 | HTTP 400 kèm thông báo ID chuyến sai kiểu. |
| `?limit=-1` | HTTP 200 với hàm đọc giả lập. Đối số `-1` được chuyển xuống hàm đọc. | HTTP 400 vì giới hạn nằm ngoài khoảng hợp lệ. |

**Nguyên nhân** Route gọi `int()` trực tiếp trên tham số truy vấn và chỉ áp dụng giới hạn tối đa bằng `min(..., 200)`. Hàm đọc sử dụng đối số này trong mệnh đề SQL `LIMIT`. Kết quả HTTP 200 với số âm được ghi nhận khi giả lập hàm đọc. Truy vấn số âm trên PostgreSQL thật chưa được chạy.

**Ảnh hưởng** Tham số sai kiểu tạo lỗi máy chủ. Giới hạn âm đi tới tầng dữ liệu và có thể khiến lỗi truy vấn bị che bởi cơ chế trả danh sách rỗng của hàm đọc.

**Hướng sửa và kiểm tra lại** Xác thực `limit` là số nguyên dương và duy trì giới hạn tối đa 200 theo hành vi hiện tại. Kiểm tra ID chuyến là số nguyên dương khi được cung cấp. Thử giá trị mặc định, chữ, số âm, 0, 1, 200 và số lớn hơn 200.

[Route lịch sử camera](../backend/routes/trip_routes.py#L122) · [Hàm đọc lịch sử](../database/trip_camera_service.py#L576)

### DACN1-03 — Sự cố PostgreSQL bị báo thành lỗi đăng nhập

**Mức độ đề xuất** Trung bình. **Trạng thái** Đã quan sát trong ca chạy cô lập với PostgreSQL không khả dụng.

**Cách tái hiện** Khởi động ứng dụng ở cấu hình kiểm thử không có PostgreSQL khả dụng và gọi `POST /api/auth/login` với một JSON object. Ca đã chạy dùng object rỗng. Log xác nhận tầng cơ sở dữ liệu cố truy vấn và báo lỗi kết nối.

**Thực tế** API trả HTTP 401 với thông báo sai tài khoản, mật khẩu hoặc tài khoản đã bị khóa. **Mong đợi** Bộ xác thực kiểm tra trường bắt buộc trước khi truy vấn DB. Với payload đầy đủ khi dịch vụ dữ liệu không khả dụng, API cần trả lỗi dịch vụ phù hợp, chẳng hạn HTTP 503, cùng thông báo đăng nhập tạm thời không khả dụng.

**Nguyên nhân** Hàm `kiem_tra_dang_nhap()` bắt ngoại lệ và trả `None`. Route cũng dùng kết quả `None` để xử lý thông tin xác thực không hợp lệ.

**Ảnh hưởng** Người dùng nhận thông báo gây hiểu nhầm khi dịch vụ dữ liệu gặp sự cố. Client cũng khó xác định nên thử lại sau hay yêu cầu người dùng nhập lại thông tin.

**Hướng sửa và kiểm tra lại** Xác thực trường bắt buộc trước khi gọi DB. Phân biệt lỗi kết nối với sai mật khẩu, tài khoản không tồn tại và tài khoản bị khóa. Kiểm tra cả trường hợp DB khôi phục và đăng nhập thành công sau một lần lỗi.

[Route đăng nhập](../backend/routes/auth_routes.py#L22) · [Hàm kiểm tra đăng nhập](../database/mysql_service.py#L231)

### DACN1-04 — Expo Web thiếu thư viện lúc đóng gói

**Mức độ đề xuất** Cao đối với mục tiêu chạy app Expo trên trình duyệt. **Trạng thái** Đã tái hiện trong cả hai lần kiểm tra.

**Cách tái hiện** Chạy `npx expo export --platform web` trong `mobile`. Lần chạy lại dùng Expo CLI cục bộ ở chế độ offline.

**Thực tế** Expo CLI dừng với mã thoát 1 và báo thiếu `react-dom@19.3.0` cùng `react-native-web@~0.21.4`. **Mong đợi** Lệnh xuất bundle Web hoàn tất với các dependency đã khai báo.

**Nguyên nhân** `mobile/package.json` có script Web nhưng thiếu hai dependency mà Expo yêu cầu.

**Ảnh hưởng** Không tạo được bundle Web của app Expo. Web dashboard Flask là một phần riêng và đã qua smoke test cơ bản.

**Hướng sửa và kiểm tra lại** Nếu dự án hỗ trợ Expo Web, chạy `npx expo install react-dom react-native-web` trong `mobile`, cập nhật lockfile và chạy lại lệnh xuất. Kiểm tra tiếp đăng nhập và các màn hình dùng API native như camera trên trình duyệt.

[Cấu hình npm của ứng dụng](../mobile/package.json)

### DACN1-05 — DLL của dlib bị chặn trên Windows hiện tại

**Phân loại** Vấn đề môi trường. **Trạng thái** Đã tái hiện khi nạp backend và chạy các ca kiểm thử API.

**Cách tái hiện** Nạp `backend.app` bằng Python trong `venv` trên máy kiểm thử.

**Thực tế** Khi nạp `_dlib_pybind11`, hệ thống báo `An Application Control policy has blocked this file.` Engine embedding 128 chiều không khởi tạo được và log ghi hệ thống sẽ chuyển sang LBPH. Chưa kiểm tra chất lượng nhận diện hoặc xác nhận luồng LBPH bằng camera thật.

**Mong đợi** Engine embedding khởi tạo được trên môi trường triển khai được cấp phép và hoàn thành luồng đăng ký, xác thực khuôn mặt.

**Ảnh hưởng** Máy kiểm thử chưa xác minh được luồng nhận diện 128 chiều. Các ca so khớp vector trong pytest chỉ xác nhận logic xử lý vector đã có.

**Hướng xử lý và kiểm tra lại** Xác minh nguồn gốc và chính sách chạy DLL với quản trị viên, hoặc dùng môi trường kiểm thử đã được phép chạy dependency. Chạy lại từ bước nạp dlib đến thu ảnh, tạo embedding và xác thực khuôn mặt.

[Khởi tạo engine embedding](../face_auth/embedding_service.py#L30)

### DACN1-06 — Khóa HMAC của JWT ngắn hơn mức khuyến nghị

**Phân loại** Cảnh báo cấu hình. **Trạng thái** Ghi nhận trong lần chạy pytest đầu với cấu hình đang dùng. Lần chạy cô lập không xuất hiện cảnh báo này.

**Thực tế** PyJWT phát 14 lần `InsecureKeyLengthWarning` khi ký và xác minh token. Thông báo ghi khóa HMAC dài 30 byte, dưới mức khuyến nghị 32 byte cho HS256. Báo cáo không chứa giá trị khóa. Cấu hình các môi trường triển khai khác chưa được xác minh.

**Mong đợi** Mỗi môi trường dùng khóa JWT ngẫu nhiên dài ít nhất 32 byte cho HS256 và chạy các ca ký, xác minh token mà không phát cảnh báo.

**Ảnh hưởng** Cấu hình đã kiểm tra không đạt mức độ dài được PyJWT khuyến nghị. Ứng dụng vẫn thực hiện các ca ký và xác minh trong lần kiểm thử đó.

**Hướng sửa và kiểm tra lại** Cập nhật `JWT_SECRET_KEY` trong cấu hình môi trường bằng khóa ngẫu nhiên đủ dài. Khi thay khóa trên môi trường đang chạy, tính đến việc các JWT đã ký bằng khóa cũ có thể hết hiệu lực. Xác minh lại đăng nhập và các API dùng JWT.

[Cấu hình khóa JWT](../config/app_config.py#L12)

## Sự cố Android đã khoanh vùng

Lần xuất Android có Hermes trong sandbox dừng tại bước khởi chạy trình biên dịch với lỗi `spawn EPERM`. Xuất với `--no-bytecode` tạo được JavaScript bundle. Chạy lại cấu hình chuẩn ngoài sandbox xuất thành công tệp Hermes `.hbc`. Kết quả khoanh vùng sự cố vào quyền thực thi trong môi trường kiểm thử.

## Phạm vi còn chưa xác minh

- Tích hợp đầu cuối với PostgreSQL/Supabase và Supabase Storage thật, bao gồm truy vấn, giao dịch và dữ liệu thực. Các ca liên quan trong báo cáo dùng chạy cô lập hoặc giả lập.
- Khởi chạy ứng dụng Android và iOS trên thiết bị thật. Expo export xác nhận khả năng tạo bundle.
- Webcam, camera trên thiết bị, chất lượng nhận diện, âm thanh cảnh báo, push thật và các gián đoạn mạng trong lúc chạy.
- Luồng giao diện tương tác đầy đủ trên trình duyệt, kiểm thử tải, độ ổn định và hành vi đồng thời.

Báo cáo ghi nhận các vấn đề quan sát được trong hai lần kiểm thử. Chưa sửa mã nguồn hoặc cài thêm dependency.
