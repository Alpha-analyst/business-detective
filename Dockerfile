FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DETECTIVE_DATA=/data
# shared engine (same package FinAudit AI uses)
ARG FINENGINE=https://github.com/Alpha-analyst/finengine/archive/refs/heads/main.tar.gz
COPY pyproject.toml ./
COPY detective/ detective/
RUN pip install --no-cache-dir "finengine @ ${FINENGINE}" . && useradd -m app && mkdir /data && chown app /data
COPY samples/*.csv samples/answer_key.json samples/
COPY --from=web /web/dist web/dist
USER app
EXPOSE 8001
VOLUME /data
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % __import__('os').getenv('PORT','8001'))"
# Hosting platforms (Render, Koyeb) pass the port in $PORT
CMD ["sh", "-c", "exec uvicorn detective.api:app --host 0.0.0.0 --port ${PORT:-8001}"]
