#!/usr/bin/env bash
# macOS build script — produces dist/AIchatBox.app
set -e

pip install pyinstaller pywebview -q

pyinstaller \
  --name "AIchatBox" \
  --onefile \
  --windowed \
  --add-data "static:static" \
  --add-data ".env.example:." \
  --hidden-import "webview.platforms.cocoa" \
  --collect-all "webview" \
  app.py

echo ""
echo "Build complete: dist/AIchatBox (macOS app bundle)"
