@echo off
chcp 65001 >nul
title DACN1 V3 - Nhan dien khuon mat ^& Giam sat tai xe AI
cd /d "%~dp0"

echo ========================================================
echo   DACN1 V3.0 - KHOI CHAY NHAN DIEN KHUON MAT ^& AI CAMERA
echo ========================================================
echo.

if not exist "venv\Scripts\python.exe" (
    echo [LOI] Khong tim thay moi truong ao venv\Scripts\python.exe
    echo Hay tao venv hoac kiem tra lai duong dan du an.
    pause
    exit /b 1
)

if not exist ".env" (
    echo [CANH BAO] Khong tim thay file .env trong thu muc du an.
    echo Chuong trinh co the khong ket noi duoc CSDL Supabase.
    echo.
)

echo [INFO] Bat dau luong camera AI: Nhan dien khuon mat tai xe ^& Giam sat buon ngu.
echo [INFO] Phim dieu khien tren cua so Camera:
echo        - Phim 1 : Tam dung xe (tam ngung nhan dien ^& canh bao)
echo        - Phim 2 : Xe chay lai (hieu chuan mat ^& xac thuc lai tai xe)
echo        - Phim Q : Thoat chuong trinh
echo [INFO] Nen chay run_web.bat truoc de day canh bao realtime len Web/App.
echo.

set PYTHONPATH=%~dp0
set PYTHONUNBUFFERED=1
"venv\Scripts\python.exe" -u main.py

echo.
echo [INFO] Chuong trinh nhan dien khuon mat da dung.
pause
