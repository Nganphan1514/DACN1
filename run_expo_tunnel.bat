@echo off
chcp 65001 >nul
title DACN1 V3 - Expo Mobile App (Tunnel)
cd /d "%~dp0mobile"

echo ========================================================
echo   DACN1 V3.0 - EXPO MOBILE APP (TUNNEL MODE)
echo ========================================================
echo.
echo [INFO] Mo Expo Go tren dien thoai va quet ma QR ben duoi.
echo [INFO] Server URL nhap trong App: http://192.168.1.13:5000
echo.

call npx expo start --tunnel

echo.
pause
