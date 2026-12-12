"""AI provider setup, status check, and configuration."""
from __future__ import annotations
import asyncio
from pathlib import Path

import httpx
from dotenv import dotenv_values, set_key

ENV_PATH = Path(__file__).parent / ".env"

PROVIDERS: dict[str, dict] = {
    "ollama": {
        "name": "Ollama",
        "tag": "yerel · ücretsiz",
        "free": True,
        "local": True,
        "description": "Bilgisayarında çalışır, internet gerekmez",
        "key_env": None,
        "key_url": None,
        "steps": [
            "https://ollama.com adresinden indir ve kur",
            "ollama pull nemotron-3.5-bolt  → model indir",
            "ollama serve  → servisi başlat",
        ],
        "models_available": [
            "nemotron-3.5-bolt", "llama3.2", "llama3.2:1b",
            "mistral", "codellama", "phi3", "gemma3",
        ],
        "docs_url": "https://ollama.com",
    },
    "groq": {
        "name": "Groq",
        "tag": "bulut · ücretsiz",
        "free": True,
        "local": False,
        "description": "Dakikada 30 istek ücretsiz, Llama 3.3 70B",
        "key_env": "GROQ_API_KEY",
        "key_url": "https://console.groq.com/keys",
        "steps": [
            "https://console.groq.com/keys adresine git",
            "Hesap oluştur (ücretsiz)",
            'Create API Key → adı ver → kopyala',
            "Key'i aşağıya yapıştır ve Kaydet'e bas",
        ],
        "models_available": [
            "llama-3.3-70b-versatile", "llama-3.1-8b-instant",
            "mixtral-8x7b-32768", "gemma2-9b-it",
        ],
        "docs_url": "https://console.groq.com",
    },
    "openai": {
        "name": "OpenAI / Codex",
        "tag": "bulut · ücretli",
        "free": False,
        "local": False,
        "description": "GPT-4o, o3-mini, Codex modelleri",
        "key_env": "OPENAI_API_KEY",
        "key_url": "https://platform.openai.com/api-keys",
        "steps": [
            "https://platform.openai.com/api-keys adresine git",
            "Create new secret key",
            "Key'i kopyala ve aşağıya yapıştır",
        ],
        "models_available": ["gpt-4o-mini", "gpt-4o", "o3-mini", "o1-mini"],
        "docs_url": "https://platform.openai.com",
    },
    "grok": {
        "name": "xAI Grok",
        "tag": "bulut · ücretli",
        "free": False,
        "local": False,
        "description": "xAI'nin Grok 3 modelleri",
        "key_env": "XAI_API_KEY",
        "key_url": "https://console.x.ai",
        "steps": [
            "https://console.x.ai adresine git",
            "API Keys → Create API Key",
            "Key'i kopyala ve aşağıya yapıştır",
        ],
        "models_available": ["grok-3-mini", "grok-3", "grok-2"],
        "docs_url": "https://console.x.ai",
    },
    "gemini": {
        "name": "Google Gemini",
        "tag": "bulut · ücretsiz katman",
        "free": True,
        "local": False,
        "description": "Gemini 2.0 Flash, ücretsiz katman mevcut",
        "key_env": "GEMINI_API_KEY",
        "key_url": "https://aistudio.google.com/apikey",
        "steps": [
            "https://aistudio.google.com/apikey adresine git",
            "Create API key (ücretsiz, Google hesabı yeterli)",
            "Key'i kopyala ve aşağıya yapıştır",
        ],
        "models_available": [
            "gemini-2.0-flash-exp", "gemini-1.5-flash", "gemini-1.5-pro",
        ],
        "docs_url": "https://ai.google.dev",
    },
    "claude": {
        "name": "Anthropic Claude",
        "tag": "bulut · ücretli",
        "free": False,
        "local": False,
        "description": "Claude Haiku (hızlı/ucuz) · Sonnet · Opus",
        "key_env": "ANTHROPIC_API_KEY",
        "key_url": "https://console.anthropic.com",
        "steps": [
            "https://console.anthropic.com adresine git",
            "API Keys → Create Key",
            "Key'i kopyala ve aşağıya yapıştır",
        ],
        "models_available": [
            "claude-haiku-4-5-20251001", "claude-sonnet-4-6", "claude-opus-4-7",
        ],
        "docs_url": "https://console.anthropic.com",
    },
}


async def _check_ollama() -> dict:
    try:
        async with httpx.AsyncClient(timeout=2.0) as c:
            r = await c.get("http://localhost:11434/api/tags")
            if r.status_code == 200:
                models = [m["name"] for m in r.json().get("models", [])]
                return {"running": True, "models": models}
    except Exception:
        pass
    return {"running": False, "models": []}


def _env_keys() -> dict[str, str]:
    if not ENV_PATH.exists():
        return {}
    return dict(dotenv_values(ENV_PATH))


async def get_status(name: str) -> dict:
    info = PROVIDERS.get(name)
    if not info:
        return {"error": f"Bilinmeyen provider: {name}"}

    result = {k: v for k, v in info.items()}

    if info["local"]:
        ol = await _check_ollama()
        result["configured"] = ol["running"]
        result["installed_models"] = ol["models"]
        result["status"] = "calisıyor" if ol["running"] else "kurulu-degil"
    else:
        keys = _env_keys()
        key = keys.get(info["key_env"] or "", "")
        result["configured"] = bool(key)
        result["key_set"] = bool(key)
        result["key_preview"] = f"{key[:8]}..." if len(key) > 8 else ("***" if key else None)
        result["status"] = "hazir" if key else "key-yok"

    return result


async def get_all_status() -> list[dict]:
    items = await asyncio.gather(*[get_status(n) for n in PROVIDERS])
    for i, item in enumerate(items):
        item["id"] = list(PROVIDERS.keys())[i]
    return list(items)


def save_key(name: str, key: str) -> dict:
    info = PROVIDERS.get(name)
    if not info:
        return {"ok": False, "error": "Bilinmeyen provider"}
    if not info.get("key_env"):
        return {"ok": False, "error": "Bu provider API key gerektirmez"}
    if not key.strip():
        return {"ok": False, "error": "Key boş olamaz"}

    if not ENV_PATH.exists():
        ENV_PATH.write_text("")

    set_key(str(ENV_PATH), info["key_env"], key.strip())
    return {"ok": True, "env_var": info["key_env"], "provider": name}


async def pull_model(model: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=5.0) as c:
            r = await c.post(
                "http://localhost:11434/api/pull",
                json={"name": model, "stream": False},
                timeout=600.0,
            )
            return {"ok": r.status_code == 200}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
