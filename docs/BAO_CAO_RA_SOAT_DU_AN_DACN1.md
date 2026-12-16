# Báo cáo rà soát dự án DACN1

**Ngày rà soát** 16/12/2026  
**Phạm vi** Nhận diện tài xế, Backend Flask, ứng dụng Mobile và dữ liệu chuyến đi.

## 1. Kết luận

**Phạm vi đã xác nhận** — Chức năng nhận diện chỉ chụp ảnh khi phát hiện người ngoài danh sách tài xế đã đăng ký. Tài xế đã đăng ký vẫn là người trong danh sách dù đang lái xe khác với phân công. Hệ thống không quyết định quyền lái xe, không điều khiển phương tiện và không dùng nhận diện hay checklist để ngăn khởi hành.

Bộ kiểm thử Python hiện có đạt **56/56 trong 9,52 giây**. Khi kiểm tra riêng hàm đánh giá checklist, cả hai trường hợp đầu vào không hợp lệ đều trả về `DAT`. Các phát hiện còn lại dựa trên việc đọc mã nguồn và cần kiểm thử tích hợp để xác nhận hành vi toàn hệ thống.

| Nội dung | Kết quả |
|---|---|
| Lệnh kiểm thử tại thư mục gốc trên Windows | `.\venv\Scripts\python.exe -m pytest -q --tb=short` |
| Chống trùng lịch và ngăn chuyến chạy đồng thời | Đã có logic kiểm tra, chưa thử tải đồng thời |
| PostgreSQL, Web và Mobile kết nối với nhau | Chưa kiểm thử đầu cuối |
| Camera, nhận diện khuôn mặt và phát hiện buồn ngủ | Chưa kiểm thử trên thiết bị thực tế |

## 2. Các vấn đề cần xử lý trước nghiệm thu (P0)

### P0-01. Nhận diện đang gộp nhiều tình huống vào nhóm người lạ

Trong [luồng nhận diện](../main.py#L981), người đã được nhận diện nhưng khác xe phân công có thể đi vào [nhánh SAI_XE](../main.py#L550). Nhánh này phát cảnh báo, chụp ảnh và đưa dữ liệu vào luồng lưu người lạ. Khi kết quả nhận diện thiếu ổn định, mã hiện tại cũng gọi [hàm xử lý người lạ](../main.py#L503).

| Tình huống | Hành vi mong muốn của chức năng nhận diện |
|---|---|
| Tài xế đã đăng ký, đúng xe | Không chụp ảnh |
| Tài xế đã đăng ký, khác xe hoặc chưa phân công | Không chụp ảnh, không cảnh báo sai xe, không ghi nhận người lạ |
| Xác định có khuôn mặt ngoài danh sách đã đăng ký | Chỉ chụp ảnh người lạ, không phát lệnh cấm lái hoặc tự động lập vi phạm |
| Không thấy mặt, ảnh mờ, kết quả chưa ổn định hoặc lỗi tải danh sách | Chưa đủ dữ liệu để kết luận. Tiếp tục quan sát, không lưu ảnh người lạ |

**Tiêu chí nghiệm thu** — Đối chiếu với toàn bộ danh sách tài xế đã đăng ký. Không dùng phân công xe làm tiêu chí xác định người lạ. Không suy ra người lạ chỉ vì hết thời gian quét. Kiểm tra cả ảnh đã lưu và bản ghi sự kiện trong từng trường hợp.

### P0-01b. Checklist đang ảnh hưởng đến thao tác ghi nhận chuyến

[API trạng thái](../backend/routes/p1_routes.py#L67) trả về `require_checklist = True`. Khi kết quả là `KHONG_DAT`, [Mobile](../mobile/src/screens/SchedulesScreen.js#L357) vô hiệu hóa nút bắt đầu và [Backend](../database/trip_camera_service.py#L49) từ chối tạo chuyến. Đây là giới hạn trong phần mềm, không có bằng chứng cho thấy hệ thống khóa xe vật lý.

**Đề xuất** — Nếu giữ checklist, chỉ dùng để lưu thông tin. Dù chưa làm, đạt, không đạt hay không đọc được checklist, người dùng vẫn có thể ghi nhận chuyến. Các mục về checklist bên dưới chỉ đánh giá độ chính xác dữ liệu.

### P0-02. Checklist thiếu mục hoặc phanh không đạt vẫn được tính đạt

Đã tái hiện trực tiếp ở hàm [danh_gia_checklist](../database/p1_service.py#L19). Hàm chỉ duyệt các mục được gửi lên và cho phép dữ liệu đầu vào ghi đè thuộc tính `bat_buoc`.

| Dữ liệu kiểm tra | Thực tế | Kết quả cần đạt sau khi sửa |
|---|---|---|
| Chỉ gửi `LOP_XE` với kết quả `DAT` | `DAT` | Từ chối vì thiếu 5 mục bắt buộc |
| Gửi đủ 6 mục, riêng `PHANH` có kết quả `KHONG_DAT` và `bat_buoc=false` | `DAT` | `KHONG_DAT` theo cấu hình máy chủ |

**Đề xuất** — Dùng danh mục bắt buộc trên máy chủ. Kiểm tra kiểu dữ liệu, mã trùng và mã thiếu. Giữ khả năng gửi mục tùy chọn hợp lệ. Bổ sung cả hai trường hợp vào [bộ kiểm thử checklist](../tests/test_v3_p1_checklist_analytics.py).

### P0-03. Lịch đang thực hiện vẫn có thể bị đổi phân công

[Hàm cập nhật lịch](../database/schedule_service.py#L272) chỉ chặn [nhóm trạng thái kết thúc](../core/ops_rules.py#L276). Nhóm này không bao gồm `DANG_THUC_HIEN`.

**Tình huống cần thử** — Tài xế A khởi hành bằng xe 01. Điều phối viên đổi lịch sang tài xế B hoặc xe 02. Lịch có thể quay về `CHO_XAC_NHAN` trong khi chuyến thực tế vẫn ghi nhận A và xe 01.

**Tiêu chí nghiệm thu** — Từ chối đổi tài xế, xe hoặc khung giờ khi chuyến đang chạy. Giữ nguyên phân công và trạng thái của cả lịch lẫn chuyến. Xử lý sự cố qua quy trình ngoại lệ có lưu lịch sử.

### P0-04. Yêu cầu cũ có thể hủy lịch sau khi khởi hành

Khi [gửi yêu cầu](../database/schedule_service.py#L513), dịch vụ chặn lịch đang chạy. Khi [duyệt yêu cầu](../database/schedule_service.py#L659), dịch vụ chỉ kiểm tra nhóm trạng thái kết thúc.

**Tình huống cần thử** — Tài xế xin hủy lịch rồi khởi hành trước khi quản lý duyệt. Nếu yêu cầu được duyệt sau đó, lịch có thể chuyển sang `DA_HUY` trong khi chuyến vẫn là `DANG_CHAY`.

**Tiêu chí nghiệm thu** — Kiểm tra lại trạng thái, người được phân công và phiên bản lịch trong cùng giao dịch duyệt. Yêu cầu đã lỗi thời không được thay đổi lịch. Thử cả trường hợp duyệt và khởi hành đồng thời.

### P0-05. Kết quả kiểm tra xe cũ có thể áp dụng cho xe mới

[Truy vấn khi khởi hành](../database/trip_camera_service.py#L54) và [truy vấn lịch sử checklist](../database/p1_service.py#L161) tìm theo `lich_chay_id`. Khi lịch được đổi xe hoặc tài xế, kết quả cũ có thể tiếp tục được dùng.

**Tình huống cần thử** — Hoàn thành checklist cho xe 01, đổi sang xe 02 trên cùng lịch, xác nhận lại và thử khởi hành.

**Tiêu chí nghiệm thu** — Giữ kết quả cũ trong lịch sử của đúng xe và tài xế. Hiển thị chưa có dữ liệu cho lần phân công mới nếu chưa có checklist tương ứng.

## 3. Các cải tiến tiếp theo (P1)

| Mã | Phát hiện | Đề xuất |
|---|---|---|
| P1-01 | [Mobile](../mobile/src/screens/SchedulesScreen.js#L132) đặt sẵn mọi mục là đạt | Để trống ban đầu và yêu cầu tài xế chủ động đánh giá từng mục |
| P1-02 | [Hàm gửi checklist](../database/p1_service.py#L54) kiểm tra tài xế nhưng chưa giới hạn trạng thái lịch | Chỉ nhận checklist trong giai đoạn được phép, kiểm tra cùng giao dịch với thao tác lưu |
| P1-03 | [API sửa lịch](../backend/routes/scheduler_routes.py#L106) chuyển trực tiếp trạng thái đầu vào cho dịch vụ | Quy định các bước chuyển hợp lệ theo vai trò và trạng thái hiện tại |
| P1-04 | [Hàm tạo lịch](../database/schedule_service.py#L147) nhận trạng thái ban đầu nhưng luôn đặt `CHO_XAC_NHAN` | Thống nhất hợp đồng API và loại bỏ tham số thừa nếu trạng thái khởi tạo cố định |
| P1-05 | [Tác vụ giám sát nền](../backend/routes/realtime_routes.py#L268) bỏ qua ngoại lệ | Ghi log nguyên nhân và theo dõi lần quét thành công gần nhất |
| P1-06 | [README](../README.md) mô tả MySQL trong khi [dịch vụ dữ liệu](../database/mysql_service.py#L30) dùng PostgreSQL/Supabase | Cập nhật hướng dẫn cấu hình, schema và thứ tự migration |
| P1-07 | [Mobile](../mobile/package.json) chưa có lệnh chạy kiểm thử | Bổ sung kiểm thử cho checklist, khởi hành và đồng bộ trạng thái |

## 4. Luồng nhận diện đề xuất

```mermaid
flowchart TD
    A[Quan sát] --> B{Đủ dữ liệu nhận diện?}
    B -->|Chưa| A
    B -->|Có| C{Đối chiếu danh sách tài xế đã đăng ký}
    C -->|Đã đăng ký| A
    C -->|Chưa xác định| A
    C -->|Xác định là người lạ| D[Chụp ảnh người lạ]
    D --> A
```

Việc đối chiếu lịch và chuyến chỉ phục vụ quản lý dữ liệu. Kết quả nhận diện không tự động hủy lịch, kết thúc chuyến hay thay đổi quyền lái xe.

## 5. Kế hoạch kiểm thử bổ sung

Các mục dưới đây là phạm vi chưa kiểm chứng, chưa có đủ căn cứ kết luận có lỗi.

| Phân hệ | Tình huống cần kiểm thử |
|---|---|
| AI và khuôn mặt | Đo tỷ lệ cảnh báo sai và bỏ sót khi FPS thay đổi, thiếu sáng, đeo kính, mất dấu hoặc đổi tài xế |
| Camera và thông báo | Ngắt rồi kết nối lại, đối chiếu cảnh báo trên Web và Mobile, kiểm tra sự kiện trùng |
| Vi phạm và khiếu nại | Đối chiếu sự kiện, quyết định xử lý và số liệu thống kê sau khiếu nại |
| Phân quyền | Xác nhận phạm vi dữ liệu theo công ty, chi nhánh và đội xe với từng vai trò |
| PostgreSQL | Chạy migration trên cơ sở dữ liệu sạch, thử giao dịch đồng thời và kiểm tra hoàn tác khi lỗi |
| Mobile và ngoại tuyến | Khôi phục phiên, chuyển ứng dụng về nền, đồng bộ lại sau mất mạng và kiểm tra bản ghi trùng |
| Báo cáo | Đối chiếu Dashboard, PDF và dữ liệu nguồn với cùng bộ lọc và khoảng thời gian |

## 6. Thứ tự triển khai và nghiệm thu

- [ ] Viết kiểm thử hồi quy cho P0-01 đến P0-05 và ghi nhận kết quả trước khi sửa.
- [ ] Tách nhận diện khỏi phân công xe, bỏ điều kiện checklist khi ghi nhận chuyến và kiểm tra đồng bộ lịch.
- [ ] Đồng bộ điều kiện thao tác và thông báo trên Web, Mobile.
- [ ] Chạy lại toàn bộ kiểm thử Python và kiểm thử tích hợp PostgreSQL, bao gồm các giao dịch đồng thời.
- [ ] Kiểm thử đầu cuối với camera và điện thoại thực tế.
- [ ] Cập nhật hướng dẫn triển khai, nhật ký giám sát và bằng chứng nghiệm thu.

**Tiêu chí nghiệm thu chính** — Chức năng nhận diện chỉ lưu ảnh người lạ đã được xác định. Không chụp ảnh vì khác xe, mất dấu hay thiếu dữ liệu. Kết quả nhận diện và checklist không cản trở việc ghi nhận chuyến.
