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
query and retrieves again** (up to 2 times) before answering. Every point links to
the passage it came from, and a quote is only highlighted if it really appears in that passage.

```
retrieve → grade_documents → [sufficient?] → generate (with citations)
                  ^                  |
                  |             [insufficient]
                  +──────── rewrite_query (loop, max 2)
```

## Product code finder (UK and India)
Describe a product and get its customs code for the UK (10 digits) or India (ITC(HS), 8 digits), for example "plain cotton T-shirt, round neck".

```
propose_headings → fetch_codes (official list) → choose → code, or one question
        ^                                                |
        +──────────── [no heading fits, one more try] ───+
```

The model never writes a code. It suggests which headings to open, the app reads the real codes from the
official list, and the model picks a line from that list. If a missing
detail would change the code it asks one question at a time. If it cannot decide, it shows the closest codes.
Results are suggestions, so confirm them with a customs broker. UK codes are for Great Britain imports only.

- **UK:** live from the [UK Trade Tariff](https://www.trade-tariff.service.gov.uk).
- **India:** a dated copy of the [DGFT](https://www.dgft.gov.in) list in `backend/tariffs/india.json`. Refresh it with
  `python backend/update_india.py`. Codes that DGFT notices withdrew are removed, and codes the list describes in the
  same words are shown together instead of guessing. Indian duty rates are not included.

## Daily limit
Each visitor gets 40 questions a day and the whole site 300, so a public page can't run up the AI bill. Change them with
`VISITOR_DAILY_LIMIT` and `DAILY_LIMIT`. Counts are kept in memory, so run a single instance (`--max-instances 1`).

## Stack
- **Agent / orchestration:** LangGraph + LangChain
- **Vector search (RAG):** Chroma with local ONNX MiniLM embeddings (free, runs on-CPU, no API key)
- **Reasoning LLM:** DeepSeek (primary) with a Google Gemini fallback, so the app keeps
  answering if one provider is rate-limited or down
- **API + UI:** FastAPI + a lightweight static chat page
- **Packaging / deploy:** Docker → Google Cloud Run

## Run locally
```bash
python3.14 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -c constraints.txt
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
  --allow-unauthenticated --memory 1Gi --max-instances 1 \
  --set-env-vars "DEEPSEEK_API_KEY=...,GOOGLE_API_KEY=..."
```

## Status
Working prototype / demo. Built as a focused engineering sprint to combine supply-chain
domain knowledge with a production-shaped GenAI stack (agentic RAG, vector search,
containerised cloud deployment).

---
Author: **Rakesh Kumar L** · [GitHub](https://github.com/sonho87) · Applied AI / Supply-Chain Technology

Font: Schibsted Grotesk, SIL Open Font License (`backend/static/fonts/LICENSE.txt`).
