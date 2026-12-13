"""Auto-installer: Ollama detection, download, install, model pull."""
from __future__ import annotations
import asyncio
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import AsyncGenerator

OLLAMA_WIN_URL = "https://ollama.com/download/OllamaSetup.exe"
OLLAMA_MAC_URL = "https://ollama.com/download/Ollama-darwin.zip"
DEFAULT_MODEL   = "llama3.2:1b"   # ~700 MB, hızlı


# ── Detection ──────────────────────────────────────────────────────────────

def ollama_binary_exists() -> bool:
    return shutil.which("ollama") is not None


def ollama_service_running() -> bool:
    try:
        import httpx
        r = httpx.get("http://localhost:11434/api/tags", timeout=2.0)
        return r.status_code == 200
    except Exception:
        return False


def any_api_key_set() -> bool:
    from dotenv import dotenv_values
    env_path = Path(__file__).parent / ".env"
    if not env_path.exists():
        return False
    keys = dotenv_values(env_path)
    for k in ("GROQ_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY",
              "GEMINI_API_KEY", "XAI_API_KEY"):
        if keys.get(k, "").strip():
            return True
    return False


def needs_first_run() -> bool:
    """True if no AI is reachable on startup."""
    return not ollama_service_running() and not any_api_key_set()


# ── Helpers ────────────────────────────────────────────────────────────────

def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


# ── Ollama install ──────────────────────────────────────────────────────────

async def install_ollama_stream() -> AsyncGenerator[dict, None]:
    """Yield progress events while installing Ollama."""
    system = platform.system()

    if ollama_binary_exists():
        yield {"step": "binary", "status": "ok", "msg": "Ollama zaten kurulu"}
    else:
        # ── Windows ──
        if system == "Windows":
            # Try winget first (fast, no download needed)
            yield {"step": "binary", "status": "progress", "msg": "winget ile kuruluyor…"}
            r = _run(["winget", "install", "--id", "Ollama.Ollama",
                      "--silent", "--accept-package-agreements",
                      "--accept-source-agreements"])
            if r.returncode == 0:
                yield {"step": "binary", "status": "ok", "msg": "winget kurulumu tamamlandı"}
            else:
                # Fallback: download installer
                yield {"step": "binary", "status": "progress",
                       "msg": f"Yükleyici indiriliyor… ({OLLAMA_WIN_URL})"}
                try:
                    tmp = Path(tempfile.gettempdir()) / "OllamaSetup.exe"
                    await asyncio.to_thread(_download, OLLAMA_WIN_URL, tmp)
                    yield {"step": "binary", "status": "progress", "msg": "Yükleyici çalıştırılıyor…"}
                    r2 = _run([str(tmp), "/S"])   # silent install
                    if r2.returncode == 0:
                        yield {"step": "binary", "status": "ok", "msg": "Kurulum tamamlandı"}
                    else:
                        yield {"step": "binary", "status": "error",
                               "msg": f"Kurulum başarısız: {r2.stderr[:200]}"}
                        return
                except Exception as exc:
                    yield {"step": "binary", "status": "error", "msg": str(exc)}
                    return

        # ── macOS ──
        elif system == "Darwin":
            yield {"step": "binary", "status": "progress", "msg": "brew ile kuruluyor…"}
            r = _run(["brew", "install", "ollama"])
            if r.returncode == 0:
                yield {"step": "binary", "status": "ok", "msg": "brew kurulumu tamamlandı"}
            else:
                yield {"step": "binary", "status": "error",
                       "msg": "brew bulunamadı. https://brew.sh adresinden Homebrew kurun."}
                return
        else:
            yield {"step": "binary", "status": "error",
                   "msg": f"{system} otomatik kurulum desteklenmiyor."}
            return

    # ── Start service ──────────────────────────────────────────────────────
    if not ollama_service_running():
        yield {"step": "service", "status": "progress", "msg": "Ollama servisi başlatılıyor…"}
        try:
            if platform.system() == "Windows":
                subprocess.Popen(["ollama", "serve"],
                                 creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                subprocess.Popen(["ollama", "serve"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            # Wait up to 10s for service
            for _ in range(20):
                await asyncio.sleep(0.5)
                if ollama_service_running():
                    break
            if ollama_service_running():
                yield {"step": "service", "status": "ok", "msg": "Servis çalışıyor"}
            else:
                yield {"step": "service", "status": "error",
                       "msg": "Servis başlatılamadı — ollama serve komutunu manuel çalıştırın"}
                return
        except FileNotFoundError:
            yield {"step": "service", "status": "error",
                   "msg": "ollama komutu bulunamadı — PATH'i kontrol edin veya yeniden başlatın"}
            return
    else:
        yield {"step": "service", "status": "ok", "msg": "Servis zaten çalışıyor"}

    yield {"step": "done", "status": "ok", "msg": "Ollama hazır"}


async def pull_model_stream(model: str = DEFAULT_MODEL) -> AsyncGenerator[dict, None]:
    """Yield progress while pulling a model via ollama CLI."""
    yield {"step": "pull", "status": "progress", "msg": f"{model} indiriliyor…"}
    try:
        import httpx
        async with httpx.AsyncClient(timeout=None) as c:
            async with c.stream(
                "POST",
                "http://localhost:11434/api/pull",
                json={"name": model},
            ) as resp:
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        d = json.loads(line)
                    except Exception:
                        continue
                    status = d.get("status", "")
                    total    = d.get("total", 0)
                    completed = d.get("completed", 0)
                    pct = int(completed / total * 100) if total else 0
                    if d.get("status") == "success":
                        yield {"step": "pull", "status": "ok",
                               "msg": f"{model} hazır!"}
                        return
                    else:
                        msg = f"{status}" + (f" — %{pct}" if pct else "")
                        yield {"step": "pull", "status": "progress", "msg": msg}
    except Exception as exc:
        yield {"step": "pull", "status": "error", "msg": str(exc)}


# ── File download helper ────────────────────────────────────────────────────

def _download(url: str, dest: Path) -> None:
    urllib.request.urlretrieve(url, dest)
