# TradeFlow Copilot — 7-Day Sprint Build Guide

An **agentic RAG assistant for cross-border trade & supply-chain compliance**.
Ask it: *"What's the HS code and import duty for cotton T-shirts from India to the UAE under CEPA, and what documents do I need?"* → it **retrieves from real trade documents and answers with citations.**

## Why this project (the career angle)
This single build makes **four CV keywords honestly true**, on YOUR supply-chain turf:

| Gap it closes | How |
|---|---|
| **LangGraph / agentic framework** | A self-correcting RAG agent (retrieve → grade → rewrite-if-weak → answer) |
| **Vector DB + RAG** | Chroma vector store over a real trade-doc corpus |
| **Docker** | One container for the whole app |
| **Cloud (GCP)** | Deployed to Cloud Run → public URL |

After shipping: LangGraph · RAG · vector databases · Docker · GCP all go on your résumé — **earned, not padded.**

---

## Stack (deliberately minimal)
- **Backend:** Python 3.11 · FastAPI · uvicorn
- **Agent:** LangGraph + LangChain
- **Vector DB:** Chroma (local file, baked into the image — no DB server to run)
- **Embeddings:** OpenAI `text-embedding-3-small` (cheap, you have the key)
- **LLM:** Anthropic Claude (`claude-sonnet-4-6`) — strong at agentic reasoning; you have the key
- **Frontend:** one static chat page served by FastAPI (no separate deploy)
- **Deploy:** GCP Cloud Run (`gcloud run deploy --source .`)

> One provider for embeddings (OpenAI) + one for generation (Anthropic) is a totally normal, CV-positive combo — it shows you can wire multiple LLM providers.

---

## Repo layout (already scaffolded for you)
```
tradeflow-copilot/
  BUILD_GUIDE.md        ← this file
  README.md             ← the public-facing story (recruiters read this)
  requirements.txt
  .env.example          ← copy to .env, add your keys
  .gitignore
  Dockerfile
  data/
    README.md           ← the corpus: what docs to drop here & where to get them
  backend/
    ingest.py           ← builds the Chroma index from data/
    agent.py            ← the LangGraph agentic-RAG graph
    main.py             ← FastAPI app + serves the chat UI
    static/
      index.html        ← minimal chat page
```

---

## DAY 0 — Setup (30 min)
```bash
cd ~/Desktop/tradeflow-copilot
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then open .env and paste your OPENAI_API_KEY + ANTHROPIC_API_KEY
```

## DAY 1–2 — Corpus + RAG working
1. Drop 8–15 trade docs into `data/` (see `data/README.md` for the exact list + free sources). **Start with 5 — you can grow it.**
2. Build the vector index:
   ```bash
   python backend/ingest.py
   ```
   This chunks every doc, embeds it, and writes `./chroma_db/`.
3. Sanity-check retrieval (a quick REPL):
   ```python
   from backend.ingest import get_vectorstore
   vs = get_vectorstore()
   for d in vs.similarity_search("HS code for cotton t-shirts", k=3):
       print(d.metadata["source"], "—", d.page_content[:120])
   ```
   ✅ **Milestone:** you have working RAG retrieval. *"Vector databases" is now real.*

## DAY 3–4 — The LangGraph agent
- `backend/agent.py` is already written: a **self-correcting RAG graph** —
  `retrieve → grade_documents → (if weak) rewrite_query → retrieve → generate (with citations)`.
- Run it standalone:
  ```bash
  python backend/agent.py "What documents do I need to import garments into the UAE?"
  ```
- Read every line and make sure you can explain it (this is the interview gold). The conditional edge (grade → rewrite vs generate) is what makes it **agentic**, not just a pipeline.
  ✅ **Milestone:** *"LangGraph" and "agentic RAG" are now real.*

## DAY 5 — API + chat UI
```bash
uvicorn backend.main:app --reload --port 8080
# open http://localhost:8080
```
Type a question, get an answer with cited sources. Tweak the UI in `backend/static/index.html` if you like.

## DAY 6 — Docker + GCP Cloud Run
```bash
# 1. Build the Chroma index locally first (it gets baked into the image)
python backend/ingest.py

# 2. Test the container locally
docker build -t tradeflow .
docker run -p 8080:8080 --env-file .env tradeflow
# open http://localhost:8080 — confirm it works in the container

# 3. Deploy to Cloud Run (one-time GCP setup below)
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
gcloud run deploy tradeflow \
  --source . \
  --region asia-south1 \
  --allow-unauthenticated \
  --set-env-vars "OPENAI_API_KEY=sk-...,ANTHROPIC_API_KEY=sk-ant-..."
```
Cloud Run returns a public `https://tradeflow-xxxx.run.app` URL.
> **One-time GCP setup:** create a free GCP account → new project → enable billing (free tier covers this) → `gcloud components install` if needed. Cloud Run's free tier is generous; a demo app costs ~₹0.
  ✅ **Milestone:** *"Docker" and "GCP Cloud Run" are now real.* You have a LIVE public AI app.

## DAY 7 — Ship the story (this is the career payoff)
1. **Push to GitHub** (github.com/sonho87) with the polished `README.md`.
2. **Record a 60-sec demo** (QuickTime screen record: ask 2–3 real questions, show citations).
3. **LinkedIn post** (draft below).
4. **Tell me it's live** → I update your CV with the now-honest keywords and we re-shoot at the roles that were filtering you out.

---

## LinkedIn post draft
> I spent 14 years moving goods across borders. This week I built an AI copilot that answers cross-border trade-compliance questions — with **cited regulations**, not hallucinations.
>
> 🧠 Self-correcting **agentic RAG** (LangGraph): it retrieves, grades its own evidence, reformulates the query if the evidence is weak, then answers with sources.
> 🔎 **Vector search** (Chroma) over Incoterms, HS-code notes, and India–UAE CEPA text.
> ⚙️ **FastAPI + Docker**, deployed on **GCP Cloud Run**.
> 🤝 Claude for reasoning, OpenAI for embeddings.
>
> This is where supply-chain domain meets applied GenAI — the exact intersection I'm building my career on.
>
> Live demo 👇 | Code: github.com/sonho87/tradeflow-copilot
> #AppliedAI #GenAI #LangGraph #RAG #SupplyChain

---

## Honest scope notes
- This is a **demo-grade MVP**, and your README/LinkedIn should say so — "a working prototype," not "production SaaS." That honesty is a strength.
- The agentic self-correction loop is genuinely non-trivial — most "RAG demos" skip it. Yours having it is what makes the keyword *defensible* in interviews.
- If you get stuck on any day, paste the error here and I'll debug with you.
