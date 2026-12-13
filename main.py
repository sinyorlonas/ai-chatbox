"""AI ChatBox — FastAPI backend"""
from __future__ import annotations
import json
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from pydantic import BaseModel

from providers import ProviderRouter
from db import init_db, create_session, session_exists, save_message, load_history, list_sessions, delete_session
from setup_providers import get_status, get_all_status, save_key, pull_model
from network import get_lan_ip, start_ngrok, ngrok_url
from installer import (
    needs_first_run, ollama_service_running, ollama_binary_exists,
    install_ollama_stream, pull_model_stream, DEFAULT_MODEL,
)

router_ai = ProviderRouter()
STATIC = Path(__file__).parent / "static"
_server_port: int = 8000  # updated by app.py launcher


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    await router_ai.initialize()
    yield


app = FastAPI(title="AI ChatBox", docs_url=None, redoc_url=None, lifespan=lifespan)


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/providers")
async def providers() -> JSONResponse:
    return JSONResponse(router_ai.get_status())


@app.get("/api/sessions")
async def sessions() -> JSONResponse:
    return JSONResponse(list_sessions())


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


@app.post("/api/chat")
async def chat(req: ChatRequest) -> StreamingResponse:
    # Resolve or create session
    if req.session_id and session_exists(req.session_id):
        sid = req.session_id
    else:
        sid = create_session()

    # Persist user message
    save_message(sid, "user", req.message)

    # Load full history from DB for context
    history = load_history(sid)

    async def generate():
        full_text = ""
        try:
            async for event in router_ai.stream_chat(history):
                if event["type"] == "text":
                    full_text += event["text"]
                    yield f"data: {json.dumps({'type': 'text', 'text': event['text'], 'session_id': sid})}\n\n"
                elif event["type"] in ("provider_switch", "error"):
                    yield f"data: {json.dumps(event)}\n\n"
                elif event["type"] == "done":
                    break
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'text': str(exc)})}\n\n"
        finally:
            if full_text:
                save_message(sid, "assistant", full_text)
            yield f"data: {json.dumps({'type': 'done', 'session_id': sid})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── Setup endpoints ──────────────────────────────────────────────────────────

@app.get("/api/setup")
async def setup_all() -> JSONResponse:
    return JSONResponse(await get_all_status())


@app.get("/api/setup/{name}")
async def setup_one(name: str) -> JSONResponse:
    return JSONResponse(await get_status(name))


class SaveKeyRequest(BaseModel):
    key: str


@app.post("/api/setup/{name}/key")
async def setup_save_key(name: str, req: SaveKeyRequest) -> JSONResponse:
    result = save_key(name, req.key)
    if result["ok"]:
        await router_ai.initialize()   # reload providers with new key
    return JSONResponse(result)


class PullModelRequest(BaseModel):
    model: str


@app.post("/api/setup/ollama/pull")
async def setup_pull_model(req: PullModelRequest) -> JSONResponse:
    result = await pull_model(req.model)
    return JSONResponse(result)


# ─────────────────────────────────────────────────────────────────────────────

@app.get("/api/session/{sid}/messages")
async def get_messages(sid: str) -> JSONResponse:
    return JSONResponse(load_history(sid))


@app.delete("/api/session/{sid}")
async def clear_session(sid: str) -> dict:
    delete_session(sid)
    return {"ok": True}


# ── Network / remote access ───────────────────────────────────────────────────

@app.get("/api/network")
async def network_info() -> JSONResponse:
    lan = get_lan_ip()
    return JSONResponse({
        "lan_ip": lan,
        "lan_url": f"http://{lan}:{_server_port}",
        "ngrok_url": ngrok_url(),
        "port": _server_port,
    })


@app.get("/api/firstrun")
async def firstrun_check() -> JSONResponse:
    return JSONResponse({
        "needs_setup": needs_first_run(),
        "ollama_installed": ollama_binary_exists(),
        "ollama_running": ollama_service_running(),
        "default_model": DEFAULT_MODEL,
    })


@app.post("/api/install/ollama")
async def install_ollama() -> StreamingResponse:
    async def gen():
        async for ev in install_ollama_stream():
            yield f"data: {json.dumps(ev)}\n\n"
        yield "data: {\"type\":\"done\"}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


class PullRequest(BaseModel):
    model: str = DEFAULT_MODEL


@app.post("/api/install/pull")
async def install_pull(req: PullRequest) -> StreamingResponse:
    async def gen():
        async for ev in pull_model_stream(req.model):
            yield f"data: {json.dumps(ev)}\n\n"
        yield "data: {\"type\":\"done\"}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@app.post("/api/network/share")
async def network_share() -> JSONResponse:
    result = start_ngrok(_server_port)
    return JSONResponse(result)


if __name__ == "__main__":
    import uvicorn
    from network import get_lan_ip as _lan
    _server_port = 8000
    print(f"AI ChatBox -> http://localhost:{_server_port}")
    print(f"LAN        -> http://{_lan()}:{_server_port}")
    uvicorn.run(app, host="0.0.0.0", port=_server_port)
