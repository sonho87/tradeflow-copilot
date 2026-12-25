"""
ingest.py — build the Chroma vector index from documents in ../data/

Run once (and re-run whenever you add/change docs):
    python backend/ingest.py

Supports .pdf, .txt, and .md files. Writes the index to ./chroma_db/
"""
import os
import glob
import threading
from dotenv import load_dotenv
from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.embeddings import Embeddings
from langchain_chroma import Chroma

load_dotenv()

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
CHROMA_DIR = os.path.join(os.path.dirname(__file__), "..", "chroma_db")
COLLECTION = "trade_docs"

_store = None
_store_lock = threading.Lock()


def _load_documents():
    docs = []
    patterns = ("*.pdf", "*.txt", "*.md")
    files = []
    for p in patterns:
        files.extend(glob.glob(os.path.join(DATA_DIR, p)))
    if not files:
        raise SystemExit(
            f"No documents found in {DATA_DIR}. "
            "Drop some .pdf/.txt/.md trade docs there (see data/README.md)."
        )
    for f in files:
        name = os.path.basename(f)
        if f.lower().endswith(".pdf"):
            loaded = PyPDFLoader(f).load()
        else:
            loaded = TextLoader(f, encoding="utf-8").load()
        # Tag every chunk with a clean source name for citations
        for d in loaded:
            d.metadata["source"] = name
        docs.extend(loaded)
        print(f"  loaded {name} ({len(loaded)} page(s)/section(s))")
    return docs


class LocalEmbeddings(Embeddings):
    """Free, offline embeddings using Chroma's built-in ONNX MiniLM model.

    No API key, no billing — the model (~80MB) downloads once and runs on-CPU.
    """
    def __init__(self):
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
        self.ef = DefaultEmbeddingFunction()

    def embed_documents(self, texts):
        return [[float(x) for x in vec] for vec in self.ef(input=texts)]

    def embed_query(self, text):
        return [float(x) for x in self.ef(input=[text])[0]]


def get_embeddings():
    return LocalEmbeddings()


def get_vectorstore():
    """Load the persisted Chroma store (used by ingest AND the agent).

    Opened once and shared: Chroma fails if several requests open it at once.
    """
    global _store
    with _store_lock:
        if _store is None:
            _store = Chroma(
                collection_name=COLLECTION,
                embedding_function=get_embeddings(),
                persist_directory=CHROMA_DIR,
            )
        return _store


def build():
    print("Loading documents...")
    docs = _load_documents()

    print("Chunking...")
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
    chunks = splitter.split_documents(docs)
    print(f"  {len(chunks)} chunks from {len(docs)} document parts")

    print("Embedding + writing to Chroma (local ONNX MiniLM model — free, offline)...")
    vs = get_vectorstore()
    vs.add_documents(chunks)
    print(f"Done. Index written to {os.path.abspath(CHROMA_DIR)}")


if __name__ == "__main__":
    build()
