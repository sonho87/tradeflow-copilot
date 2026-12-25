FROM python:3.14-slim

WORKDIR /app

# Install deps first (better layer caching)
# constraints.txt locks every version, so a rebuild can't pull in a breaking release
COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt

# Pre-download the local embedding model into the image (avoids 80MB download on every cold start)
RUN python -c "from chromadb.utils.embedding_functions import DefaultEmbeddingFunction as D; D()(input=['warmup'])"

# Copy app code, data, and the PREBUILT chroma index (run ingest.py before building)
COPY backend/ ./backend/
COPY data/ ./data/
COPY chroma_db/ ./chroma_db/

# Cloud Run sends traffic to $PORT (defaults to 8080)
ENV PORT=8080
EXPOSE 8080

CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT}"]
