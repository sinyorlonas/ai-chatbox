"""AI ChatBox — cross-platform desktop launcher (pywebview)"""
import sys
import socket
import threading
import time
import urllib.request
from pathlib import Path

# When frozen by PyInstaller, resources live under sys._MEIPASS
BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
sys.path.insert(0, str(BASE))

SPLASH_HTML = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    background: #0d0d0d;
    color: #c9d1d9;
    font-family: 'Cascadia Code', 'Fira Code', monospace;
    display: flex; flex-direction: column;
    align-items: center; justify-content: center;
    height: 100vh; gap: 24px;
  }
  .logo { font-size: 2rem; color: #58a6ff; letter-spacing: 2px; }
  .sub  { font-size: 0.85rem; color: #8b949e; }
  .bar  {
    width: 240px; height: 3px; background: #161b22;
    border-radius: 2px; overflow: hidden;
  }
  .fill {
    height: 100%; background: #58a6ff;
    animation: pulse 1.4s ease-in-out infinite;
  }
  @keyframes pulse {
    0%,100% { opacity: .3; transform: scaleX(.3); transform-origin: left; }
    50%      { opacity: 1;  transform: scaleX(1); }
  }
</style>
</head>
<body>
  <div class="logo">AI ChatBox</div>
  <div class="bar"><div class="fill"></div></div>
  <div class="sub">Sunucu başlatılıyor…</div>
</body>
</html>"""


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("0.0.0.0", 0))
        return s.getsockname()[1]


def _run_server(port: int) -> None:
    import uvicorn
    import main as _main
    _main._server_port = port          # make port visible to /api/network
    uvicorn.run(_main.app, host="0.0.0.0", port=port, log_level="warning")


def _wait_ready(port: int, timeout: float = 25.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/providers", timeout=1
            )
            return True
        except Exception:
            time.sleep(0.3)
    return False


def _navigate(window, port: int) -> None:
    if _wait_ready(port):
        from network import get_lan_ip
        lan = get_lan_ip()
        # Update title to show LAN address
        window.set_title(f"AI ChatBox  —  LAN: {lan}:{port}")
        window.load_url(f"http://127.0.0.1:{port}")
    else:
        window.load_html(
            "<body style='background:#0d0d0d;color:#f85149;font-family:monospace;"
            "display:flex;align-items:center;justify-content:center;height:100vh'>"
            "<h2>Sunucu başlatılamadı. Terminalde python main.py komutunu çalıştırın.</h2>"
            "</body>"
        )


if __name__ == "__main__":
    import webview  # noqa: E402  (pywebview)

    port = _free_port()

    server_thread = threading.Thread(target=_run_server, args=(port,), daemon=True)
    server_thread.start()

    window = webview.create_window(
        title="AI ChatBox",
        html=SPLASH_HTML,
        width=1340,
        height=840,
        min_size=(900, 620),
    )

    webview.start(
        func=_navigate,
        args=(window, port),
        debug=False,
    )
