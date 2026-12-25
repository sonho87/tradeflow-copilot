"""
main.py — FastAPI app: serves the chat UI and a /chat endpoint.

Run locally:
    uvicorn backend.main:app --reload --port 8080
    open http://localhost:8080
"""
import logging
import os
from typing import List, Literal

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

try:
    from .agent import answer_question
    from .hs import MAX_QUESTIONS, TariffError, find_code
except ImportError:
    from agent import answer_question
    from hs import MAX_QUESTIONS, TariffError, find_code

app = FastAPI(title="TradeFlow Copilot")

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class Answer(BaseModel):
    question: str = Field(max_length=300)
    answer: str = Field(min_length=1, max_length=300)


class CodeRequest(BaseModel):
    product: str = Field(min_length=1, max_length=1000)
    country: Literal["UK"] = "UK"
    answers: List[Answer] = Field(default=[], max_length=MAX_QUESTIONS)


@app.get("/")
def home():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat")
def chat(req: ChatRequest):
    try:
        return answer_question(req.question)
    except Exception:
        logging.exception("Question failed")  # details go to the server log, not to visitors
        return JSONResponse(
            {"answer": "The AI service did not reply. Please wait a minute and ask again."}, status_code=503)


@app.post("/hs-code")
def hs_code(req: CodeRequest):
    try:
        return find_code(req.product, [a.model_dump() for a in req.answers])
    except TariffError:
        logging.exception("Official tariff failed")
        message = "The official UK tariff did not reply. Please try again in a minute."
    except Exception:
        logging.exception("Code search failed")
        message = "The AI service did not reply. Please wait a minute and try again."
    return JSONResponse({"answer": message}, status_code=503)


# Serve any other static assets (css/js) if you add them later
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
