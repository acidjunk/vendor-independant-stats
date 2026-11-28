"""Sensor side: UXI test results to ``SensorTest``, Orb datasets to ``SensorExperience``."""

from collections import Counter, defaultdict
from statistics import fmean

from wireless_stats.normalized.models import NetworkType, SensorExperience, SensorTest
from wireless_stats.normalized.units import (
    band_from_frequency,
    band_from_name,
    bps_to_mbps,
    bucket,
    clean_text,
    kbps_to_mbps,
    ms_to_s,
    normalize_mac,
    to_int,
    us_to_ms,
    us_to_s,
    width_mhz,
)
from wireless_stats.vendors.orb.models import Responsiveness, Scores, Speed, WebResponsiveness, WifiLink
from wireless_stats.vendors.uxi.models import TestResult

# --------------------------------------------------------------------------- UXI

# Which UXI test feeds which KPI. HTTP_DL/UL in the current wireless stats database are the 50 Mbit/s iPerf3
# test (Wireless statistieken v2, assumption until checked with SHOW FIELD KEYS).
KPI_TESTS = {"AP_ASSOC", "IEEE8021X_AUTH", "DHCP", "DNS_RESOLVE", "VOIP_MOS", "IPERF2", "IPERF3", "SPEED", "LIBRESPEED"}
EXTRA_TESTS = {"PING", "HTTP_GET"}


def from_uxi(t: TestResult) -> SensorTest | None:
    """None for tests that feed no normalized field (AP_SCAN, WIFI_STATS, TELNET ...)."""
    if t.code not in KPI_TESTS | EXTRA_TESTS:
        return None
    c = t.context
    lan = (c.interface_type or "").lower() == "ethernet" or (c.interface_name or "").startswith("eth")
    row = SensorTest(
        ts=t.timestamp,
        test_uid=t.dedup_key,
        sensor_id=t.sensor_id,
        sensor_name=c.sensor_name or "",
        group=c.hierarchy_node_name or "",
        network_type=NetworkType.LAN if lan else NetworkType.WIFI,
        band=None if lan else band_from_frequency(c.wifi_frequency),
        test_code=t.code,
        bssid=normalize_mac(c.wifi_bssid),
        rssi_dbm=c.wifi_signal_level,
    )
    match t.code:
        case "AP_ASSOC":
            row.assoc_time_s = ms_to_s(t.connect_time_milliseconds)
            row.radius_time_s = t.eap_time_seconds
        case "IEEE8021X_AUTH":
            row.radius_time_s = t.eap_time_seconds
        case "DHCP":
            row.dhcp_time_s = ms_to_s(t.dora_time_milliseconds)
        case "DNS_RESOLVE":
            row.dns_time_s = ms_to_s(t.resolve_time_milliseconds)
        case "VOIP_MOS":
            row.mos = t.mean_opinion_score
            _ping(row, t)
        case "IPERF2" | "IPERF3":
            row.http_dl_mbps = bps_to_mbps(t.speed_download_bps)
            row.http_ul_mbps = bps_to_mbps(t.speed_upload_bps)
        case "SPEED" | "LIBRESPEED":
            row.internet_dl_mbps = bps_to_mbps(t.speed_download_bps)
        case "PING":
            _ping(row, t)
        case "HTTP_GET":
            row.web_time_s = ms_to_s(t.request_time_milliseconds)
    return row


def _ping(row: SensorTest, t: TestResult) -> None:
    row.latency_ms = t.latency_milliseconds
    row.jitter_ms = t.jitter_milliseconds
    if t.packets_sent:
        lost = t.packets_dropped if t.packets_dropped is not None else t.packets_sent - (t.packets_received or 0)
        row.packet_loss_pct = 100.0 * lost / t.packets_sent


# --------------------------------------------------------------------------- Orb

OrbRecord = Scores | Responsiveness | WebResponsiveness | Speed | WifiLink


def _mean(values) -> float | None:
    vals = [v for v in values if v is not None]
    return fmean(vals) if vals else None


def from_orb(records: list[OrbRecord], interval_s: int = 900) -> list[SensorExperience]:
    """Merge the Orb datasets of one sensor into one row per interval.

    Means per interval; ``ap_changes`` counts BSSID changes between consecutive samples.
    The dominant BSSID of the interval is kept (excluded from storage) for the resolver.
    """
    groups: dict[tuple[str, object], list[OrbRecord]] = defaultdict(list)
    for r in records:
        groups[(r.orb_id, bucket(r.timestamp, interval_s))].append(r)

    out = []
    for (orb_id, ts), recs in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        by = defaultdict(list)
        for r in recs:
            by[type(r)].append(r)
        scores, resp, web = by[Scores], by[Responsiveness], by[WebResponsiveness]
        speed, link = by[Speed], by[WifiLink]

        ordered = sorted(recs, key=lambda r: r.timestamp)
        bssids = [normalize_mac(r.bssid) for r in ordered if normalize_mac(r.bssid)]
        changes = sum(1 for a, b in zip(bssids, bssids[1:]) if a != b)
        wifi = any(r.is_wifi for r in recs)
        last_link = max(link, key=lambda r: r.timestamp) if link else None

        band = None
        if last_link:
            band = band_from_name(last_link.channel_band) or band_from_frequency(last_link.frequency_mhz)

        out.append(
            SensorExperience(
                ts=ts,
                sensor_id=orb_id,
                sensor_name=recs[0].orb_name or recs[0].device_name,
                band=band,
                network_type=NetworkType.WIFI if wifi else NetworkType.LAN,
                phy_mode=clean_text(last_link.phy_mode) if last_link else "",
                interval_s=interval_s,
                bssid=Counter(bssids).most_common(1)[0][0] if bssids else "",
                orb_score=_mean(r.orb_score for r in scores),
                responsiveness_score=_mean(r.responsiveness_score for r in scores),
                reliability_score=_mean(r.reliability_score for r in scores),
                speed_score=_mean(r.speed_score for r in scores),
                dns_time_s=us_to_s(_mean(r.dns_us for r in web)),
                web_ttfb_s=us_to_s(_mean(r.ttfb_us for r in web)),
                internet_dl_mbps=kbps_to_mbps(_mean(r.download_kbps for r in speed)),
                internet_ul_mbps=kbps_to_mbps(_mean(r.upload_kbps for r in speed)),
                latency_ms=us_to_ms(_mean(r.latency_avg_us for r in resp)),
                jitter_ms=us_to_ms(_mean(r.jitter_avg_us for r in resp)),
                packet_loss_pct=_mean(r.packet_loss_pct for r in resp),
                router_latency_ms=us_to_ms(_mean(r.router_latency_avg_us for r in resp)),
                router_packet_loss_pct=_mean(r.router_packet_loss_pct for r in resp),
                rssi_dbm=_mean(r.rssi_avg for r in link),
                tx_phy_mbps=_mean(r.tx_rate_mbps for r in link),
                rx_phy_mbps=_mean(r.rx_rate_mbps for r in link),
                channel=to_int(last_link.channel_number) if last_link else None,
                channel_width_mhz=width_mhz(last_link.channel_width) if last_link else None,
                ap_changes=changes if bssids else None,
                mos_est=None,  # Orb has no MOS; an estimate is a later step and never goes to wireless_kpis.mos
            )
        )
    return out
