#!/bin/bash
# macOS: çift tıkla çalıştır (chmod +x baslat.command yapılmış olmalı)
cd "$(dirname "$0")"

echo ""
echo " ◈ AI ChatBox Başlatılıyor..."
echo " ─────────────────────────────"
echo ""

# ── 1. Python kontrolü ───────────────────────────────────────────────────
if ! command -v python3 &>/dev/null; then
    echo " [!] Python3 bulunamadı. Homebrew ile kuruluyor..."
    if ! command -v brew &>/dev/null; then
        echo " [!] Homebrew bulunamadı. Kuruluyor..."
        /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    fi
    brew install python
fi

PYTHON=python3

# ── 2. pip paketleri ─────────────────────────────────────────────────────
$PYTHON -c "import fastapi, uvicorn, httpx, dotenv, webview" 2>/dev/null
if [ $? -ne 0 ]; then
    echo " [*] Paketler yükleniyor..."
    $PYTHON -m pip install -r requirements.txt -q
fi

# ── 3. .env oluştur ───────────────────────────────────────────────────────
[ ! -f .env ] && [ -f .env.example ] && cp .env.example .env

# ── 4. Başlat ─────────────────────────────────────────────────────────────
echo " [OK] Uygulama başlatılıyor..."
$PYTHON app.py
