"""
agent.py — the LangGraph "agentic RAG" graph.

Flow (this is what makes it AGENTIC, not just a pipeline):

    retrieve --> grade_documents --> [relevant?] --> generate --> END
                       ^                  |
                       |              [not relevant]
                       |                  v
                       +------------ rewrite_query   (loop, max 2 tries)

The grade + conditional rewrite is a self-correcting loop: if the retrieved
evidence is weak, the agent reformulates its own search query and tries again
before answering. Answers always cite their sources.

Run standalone:
    python backend/agent.py "What documents do I need to import garments into the UAE?"
"""
import os
import re
import sys
from typing import List, TypedDict

from dotenv import load_dotenv
from langchain_deepseek import ChatDeepSeek
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph, START, END

# Allow running as `python backend/agent.py` or importing as a module
try:
    from .ingest import get_vectorstore
except ImportError:
    from ingest import get_vectorstore

load_dotenv()

LLM = ChatDeepSeek(model="deepseek-chat", temperature=0).with_fallbacks(
    [ChatGoogleGenerativeAI(model="gemini-3-flash-preview", temperature=0)]
)
MAX_REWRITES = 2


def _text(msg) -> str:
    """Extract plain text from a model reply (Gemini 3 returns content blocks)."""
    c = msg.content
    if isinstance(c, str):
        return c
    return "".join(b.get("text", "") for b in c if isinstance(b, dict))


class State(TypedDict):
    question: str          # original user question
    search_query: str      # current (possibly rewritten) search query
    documents: List[Document]
    grade: str             # "yes" if the documents can answer the question
    rewrites: int          # how many times we've reformulated
    answer: str            # plain text, for the command line and older clients
    summary: str
    points: List[dict]     # {"head", "text", "source", "quote"}
    sources: List[dict]    # {"n", "name", "text"}


def retrieve(state: State) -> dict:
    vs = get_vectorstore()
    docs = vs.similarity_search(state["search_query"], k=4)
    return {"documents": docs}


def grade_documents(state: State) -> dict:
    """Ask the LLM whether the retrieved docs are good enough to answer."""
    if not state["documents"]:
        return {"grade": "no"}  # nothing retrieved; routing will send us to rewrite
    context = "\n\n".join(d.page_content[:500] for d in state["documents"])
    prompt = ChatPromptTemplate.from_messages([
        ("system",
         "You are a grader. Decide if the CONTEXT contains enough relevant "
         "information to answer the QUESTION. Reply with exactly 'yes' or 'no'."),
        ("human", "QUESTION:\n{q}\n\nCONTEXT:\n{c}"),
    ])
    verdict = _text((prompt | LLM).invoke(
        {"q": state["question"], "c": context}
    )).strip().lower()
    # Must be returned: LangGraph discards changes made directly to `state`.
    return {"grade": "yes" if verdict.startswith("y") else "no"}


def route_after_grade(state: State) -> str:
    if state["grade"] == "yes":
        return "generate"
    if state["rewrites"] >= MAX_REWRITES:
        # Give up reformulating; answer with what we have (or say we couldn't find it)
        return "generate"
    return "rewrite_query"


def rewrite_query(state: State) -> dict:
    prompt = ChatPromptTemplate.from_messages([
        ("system",
         "Rewrite the user's question into a better search query for a trade & "
         "customs compliance document database. Return ONLY the rewritten query."),
        ("human", "{q}"),
    ])
    new_q = _text((prompt | LLM).invoke({"q": state["question"]})).strip()
    return {"search_query": new_q, "rewrites": state["rewrites"] + 1}


GUIDE_NAMES = {
    "incoterms-basics.txt": "Incoterms basics",
    "customs-holds-playbook.txt": "Customs holds playbook",
    "import-docs-checklist.txt": "Import documents checklist",
    "hs-classification.txt": "HS classification",
}
NOT_FOUND = "I couldn't find this in the guides. Try rephrasing the question."

ANSWER_PROMPT = """You are TradeFlow Copilot, an assistant for cross-border trade and customs compliance.
Answer the QUESTION using ONLY the numbered PASSAGES. Be concise and practical. Use short, plain sentences.
Never use Markdown or em dashes.

Reply in exactly this format, one item per line:
SUMMARY: the direct answer in one or two sentences
POINT: short heading | one or two sentences | passage number | exact words from that passage

Give 2 to 6 POINT lines. Keep steps in the order they are done. Each point uses one passage. The exact words must be
copied character for character from that passage, as one continuous piece of 8 to 40 words that supports the point.
In SUMMARY call the passages "the guides".
If the passages do not answer the question, say so honestly in SUMMARY and give no POINT lines."""


def _passage(doc: Document) -> str:
    """Passage text without the web links left in some guides."""
    return re.sub(r"\s*\[[^\]]+\]\(https?://[^)]*\)", "", doc.page_content).strip()


def _find_quote(quote: str, passage: str) -> str:
    """The quote as it is written in the passage, or "" if it is not really there."""
    words = quote.strip().strip('"\u201c\u201d').split()
    if len(words) < 3:
        return ""
    match = re.search(r"\s+".join(map(re.escape, words)), passage, re.IGNORECASE)
    return match.group(0) if match else ""


def parse_reply(reply: str, documents: List[Document]) -> dict:
    """Turn the model's reply into a summary, points and the passages they cite."""
    passages = [_passage(d) for d in documents]
    summary, points = "", []
    for line in reply.splitlines():
        line = line.strip()
        if line.upper().startswith("SUMMARY:"):
            summary = line[8:].strip()
        elif line.upper().startswith("POINT:"):
            parts = [part.strip() for part in line[6:].split("|", 3)]
            if len(parts) < 2:
                continue
            number = re.search(r"\d+", parts[2]) if len(parts) > 2 else None
            index = int(number.group()) - 1 if number else -1
            known = 0 <= index < len(passages)
            points.append({
                "head": parts[0], "text": parts[1], "index": index if known else None,
                "quote": _find_quote(parts[3], passages[index]) if known and len(parts) > 3 else "",
            })
    if summary or points:
        used = list(dict.fromkeys(p["index"] for p in points if p["index"] is not None))
    else:
        summary, used = reply.strip(), list(range(len(passages)))  # unexpected format: show it as it is
    numbers = {index: n for n, index in enumerate(used, 1)}
    for point in points:
        point["source"] = numbers.get(point.pop("index"))
    files = [d.metadata.get("source", "?") for d in documents]
    sources = [{"n": numbers[i], "name": GUIDE_NAMES.get(files[i], files[i]), "text": passages[i]} for i in used]

    lines = [summary] + [
        f"{i}. {p['head']}: {p['text']}" + (f" [{p['source']}]" if p["source"] else "") for i, p in enumerate(points, 1)
    ]
    if sources:
        lines.append("Sources: " + ", ".join(dict.fromkeys(files[i] for i in used)))
    return {"summary": summary, "points": points, "sources": sources, "answer": "\n\n".join(filter(None, lines))}


def generate(state: State) -> dict:
    if not state["documents"]:
        return {"answer": NOT_FOUND, "summary": NOT_FOUND, "points": [], "sources": []}
    context = "\n\n".join(f"PASSAGE {i}:\n{_passage(d)}" for i, d in enumerate(state["documents"], 1))
    prompt = ChatPromptTemplate.from_messages([
        ("system", ANSWER_PROMPT),
        ("human", "QUESTION:\n{q}\n\nPASSAGES:\n{c}"),
    ])
    reply = _text((prompt | LLM).invoke({"q": state["question"], "c": context}))
    return parse_reply(reply, state["documents"])


def build_graph():
    g = StateGraph(State)
    g.add_node("retrieve", retrieve)
    g.add_node("grade_documents", grade_documents)
    g.add_node("rewrite_query", rewrite_query)
    g.add_node("generate", generate)

    g.add_edge(START, "retrieve")
    g.add_edge("retrieve", "grade_documents")
    g.add_conditional_edges("grade_documents", route_after_grade,
                            {"generate": "generate", "rewrite_query": "rewrite_query"})
    g.add_edge("rewrite_query", "retrieve")
    g.add_edge("generate", END)
    return g.compile()


GRAPH = build_graph()


def answer_question(question: str) -> dict:
    result = GRAPH.invoke({
        "question": question,
        "search_query": question,
        "documents": [],
        "grade": "no",
        "rewrites": 0,
        "answer": "",
        "summary": "",
        "points": [],
        "sources": [],
    })
    return {
        **{key: result[key] for key in ("answer", "summary", "points", "sources", "rewrites")},
        "enough_evidence": result["grade"] == "yes",
    }


def ask(question: str) -> str:
    return answer_question(question)["answer"]


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What is the HS code for cotton t-shirts?"
    print(f"\nQ: {q}\n")
    print(ask(q))
