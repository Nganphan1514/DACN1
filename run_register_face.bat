@echo off
chcp 65001 >nul
title DACN1 V3 - Dang ky Khuon mat Tai xe
cd /d "%~dp0"

echo ========================================================
echo   DACN1 V3.0 - DANG KY KHUON MAT TAI XE (LBPH)
echo ========================================================
echo.
echo [INFO] Nhap ID tai xe (VD: 1 = Nguyen Van An, 2 = Tran Van Binh, 5 = Hoang Gia Bao, 6 = ngocvoo).
echo [INFO] Tren cua so Camera: nhan phim S de chup (du 60 anh tu dong luu), phim Q de thoat.
echo.

set PYTHONPATH=%~dp0
set PYTHONUNBUFFERED=1
"venv\Scripts\python.exe" -u face_auth\register_face.py

echo.
echo [INFO] Hoan tat dang ky khuon mat.
pause
