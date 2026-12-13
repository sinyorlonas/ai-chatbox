@echo off
chcp 65001 >nul
title AI ChatBox

echo.
echo  ◈ AI ChatBox Baslatiliyor...
echo  ─────────────────────────────
echo.

:: ── 1. Python kontrolü ───────────────────────────────────────────────────
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo  [!] Python bulunamadi. Kuruluyor...
    echo.
    winget install --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
    if %errorlevel% neq 0 (
        echo  [HATA] winget ile Python kurulamadi.
        echo  Lutfen https://python.org/downloads adresinden manuel kurun.
        pause
        exit /b 1
    )
    echo.
    echo  [OK] Python kuruldu. PATH yenileniyor...
    :: Refresh PATH in this session
    for /f "tokens=*" %%i in ('where python 2^>nul') do set PYTHON=%%i
    if not defined PYTHON (
        echo  [!] Terminali kapatip baslat.bat'i tekrar calistirin.
        pause
        exit /b 1
    )
)

:: ── 2. pip paketleri ─────────────────────────────────────────────────────
echo  [*] Bagimliliklar kontrol ediliyor...
python -c "import fastapi, uvicorn, httpx, dotenv, webview" >nul 2>&1
if %errorlevel% neq 0 (
    echo  [*] Paketler yukleniyor...
    python -m pip install -r requirements.txt -q --disable-pip-version-check
    if %errorlevel% neq 0 (
        echo  [HATA] Paket kurulumu basarisiz.
        pause
        exit /b 1
    )
    echo  [OK] Paketler hazir.
)

:: ── 3. .env olustur (yoksa) ───────────────────────────────────────────────
if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
    )
)

:: ── 4. Uygulamayı başlat ──────────────────────────────────────────────────
echo  [OK] Uygulama baslatiliyor...
echo.
python app.py

if %errorlevel% neq 0 (
    echo.
    echo  [HATA] Uygulama beklenmedik sekilde kapandi.
    pause
)
