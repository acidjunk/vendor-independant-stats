# wireless-stats

Prototype for the technical design *Wireless statistieken v2*: wireless statistics from every vendor (Aruba, Juniper Mist, OpenWiFi, UXI, Orb) are parsed in their own shape, mapped to one vendor independent layer keyed on `subscription_id`, stored in ThingsDB and shown in a NOC style web UI.

## Demo

<video src="https://github.com/acidjunk/vendor-independant-stats/raw/main/docs/stats.mp4" controls muted width="100%"></video>

Video does not play? Open [`docs/stats.mp4`](docs/stats.mp4).

Background per vendor: the design page *Wireless statistieken: vendors naast elkaar* and its vendor pages (UXI, Orb, Aruba, Mist, OpenWiFi).

```text
vendor payload (Aruba, Mist, OpenWiFi, UXI, Orb)
  stored as-is per device              tier 1: raw
  parse -> normalize -> resolve        tier 2: vendor models, mappers, site / BSSID -> subscription
  normalized rows in ThingsDB          tier 3: AP status, building summaries, UXI KPIs, Orb experience
```

| Service | What | Port (localhost only) |
|---|---|---|
| `frontend` | Next.js 15 UI | http://localhost:3000 |
| `backend` | FastAPI: ingest, pipeline, read API | http://localhost:8000 (API docs at `/docs`) |
| `thingsdb` | ThingsDB 1.11.1, built from source | 9200 (socket), 9210 (HTTP API), 8088 (status) |

---

## Run it with Docker Compose

### 1. Prerequisites

- Docker with Compose v2.24 or newer (`docker compose version`); the compose file uses an optional `env_file`.
- About 4 GB of free memory for the full seed. ThingsDB keeps everything in memory; the default seed uses about 2.5 GB.
- Free ports 3000, 8000, 8088, 9200 and 9210 on 127.0.0.1.
- Internet access during the build (Alpine, PyPI, npm, and GitHub for the ThingsDB source and aruba-client).

Nothing else needs to be checked out next to this repository. The backend depends on the Aruba Central and UXI client [aruba-client](https://github.com/workfloworchestrator/aruba-client) 0.3.0; PyPI only has 0.2.0, without the UXI API, so `backend/pyproject.toml` pins the GitHub commit of branch `uxi-sensors` (version 0.3.0). Switch to `aruba-client>=0.3.0` once that is on PyPI.

### 2. Build the images

```sh
docker compose build
```

On hosts where the default Docker bridge network cannot resolve package mirrors during a build (the build then fails with "temporary error" from `apk`, or "Failed to fetch" from `uv`), build with host networking instead. The script builds the same three images with the same tags:

```sh
./build-images.sh
```

The first build takes a few minutes: ThingsDB is compiled from source, because the official image is amd64 only and this prototype also runs on arm64.

### 3. Start the stack

```sh
docker compose up -d
docker compose ps          # thingsdb should report (healthy), backend and frontend Up
curl -s localhost:8000/health
# {"thingsdb":true}
```

The backend waits for ThingsDB to be healthy. On its first start it creates the ThingsDB collection `wireless` from `backend/wireless_stats/db/schema.ti`, and it writes the customers, locations and buildings from `config/*.yaml`. The collection is still empty of measurements at this point, so the UI shows the locations without data.

### 4. Seed

```sh
docker compose exec backend python scripts/seed.py --reset
```

This takes about 90 seconds and prints one line per location, then a summary:

```text
collection wireless created with 30 statements
hs-noord     aruba_central  buildings=3 aps= 69 uxis=5 orbs=1 incidents=dhcp_slow,dns_slow   5.1s
...
{'ap_samples': 825330, 'raw_records': 29760, 'uxi_tests': 369752, 'kpis': 46219, 'orb_samples': 12749, ...}
fixtures loaded
```

What you get: 10 fictional customers with 20 locations (7 Aruba new Central, 2 Aruba classic, 6 Mist, 3 OpenWiFi uCentral, 2 NetExperience), 1230 APs, 69 UXIs and 19 Orbs, with 7 days of history per 15 minutes ending now, plus the test fixtures (customer "Demo"). See [Seed data](#seed-data) for what the data contains.

Seed options:

| Option | Default | Effect |
|---|---|---|
| `--reset` | off | Drop and recreate the collection first. Needed after a schema change, and the normal way to start fresh. |
| `--days N` | 7 | Days of history. Seed time and memory scale with it; `--days 1` is a quick check. |
| `--raw-hours N` | 24 | Hours of raw vendor payloads kept per device (for Vendor vs Normalized). |
| `--no-fixtures` | off | Skip the test fixtures (customer "Demo"). |
| `--write-config` | | Only regenerate `config/locations.seed.yaml` from `backend/wireless_stats/seed.py`, then stop. |

Only the fixtures, without the seed:

```sh
docker compose exec backend python scripts/load_fixtures.py --reset --history 8
```

`--history N` adds N earlier intervals with varied values so the charts have something to show; `--as-is` keeps the fixture timestamps instead of moving them to now.

### 5. Open the UI

- http://localhost:3000: Klanten (customers), Locaties (locations) and Vendor vs Normalized. NL by default, EN and light / dark / auto in the header.
- http://localhost:8000/docs: the API.

### Day to day

```sh
docker compose logs -f backend               # follow the backend
docker compose restart backend               # e.g. after editing config/*.yaml (also picked up live)
docker compose exec backend python -m pytest -q
docker compose stop                          # stop, keep the data
docker compose down                          # remove containers, keep the ThingsDB volume
docker compose down -v                       # remove containers and the ThingsDB volume (all data)
```

- **The data ages.** The seed ends at the moment you run it, and ThingsDB prunes samples older than 7 days and raw payloads older than 2 days every hour. Run `seed.py --reset` again for fresh data.
- **Restarts keep the data.** ThingsDB stores it in the `thingsdb-data` volume; `--init` on an existing data directory only logs a warning.
- **After pulling code changes**, rebuild (`docker compose build` or `./build-images.sh`), then `docker compose up -d`. If `backend/wireless_stats/db/schema.ti` changed, reseed with `--reset`; the backend only creates the collection when it does not exist.
- **Config** in `config/` is mounted read-only into the backend and reloaded when a file changes.

### Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Build fails on `apk add` ("temporary error") or `uv` ("Failed to fetch") | No DNS in the Docker bridge during builds. Use `./build-images.sh`. |
| Backend build fails while downloading `aruba-client` | GitHub is not reachable from the build; check the network, or use `./build-images.sh`. |
| `exec format error` for ThingsDB | An image built for another architecture. Rebuild locally (`docker compose build thingsdb`). |
| UI shows locations but no numbers or charts | Not seeded yet, or the data is older than 7 days and was pruned. Run the seed. |
| ThingsDB errors like `mismatch in type` or an unknown procedure after an update | The schema changed. `seed.py --reset`. |
| ThingsDB container killed or very slow | Not enough memory for the seed. Use `--days 1`, or give Docker more memory. |
| `port is already allocated` | Another process uses 3000, 8000, 8088, 9200 or 9210. Stop it, or change the left side of the port mapping in `docker-compose.yml`. |

---

## Development without containers

ThingsDB in Docker, backend and frontend on the host:

```sh
docker compose up -d thingsdb

cd backend
uv sync --extra dev                  # Python 3.13; installs aruba-client 0.3.0 from GitHub
uv run pytest
uv run python scripts/seed.py --reset
uv run uvicorn wireless_stats.main:app --reload            # http://localhost:8000

cd ../frontend
npm install
BACKEND_URL=http://localhost:8000 npm run dev              # http://localhost:3000
```

The backend reads `THINGSDB_HOST` (default `localhost`), `THINGSDB_PORT`, `THINGSDB_USER` / `THINGSDB_PASSWORD` (default `admin` / `pass`, the ThingsDB defaults after `--init`) and `CONFIG_PATH` (default `../config`) from the environment or `backend/.env`.

---

## Configuration

| What | Where |
|---|---|
| Customers, locations, buildings and the vendor building keys | `config/subscriptions.yaml` (fixtures) and `config/locations.seed.yaml` (seed, generated). Every `config/*.yaml` is read. |
| Smiley thresholds per KPI (placeholders, versioned) | `config/thresholds.yaml` |
| Live sources (credentials, pull interval) | `backend/.env`, see `backend/.env.example` |

The config files stand in for the orchestrator, which is not connected to this prototype.

## Hierarchy

**Customer** (institution) contains **locations** (campuses, exactly one AP vendor each; a customer can mix vendors), which contain **buildings** (wireless subscriptions, keyed on `subscription_id`), which contain **APs** and **sensors** (UXI, Orb). A building inherits the vendor of its location; a mismatch is a config error. Locations at the top level of a config file (`locations:`) belong to the customer `unassigned`.

The resolver links an AP to its building by the vendor site id first (`site_id`: Aruba `siteId`, Mist `site_id`, NetExperience `locationId`; survives a rename), then by site name (also used for UXI groups, which are named after the Aruba site). A sensor measurement is linked through the BSSID of the AP it measured through; when that fails it lands on `unassigned` and is kept.

## What it does

APs and sensors deliver very different data, so the vendor independent layer has two families:

| Family | Sources | Normalized | Design table |
|---|---|---|---|
| AP | Aruba Central (new and classic), Juniper Mist, OpenWiFi uCentral, OpenWiFi NetExperience | `ApStatus` with `RadioStatus` per band, aggregated into `Summary` per building | `wireless_ap_status`, `wireless_summaries` |
| Sensor, UXI | UXI Data Push test results | `SensorTest` per test, aggregated into `WirelessKpi` per building, band and 15 minutes | `wireless_kpis` |
| Sensor, Orb | Orb datasets (scores, responsiveness, web, speed, wifi_link) | `SensorExperience` per sensor and 15 minutes | `wireless_sensor_experience` |

Field by field mapping: [docs/mapping.md](docs/mapping.md). The vendor key to normalized key index used by the UI is `backend/wireless_stats/normalized/field_map.py`.

## Layout

```text
thingsdb/            Dockerfile: ThingsDB 1.11.1 built from source
config/              customers, locations, buildings; smiley thresholds
backend/             FastAPI, Python 3.13, uv
  wireless_stats/
    vendors/         raw pydantic models per source (Aruba reuses aruba-client)
    normalized/      vendor independent models, units, mappers, KPIs, summaries, field map
    resolver.py      site -> subscription, sensor BSSID -> AP -> subscription
    pipeline.py      raw -> parse -> normalize -> resolve -> ThingsDB
    seed.py          seed customers and devices, generated in each vendor's own payload shape
    db/schema.ti     ThingsDB types, procedures, retention task
    ingest/pull.py   live pulls; api/routes.py push endpoints; api/read.py read API
  scripts/           seed.py, load_fixtures.py
  tests/fixtures/    one fixture set per source
frontend/            Next.js 15 (App Router); server components read the backend
.claude/skills/      wireless-vendor-data: rules for faithful vendor data (Claude Code)
```

## Seed data

Every interval is generated in the vendor's own payload shape and goes through the same parsers and mappers as live data. Behaviour over time:

- a school day curve (night and weekend low); utilisation follows the clients;
- APs reboot now and then (uptime back to zero, down for one or two intervals) and change channel (RRM); the noise floor drifts slowly;
- each location has two incidents of different kinds and durations: slow DHCP, DNS or RADIUS, DHCP time-outs, a whole day of 2.4 GHz interference, a switch failure, a UXI offline for hours;
- UXI tests time out now and then; Orbs roam between three nearby APs.

Raw vendor payloads are kept per device (site, organisation, AP or sensor), so Vendor vs Normalized can step through one device over time. The data is reproducible: every value comes from a random generator seeded with device and time. The rules for faithful vendor data, and how to add a source or a scenario, are in the Claude Code skill `.claude/skills/wireless-vendor-data`.

## Fixtures

| Source | File | Origin |
|---|---|---|
| Orb | `orb/orb_testvm_records.json` | **Real rows** from the Orb test VM (2026-11-12). City, state, ISP, SSID, resolvers and test servers removed; `orb_id` and `bssid` replaced by fixture values |
| UXI | `uxi/uxi_datapush_synthetic.json` | Synthetic, from the Data Push test result schema. Includes an epoch timestamp, a wired test and a duplicate delivery |
| Aruba | `aruba/aruba_new_central_synthetic.json`, `aruba_classic_synthetic.json` | Synthetic, keys as parsed by `aruba_client.schema` |
| Mist | `mist/mist_stats_devices_synthetic.json` | Synthetic, from the Mist OpenAPI `stats_ap` |
| OpenWiFi | `openwifi/ucentral_state_synthetic.json`, `netexperience_synthetic.json` | Synthetic. uCentral from the state schema; NetExperience shape inferred from the current wireless stats table |

## Live data

Copy `backend/.env.example` to `backend/.env` and fill in what you have; compose passes it to the backend. A source is active when its credentials are set. `PULL_INTERVAL_S=900` starts a scheduler that pulls every configured source every 15 minutes.

| Source | How | Endpoint |
|---|---|---|
| Aruba Central | pull via aruba-client (MSP token exchange); only sites listed in the config | `POST /pull/aruba` |
| UXI status | pull via aruba-client (GreenLake UXI API: inventory and online status only) | `POST /pull/uxi` |
| UXI tests | **push**: point a Data Push "generic HTTP" destination at the backend | `POST /ingest/uxi` |
| Mist | pull, one call per organisation per page | `POST /pull/mist` |
| OpenWiFi uCentral | pull from owgw per serial | `POST /pull/ucentral` |
| Orb | pull from the Local API per sensor, or push | `POST /pull/orb`, `POST /ingest/orb?dataset=` |
| any AP vendor | push a snapshot in the fixture shape | `POST /ingest/{source}` |

None of the live pulls has run against a real tenant yet; see [Open points](#open-points).

## Read API

| Endpoint | Content |
|---|---|
| `GET /customers`, `GET /customers/{id}?hours=24` | customers with totals and vendors; one customer with its locations and chart series over all its buildings |
| `GET /locations?customer=` | locations with customer, buildings, APs up, UXIs online, clients per band (all, or one customer) |
| `GET /locations/{id}?hours=24` | buildings, and chart series over the buildings (AP side and UXI KPIs per band); hourly means above 48 hours |
| `GET /locations/{id}/aps`, `/locations/{id}/uxis` | all APs or UXIs of a location with their latest values and smiley status |
| `GET /buildings/{id}?hours=24` | one building: series, latest KPIs per band, APs, sensors |
| `GET /aps/{serial}?hours=24` | one AP with its samples (radios per band) |
| `GET /uxis/{id}?hours=48` | one UXI with its tests per interval and band, and the smiley grid (tests are kept 48 hours) |
| `GET /sensors/{id}` | one Orb sensor with its experience samples |
| `GET /raw/{source}/devices`, `GET /raw/{source}?device=` | devices with raw history, and their raw payloads |
| `GET /compare/{source}?device=&index=0` | raw payload of one device next to its normalized form (computed again now), the previous measurement and the field map |
| `GET /thresholds` | the active smiley thresholds and their version |

## Frontend

- **Klanten** groups locations per customer; a customer page has its locations and charts over all its buildings.
- **Locaties** lists all locations (the NOC view) with a customer filter. A location shows its APs and UXIs, each linking to a list and from there to an AP or UXI detail page.
- Filters **Alles / AP's / UXI's** and **24 uur / 7 dagen** change the charts and live in the URL (`toon`, `uren`), so a view can be shared.
- **UXI smiley view**: a sensor by KPI matrix with a 24 hour strip, and per UXI a KPI by hour grid. Faces: smile good, flat fair, frown poor, dashed no data. Thresholds in `config/thresholds.yaml` are placeholders.
- **Vendor vs Normalized**: pick a source and a device; older / newer steps through its measurements. Changed values are marked, the panes scroll in sync, and clicking a line highlights its counterpart on the other side.
- Styling follows the Workflow Orchestrator UI (navy header, Inter, EUI colours), with light, dark and auto mode and NL / EN.

## Bands

The normalized layer knows 2.4, 5 and 6 GHz. 6 GHz (Wi-Fi 6E and 7) comes from Aruba (`band: 6 GHz`), Mist (`radio_stat.band_6`), uCentral (`band: [6G]` or a frequency above 5925 MHz) and UXI (`wifi_frequency` above 5.925 GHz). Not modelled: sub-1 GHz (802.11ah) and 60 GHz (802.11ad/ay), which no platform in scope uses, and Wi-Fi 7 multi-link, which needs a decision on how to count clients per band.

## ThingsDB notes

- ThingsDB keeps everything in memory and is not a time series database. Full production scale with 7 days of history per AP (100k APs is about 67M samples) does not fit; this prototype is about the data structures. The design puts the time series in InfluxDB.
- Types fix field types before the first write: a `float?` field rejects an int.
- `datetime()` only parses `YYYY-MM-DDTHH:MM:SSZ`; `pipeline.to_tdb()` converts every timestamp.
- Query results return nested things as ids unless you ask for depth (`return x, 3;`).

## Open points

- Live pulls are written against the documented APIs but not yet run against real tenants (new Central fleet radio list and AP serial, owgw statistics shape, Orb Local API dataset names).
- Which UXI test feeds which field of the current wireless stats database is an assumption (iPerf3 for HTTP_DL/UL, SPEED for `speed_DL`), as on the v2 page.
- Orb `network_type` 1 = Wi-Fi is inferred; BSSID to AP for Aruba (radio MAC plus low 4 bits) is not tested on real data; the NetExperience model follows the current wireless stats table, the real API is unknown.
- Smiley thresholds are placeholders until the operator sets them.
