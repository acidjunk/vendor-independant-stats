"""Read API for the frontend: locations -> buildings -> APs and UXI sensors, with chart series."""

from fastapi import APIRouter, HTTPException, Query, Request

from wireless_stats.api.series import (
    ap_series, kpi_series, latest, latest_cells, resample_ap, resample_kpi, resample_samples, smiley_grid, step_for,
    window,
)
from wireless_stats.normalized.kpi import aggregate
from wireless_stats.normalized.models import SensorTest

router = APIRouter(tags=["read"])

Hours = Query(24, ge=1, le=24 * 31, description="window before the newest interval")


def _db(request: Request):
    return request.app.state.pipeline.db


def _thresholds(request: Request):
    t = request.app.state.thresholds
    t.reload()
    return t


LOCATIONS = """
rows = .locations.values().map(|loc| {
    subs = loc.subscription_ids.map(|id| .subscriptions.get(id, nil)).filter(|s| !is_nil(s));
    {
        location_id: loc.location_id, name: loc.name, vendor: loc.vendor, customer_id: loc.customer_id,
        customer: .customers.get(loc.customer_id, {name: ''}).name,
        buildings: subs.map(|s| {
            last = s.summaries.len() ? s.summaries.reduce(|a, b| b.ts > a.ts ? b : a) : nil;
            {subscription_id: s.subscription_id, location_name: s.location_name, summary: is_nil(last) ? nil : last.wrap()};
        }),
        aps: .aps.values().filter(|ap| loc.subscription_ids.has(ap.subscription_id)).len(),
        uxis: .sensors.values().filter(|x| x.source == 'uxi' && loc.subscription_ids.has(x.subscription_id)).map(|x| x.online),
        orbs: .sensors.values().filter(|x| x.source == 'orb' && loc.subscription_ids.has(x.subscription_id)).len(),
    };
});
return rows, 4;
"""

LOCATION = """
loc = .locations.get(lid, nil);
if (is_nil(loc)) {
    return nil;
};
subs = loc.subscription_ids.map(|id| .subscriptions.get(id, nil)).filter(|s| !is_nil(s));
res = {
    location_id: loc.location_id, name: loc.name, vendor: loc.vendor, customer_id: loc.customer_id,
    customer: .customers.get(loc.customer_id, {name: ''}).name,
    buildings: subs.map(|s| {
        subscription_id: s.subscription_id, location_name: s.location_name, location_ref: s.location_ref,
        sites: s.sites,
        aps: .aps.values().filter(|ap| ap.subscription_id == s.subscription_id).len(),
        uxis: .sensors.values().filter(|x| x.source == 'uxi' && x.subscription_id == s.subscription_id).len(),
        orbs: .sensors.values().filter(|x| x.source == 'orb' && x.subscription_id == s.subscription_id).len(),
        summaries: s.summaries.map(|x| x.wrap()),
        kpis: s.kpis.map(|x| x.wrap()),
    }),
};
return res, 4;
"""

AP_FIELDS = """{
    serial: ap.serial, hostname: ap.hostname, model: ap.model, ap_mac: ap.ap_mac,
    vendor: ap.vendor, source: ap.source, site: ap.site, last_seen: ap.last_seen,
    subscription_id: ap.subscription_id,
    building: .subscriptions.get(ap.subscription_id, {location_name: ''}).location_name,
    latest: is_nil(last) ? nil : {
        ts: last.ts, up: last.up, clients: last.clients, uptime_s: last.uptime_s,
        cpu_pct: last.cpu_pct, mem_free_bytes: last.mem_free_bytes,
        radios: last.radios.map(|r| r.wrap()),
    },
}"""

LOCATION_APS = f"""
loc = .locations.get(lid, nil);
if (is_nil(loc)) {{
    return nil;
}};
rows = .aps.values().filter(|ap| loc.subscription_ids.has(ap.subscription_id)).map(|ap| {{
    last = ap.samples.len() ? ap.samples.reduce(|a, b| b.ts > a.ts ? b : a) : nil;
    {AP_FIELDS};
}});
return {{location_id: loc.location_id, name: loc.name, vendor: loc.vendor, customer_id: loc.customer_id,
         customer: .customers.get(loc.customer_id, {{name: ''}}).name, aps: rows}}, 5;
"""

SENSOR_FIELDS = """{
    sensor_id: x.sensor_id, name: x.name, source: x.source, group: x.group, online: x.online,
    last_seen: x.last_seen, subscription_id: x.subscription_id,
    building: is_nil(sub) ? '' : sub.location_name,
}"""

LOCATION_UXIS = f"""
loc = .locations.get(lid, nil);
if (is_nil(loc)) {{
    return nil;
}};
rows = .sensors.values().filter(|x| x.source == 'uxi' && loc.subscription_ids.has(x.subscription_id)).map(|x| {{
    sub = .subscriptions.get(x.subscription_id, nil);
    t = is_nil(sub) ? [] : sub.tests.filter(|z| z.sensor_id == x.sensor_id);
    s = {SENSOR_FIELDS};
    s.tests = t.len();
    s.recent = t.map(|z| z.wrap());
    s;
}});
return {{location_id: loc.location_id, name: loc.name, vendor: loc.vendor, customer_id: loc.customer_id,
         customer: .customers.get(loc.customer_id, {{name: ''}}).name, uxis: rows}}, 5;
"""

BUILDING = f"""
s = .subscriptions.get(sid, nil);
if (is_nil(s)) {{
    return nil;
}};
loc = .locations.get(s.location_id, nil);
aps = .aps.values().filter(|ap| ap.subscription_id == sid).map(|ap| {{
    last = ap.samples.len() ? ap.samples.reduce(|a, b| b.ts > a.ts ? b : a) : nil;
    {AP_FIELDS};
}});
sensors = .sensors.values().filter(|x| x.subscription_id == sid).map(|x| {{
    sub = s;
    last = x.samples.len() ? x.samples.reduce(|a, b| b.ts > a.ts ? b : a) : nil;
    r = {SENSOR_FIELDS};
    r.samples = x.samples.len();
    r.latest = is_nil(last) ? nil : last.wrap();
    r;
}});
res = {{
    subscription_id: s.subscription_id, vendor: s.vendor, location_ref: s.location_ref,
    location_name: s.location_name, sites: s.sites, location_id: s.location_id,
    location: is_nil(loc) ? '' : loc.name,
    customer_id: is_nil(loc) ? '' : loc.customer_id, customer: is_nil(loc) ? '' : .customers.get(loc.customer_id, {{name: ''}}).name,
    summaries: s.summaries.map(|x| x.wrap()),
    kpis: s.kpis.map(|x| x.wrap()),
    aps: aps,
    sensors: sensors,
}};
return res, 5;
"""

AP = """
ap = .aps.get(serial, nil);
if (is_nil(ap)) {
    return nil;
};
sub = .subscriptions.get(ap.subscription_id, nil);
loc = is_nil(sub) ? nil : .locations.get(sub.location_id, nil);
res = {
    serial: ap.serial, hostname: ap.hostname, model: ap.model, ap_mac: ap.ap_mac, vendor: ap.vendor,
    source: ap.source, site: ap.site, last_seen: ap.last_seen, subscription_id: ap.subscription_id,
    building: is_nil(sub) ? '' : sub.location_name,
    location_id: is_nil(loc) ? '' : loc.location_id, location: is_nil(loc) ? '' : loc.name,
    customer_id: is_nil(loc) ? '' : loc.customer_id, customer: is_nil(loc) ? '' : .customers.get(loc.customer_id, {name: ''}).name,
    samples: ap.samples.map(|x| x.wrap()),
};
return res, 4;
"""

UXI = f"""
x = .sensors.get(id, nil);
if (is_nil(x)) {{
    return nil;
}};
sub = .subscriptions.get(x.subscription_id, nil);
loc = is_nil(sub) ? nil : .locations.get(sub.location_id, nil);
s = {SENSOR_FIELDS};
s.location_id = is_nil(loc) ? '' : loc.location_id;
s.location = is_nil(loc) ? '' : loc.name;
s.customer_id = is_nil(loc) ? '' : loc.customer_id;
s.customer = is_nil(loc) ? '' : .customers.get(loc.customer_id, {{name: ''}}).name;
s.tests = is_nil(sub) ? [] : sub.tests.filter(|z| z.sensor_id == x.sensor_id).map(|z| z.wrap());
return s, 4;
"""


def _strip(row: dict) -> dict:
    row.pop("#", None)
    return row


def latest_per_band(kpis: list[dict]) -> list[dict]:
    """Newest KPI row per (network type, band). A UXI tests one band per cycle, so the newest
    interval alone often misses bands."""
    out: dict[tuple, dict] = {}
    for k in sorted(kpis, key=lambda k: k["ts"]):
        out[(k["network_type"], k.get("band") or "")] = k
    return [out[key] for key in sorted(out)]


def _sum_latest(buildings: list[dict]) -> dict:
    keys = ("aps_total", "aps_up", "clients_2_4ghz", "clients_5ghz", "clients_6ghz", "clients_total")
    sums = [b["summary"] for b in buildings if b.get("summary")]
    out = {k: sum(s.get(k) or 0 for s in sums) for k in keys}
    out["ts"] = max((s["ts"] for s in sums), default=None)
    return out


@router.get("/locations")
async def locations(request: Request, customer: str | None = None):
    """All locations (the NOC view), or the locations of one customer."""
    rows = await _db(request).query(LOCATIONS)
    out = []
    for r in rows:
        if customer and r["customer_id"] != customer:
            continue
        uxis = r.pop("uxis")
        out.append({
            "location_id": r["location_id"], "name": r["name"], "vendor": r["vendor"],
            "customer_id": r["customer_id"], "customer": r["customer"],
            "buildings": len(r["buildings"]), "aps": r["aps"], "orbs": r["orbs"],
            "uxis_total": len(uxis), "uxis_online": sum(1 for u in uxis if u),
            "summary": _sum_latest(r["buildings"]),
        })
    # unassigned last, the rest by customer and name
    return sorted(out, key=lambda r: (r["location_id"] == "unassigned", r["customer"].lower(), r["name"].lower()))


SUM_KEYS = ("aps_total", "aps_up", "clients_2_4ghz", "clients_5ghz", "clients_6ghz", "clients_total")


def _sum_rows(rows: list[dict]) -> dict:
    out = {k: sum(r["summary"].get(k) or 0 for r in rows) for k in SUM_KEYS}
    out["ts"] = max((r["summary"]["ts"] for r in rows if r["summary"].get("ts")), default=None)
    return out


@router.get("/customers")
async def customers(request: Request):
    """Customers (institutions) with their locations, totals and AP vendors."""
    rows = await locations(request)
    names = await _db(request).query(".customers.values().map(|c| [c.customer_id, c.name]);")
    out = []
    for cid, name in names:
        locs = [r for r in rows if r["customer_id"] == cid]
        out.append({
            "customer_id": cid, "name": name, "locations": len(locs),
            "vendors": sorted({r["vendor"] for r in locs}),
            "buildings": sum(r["buildings"] for r in locs), "aps": sum(r["aps"] for r in locs),
            "uxis_total": sum(r["uxis_total"] for r in locs), "uxis_online": sum(r["uxis_online"] for r in locs),
            "orbs": sum(r["orbs"] for r in locs), "summary": _sum_rows(locs),
        })
    return sorted(out, key=lambda c: (c["customer_id"] == "unassigned", c["name"].lower()))


@router.get("/customers/{cid}")
async def customer(request: Request, cid: str, hours: int = Hours):
    """One customer: its locations, and chart series over all its buildings."""
    name = await _db(request).query("c = .customers.get(cid, nil); is_nil(c) ? nil : c.name;", cid=cid)
    if name is None:
        raise HTTPException(404, "unknown customer")
    rows = await locations(request, customer=cid)
    all_summaries, all_kpis = [], []
    for r in rows:
        res = await _db(request).query(LOCATION, lid=r["location_id"])
        for b in res["buildings"]:
            all_summaries += [_strip(x) for x in b["summaries"]]
            all_kpis += [_strip(x) for x in b["kpis"]]
    step = step_for(hours)
    return {
        "customer_id": cid, "name": name, "locations": rows, "summary": _sum_rows(rows), "hours": hours, "step_s": step,
        "vendors": sorted({r["vendor"] for r in rows}),
        "aps": sum(r["aps"] for r in rows), "uxis_total": sum(r["uxis_total"] for r in rows),
        "uxis_online": sum(r["uxis_online"] for r in rows), "buildings": sum(r["buildings"] for r in rows),
        "ap_series": resample_ap(ap_series(window(all_summaries, hours)), step),
        "kpi_series": resample_kpi(kpi_series(window(all_kpis, hours)), step),
    }


@router.get("/locations/{lid}")
async def location(request: Request, lid: str, hours: int = Hours):
    res = await _db(request).query(LOCATION, lid=lid)
    if res is None:
        raise HTTPException(404, "unknown location")
    all_summaries, all_kpis, buildings = [], [], []
    for b in res["buildings"]:
        summaries = [_strip(s) for s in b.pop("summaries")]
        kpis = [_strip(k) for k in b.pop("kpis")]
        all_summaries += summaries
        all_kpis += kpis
        b["summary"] = latest(summaries)
        b["kpis"] = latest_per_band(kpis)
        buildings.append(b)
    res["buildings"] = sorted(buildings, key=lambda b: b["location_name"].lower())
    res["summary"] = _sum_latest(buildings)
    res["aps"] = sum(b["aps"] for b in buildings)
    res["uxis"] = sum(b["uxis"] for b in buildings)
    res["orbs"] = sum(b["orbs"] for b in buildings)
    res["hours"] = hours
    res["step_s"] = step = step_for(hours)
    res["ap_series"] = resample_ap(ap_series(window(all_summaries, hours)), step)
    res["kpi_series"] = resample_kpi(kpi_series(window(all_kpis, hours)), step)
    return res


@router.get("/locations/{lid}/aps")
async def location_aps(request: Request, lid: str):
    res = await _db(request).query(LOCATION_APS, lid=lid)
    if res is None:
        raise HTTPException(404, "unknown location")
    res["aps"] = sorted(res["aps"], key=lambda a: (a["building"].lower(), a["hostname"]))
    return res


@router.get("/locations/{lid}/uxis")
async def location_uxis(request: Request, lid: str):
    res = await _db(request).query(LOCATION_UXIS, lid=lid)
    if res is None:
        raise HTTPException(404, "unknown location")
    thresholds = _thresholds(request)
    for u in res["uxis"]:
        tests = sorted(u.pop("recent"), key=lambda t: t["ts"])
        grid = smiley_grid(tests, thresholds, hours=24)
        u["strip"] = grid["overall"]
        u["matrix"] = latest_cells(grid)
        last: dict[str, dict] = {}
        for t in tests:
            last[t["test_code"]] = t
        u["last"] = {
            "ts": max((t["ts"] for t in last.values()), default=None),
            "band": (last.get("DHCP") or {}).get("band"),
            "dhcp_time_s": (last.get("DHCP") or {}).get("dhcp_time_s"),
            "dns_time_s": (last.get("DNS_RESOLVE") or {}).get("dns_time_s"),
            "mos": (last.get("VOIP_MOS") or {}).get("mos"),
            "http_dl_mbps": (last.get("IPERF3") or {}).get("http_dl_mbps"),
        }
    res["uxis"] = sorted(res["uxis"], key=lambda u: (u["building"].lower(), u["name"]))
    res["thresholds_version"] = thresholds.version
    return res


@router.get("/buildings/{sid}")
async def building(request: Request, sid: str, hours: int = Hours):
    res = await _db(request).query(BUILDING, sid=sid)
    if res is None:
        raise HTTPException(404, "unknown building")
    summaries = [_strip(s) for s in res.pop("summaries")]
    kpis = [_strip(k) for k in res.pop("kpis")]
    res["summary"] = latest(summaries)
    res["kpis"] = latest_per_band(kpis)
    res["hours"] = hours
    res["step_s"] = step = step_for(hours)
    res["ap_series"] = resample_ap(ap_series(window(summaries, hours)), step)
    res["kpi_series"] = resample_kpi(kpi_series(window(kpis, hours)), step)
    res["aps"] = sorted(res["aps"], key=lambda a: a["hostname"])
    return res


@router.get("/aps/{serial}")
async def ap_detail(request: Request, serial: str, hours: int = Hours):
    res = await _db(request).query(AP, serial=serial)
    if res is None:
        raise HTTPException(404, "unknown AP")
    samples = [_strip(s) for s in res.pop("samples")]
    for s in samples:
        for r in s.get("radios", []):
            _strip(r)
    res["latest"] = latest(samples)
    res["hours"] = hours
    res["step_s"] = step = step_for(hours)
    res["samples"] = resample_samples(window(samples, hours), step)
    return res


@router.get("/uxis/{sensor_id}")
async def uxi_detail(request: Request, sensor_id: str, hours: int = Query(48, ge=1, le=24 * 7)):
    res = await _db(request).query(UXI, id=sensor_id)
    if res is None or res.get("source") != "uxi":
        raise HTTPException(404, "unknown UXI sensor")
    tests = [SensorTest.model_validate(_strip(t)) for t in res.pop("tests")]
    rows = window([t.model_dump(mode="json") | {"ts": t.ts.strftime("%Y-%m-%dT%H:%M:%SZ")} for t in tests], hours)
    in_window = [SensorTest.model_validate(r) for r in rows]
    per_interval = [k.model_dump(mode="json") for k in aggregate(in_window, request.app.state.pipeline.resolver.by_id(res["subscription_id"]))]
    for k in per_interval:
        k["ts"] = k["ts"].replace("+00:00", "Z")
    res["hours"] = hours
    res["tests_total"] = len(tests)
    res["kpi_series"] = kpi_series(per_interval)
    res["recent"] = list(reversed(rows[-40:]))
    res["grid"] = smiley_grid(rows, _thresholds(request), hours=hours)
    return res


@router.get("/thresholds")
async def thresholds(request: Request):
    return _thresholds(request).as_dict()
