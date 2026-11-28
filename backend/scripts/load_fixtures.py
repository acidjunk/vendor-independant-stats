"""Load all fixtures through the full pipeline into ThingsDB.

    uv run python scripts/load_fixtures.py            # timestamps shifted so the newest is "now"
    uv run python scripts/load_fixtures.py --as-is    # keep the fixture timestamps (2026-11-12)
    uv run python scripts/load_fixtures.py --reset    # recreate the collection first
    uv run python scripts/load_fixtures.py --history 8  # also 8 earlier intervals, values varied (demo only)
"""

import math

import argparse
import asyncio
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from wireless_stats.db.client import db
from wireless_stats.db.migrate import migrate
from wireless_stats.normalized.models import Source
from wireless_stats.pipeline import Pipeline
from wireless_stats.resolver import Resolver
from wireless_stats.settings import settings

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
FIXTURE_NOW = datetime(2026, 11, 12, 18, 15, tzinfo=UTC)

ORDER = [
    # APs first: the Orb resolver needs the MAC index
    (Source.ARUBA_CENTRAL, "aruba/aruba_new_central_synthetic.json"),
    (Source.MIST, "mist/mist_stats_devices_synthetic.json"),
    (Source.UCENTRAL, "openwifi/ucentral_state_synthetic.json"),
    (Source.NETEXPERIENCE, "openwifi/netexperience_synthetic.json"),
    (Source.UXI, "uxi/uxi_datapush_synthetic.json"),
    (Source.ORB, "orb/orb_testvm_records.json"),
]
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


VARY = ("_milliseconds", "_seconds", "_bps", "_kbps", "_us", "_score", "clientCount", "num_clients", "util_all")


def vary(obj, factor: float):
    """Demo history: scale measured values so charts have something to show."""
    if isinstance(obj, list):
        return [vary(x, factor) for x in obj]
    if not isinstance(obj, dict):
        return obj
    out = {}
    for k, v in obj.items():
        if isinstance(v, int | float) and not isinstance(v, bool) and k.endswith(VARY) and "lease" not in k:
            scaled = v * factor
            if k.endswith("_score"):
                scaled = min(100.0, scaled)
            out[k] = round(scaled) if isinstance(v, int) else scaled
        else:
            out[k] = vary(v, factor)
    return out


def shift(obj, delta: timedelta, keys=("ts", "timestamp", "time")):
    """Move every timestamp in a fixture by ``delta`` (ISO strings and epoch numbers)."""
    if isinstance(obj, list):
        return [shift(x, delta, keys) for x in obj]
    if not isinstance(obj, dict):
        return obj
    out = {}
    for k, v in obj.items():
        if k in keys and isinstance(v, str) and ISO.match(v):
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
            dt = dt if dt.tzinfo else dt.replace(tzinfo=UTC)
            out[k] = (dt + delta).isoformat()
        elif k in keys and isinstance(v, int | float) and v > 1e9:
            out[k] = v + delta.total_seconds() * (1000 if v > 1e11 else 1)
        else:
            out[k] = shift(v, delta, keys)
    return out


async def load(pipeline: Pipeline, as_is: bool = False, history: int = 0, log=print) -> None:
    delta = timedelta(0) if as_is else datetime.now(tz=UTC) - FIXTURE_NOW
    delta = timedelta(seconds=int(delta.total_seconds()) // settings.interval_s * settings.interval_s)
    for step in range(history, -1, -1):
        factor = 1.0 + 0.25 * math.sin(step * 1.3) if step else 1.0
        for source, rel in ORDER:
            data = json.loads((FIXTURES / rel).read_text())
            data.pop("_note", None)
            payload = data["records"] if source in (Source.UXI, Source.ORB) else data
            payload = shift(payload, delta - timedelta(seconds=step * settings.interval_s))
            if step:
                payload = vary(payload, factor)
            result = await pipeline.ingest(source, payload)
            log(f"{step:2} {source:15} {rel:45} {result}")


async def main(as_is: bool, reset: bool, history: int = 0) -> None:
    try:
        await migrate(reset=reset)
        pipeline = Pipeline(db, Resolver.from_config(settings.config_path))
        await pipeline.sync_locations()
        await load(pipeline, as_is, history)
    finally:
        await db.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--as-is", action="store_true")
    p.add_argument("--reset", action="store_true")
    p.add_argument("--history", type=int, default=0, help="extra earlier intervals with varied values (demo)")
    a = p.parse_args()
    asyncio.run(main(a.as_is, a.reset, a.history))
