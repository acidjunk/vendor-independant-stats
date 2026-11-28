"""Tier 2 of the design: raw vendor data in, normalized rows out, both stored in ThingsDB.

Every ingest (push or pull) follows the same steps:
1. store the untouched payload (``add_raw``) so normalizing can be redone later
2. parse with the vendor models
3. map to the vendor independent layer
4. resolve the subscription keys (subscription by site / group, or by BSSID for Orb)
5. write the normalized rows and update the derived rows (KPIs, summary)
"""

import json
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any

import structlog

from wireless_stats.db.client import ThingsDB
from wireless_stats.normalized import ap as ap_map
from wireless_stats.normalized import sensor as sensor_map
from wireless_stats.normalized.kpi import aggregate
from wireless_stats.normalized.models import UNASSIGNED, ApStatus, SensorTest, Source
from wireless_stats.normalized.summary import summarize
from wireless_stats.normalized.units import bucket
from wireless_stats.resolver import Resolver
from wireless_stats.settings import settings
from wireless_stats.vendors.aruba.models import parse_classic, parse_new_central
from wireless_stats.vendors.mist.models import parse as parse_mist
from wireless_stats.vendors.openwifi.netexperience import parse as parse_netexperience
from wireless_stats.vendors.openwifi.ucentral import parse as parse_ucentral
from wireless_stats.vendors.orb.models import parse as parse_orb
from wireless_stats.vendors.uxi.models import parse as parse_uxi

log = structlog.get_logger()

AP_SOURCES = {
    Source.ARUBA_CENTRAL: lambda p: ap_map.from_aruba(parse_new_central(p)),
    Source.ARUBA_CLASSIC: lambda p: ap_map.from_aruba_classic(parse_classic(p)),
    Source.MIST: lambda p: ap_map.from_mist(parse_mist(p)),
    Source.UCENTRAL: lambda p: [ap_map.from_ucentral(parse_ucentral(p))],
    Source.NETEXPERIENCE: lambda p: ap_map.from_netexperience(parse_netexperience(p)),
}

MAC_LOOKUP = """
found = macs.find(|m| .mac_index.has(m));
if (is_nil(found)) {
    return nil;
};
ap = .aps.get(.mac_index.get(found));
{serial: ap.serial, hostname: ap.hostname, subscription_id: ap.subscription_id, site: ap.site};
"""

APS_IN_INTERVAL = """
from = datetime(start);
to = datetime(end);
rows = .aps.values().filter(|ap| ap.subscription_id == sid).map(|ap| {
    s = ap.samples.filter(|x| x.ts >= from && x.ts < to);
    if (s.len() == 0) {
        return nil;
    };
    last = s.reduce(|a, b| b.ts > a.ts ? b : a);
    {
        serial: ap.serial, hostname: ap.hostname, model: ap.model, ap_mac: ap.ap_mac,
        vendor: ap.vendor, source: ap.source, site: ap.site,
        ts: last.ts, up: last.up, clients: last.clients, uptime_s: last.uptime_s,
        cpu_pct: last.cpu_pct, mem_free_bytes: last.mem_free_bytes,
        radios: last.radios.map(|r| r.wrap()),
    };
}).filter(|x| !is_nil(x));
return rows, 3;
"""

SENSORS_ONLINE = """
from = datetime(start);
.sensors.values().filter(|s| s.subscription_id == sid).map(|s|
    is_nil(s.online) ? (is_nil(s.last_seen) ? nil : s.last_seen >= from) : s.online
);
"""

TESTS_IN_RANGE = """
sub = .subscriptions.get(sid);
from = datetime(start);
to = datetime(end);
sub.tests.filter(|t| t.ts >= from && t.ts < to).map(|t| t.wrap());
"""


def tdb_time(dt: datetime) -> str:
    """ThingsDB ``datetime()`` only accepts YYYY-MM-DDTHH:MM:SSZ (no fraction, no +00:00)."""
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_tdb(obj: Any) -> Any:
    if isinstance(obj, datetime):
        return tdb_time(obj)
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, dict):
        return {k: to_tdb(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple | set):
        return [to_tdb(v) for v in obj]
    return obj


def default_device_key(source: Source, payload: Any, rows: list[ApStatus]) -> str:
    """Raw history key when the caller gives none: what one payload describes."""
    if source == Source.UCENTRAL:
        return rows[0].serial if rows else ""
    if source == Source.MIST and isinstance(payload, dict) and payload.get("org_id"):
        return f"org-{payload['org_id']}" if not str(payload["org_id"]).startswith("org-") else payload["org_id"]
    sites = sorted({r.site for r in rows if r.site})
    return ", ".join(sites)


def split_by_device(source: Source, records: list[dict]) -> dict[str, list[dict]]:
    """A push batch can hold several sensors; raw history is kept per sensor, records untouched."""
    out: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        if source == Source.UXI:
            ctx = r.get("context") or {}
            key = ctx.get("sensor_serial") or ctx.get("sensor_uid") or ""
        else:
            key = r.get("orb_id", "")
        out[key].append(r)
    return dict(out)


def normalize_payload(source: Source, payload: Any, resolver: Resolver, interval_s: int) -> list[dict]:
    """Normalized form of one stored raw payload, computed again now (used by Vendor vs Normalized)."""
    if source == Source.UXI:
        return [t.model_dump(mode="json") | {"subscription": resolver.by_site(t.group).model_dump(mode="json")}
                for t in (sensor_map.from_uxi(r) for r in parse_uxi(payload)) if t]
    if source == Source.ORB:
        # the BSSID is shown here only to explain the resolver; it is never stored in normalized rows
        return [e.model_dump(mode="json") | {"bssid_for_resolver": e.bssid}
                for e in sensor_map.from_orb(parse_orb(payload), interval_s)]
    rows = AP_SOURCES[source](payload)
    for r in rows:
        r.tags = resolver.by_site_ref(r.site_id, r.site)
    return [r.model_dump(mode="json") for r in rows]


def _json(model) -> dict:
    """Pydantic model to ThingsDB arguments. Excluded fields (bssid) are not sent."""
    return to_tdb(model.model_dump())


class Pipeline:
    def __init__(self, db: ThingsDB, resolver: Resolver, interval_s: int | None = None) -> None:
        self.db = db
        self.resolver = resolver
        self.interval_s = interval_s or settings.interval_s

    # ------------------------------------------------------------------ setup

    async def sync_locations(self) -> int:
        """Write customers, locations and buildings from config/*.yaml to ThingsDB (incl. ``unassigned``)."""
        for cust in self.resolver.customers:
            for loc in cust.locations:
                for sub in loc.subscriptions:
                    await self.db.run("upsert_subscription", {
                        **_json(sub.tags), "location_id": loc.location_id, "sites": sub.sites,
                    })
                await self.db.run("upsert_location", {
                    "location_id": loc.location_id, "name": loc.name, "vendor": loc.vendor.value,
                    "customer_id": cust.customer_id,
                    "subscription_ids": [s.subscription_id for s in loc.subscriptions],
                })
            await self.db.run("upsert_customer", {
                "customer_id": cust.customer_id, "name": cust.name,
                "location_ids": [loc.location_id for loc in cust.locations],
            })
        return len(self.resolver.locations)

    async def reload_config(self) -> None:
        if self.resolver.reload_if_changed():
            await self.sync_locations()

    async def _raw(self, source: str, device_key: str, payload: Any, received_at: datetime | None = None) -> None:
        when = received_at or datetime.now(tz=UTC)
        await self.db.run("add_raw", source, device_key, tdb_time(when), json.dumps(payload))

    # ------------------------------------------------------------------ AP side

    async def ingest_aps(self, source: Source, payload: Any, device_key: str = "") -> list[ApStatus]:
        rows = AP_SOURCES[source](payload)
        await self._raw(source, device_key or default_device_key(source, payload, rows), payload)
        for row in rows:
            row.tags = self.resolver.by_site_ref(row.site_id, row.site)
        if rows:
            await self.db.run("add_ap_samples", [_json(r) for r in rows])
        for sid, ts in {(r.tags.subscription_id, bucket(r.ts, self.interval_s)) for r in rows}:
            await self.update_summary(sid, ts)
        log.info("ingest_aps", source=source, aps=len(rows))
        return rows

    async def _refresh_summaries(self, keys: set[tuple[str, datetime]]) -> None:
        """Sensor counts are part of the summary, so refresh it after a sensor ingest."""
        for sid, ts in keys:
            if sid != UNASSIGNED:
                await self.update_summary(sid, ts)

    async def update_summary(self, subscription_id: str, ts: datetime) -> None:
        start, end = ts, ts + timedelta(seconds=self.interval_s)
        aps = await self.db.query(APS_IN_INTERVAL, sid=subscription_id, start=tdb_time(start), end=tdb_time(end))
        aps = [ApStatus.model_validate(a) for a in aps]
        if not aps:
            return  # no AP data in this interval (sensor data only): nothing to summarize
        sensors = await self.db.query(SENSORS_ONLINE, sid=subscription_id, start=tdb_time(end - timedelta(hours=1)))
        summary = summarize(ts, self.resolver.by_id(subscription_id), aps, sensors, self.interval_s)
        await self.db.run("put_summary", subscription_id, _json(summary))

    # ------------------------------------------------------------------ sensors: UXI

    async def upsert_uxi_sensor(self, sensor_id: str, name: str, group: str, online: bool | None = None,
                                last_seen: datetime | None = None) -> None:
        tags = self.resolver.by_site(group)
        await self.db.run("upsert_sensor", {
            "sensor_id": sensor_id, "name": name, "source": Source.UXI, "group": group,
            "subscription_id": tags.subscription_id, "online": online,
            "last_seen": tdb_time(last_seen) if last_seen else None,
        })

    async def ingest_uxi(self, payload: Any) -> dict:
        records = payload.get("records", payload) if isinstance(payload, dict) else payload
        if isinstance(records, dict):
            records = [records]
        for key, recs in split_by_device(Source.UXI, records).items():
            await self._raw(Source.UXI, key, recs)
        tests = [t for t in (sensor_map.from_uxi(r) for r in parse_uxi(records)) if t]

        by_sub: dict[str, list[SensorTest]] = defaultdict(list)
        sensors: dict[str, SensorTest] = {}
        for t in tests:
            by_sub[self.resolver.by_site(t.group).subscription_id].append(t)
            if t.sensor_id not in sensors or t.ts > sensors[t.sensor_id].ts:
                sensors[t.sensor_id] = t

        for s in sensors.values():
            await self.upsert_uxi_sensor(s.sensor_id, s.sensor_name, s.group, last_seen=s.ts)

        added = 0
        for sid, rows in by_sub.items():
            added += await self.db.run("add_sensor_tests", sid, [_json(r) for r in rows])
            await self.recompute_kpis(sid, {bucket(r.ts, self.interval_s) for r in rows})
        await self._refresh_summaries({(sid, bucket(r.ts, self.interval_s)) for sid, rows in by_sub.items() for r in rows})
        log.info("ingest_uxi", tests=len(tests), added=added)
        return {"tests": len(tests), "added": added, "duplicates": len(tests) - added}

    async def recompute_kpis(self, subscription_id: str, buckets: set[datetime]) -> None:
        tags = self.resolver.by_id(subscription_id)
        for ts in sorted(buckets):
            end = ts + timedelta(seconds=self.interval_s)
            rows = await self.db.query(TESTS_IN_RANGE, sid=subscription_id, start=tdb_time(ts), end=tdb_time(end))
            kpis = aggregate([SensorTest.model_validate(r) for r in rows], tags, self.interval_s)
            if kpis:
                await self.db.run("put_kpis", subscription_id, [{**_json(k), "tags": None} for k in kpis])

    # ------------------------------------------------------------------ sensors: Orb

    async def mac_lookup(self, macs: list[str]) -> dict | None:
        return await self.db.query(MAC_LOOKUP, macs=macs)

    async def ingest_orb(self, payload: Any, dataset: str | None = None) -> dict:
        recs = payload.get("records", [payload]) if isinstance(payload, dict) else payload
        for key, part in split_by_device(Source.ORB, recs).items():
            await self._raw(Source.ORB, key, part)
        rows = sensor_map.from_orb(parse_orb(payload, dataset), self.interval_s)
        unresolved = 0
        for row in rows:
            tags, ap = await self.resolver.by_bssid(row.bssid, self.mac_lookup)
            row.tags = tags
            if ap:
                row.ap_serial, row.ap_name = ap["serial"], ap["hostname"]
            if tags.subscription_id == UNASSIGNED:
                unresolved += 1
            await self.db.run("upsert_sensor", {
                "sensor_id": row.sensor_id, "name": row.sensor_name, "source": Source.ORB, "group": "",
                "subscription_id": tags.subscription_id, "online": None, "last_seen": None,
            })
            await self.db.run("add_experience", row.sensor_id, [_json(row)])
        await self._refresh_summaries({(r.tags.subscription_id, r.ts) for r in rows})
        log.info("ingest_orb", rows=len(rows), unassigned=unresolved)
        return {"rows": len(rows), "unassigned": unresolved}

    # ------------------------------------------------------------------ dispatch

    async def ingest(self, source: Source, payload: Any, device_key: str = "") -> Any:
        await self.reload_config()
        if source == Source.UXI:
            return await self.ingest_uxi(payload)
        if source == Source.ORB:
            return await self.ingest_orb(payload)
        rows = await self.ingest_aps(source, payload, device_key)
        return {"aps": len(rows)}
