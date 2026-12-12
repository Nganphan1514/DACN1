@echo off
title DACN1 - Review & Lam sach Dataset AI
cd /d "%~dp0"
echo ========================================================
echo   CONG CU REVIEW & LAM SACH DATASET AI (DACN1)
echo ========================================================
echo.
echo 1. Xem bao cao kiem dinh + xuat HTML (exports\dataset_review_report.html)
echo 2. Review tuong tac tung mau loi (Xoa / Doi nhan / Giu lai)
echo 3. Tu dong backup va lam sach toan bo mau loi
echo.
set /p choice="Chon che do [1/2/3] (mac dinh 1): "
if "%choice%"=="" set choice=1

if "%choice%"=="1" (
    .\venv\Scripts\python.exe ai\review_dataset.py
    start "" "exports\dataset_review_report.html"
) else if "%choice%"=="2" (
    .\venv\Scripts\python.exe ai\review_dataset.py --interactive
) else if "%choice%"=="3" (
    .\venv\Scripts\python.exe ai\review_dataset.py --clean
    start "" "exports\dataset_review_report.html"
) else (
    echo Lua chon khong hop le.
)
pause
