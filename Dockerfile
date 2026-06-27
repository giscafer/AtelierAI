# Stage 1: Build React UI
FROM node:20-slim AS ui-build
WORKDIR /app/ui
COPY ui/package.json ui/yarn.lock ./
RUN corepack enable && yarn install --frozen-lockfile
COPY ui/ ./
RUN yarn build

# Stage 2: Python runtime
FROM python:3.11-slim
WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY src/ ./src/
COPY --from=ui-build /app/src/ai_fashion_house/web/static ./src/ai_fashion_house/web/static/

RUN pip install --no-cache-dir uv \
  && uv sync --frozen \
  && uv pip install -e .

ENV PATH="/app/.venv/bin:$PATH"
ENV PORT=8080
EXPOSE 8080

CMD ["sh", "-c", "ai-fashion-house start --host 0.0.0.0 --port ${PORT} --workers 1"]
