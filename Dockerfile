FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MALLOC_ARENA_MAX=2
COPY requirements.txt ./
RUN pip install -r requirements.txt
COPY strikecast/ strikecast/
COPY model/ model/
COPY --from=web /web/dist web/dist
RUN useradd --no-create-home app
USER app
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn strikecast.app:create_app --factory --host 0.0.0.0 --port ${PORT:-8000}"]
