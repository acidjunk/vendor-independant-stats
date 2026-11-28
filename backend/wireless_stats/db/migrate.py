"""Create the //wireless collection from schema.ti.

    uv run python -m wireless_stats.db.migrate          # create when missing
    uv run python -m wireless_stats.db.migrate --reset  # drop and recreate (prototype)
"""

import argparse
import asyncio
from pathlib import Path

from wireless_stats.db.client import db
from wireless_stats.settings import settings

SCHEMA = Path(__file__).with_name("schema.ti")


def statements() -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    for line in SCHEMA.read_text().splitlines():
        if line.startswith("// ---"):
            parts.append("\n".join(current))
            current = []
        elif not line.lstrip().startswith("//"):
            current.append(line)
    parts.append("\n".join(current))
    return [p.strip() for p in parts if p.strip()]


async def migrate(reset: bool = False) -> None:
    name = settings.thingsdb_collection
    exists = await db.query(f"has_collection('{name}');", scope="@thingsdb")
    if exists and reset:
        await db.query(f"del_collection('{name}');", scope="@thingsdb")
        exists = False
    if exists:
        print(f"collection {name} exists, nothing to do (use --reset to recreate)")
        return
    await db.query(f"new_collection('{name}');", scope="@thingsdb")
    for stmt in statements():
        await db.query(stmt)
    print(f"collection {name} created with {len(statements())} statements")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--reset", action="store_true")
    args = p.parse_args()

    async def _run():
        try:
            await migrate(args.reset)
        finally:
            await db.close()

    asyncio.run(_run())


if __name__ == "__main__":
    main()
