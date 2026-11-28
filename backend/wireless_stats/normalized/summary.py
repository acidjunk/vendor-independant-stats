"""Per building summary for the NWD list page (``wireless_summaries``)."""

from datetime import datetime
from statistics import fmean

from wireless_stats.normalized.models import ApStatus, Band, SubscriptionTags, Summary


def summarize(
    ts: datetime,
    tags: SubscriptionTags,
    aps: list[ApStatus],
    sensors_online: list[bool | None] = (),
    interval_s: int = 900,
) -> Summary:
    """``aps``: the latest status of every AP of the building in this interval."""
    per_band = {Band.B2_4: 0, Band.B5: 0, Band.B6: 0}
    util: dict[Band, list[float]] = {Band.B2_4: [], Band.B5: [], Band.B6: []}
    total = 0
    for ap in aps:
        radio_clients = 0
        for r in ap.radios:
            if r.band in util and r.util_pct is not None and ap.up != 0:
                util[r.band].append(r.util_pct)
            if r.band in per_band and r.clients is not None:
                per_band[r.band] += r.clients
                radio_clients += r.clients
        # AP total can be higher than the sum of radios (wired clients, radios without band)
        total += max(ap.clients or 0, radio_clients)
    return Summary(
        ts=ts,
        tags=tags,
        interval_s=interval_s,
        aps_total=len(aps),
        aps_up=sum(1 for ap in aps if ap.up == 1),
        clients_2_4ghz=per_band[Band.B2_4],
        clients_5ghz=per_band[Band.B5],
        clients_6ghz=per_band[Band.B6],
        clients_total=total,
        sensors_total=len(sensors_online),
        sensors_up=sum(1 for s in sensors_online if s),
        util_2_4_pct=round(fmean(util[Band.B2_4]), 1) if util[Band.B2_4] else None,
        util_5_pct=round(fmean(util[Band.B5]), 1) if util[Band.B5] else None,
        util_6_pct=round(fmean(util[Band.B6]), 1) if util[Band.B6] else None,
    )
