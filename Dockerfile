FROM node:24-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
# Public values (Supabase URL and publishable key), compiled into the frontend. Never pass a secret key here.
ARG VITE_SUPABASE_URL
ARG VITE_SUPABASE_PUBLISHABLE_KEY
ENV VITE_SUPABASE_URL=$VITE_SUPABASE_URL VITE_SUPABASE_PUBLISHABLE_KEY=$VITE_SUPABASE_PUBLISHABLE_KEY
RUN npm run build

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr docker-cli \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/ ./
RUN pip install --no-cache-dir ".[openai]"
# Bake Chroma's default embedding model into the image (runs as root: cache is /root/.cache/chroma)
RUN python -c "from chromadb.utils import embedding_functions as ef; ef.DefaultEmbeddingFunction()(['warmup'])"
COPY --from=web /web/dist /app/static
ENV EXAMGEN_DATA_DIR=/data
EXPOSE 8080
CMD ["uvicorn", "app.serve:root", "--host", "0.0.0.0", "--port", "8080"]
