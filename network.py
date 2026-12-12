"""Network helpers — LAN IP detection and optional ngrok tunnel."""
from __future__ import annotations
import socket


def get_lan_ip() -> str:
    """Return the machine's LAN IPv4 address (best-effort)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


# ── optional ngrok tunnel ─────────────────────────────────────────────────────

_tunnel_url: str | None = None


def start_ngrok(port: int) -> dict:
    """Start an ngrok HTTP tunnel. Returns {"url": ..., "ok": True} or {"ok": False, ...}."""
    global _tunnel_url
    if _tunnel_url:
        return {"ok": True, "url": _tunnel_url}
    try:
        from pyngrok import ngrok  # type: ignore
        tunnel = ngrok.connect(port, "http")
        _tunnel_url = tunnel.public_url
        return {"ok": True, "url": _tunnel_url}
    except ImportError:
        return {"ok": False, "error": "pyngrok kurulu değil — pip install pyngrok"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def stop_ngrok() -> None:
    global _tunnel_url
    try:
        from pyngrok import ngrok  # type: ignore
        ngrok.disconnect(_tunnel_url)
        ngrok.kill()
    except Exception:
        pass
    _tunnel_url = None


def ngrok_url() -> str | None:
    return _tunnel_url
