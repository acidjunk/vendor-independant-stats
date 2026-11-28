"""Read API for the frontend, plus push and pull endpoints."""

import json
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request

from wireless_stats.ingest import pull as pull_mod
from wireless_stats.normalized.field_map import field_map
from wireless_stats.normalized.models import Source
from wireless_stats.pipeline import AP_SOURCES, Pipeline, normalize_payload
from wireless_stats.settings import settings

router = APIRouter()


def pipeline(request: Request) -> Pipeline:
    return request.app.state.pipeline


# --------------------------------------------------------------------------- ingest


@router.post("/ingest/uxi", tags=["ingest"])
async def ingest_uxi(request: Request, payload: Any = Body(...)):
    """UXI Data Push (generic HTTP endpoint): one test result or a list."""
    return await pipeline(request).ingest_uxi(payload)


@router.post("/ingest/orb", tags=["ingest"])
async def ingest_orb(request: Request, dataset: str | None = None, payload: Any = Body(...)):
    """Orb Data Push: records of one dataset (pass ?dataset= when the records do not carry it)."""
    return await pipeline(request).ingest_orb(payload, dataset)


@router.post("/ingest/{source}", tags=["ingest"])
async def ingest_ap(request: Request, source: Source, payload: Any = Body(...)):
    """AP snapshot in the vendor's own shape (see tests/fixtures/<vendor>/)."""
    if source not in AP_SOURCES:
        raise HTTPException(400, f"use /ingest/{source.value} for sensor data")
    return await pipeline(request).ingest(source, payload)


@router.post("/pull/{name}", tags=["ingest"])
async def pull_now(request: Request, name: str):
    if name not in pull_mod.PULLERS:
        raise HTTPException(404, f"unknown source, choose from {sorted(pull_mod.PULLERS)}")
    try:
        return await pull_mod.pull(name, pipeline(request))
    except pull_mod.SourceNotConfigured as exc:
        raise HTTPException(409, f"{name} not configured: {exc}") from exc


@router.get("/sources", tags=["ingest"])
async def sources():
    return {
        "aruba": bool(settings.aruba_msp_client_id),
        "uxi": bool(settings.aruba_uxi_client_id),
        "mist": bool(settings.mist_api_token and settings.mist_org_ids),
        "ucentral": bool(settings.owgw_url and settings.owgw_serials),
        "orb": bool(settings.orb_local_urls),
        "scheduler_interval_s": settings.pull_interval_s,
    }


# --------------------------------------------------------------------------- read

def _sorted(rows, key="ts"):
    return sorted(rows or [], key=lambda r: r.get(key) or "")


@router.get("/aps/{serial}/samples", tags=["read"])
async def ap_samples(request: Request, serial: str):
    res = await pipeline(request).db.query(
        "ap = .aps.get(serial, nil); if (is_nil(ap)) {return nil;}; return ap.samples.map(|s| s.wrap()), 3;",
        serial=serial,
    )
    if res is None:
        raise HTTPException(404, "unknown AP")
    return _sorted(res)


@router.get("/sensors/{sensor_id}", tags=["read"])
async def sensor_samples(request: Request, sensor_id: str):
    res = await pipeline(request).db.query(
        "s = .sensors.get(sid, nil); if (is_nil(s)) {return nil;}; return s.wrap(), 3;",
        sid=sensor_id,
    )
    if res is None:
        raise HTTPException(404, "unknown sensor")
    res["samples"] = _sorted(res.get("samples"))
    return res


RAW_DEVICES = """
devs = .raw.get(src, {});
devs.keys().map(|k| {
    l = devs.get(k);
    {device_key: k, count: l.len(), newest: l.len() ? l[-1].received_at : nil, oldest: l.len() ? l[0].received_at : nil};
});
"""

RAW_RECORDS = """
devs = .raw.get(src, {});
l = devs.get(dev, []);
start = l.len() - off - n;
start = start < 0 ? 0 : start;
end = l.len() - off;
end = end < 0 ? 0 : end;
return {total: l.len(), rows: l[start:end].map(|r| r.wrap())}, 3;
"""


@router.get("/raw/{source}/devices", tags=["read"])
async def raw_devices(request: Request, source: Source):
    """Devices with stored vendor payloads (site, organisation, AP or sensor), those with history first."""
    rows = await pipeline(request).db.query(RAW_DEVICES, src=source.value)
    # devices with history first (the default is the first one), then by name
    return sorted(rows, key=lambda r: (r["count"] < 2, r["device_key"].lower()))


async def _records(request: Request, source: Source, device: str, offset: int, limit: int) -> tuple[int, list[dict]]:
    res = await pipeline(request).db.query(RAW_RECORDS, src=source.value, dev=device, off=offset, n=limit)
    rows = []
    for r in reversed(res["rows"]):  # newest first
        r.pop("#", None)
        r["payload"] = json.loads(r["payload"])
        rows.append(r)
    return res["total"], rows


@router.get("/raw/{source}", tags=["read"])
async def raw(request: Request, source: Source, device: str | None = None, offset: int = 0, limit: int = 20):
    if device is None:
        devices = await raw_devices(request, source)
        if not devices:
            return {"device_key": None, "total": 0, "rows": []}
        device = devices[0]["device_key"]
    total, rows = await _records(request, source, device, offset, limit)
    return {"device_key": device, "total": total, "rows": rows}


@router.get("/compare/{source}", tags=["read"])
async def compare(request: Request, source: Source, device: str | None = None, index: int = 0):
    """Raw record ``index`` (0 = newest) of one device next to its normalized form, computed again
    now, plus the previous record of the same device so the page can mark what changed.

    Recomputing from the stored raw payload shows that normalizing can be redone (tier 1).
    """
    p = pipeline(request)
    devices = await raw_devices(request, source)
    if not devices:
        raise HTTPException(404, "no raw record")
    if device is None:
        device = devices[0]["device_key"]
    total, rows = await _records(request, source, device, index, 2)
    if not rows:
        raise HTTPException(404, "no raw record")
    norm = lambda payload: normalize_payload(source, payload, p.resolver, settings.interval_s)  # noqa: E731
    cur = rows[0]
    prev = rows[1] if len(rows) > 1 else None
    return {
        "source": source, "device_key": device, "index": index, "total": total,
        "field_map": field_map(source),
        "devices": devices,
        "received_at": cur["received_at"], "raw": cur["payload"], "normalized": norm(cur["payload"]),
        "previous": None if prev is None else {
            "received_at": prev["received_at"], "raw": prev["payload"], "normalized": norm(prev["payload"]),
        },
    }
