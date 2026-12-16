FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Ho_Chi_Minh

WORKDIR /app

# Cai thu vien he thong toi thieu: font Unicode (xuat PDF tieng Viet co dau) + OpenCV headless + libpq
RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-dejavu-core \
    libglib2.0-0 \
    libgl1 \
    libpq5 \
    tzdata \
    && rm -rf /var/lib/apt/lists/*

# Cai dat Python dependencies rieng cho Backend Web/API (nhe, build nhanh)
COPY requirements-web.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements-web.txt

# Copy ma nguon can thiet cho Backend API, Face Embedding 128D & Mobile Backup AI Monitor
COPY alerts/snapshot.py ./alerts/snapshot.py
COPY backend/ ./backend/
COPY config/ ./config/
COPY core/ ./core/
COPY database/ ./database/
COPY detection/ ./detection/
COPY model/drowsy_model.pkl ./model/drowsy_model.pkl
COPY model/scaler.pkl ./model/scaler.pkl
COPY model/model_meta.json ./model/model_meta.json
COPY services/ ./services/
COPY face_auth/embedding_service.py ./face_auth/embedding_service.py
COPY face_auth/recognize_driver.py ./face_auth/recognize_driver.py
COPY face_auth/face_pipeline.py ./face_auth/face_pipeline.py

# Tao cac thu muc du lieu mount volume
RUN mkdir -p /app/snapshots /app/exports /app/logs

EXPOSE 5000

# Dung gevent async worker (--worker-connections 1000) de khong bi nghen thread khi nhieu Admin mo SSE dong thoi
# Ho tro $PORT dong cua Render / Railway va mac dinh 5000 khi chay Docker local
CMD ["sh", "-c", "gunicorn --workers 1 --worker-class gevent --worker-connections 1000 --timeout 120 --bind 0.0.0.0:${PORT:-5000} backend.app:app"]
