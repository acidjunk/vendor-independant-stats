"""Seed ThingsDB with fictional locations and 7 days of history, plus the fixtures.

    uv run python scripts/seed.py --write-config   # regenerate config/locations.seed.yaml
    uv run python scripts/seed.py --reset          # recreate the collection and seed (about a minute)
    uv run python scripts/seed.py --reset --days 1 # quicker
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from load_fixtures import load as load_fixtures  # noqa: E402

from wireless_stats.db.client import db  # noqa: E402
from wireless_stats.db.migrate import migrate  # noqa: E402
from wireless_stats.pipeline import Pipeline  # noqa: E402
from wireless_stats.resolver import Resolver  # noqa: E402
from wireless_stats.seed import seed, write_config  # noqa: E402
from wireless_stats.settings import settings  # noqa: E402


async def main(reset: bool, days: int, fixtures: bool, raw_hours: int) -> None:
    try:
        await migrate(reset=reset)
        pipeline = Pipeline(db, Resolver.from_config(settings.config_path))
        await pipeline.sync_locations()
        stats = await seed(pipeline, settings.config_path, days=days, raw_hours=raw_hours)
        print(stats)
        if fixtures:
            await load_fixtures(pipeline, log=lambda *_: None)
            print("fixtures loaded")
    finally:
        await db.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--write-config", action="store_true", help="write config/locations.seed.yaml and stop")
    p.add_argument("--reset", action="store_true")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--no-fixtures", action="store_true")
    p.add_argument("--raw-hours", type=int, default=24, help="hours of raw vendor payloads per device")
    a = p.parse_args()
    if a.write_config:
        print(write_config(settings.config_path))
    else:
        asyncio.run(main(a.reset, a.days, not a.no_fixtures, a.raw_hours))
