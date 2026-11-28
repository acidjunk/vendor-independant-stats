"""UXI tests to ``WirelessKpi``: mean per building, band, network type and interval."""

from collections import defaultdict
from statistics import fmean

from wireless_stats.normalized.models import KPI_FIELDS, SensorTest, SubscriptionTags, WirelessKpi
from wireless_stats.normalized.units import bucket


def aggregate(tests: list[SensorTest], tags: SubscriptionTags, interval_s: int = 900) -> list[WirelessKpi]:
    groups: dict[tuple, list[SensorTest]] = defaultdict(list)
    for t in tests:
        groups[(bucket(t.ts, interval_s), t.band, t.network_type)].append(t)

    out = []
    for (ts, band, network_type), rows in sorted(groups.items(), key=lambda kv: (kv[0][0], str(kv[0][1]), kv[0][2])):
        values = {}
        for f in KPI_FIELDS:
            vals = [getattr(r, f) for r in rows if getattr(r, f) is not None]
            values[f] = round(fmean(vals), 4) if vals else None
        if all(v is None for v in values.values()):
            continue  # only PING / HTTP_GET in this interval: no KPI row
        out.append(
            WirelessKpi(
                ts=ts,
                tags=tags,
                band=band,
                network_type=network_type,
                interval_s=interval_s,
                tests=sum(1 for r in rows if any(getattr(r, f) is not None for f in KPI_FIELDS)),
                **values,
            )
        )
    return out
