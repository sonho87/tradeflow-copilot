# TradeFlow Copilot 🚢🤖

An **agentic RAG assistant for cross-border trade & customs compliance.** Ask it a real
import/export question and it retrieves from a corpus of trade documents (Incoterms,
HS-code notes, a customs-hold playbook, import-documentation checklists) and answers
**with cited sources**, not hallucinations.

### ▶️ Live demo: https://tradeflow-243211868400.asia-south1.run.app
*(First request after idle takes ~15 seconds to wake the container, then it's fast.)*

> Built by an operations professional with 14+ years in global supply chain, where
> domain expertise meets applied GenAI.

## What makes it "agentic" (not just a RAG pipeline)
A **self-correcting LangGraph agent**: it retrieves evidence, **grades whether that
evidence is actually sufficient**, and if it's weak it **reformulates its own search
query and retrieves again** (up to 2 times) before answering. Every answer cites the
source document(s).

```
retrieve → grade_documents → [sufficient?] → generate (with citations)
                  ^                  |
                  |             [insufficient]
                  +──────── rewrite_query (loop, max 2)
```

## Stack
- **Agent / orchestration:** LangGraph + LangChain
- **Vector search (RAG):** Chroma with local ONNX MiniLM embeddings (free, runs on-CPU, no API key)
- **Reasoning LLM:** DeepSeek (primary) with a Google Gemini fallback, so the app keeps
  answering if one provider is rate-limited or down
- **API + UI:** FastAPI + a lightweight static chat page
- **Packaging / deploy:** Docker → Google Cloud Run

## Run locally
```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # add DEEPSEEK_API_KEY + GOOGLE_API_KEY
# add or edit docs in data/  (see data/README.md)
python backend/ingest.py      # build the local vector index (no API key needed)
uvicorn backend.main:app --reload --port 8080
# open http://localhost:8080
```

## Deploy (GCP Cloud Run)
```bash
python backend/ingest.py      # bake a fresh index into the image
gcloud run deploy tradeflow --source . --region asia-south1 \
  --allow-unauthenticated --memory 1Gi \
  --set-env-vars "DEEPSEEK_API_KEY=...,GOOGLE_API_KEY=..."
```

## Status
Working prototype / demo. Built as a focused engineering sprint to combine supply-chain
domain knowledge with a production-shaped GenAI stack (agentic RAG, vector search,
containerised cloud deployment).

---
Author: **Rakesh Kumar L** · [GitHub](https://github.com/sonho87) · Applied AI / Supply-Chain Technology
