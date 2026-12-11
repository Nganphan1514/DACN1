@echo off
chcp 65001 >nul
title DACN1 V3 - Thu thap Du lieu CSV Ngu gat (v2)
cd /d "%~dp0"

echo ========================================================
echo   DACN1 V3.0 - THU THAP DU LIEU DAC TRUNG KHUON MAT (CSV)
echo ========================================================
echo.

if not exist "venv\Scripts\python.exe" (
    echo [LOI] Khong tim thay moi truong ao venv\Scripts\python.exe
    pause
    exit /b 1
)

echo [INFO] Phim dieu khien tren cua so Camera:
echo        - Phim 0 / A : Bat/tat ghi nhan TINH TAO
echo        - Phim 1 / Y : Bat/tat ghi nhan MET MOI / NGAP
echo        - Phim 2 / D : Bat/tat ghi nhan BUON NGU / NGU GAT
echo        - Phim SPACE : Tam dung ghi
echo        - Phim R     : Hieu chuan mat lai (khi doi nguoi)
echo        - Phim Q     : Luu va thoat
echo.

set PYTHONPATH=%~dp0
set PYTHONUNBUFFERED=1
"venv\Scripts\python.exe" -u ai\collect_dataset.py

echo.
echo [INFO] Chuong trinh thu thap du lieu da dung.
pause
