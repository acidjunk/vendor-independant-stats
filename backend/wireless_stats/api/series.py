"""Time series for the charts: building rows combined per location, per interval."""

from collections import defaultdict
from datetime import datetime, timedelta

from wireless_stats.normalized.models import KPI_FIELDS


def _ts(row: dict) -> datetime:
    return datetime.fromisoformat(row["ts"].replace("Z", "+00:00"))


def window(rows: list[dict], hours: int) -> list[dict]:
    """Rows of the last ``hours`` before the newest row (not before "now": seed data can be old)."""
    if not rows:
        return []
    newest = max(_ts(r) for r in rows)
    start = newest - timedelta(hours=hours)
    return sorted((r for r in rows if _ts(r) > start), key=lambda r: r["ts"])


def ap_series(summaries: list[dict]) -> list[dict]:
    """Sum counts over buildings per interval; utilisation is the mean weighted by APs up."""
    by_ts: dict[str, list[dict]] = defaultdict(list)
    for s in summaries:
        by_ts[s["ts"]].append(s)
    out = []
    for ts in sorted(by_ts):
        rows = by_ts[ts]
        row = {"ts": ts}
        for f in ("aps_total", "aps_up", "clients_2_4ghz", "clients_5ghz", "clients_6ghz", "clients_total",
                  "sensors_total", "sensors_up"):
            row[f] = sum(r.get(f) or 0 for r in rows)
        for f in ("util_2_4_pct", "util_5_pct", "util_6_pct"):
            pairs = [(r[f], max(r.get("aps_up") or 0, 1)) for r in rows if r.get(f) is not None]
            w = sum(p[1] for p in pairs)
            row[f] = round(sum(v * n for v, n in pairs) / w, 1) if pairs else None
        out.append(row)
    return out


def kpi_series(kpis: list[dict]) -> list[dict]:
    """KPI per interval and band (Wi-Fi only), mean over buildings weighted by number of tests."""
    groups: dict[tuple[str, str | None], list[dict]] = defaultdict(list)
    for k in kpis:
        if k.get("network_type", "wifi") == "wifi":
            groups[(k["ts"], k.get("band"))].append(k)
    out = []
    for (ts, band), rows in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
        row = {"ts": ts, "band": band, "tests": sum(r.get("tests") or 0 for r in rows)}
        for f in KPI_FIELDS:
            pairs = [(r[f], max(r.get("tests") or 0, 1)) for r in rows if r.get(f) is not None]
            w = sum(p[1] for p in pairs)
            row[f] = round(sum(v * n for v, n in pairs) / w, 4) if pairs else None
        out.append(row)
    return out


def latest(rows: list[dict]) -> dict | None:
    return max(rows, key=lambda r: r["ts"]) if rows else None


def step_for(hours: int) -> int:
    """15 minute points up to 2 days, hourly means beyond (7 days = 168 points per line)."""
    return 900 if hours <= 48 else 3600


def _floor(ts: str, seconds: int) -> str:
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    epoch = int(dt.timestamp())
    return datetime.fromtimestamp(epoch - epoch % seconds, tz=dt.tzinfo).strftime("%Y-%m-%dT%H:%M:%SZ")


def _mean(values: list[float | None], digits: int = 2) -> float | None:
    vals = [v for v in values if v is not None]
    return round(sum(vals) / len(vals), digits) if vals else None


def resample_ap(rows: list[dict], seconds: int) -> list[dict]:
    """Mean per bucket of the per interval location rows (counts become averages)."""
    if seconds <= 900:
        return rows
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[_floor(r["ts"], seconds)].append(r)
    out = []
    for ts in sorted(groups):
        g = groups[ts]
        out.append({"ts": ts} | {k: _mean([r.get(k) for r in g], 1) for k in g[0] if k != "ts"})
    return out


def resample_kpi(rows: list[dict], seconds: int) -> list[dict]:
    """Per bucket and band, weighted by tests."""
    if seconds <= 900:
        return rows
    return kpi_series([r | {"ts": _floor(r["ts"], seconds), "network_type": "wifi"} for r in rows])


def resample_samples(samples: list[dict], seconds: int) -> list[dict]:
    """AP samples: mean per bucket of the AP values and of every radio value per band."""
    if seconds <= 900:
        return samples
    groups: dict[str, list[dict]] = defaultdict(list)
    for s in samples:
        groups[_floor(s["ts"], seconds)].append(s)
    out = []
    for ts in sorted(groups):
        g = groups[ts]
        row = {"ts": ts} | {k: _mean([s.get(k) for s in g], 1) for k in ("up", "clients", "uptime_s", "cpu_pct", "mem_free_bytes")}
        bands: dict[str, list[dict]] = defaultdict(list)
        for s in g:
            for r in s.get("radios", []):
                bands[r.get("band")].append(r)
        row["radios"] = [
            {"band": band} | {k: _mean([r.get(k) for r in rs], 1) for k in rs[0] if k not in ("band", "radio_mac", "bssids")}
            for band, rs in bands.items()
        ]
        out.append(row)
    return out


def smiley_grid(tests: list[dict], thresholds, hours: int, step: int = 3600) -> dict:
    """UXI tests -> one cell per KPI per hour: mean over all bands, with its status.

    Columns run back ``hours`` from the newest test; an hour without a value is a cell
    with status None (no data), not good.
    """
    from wireless_stats.normalized.models import KPI_FIELDS
    from wireless_stats.thresholds import worst

    if not tests:
        return {"columns": [], "rows": [], "overall": [], "version": thresholds.version}
    newest = max(_floor(t["ts"], step) for t in tests)
    end = datetime.fromisoformat(newest.replace("Z", "+00:00"))
    columns = [(end - timedelta(seconds=step * i)).strftime("%Y-%m-%dT%H:%M:%SZ") for i in range(hours * 3600 // step - 1, -1, -1)]
    buckets: dict[str, list[dict]] = defaultdict(list)
    for t in tests:
        buckets[_floor(t["ts"], step)].append(t)
    rows = []
    for f in KPI_FIELDS:
        cells = []
        for ts in columns:
            v = _mean([t.get(f) for t in buckets.get(ts, [])], 4)
            cells.append({"ts": ts, "value": v, "status": thresholds.status(f, v)})
        rows.append({"field": f, "cells": cells})
    overall = [{"ts": ts, "status": worst(r["cells"][i]["status"] for r in rows)} for i, ts in enumerate(columns)]
    return {"columns": columns, "rows": rows, "overall": overall, "version": thresholds.version}


def latest_cells(grid: dict) -> dict:
    """Newest cell with a value per KPI (for the sensor x KPI matrix)."""
    out = {}
    for r in grid["rows"]:
        cell = next((c for c in reversed(r["cells"]) if c["value"] is not None), None)
        out[r["field"]] = cell
    return out
