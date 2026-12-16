# Hướng Dẫn Lấy Code & Chạy Dự Án DACN1 Từ A → Z (Dành Cho Thành Viên Nhóm)

Tài liệu này hướng dẫn chi tiết từng bước để bất kỳ thành viên nào trong nhóm cũng có thể tải code về máy Windows, cài đặt môi trường và chạy trơn tru **Backend Web/API**, **Camera AI (`main.py`)**, và **App Mobile (Expo Go / Web)** mà không gặp lỗi.

---

## 0. Các đường link Online dùng chung của nhóm (không cần chạy local nếu chỉ muốn test)

| Thành phần | Đường dẫn | Ghi chú |
|---|---|---|
| **GitHub Repository** | https://github.com/Nganphan1514/DACN1.git | Nhánh chính: `main` |
| **GitHub Actions CI/CD** | https://github.com/Nganphan1514/DACN1/actions | Tự chạy test & deploy mỗi khi push |
| **Web App (Cloudflare Workers)** | https://dacn1-driver-web.nganphan1514.workers.dev | Tự kết nối tới Backend Render HTTPS |
| **Backend API / Web Quản trị (Render)** | https://dacn1-backend.onrender.com/login | Gói Free ngủ sau 15 phút không dùng (chờ ~30–50s ở lần mở đầu tiên) |

* **Tài khoản mẫu:**
  * Quản lý (Admin): `admin` / `123456`
  * Tài xế: `taixe01` / `123456`

---

## 1. Phần mềm bắt buộc cần cài trước (chỉ cài 1 lần)

Hãy cài đúng các phần mềm và **đúng phiên bản** sau trên Windows:

1. **Git:** https://git-scm.com/download/win (cài mặc định Next → Next).
2. **Python 3.11 (64-bit):** https://www.python.org/downloads/release/python-3119/
   * > **QUAN TRỌNG:** Bắt buộc dùng **Python 3.11** (không dùng Python 3.12 / 3.13 / 3.14 vì `mediapipe==0.10.21` chưa tương thích).
   * Khi cài, bắt buộc tick vào ô **`Add python.exe to PATH`** ở màn hình đầu tiên.
3. **Node.js LTS (v20 hoặc v22+):** https://nodejs.org/ (chọn bản **LTS**).
4. **Ứng dụng Expo Go** trên điện thoại (tải từ App Store / Google Play để test App Mobile).
5. **Không cần cài XAMPP / MySQL** — cả nhóm dùng chung cơ sở dữ liệu **PostgreSQL trên Supabase**.

Kiểm tra lại trong **PowerShell** sau khi cài xong:
```powershell
git --version
python --version   # Phải hiện Python 3.11.x
node --version     # Phải hiện v20.x hoặc v22.x trở lên
npm --version
```

---

## 2. Bước 1 — Lấy code từ GitHub về máy

Mở **PowerShell** tại thư mục bạn muốn lưu dự án (ví dụ `D:\PROJECT`):

### Lần đầu tiên lấy code:
```powershell
git clone https://github.com/Nganphan1514/DACN1.git
cd DACN1
```

### Các lần sau cập nhật code mới nhất của nhóm:
```powershell
cd D:\PROJECT\DACN1
git pull origin main
```

---

## 3. Bước 2 — Cài đặt môi trường Python (`venv`)

Chạy lần lượt các lệnh sau tại thư mục gốc `DACN1`:

```powershell
# 1. Tạo môi trường ảo bằng đúng Python 3.11
py -3.11 -m venv venv
# (Nếu lệnh py không có, dùng: python -m venv venv)

# 2. Nâng cấp pip
.\venv\Scripts\python.exe -m pip install --upgrade pip

# 3. Cài toàn bộ thư viện AI + Backend
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

> **Lưu ý:** Dự án đã sử dụng `dlib-bin` nên cài trực tiếp trên Windows **không cần cài CMake hay Visual Studio C++ Build Tools**.

Kiểm tra cài đặt thư viện AI thành công:
```powershell
.\venv\Scripts\python.exe -c "import cv2, mediapipe, dlib, flask, psycopg2; print('MOI TRUONG PYTHON OK')"
```

---

## 4. Bước 3 — Cấu hình file `.env` (BẮT BUỘC)

File `.env` chứa thông tin kết nối **Supabase PostgreSQL** và khóa bảo mật nên **không đẩy lên Git**.

1. **Xin file `.env` từ trưởng nhóm** và chép vào đúng thư mục gốc `DACN1\.env`.
2. *(Nếu tự tạo từ mẫu)*:
   ```powershell
   Copy-Item .env.example .env
   ```
   Sau đó mở `.env` điền các biến chính:
   * `DATABASE_URL` — chuỗi kết nối PostgreSQL Pooler từ Supabase (`sslmode=require`)
   * `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_SNAPSHOT_BUCKET=snapshots`
   * `SECRET_KEY`, `JWT_SECRET_KEY`, `INTERNAL_API_KEY`
   * `FLASK_HOST=0.0.0.0`, `FLASK_PORT=5000`
   * `VEHICLE_ID=1`, `VEHICLE_NAME=43A-123.45`

> **Lưu ý về Database:** Vì cả nhóm dùng chung Supabase đã tạo sẵn bảng, thành viên mới **không cần chạy lại SQL schema**. Chỉ khi nào dựng 1 project Supabase mới hoàn toàn mới chạy:
> 1. `database/schema_postgres.sql` trong Supabase SQL Editor
> 2. `database/seed_data_postgres.sql` trong Supabase SQL Editor
> 3. `.\venv\Scripts\python.exe scripts\run_v3_migrations.py`

---

## 5. Bước 4 — Cài đặt thư viện cho App Mobile (`mobile/`)

```powershell
cd mobile
npm install
cd ..
```

---

## 6. Bước 5 — Khởi chạy toàn bộ dự án

### 6.1. Chạy Backend API & Web Server (chạy đầu tiên)
* **Cách nhanh nhất:** Nhấp đúp file **`run_web.bat`** ở thư mục gốc `DACN1`.
* **Hoặc chạy bằng lệnh PowerShell:**
  ```powershell
  $env:PYTHONPATH = (Get-Location).Path
  $env:FLASK_HOST = "0.0.0.0"
  $env:FLASK_PORT = "5000"
  .\venv\Scripts\python.exe backend\app.py
  ```
* Khi thấy log `* Running on http://127.0.0.1:5000` và `* Running on http://<IP_LAN>:5000` là thành công!
* Mở trình duyệt:
  * Trang đăng nhập: http://127.0.0.1:5000/login
  * Trung tâm Vận hành V3: http://127.0.0.1:5000/admin/operations

---

### 6.2. Chạy App Mobile (Expo Go + Expo Web)
Mở **cửa sổ terminal thứ 2**:
* **Cách 1 (Điện thoại & máy tính cùng Wi-Fi — khuyên dùng):** Nhấp đúp **`run_expo.bat`** (hoặc chạy `cd mobile; npx expo start`).
* **Cách 2 (Khác Wi-Fi / dùng 4G):** Nhấp đúp **`run_expo_tunnel.bat`** (hoặc chạy `cd mobile; npx expo start --tunnel`).

**Cách mở App:**
* **Trên trình duyệt máy tính (Expo Web):** Nhấn phím `w` trong cửa sổ Expo hoặc mở http://localhost:8081.
* **Trên điện thoại (Expo Go):** Mở app **Expo Go** → quét mã QR (hoặc nhập URL `exp://<IP_LAN>:8081`).
* **Cấu hình Server URL trên App (biểu tượng bánh răng ⚙️ góc trên phải màn hình Đăng nhập):**
  * Nếu chạy Backend local cùng Wi-Fi: nhập `http://<IP_LAN_MAY_TINH>:5000` (xem IP bằng lệnh `ipconfig` → dòng `IPv4 Address`).
  * Nếu muốn dùng Backend Online 24/7 (không cần bật `run_web.bat` ở máy): nhập `https://dacn1-backend.onrender.com`.
  * Bấm **Kiểm tra (Ping)** báo xanh → bấm **Lưu cấu hình**.

---

### 6.3. Chạy Camera AI giám sát buồn ngủ trên Laptop (`main.py`)
Mở **cửa sổ terminal thứ 3** (nên chạy `run_web.bat` trước để đồng bộ cảnh báo realtime & GPS trạm nghỉ):
* Nhấp đúp **`run_face_recognition.bat`** (hoặc chạy `.\venv\Scripts\python.exe -u main.py`).
* **Phím điều khiển trên cửa sổ Camera:**
  * Phím **`1`**: Tạm dừng xe (tạm ngưng nhận diện & cảnh báo).
  * Phím **`2`**: Xe chạy lại (hiệu chuẩn mắt 3 giây & nhận diện lại tài xế).
  * Phím **`Q`**: Thoát chương trình.
* *Ghi chú an toàn:* Cảnh báo giọng nói buồn ngủ trên xe chạy **100% offline-first** (không chờ mạng). Khi có mạng, xe đồng bộ thêm GPS thật từ điện thoại tài xế qua Server để đọc tên trạm xăng / trạm nghỉ gần nhất.

---

### 6.4. Đăng ký khuôn mặt tài xế & Train lại AI
* **Trên App Mobile (Role Admin — khuyên dùng):** Đăng nhập tài khoản `admin` → vào tab **Đội ngũ** → chọn **Đăng ký khuôn mặt + Xác thực CCCD** (Bước 1 chụp mặt trước CCCD, Bước 2 thu thập 60 mẫu với Tấm 1 đủ ngũ quan → hệ thống tự làm sạch & train lại AI). Ngoài ra có sẵn nút **Nhận diện khuôn mặt AI** và **Làm sạch & Train AI** ngay trên màn hình này.
* **Trên Laptop:** Nhấp đúp **`run_register_face.bat`** rồi nhập ID tài xế.

---

## 7. Bước 6 — Chạy kiểm thử tự động trước khi đẩy code lên GitHub

Mỗi khi sửa code xong, hãy chạy 2 lệnh kiểm thử này để đảm bảo không làm hỏng chức năng cũ và GitHub Actions CI/CD luôn xanh:

```powershell
# 1. Kiểm thử Backend Python (hiện 70/70 passed)
.\venv\Scripts\python.exe -m pytest -q --tb=short

# 2. Kiểm thử Mobile App (hiện 4/4 passed)
cd mobile
npm test
cd ..
```

Quy trình đẩy code an toàn cho thành viên:
```powershell
git pull origin main
git status                  # Kiểm tra chắc chắn KHÔNG có file .env trong danh sách
git add <các_file_đã_sửa>
git commit -m "mo ta ngan gon thay doi"
git push origin main
```

---

## 8. Xử lý các lỗi thường gặp (Troubleshooting)

| Lỗi gặp phải | Nguyên nhân | Cách xử lý |
|---|---|---|
| Cài `mediapipe` hoặc `dlib-bin` bị lỗi build | Máy đang dùng Python 3.12 / 3.13 / 3.14 | Gỡ `venv`, cài **Python 3.11 (64-bit)** và tạo lại bằng `py -3.11 -m venv venv` |
| PowerShell báo `running scripts is disabled` | Chính sách ExecutionPolicy của Windows | Chạy `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` hoặc chạy trực tiếp `.\venv\Scripts\python.exe ...` |
| App trên điện thoại báo *"Không kết nối được máy chủ"* | Khác mạng Wi-Fi, sai IP LAN hoặc Windows Firewall chặn cổng 5000 | 1) Kiểm tra cùng Wi-Fi & đúng IP từ `ipconfig`<br>2) Mở Firewall cổng `5000` (hoặc đổi Server URL sang `https://dacn1-backend.onrender.com`) |
| `Database Pool Error` khi chạy Backend | Thiếu file `.env` hoặc sai `DATABASE_URL` | Kiểm tra file `DACN1\.env` đã đặt đúng thư mục gốc và có mạng Internet để nối Supabase |
| Expo báo lỗi thiếu module sau khi `git pull` | Nhóm vừa cài thêm thư viện mới (vd: `expo-location`) | Chạy lại `cd mobile && npm install` rồi khởi động lại `run_expo.bat` |
| Không nghe tiếng cảnh báo trên iPhone | Điện thoại đang gạt công tắc Im lặng (Silent mode) | Tắt chế độ im lặng và tăng âm lượng media |
| Gọi Backend Render lần đầu bị chậm (~30–50s) | Render gói Free tự ngủ sau 15 phút không có truy cập | Chờ 30–50 giây rồi bấm **Kiểm tra (Ping)** lại, sau đó sẽ chạy nhanh bình thường |
| `pytest` báo `ModuleNotFoundError` | Chạy `pytest` trần không qua `python -m` | Chạy đúng lệnh `.\venv\Scripts\python.exe -m pytest -q --tb=short` |
