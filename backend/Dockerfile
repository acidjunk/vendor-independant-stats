FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.8.17 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml README.md* ./
COPY wireless_stats ./wireless_stats
COPY scripts ./scripts
COPY tests ./tests
RUN uv pip install --system . pytest pytest-asyncio
ENV CONFIG_PATH=/config
EXPOSE 8000
CMD ["uvicorn", "wireless_stats.main:app", "--host", "0.0.0.0", "--port", "8000"]
