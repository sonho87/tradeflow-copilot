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
    answer: str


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


def generate(state: State) -> dict:
    if not state["documents"]:
        return {"answer": "I couldn't find relevant information in the trade-document "
                          "corpus to answer that. Try rephrasing, or add more source docs."}
    context = "\n\n".join(
        f"[{d.metadata.get('source', '?')}] {d.page_content}" for d in state["documents"]
    )
    prompt = ChatPromptTemplate.from_messages([
        ("system",
         "You are TradeFlow Copilot, an assistant for cross-border trade and "
         "customs compliance. Answer the QUESTION using ONLY the CONTEXT. "
         "Be concise and practical. Write in plain text only — never use Markdown: no asterisks, no bold markers, no # headings. Use simple numbered lists like 1. 2. 3. and blank lines between sections. ALWAYS cite the source document name(s) in "
         "square brackets after each claim, e.g. [Incoterms-2020.pdf]. If the "
         "context doesn't cover it, say so honestly."),
        ("human", "QUESTION:\n{q}\n\nCONTEXT:\n{c}"),
    ])
    answer = _text((prompt | LLM).invoke({"q": state["question"], "c": context}))
    sources = sorted({d.metadata.get("source", "?") for d in state["documents"]})
    return {"answer": answer + "\n\nSources: " + ", ".join(sources)}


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


def ask(question: str) -> str:
    result = GRAPH.invoke({
        "question": question,
        "search_query": question,
        "documents": [],
        "grade": "no",
        "rewrites": 0,
        "answer": "",
    })
    return result["answer"]


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What is the HS code for cotton t-shirts?"
    print(f"\nQ: {q}\n")
    print(ask(q))
