"""
AI provider implementations with auto-fallback routing.
Priority order: Ollama → Groq → OpenAI → xAI → Gemini → Claude
"""
from __future__ import annotations
import os
import json
import asyncio
import time
from typing import AsyncGenerator
from abc import ABC, abstractmethod

import httpx
from dotenv import load_dotenv

load_dotenv()


class BaseProvider(ABC):
    def __init__(self, name: str, display_name: str, priority: int, model: str):
        self.name = name
        self.display_name = display_name
        self.priority = priority
        self.model = model
        self.available = False
        self.rate_limited = False
        self._rate_limit_until: float = 0

    @property
    def is_usable(self) -> bool:
        if self.rate_limited:
            if time.time() >= self._rate_limit_until:
                self.rate_limited = False
            else:
                return False
        return self.available

    def mark_rate_limited(self, seconds: int = 60) -> None:
        self.rate_limited = True
        self._rate_limit_until = time.time() + seconds

    @abstractmethod
    async def check_available(self) -> bool: ...

    @abstractmethod
    async def stream(self, messages: list[dict]) -> AsyncGenerator[str, None]: ...

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "display_name": self.display_name,
            "model": self.model,
            "available": self.available,
            "rate_limited": self.rate_limited,
            "usable": self.is_usable,
        }


# ─────────────────────────── Ollama (local, free) ───────────────────────────

class OllamaProvider(BaseProvider):
    def __init__(self):
        self.base_url = os.getenv("OLLAMA_URL", "http://localhost:11434")
        model = os.getenv("OLLAMA_MODEL", "nemotron-3.5-bolt:latest")
        super().__init__("ollama", "Ollama", 1, model)

    async def check_available(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3.0) as c:
                r = await c.get(f"{self.base_url}/api/tags")
                self.available = r.status_code == 200
        except Exception:
            self.available = False
        return self.available

    async def stream(self, messages: list[dict]) -> AsyncGenerator[str, None]:
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, read=180.0)) as c:
            async with c.stream(
                "POST",
                f"{self.base_url}/api/chat",
                json={"model": self.model, "messages": messages, "stream": True},
            ) as r:
                if r.status_code != 200:
                    raise RuntimeError(f"Ollama HTTP {r.status_code}")
                async for line in r.aiter_lines():
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                        content = data.get("message", {}).get("content", "")
                        if content:
                            yield content
                        if data.get("done"):
                            break
                    except json.JSONDecodeError:
                        continue


# ───────────────────────── OpenAI-compatible base ───────────────────────────

class _OpenAICompat(BaseProvider):
    def __init__(self, name, display_name, priority, model, base_url, api_key):
        super().__init__(name, display_name, priority, model)
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    async def check_available(self) -> bool:
        self.available = bool(self.api_key)
        return self.available

    async def stream(self, messages: list[dict]) -> AsyncGenerator[str, None]:
        if not self.api_key:
            raise RuntimeError(f"{self.name}: API key not configured")
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, read=180.0)) as c:
            async with c.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers=headers,
                json={"model": self.model, "messages": messages, "stream": True},
            ) as r:
                if r.status_code == 429:
                    self.mark_rate_limited(60)
                    raise RuntimeError(f"{self.name}: rate limited (429)")
                if r.status_code not in (200, 201):
                    raise RuntimeError(f"{self.name}: HTTP {r.status_code}")
                async for line in r.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    payload = line[6:].strip()
                    if payload == "[DONE]":
                        break
                    try:
                        data = json.loads(payload)
                        text = data["choices"][0]["delta"].get("content") or ""
                        if text:
                            yield text
                    except (json.JSONDecodeError, KeyError, IndexError):
                        continue


class GroqProvider(_OpenAICompat):
    def __init__(self):
        super().__init__(
            "groq", "Groq", 2,
            os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
            "https://api.groq.com/openai/v1",
            os.getenv("GROQ_API_KEY"),
        )


class OpenAIProvider(_OpenAICompat):
    def __init__(self):
        super().__init__(
            "openai", "OpenAI", 3,
            os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            "https://api.openai.com/v1",
            os.getenv("OPENAI_API_KEY"),
        )


class XAIProvider(_OpenAICompat):
    def __init__(self):
        super().__init__(
            "grok", "xAI Grok", 4,
            os.getenv("XAI_MODEL", "grok-3-mini"),
            "https://api.x.ai/v1",
            os.getenv("XAI_API_KEY"),
        )


# ─────────────────────────── Google Gemini ──────────────────────────────────

class GeminiProvider(BaseProvider):
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash-exp")
        super().__init__("gemini", "Gemini", 5, model)

    async def check_available(self) -> bool:
        self.available = bool(self.api_key)
        return self.available

    async def stream(self, messages: list[dict]) -> AsyncGenerator[str, None]:
        if not self.api_key:
            raise RuntimeError("Gemini: API key not configured")
        contents = [
            {"role": "user" if m["role"] == "user" else "model",
             "parts": [{"text": m["content"]}]}
            for m in messages
        ]
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:streamGenerateContent?key={self.api_key}&alt=sse"
        )
        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, read=180.0)) as c:
            async with c.stream("POST", url, json={"contents": contents}) as r:
                if r.status_code == 429:
                    self.mark_rate_limited(60)
                    raise RuntimeError("Gemini: rate limited (429)")
                if r.status_code != 200:
                    raise RuntimeError(f"Gemini: HTTP {r.status_code}")
                async for line in r.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    try:
                        data = json.loads(line[6:])
                        for part in data["candidates"][0]["content"]["parts"]:
                            if "text" in part:
                                yield part["text"]
                    except (json.JSONDecodeError, KeyError, IndexError):
                        continue


# ─────────────────────────── Anthropic Claude ───────────────────────────────

class AnthropicProvider(BaseProvider):
    def __init__(self):
        self.api_key = os.getenv("ANTHROPIC_API_KEY")
        model = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")
        super().__init__("claude", "Claude", 6, model)

    async def check_available(self) -> bool:
        self.available = bool(self.api_key)
        return self.available

    async def stream(self, messages: list[dict]) -> AsyncGenerator[str, None]:
        if not self.api_key:
            raise RuntimeError("Claude: API key not configured")
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, read=180.0)) as c:
            async with c.stream(
                "POST",
                "https://api.anthropic.com/v1/messages",
                headers=headers,
                json={
                    "model": self.model,
                    "messages": messages,
                    "max_tokens": 4096,
                    "stream": True,
                },
            ) as r:
                if r.status_code == 429:
                    self.mark_rate_limited(60)
                    raise RuntimeError("Claude: rate limited (429)")
                if r.status_code != 200:
                    raise RuntimeError(f"Claude: HTTP {r.status_code}")
                async for line in r.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    try:
                        data = json.loads(line[6:])
                        if data.get("type") == "content_block_delta":
                            text = data.get("delta", {}).get("text", "")
                            if text:
                                yield text
                    except (json.JSONDecodeError, KeyError):
                        continue


# ─────────────────────────── Router ─────────────────────────────────────────

class ProviderRouter:
    def __init__(self):
        self._providers: list[BaseProvider] = [
            OllamaProvider(),
            GroqProvider(),
            OpenAIProvider(),
            XAIProvider(),
            GeminiProvider(),
            AnthropicProvider(),
        ]
        self.current: BaseProvider | None = None

    async def initialize(self) -> None:
        await asyncio.gather(*[p.check_available() for p in self._providers])
        for p in self._usable():
            self.current = p
            break

    def _usable(self) -> list[BaseProvider]:
        return sorted(
            (p for p in self._providers if p.is_usable),
            key=lambda p: p.priority,
        )

    def get_status(self) -> dict:
        return {
            "current": self.current.name if self.current else None,
            "providers": [p.to_dict() for p in self._providers],
        }

    async def stream_chat(self, messages: list[dict]) -> AsyncGenerator[dict, None]:
        usable = self._usable()
        if not usable:
            await asyncio.gather(*[p.check_available() for p in self._providers])
            usable = self._usable()

        if not usable:
            yield {"type": "text", "text": "No AI providers available. Add API keys to .env"}
            yield {"type": "done"}
            return

        for provider in usable:
            if provider is not self.current:
                yield {
                    "type": "provider_switch",
                    "from": self.current.name if self.current else None,
                    "to": provider.name,
                    "display": provider.display_name,
                }
                self.current = provider

            try:
                async for chunk in provider.stream(messages):
                    yield {"type": "text", "text": chunk}
                yield {"type": "done"}
                return
            except Exception as exc:
                provider.available = False
                yield {"type": "error", "text": f"[{provider.name} failed: {exc}]\n"}
                continue

        yield {"type": "text", "text": "All providers exhausted. Check .env configuration."}
        yield {"type": "done"}
