@echo off
REM Windows build script — produces dist\AIchatBox.exe
pip install pyinstaller pywebview pywin32 -q

pyinstaller ^
  --name "AIchatBox" ^
  --onefile ^
  --windowed ^
  --add-data "static;static" ^
  --add-data ".env.example;." ^
  --hidden-import "webview.platforms.winforms" ^
  --hidden-import "clr" ^
  --collect-all "webview" ^
  app.py

echo.
echo Build complete: dist\AIchatBox.exe
pause
