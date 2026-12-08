@echo off
chcp 65001 >nul
title ReplikAI Türkçe Yama Stüdyosu
cd /d "%~dp0"

echo ============================================================
echo   ReplikAI Türkçe Yama Stüdyosu Baslatiliyor...
echo   %%0 FPS Kaybi - %%0 API Token - %%100 Yerel Acik Kaynak
echo ============================================================

if exist "..\Proje\.venv\Scripts\python.exe" (
    "..\Proje\.venv\Scripts\python.exe" main.py
) else if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py
) else (
    python main.py
)

if errorlevel 1 (
    echo.
    echo [HATA] Uygulama beklenmedik bir kodla kapandi.
    pause
)
