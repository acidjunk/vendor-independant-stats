# CLAUDE.md

Prototype for "Wireless statistieken v2": vendor wireless payloads -> vendor independent layer -> ThingsDB -> Next.js NOC UI. Architecture, run and seed instructions: `README.md`. Field mapping: `docs/mapping.md`.

## Commands

- Backend tests: `cd backend && uv run pytest` (all must pass before you report done).
- Frontend check: `cd frontend && npx tsc --noEmit && npm run build`.
- Stack and seed: README, "Run it with Docker Compose". On this host the Docker bridge has no DNS during builds: build with `./build-images.sh`, not `docker compose build`.
- Reseed: `docker compose exec backend python scripts/seed.py --reset` (about 90 s; `--days 1` for a quick run).

## Where to change what

- New vendor source, payload field, fixture, seed scenario or incident: use the skill `wireless-vendor-data` (`.claude/skills/`). Its rule: generate data in the vendor's own shape and pass it through the real parsers.
- New normalized field: `normalized/models.py`, the ThingsDB type in `db/schema.ti` **and** every procedure that lists fields explicitly (`add_ap_samples`, `append_*`, `put_*`, `add_experience`), `normalized/field_map.py` (checked by `tests/test_field_map.py`), `docs/mapping.md`.
- Schema changes reach ThingsDB only when the collection is created: reseed with `--reset` after editing `schema.ti`.
- UI text: `frontend/lib/i18n.ts`, in both `nl` and `en` (`en` is typed against `nl`, so `tsc` catches a missing key).
- Colours: tokens in `frontend/app/globals.css`, defined three times (`:root`, the dark media query, `[data-theme="dark"]`); keep the two dark blocks identical. Band colours are a validated palette; use the `dataviz` skill before changing chart colours.
- Customers, locations, buildings: `config/*.yaml`; seed config is generated (`seed.py --write-config`), edit `CUSTOMERS` / `LOCATIONS` in `seed.py` instead.
- aruba-client is pinned to a GitHub commit (0.3.0, branch `uxi-sensors`) in `backend/pyproject.toml`, because PyPI only has 0.2.0. After changing the pin: `uv lock`, then rebuild the backend image.

## ThingsDB gotchas

- A `float?` field rejects an int, and `datetime()` only parses `YYYY-MM-DDTHH:MM:SSZ`. Send rows through `pipeline._json()` / `to_tdb()`, which handle both.
- Nested things come back as ids unless the query ends with a depth: `return x, 3;`.
- Several queries in `api/read.py` are Python f-strings: double the braces of ThingsDB thing literals (`{{name: ''}}`).
- Thing key `-` is reserved (empty raw device keys become `unknown`). Slice lists with `l[a:b]`; `list.has(x)` exists.
- `add_*` / `put_*` procedures remove rows with the same timestamp first (O(n) per row); bulk loads use the `append_*` procedures.

## Verifying UI changes

- Pages are server components that fetch `BACKEND_URL`. To run a production build outside Docker, copy `.next/static` and `public` into `.next/standalone` before `node .next/standalone/server.js`.
- Screenshots and browser checks: local Chromium misses system libraries here; run Playwright in `mcr.microsoft.com/playwright/python:v1.55.0-noble` with `--network host`. For client-side navigation wait with `wait_until="commit"`.

## Conventions

- Docs and code comments in English; the UI is Dutch by default with English as option. No em dashes in docs.
- Seed and fixture data is fictional and marked "(seed)" / `synthetic`; real data (the Orb fixture) is scrubbed.
- `backend/.env` holds credentials: never read, print or commit it; `.env.example` lists the keys.
