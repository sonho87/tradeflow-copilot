"""
main.py — FastAPI app: serves the chat UI and a /chat endpoint.

Run locally:
    uvicorn backend.main:app --reload --port 8080
    open http://localhost:8080
"""
import os
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

try:
    from .agent import ask
except ImportError:
    from agent import ask

app = FastAPI(title="TradeFlow Copilot")

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")


class ChatRequest(BaseModel):
    question: str


@app.get("/")
def home():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat")
def chat(req: ChatRequest):
    try:
        return {"answer": ask(req.question)}
    except Exception as e:
        return {"answer": f"⚠️ Engine error ({type(e).__name__}): {str(e)[:300]}\n\nIf this mentions quota/429/ResourceExhausted — the free AI tier allows only a few calls per minute. Wait 60 seconds and ask again."}


# Serve any other static assets (css/js) if you add them later
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
