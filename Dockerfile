FROM node:22-slim AS web
WORKDIR /build
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build -- --outDir dist-review

FROM node:22-slim AS agent
WORKDIR /desk
COPY schemas/ schemas/
COPY agent/*.mjs agent/
ENV IA_RUNTIME=cloud IA_BIND=0.0.0.0 IA_AGENT_PORT=4279
CMD ["node","agent/server.mjs"]

FROM python:3.14-slim AS api
WORKDIR /desk
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr-eng tesseract-ocr && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir 'fastapi>=0.120,<1' 'uvicorn<1' 'psycopg[binary]>=3.2,<4' 'pymupdf>=1.26,<2' python-multipart pillow
COPY api/ api/
COPY cases/ cases/
COPY reference_data/ reference_data/
COPY recordings/cloud/ recordings/cloud/
COPY schemas/ schemas/
COPY --from=web /build/dist-review web/dist-review/
CMD ["python","-m","uvicorn","api.main:app","--host","0.0.0.0","--port","8567"]
