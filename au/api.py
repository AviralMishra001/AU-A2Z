import os
import socket
import threading
import time
import webbrowser
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import answer, config
from .cache import AnswerCache
from .embed import get_embedder
from .retrieve import best_sentence, get_reranker, hybrid
from .store import Store


def _open_when_ready(port):
    """Open the default browser once the server really accepts connections (set AU_OPEN_PORT to enable)."""
    for _ in range(180):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            webbrowser.open(f"http://localhost:{port}")
            return
        except OSError:
            time.sleep(1)


@asynccontextmanager
async def lifespan(_app):
    s = _load()
    s["emb"].query("warm up")  # load the models once, at startup, not on the first customer question
    s["rr"] = get_reranker()
    if os.environ.get("AU_OPEN_PORT", "").isdigit():
        threading.Thread(target=_open_when_ready, args=(int(os.environ["AU_OPEN_PORT"]),), daemon=True).start()
    yield


app = FastAPI(title="AU assistant", version="1", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("AU_ORIGINS", "*").split(","), allow_methods=["*"], allow_headers=["*"])
_state = {}
_cache = AnswerCache()
_ms = {"chat": deque(maxlen=2000), "quick": deque(maxlen=2000)}


def _pct(values, p):
    v = sorted(values)
    return v[min(len(v) - 1, int(len(v) * p))] if v else None


def _load():
    if not _state:
        _state["store"], _state["emb"] = Store(Path(config.DATA) / "index.db"), get_embedder()
    return _state


class Turn(BaseModel):
    role: str
    content: str


class ChatIn(BaseModel):
    message: str
    history: list[Turn] = []


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(Path(__file__).resolve().parent.parent / "static" / "index.html")


@app.get("/healthz")
def healthz():
    return {"status": "ok", **_load()["store"].stats()}


@app.post("/v1/chat")
def chat(body: ChatIn):
    s = _load()
    r = answer.respond(
        body.message[:1500], [t.model_dump() for t in body.history[-6:]], s["store"], s["emb"], reranker=s.get("rr"), cache=_cache
    )
    _ms["chat"].append(r["ms"])
    return r


@app.post("/v1/quick")
def quick(body: ChatIn):
    """The exact matching sentences and their sources, without a model call: the search-bar answer."""
    t0, s = time.time(), _load()
    q = body.message[:500]
    rows, top = hybrid(s["store"], s["emb"], q, 3, s.get("rr"), return_score=True)
    in_scope = top is None or top >= float(os.environ.get("AU_MIN_SCORE", "-99"))
    out = [{"title": r["title"], "url": r["url"], "snippet": best_sentence(r["text"], q)} for r in rows] if in_scope else []
    ms = round((time.time() - t0) * 1000)
    _ms["quick"].append(ms)
    return {"in_scope": in_scope, "results": out, "ms": ms}


@app.get("/v1/metrics")
def metrics():
    return {k: {"count": len(v), "p50_ms": _pct(v, 0.5), "p95_ms": _pct(v, 0.95)} for k, v in _ms.items()}


app.mount("/static", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "static")), name="static")