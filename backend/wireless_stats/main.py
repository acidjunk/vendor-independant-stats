"""FastAPI app: ingest (push and pull) and the read API for the Next.js frontend.

    uv run uvicorn wireless_stats.main:app --reload
"""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from wireless_stats.api import read
from wireless_stats.api.routes import router
from wireless_stats.db.client import db
from wireless_stats.db.migrate import migrate
from wireless_stats.ingest.pull import scheduler
from wireless_stats.pipeline import Pipeline
from wireless_stats.resolver import Resolver
from wireless_stats.settings import csv, export_aruba_env, settings
from wireless_stats.thresholds import Thresholds


@asynccontextmanager
async def lifespan(app: FastAPI):
    export_aruba_env()
    await migrate()
    app.state.pipeline = Pipeline(db, Resolver.from_config(settings.config_path))
    await app.state.pipeline.sync_locations()
    app.state.thresholds = Thresholds(settings.config_path / "thresholds.yaml")
    task = asyncio.create_task(scheduler(app.state.pipeline)) if settings.pull_interval_s > 0 else None
    yield
    if task:
        task.cancel()
    await db.close()


app = FastAPI(title="wireless-stats", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=csv(settings.cors_origins), allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
app.include_router(read.router)


@app.get("/health")
async def health():
    return {"thingsdb": bool(await db.query("1;"))}
