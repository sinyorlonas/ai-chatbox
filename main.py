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

router_ai = ProviderRouter()
sessions: dict[str, list[dict]] = {}

STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    await router_ai.initialize()
    yield


app = FastAPI(title="AI ChatBox", docs_url=None, redoc_url=None, lifespan=lifespan)


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/providers")
async def providers() -> JSONResponse:
    return JSONResponse(router_ai.get_status())


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


@app.post("/api/chat")
async def chat(req: ChatRequest) -> StreamingResponse:
    sid = req.session_id or str(uuid.uuid4())
    if sid not in sessions:
        sessions[sid] = []

    sessions[sid].append({"role": "user", "content": req.message})
    history = list(sessions[sid])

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
                sessions[sid].append({"role": "assistant", "content": full_text})
            yield f"data: {json.dumps({'type': 'done', 'session_id': sid})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.delete("/api/session/{sid}")
async def clear_session(sid: str) -> dict:
    sessions.pop(sid, None)
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn
    print("AI ChatBox -> http://localhost:8000")
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
