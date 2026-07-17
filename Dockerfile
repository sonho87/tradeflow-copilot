FROM python:3.11-slim

WORKDIR /app

# Install deps first (better layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app code, data, and the PREBUILT chroma index (run ingest.py before building)
COPY backend/ ./backend/
COPY data/ ./data/
COPY chroma_db/ ./chroma_db/

# Cloud Run sends traffic to $PORT (defaults to 8080)
ENV PORT=8080
EXPOSE 8080

CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT}"]
