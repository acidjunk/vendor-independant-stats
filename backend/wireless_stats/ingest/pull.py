"""Live pulls. A source is active when its credentials are set (see settings.py / README).

Each pull builds the same payload shape as the fixtures and push endpoints, and hands it
to the pipeline, so a live pull and a fixture take exactly the same path.
"""

import asyncio
from collections import defaultdict
from datetime import UTC, datetime

import httpx
import structlog

from wireless_stats.normalized.models import Source
from wireless_stats.pipeline import Pipeline
from wireless_stats.settings import csv, settings

log = structlog.get_logger()


class SourceNotConfigured(Exception):
    pass


def _now() -> str:
    return datetime.now(tz=UTC).isoformat()


# --------------------------------------------------------------------------- Aruba (aruba-client)


def _aruba_snapshots(tenants: list[str], site_filter: set[str]) -> list[dict]:
    """Blocking (pycentral is sync): run in a thread."""
    from aruba_client import get_central_client, get_msp_tenant_names, get_new_central_aps, get_new_central_sites
    from aruba_client.devices import get_access_point_radios, get_radios

    snapshots = []
    for tenant in tenants or get_msp_tenant_names():
        conn = get_central_client(tenant)
        sites = get_new_central_sites(conn).parsed()
        aps = get_new_central_aps(conn).raw
        by_site: dict[str, list[dict]] = defaultdict(list)
        for row in aps:
            by_site[str(row.get("siteId", ""))].append(row)
        for site_id, rows in by_site.items():
            name = sites.resolve_name(site_id) or ""
            if site_filter and name.lower() not in site_filter:
                continue
            radios: dict[str, list[dict]] = defaultdict(list)
            # Fleet radio list per site is one call; it carries the AP serial in most
            # responses (I). Fall back to one call per AP when it does not.
            for r in get_radios(conn, site_id=site_id).raw:
                serial = r.get("serialNumber") or r.get("deviceSerial") or r.get("apSerialNumber")
                if serial:
                    radios[serial].append(r)
            if not radios:
                for ap in rows:
                    radios[ap["serialNumber"]] = get_access_point_radios(conn, ap["serialNumber"]).raw
            snapshots.append({"ts": _now(), "site_name": name, "aps": rows, "radios": radios})
            log.info("aruba_site", tenant=tenant, site=name, aps=len(rows))
    return snapshots


async def pull_aruba(pipeline: Pipeline) -> dict:
    if not settings.aruba_msp_client_id:
        raise SourceNotConfigured("set ARUBA_MSP_CLIENT_ID, ARUBA_MSP_CLIENT_SECRET, ARUBA_MSP_WORKSPACE_ID")
    site_filter = {s.lower() for sub in pipeline.resolver.subscriptions for s in sub.sites}
    snapshots = await asyncio.to_thread(_aruba_snapshots, csv(settings.aruba_tenants), site_filter)
    total = 0
    for snap in snapshots:
        total += len(await pipeline.ingest_aps(Source.ARUBA_CENTRAL, snap, device_key=snap["site_name"]))
    return {"sites": len(snapshots), "aps": total}


# --------------------------------------------------------------------------- UXI (aruba-client)


def _uxi_sensors() -> list[dict]:
    from aruba_client import get_uxi_client, uxi

    client = get_uxi_client()
    out = []
    for s in uxi.get_sensors(client).parsed():
        status = uxi.get_sensor_status(client, s.id).parsed()
        out.append({"serial": s.serial or s.id, "name": s.name, "group": s.group_name, "online": status.is_online})
    return out


async def pull_uxi(pipeline: Pipeline) -> dict:
    """Sensor inventory and status only: the GreenLake UXI API has no test results (Data Push)."""
    if not settings.aruba_uxi_client_id:
        raise SourceNotConfigured("set ARUBA_UXI_CLIENT_ID, ARUBA_UXI_CLIENT_SECRET, ARUBA_UXI_REGION")
    sensors = await asyncio.to_thread(_uxi_sensors)
    await pipeline._raw(Source.UXI, "sensor_status", sensors)
    for s in sensors:
        await pipeline.upsert_uxi_sensor(s["serial"], s["name"], s["group"], online=s["online"])
    return {"sensors": len(sensors), "online": sum(1 for s in sensors if s["online"])}


# --------------------------------------------------------------------------- Mist


async def pull_mist(pipeline: Pipeline) -> dict:
    if not (settings.mist_api_token and settings.mist_org_ids):
        raise SourceNotConfigured("set MIST_API_TOKEN and MIST_ORG_IDS (and MIST_API_URL for non-EU clouds)")
    headers = {"Authorization": f"Token {settings.mist_api_token}"}
    total = 0
    async with httpx.AsyncClient(base_url=settings.mist_api_url, headers=headers, timeout=60) as http:
        for org_id in csv(settings.mist_org_ids):
            sites = (await http.get(f"/api/v1/orgs/{org_id}/sites", params={"limit": 1000})).raise_for_status().json()
            aps, page = [], 1
            while True:  # one call per organisation per page (5000 calls/h per token)
                resp = await http.get(f"/api/v1/orgs/{org_id}/stats/devices", params={"type": "ap", "limit": 1000, "page": page})
                batch = resp.raise_for_status().json()
                aps += batch
                if len(batch) < 1000:
                    break
                page += 1
            payload = {"ts": _now(), "org_id": org_id, "site_names": {s["id"]: s.get("name", "") for s in sites}, "aps": aps}
            total += len(await pipeline.ingest_aps(Source.MIST, payload, device_key=org_id))
    return {"aps": total}


# --------------------------------------------------------------------------- OpenWiFi (owgw)


async def pull_ucentral(pipeline: Pipeline) -> dict:
    if not (settings.owgw_url and settings.owgw_serials):
        raise SourceNotConfigured("set OWGW_URL, OWGW_TOKEN and OWGW_SERIALS")
    headers = {"Authorization": f"Bearer {settings.owgw_token}"}
    n = 0
    async with httpx.AsyncClient(base_url=settings.owgw_url, headers=headers, timeout=30, verify=False) as http:
        for serial in csv(settings.owgw_serials):
            device = (await http.get(f"/api/v1/device/{serial}")).raise_for_status().json()
            stats = (await http.get(f"/api/v1/device/{serial}/statistics", params={"lastOnly": "true"})).raise_for_status().json()
            state = stats.get("data", stats)
            if isinstance(state, list):  # history form: [{"recorded":..., "data": {...}}]
                state = state[-1].get("data", {}) if state else {}
            payload = {"ts": _now(), "venue": device.get("venue", ""), "hostname": device.get("description", serial),
                       "model": device.get("compatible", ""), "connected": device.get("connected"), "state": state}
            await pipeline.ingest_aps(Source.UCENTRAL, payload, device_key=serial)
            n += 1
    return {"aps": n}


# --------------------------------------------------------------------------- Orb (Local API)

# Local API dataset names (Orb docs; the 1m variants are an assumption, I).
ORB_DATASETS = ["scores_1m", "responsiveness_1m", "web_responsiveness_results", "speed_results", "wifi_link_1m"]


async def pull_orb(pipeline: Pipeline) -> dict:
    if not settings.orb_local_urls:
        raise SourceNotConfigured("set ORB_LOCAL_URLS (comma separated, e.g. http://10.0.0.5:7080)")
    rows = 0
    async with httpx.AsyncClient(timeout=30) as http:
        for url in csv(settings.orb_local_urls):
            for dataset in ORB_DATASETS:
                # `id` identifies this caller; the Orb returns records since the last call with that id.
                resp = await http.get(f"{url.rstrip('/')}/api/v2/datasets/{dataset}.json", params={"id": "wireless-stats"})
                if resp.status_code == 404:
                    continue
                records = resp.raise_for_status().json()
                if records:
                    rows += (await pipeline.ingest_orb(records, dataset=dataset))["rows"]
    return {"rows": rows}


PULLERS = {
    "aruba": pull_aruba,
    "uxi": pull_uxi,
    "mist": pull_mist,
    "ucentral": pull_ucentral,
    "orb": pull_orb,
}


async def pull(name: str, pipeline: Pipeline) -> dict:
    return await PULLERS[name](pipeline)


async def scheduler(pipeline: Pipeline) -> None:
    """Pull every configured source every PULL_INTERVAL_S seconds."""
    while True:
        for name in PULLERS:
            try:
                result = await pull(name, pipeline)
                log.info("pull", source=name, **result)
            except SourceNotConfigured:
                pass
            except Exception as exc:  # keep the loop alive; one bad source must not stop the others
                log.warning("pull_failed", source=name, error=str(exc))
        await asyncio.sleep(settings.pull_interval_s)
