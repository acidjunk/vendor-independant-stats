"""AP side: vendor snapshots to ``ApStatus`` with ``RadioStatus`` per band."""

import re

from wireless_stats.normalized.models import ApStatus, Band, RadioStatus, Source, Vendor
from wireless_stats.normalized.units import (
    band_from_channel,
    band_from_frequency,
    band_from_name,
    clean_text,
    normalize_mac,
    to_float,
    to_int,
    width_mhz,
)
from wireless_stats.vendors.aruba.models import ArubaSnapshot, ClassicSnapshot
from wireless_stats.vendors.mist.models import MistSnapshot
from wireless_stats.vendors.openwifi.netexperience import NetexperienceSnapshot
from wireless_stats.vendors.openwifi.ucentral import UcentralSnapshot

UP = {"up", "online", "connected"}
DOWN = {"down", "offline", "disconnected"}


def up_from_status(status) -> int | None:
    if isinstance(status, bool):
        return int(status)
    s = clean_text(status).lower()
    if s in UP:
        return 1
    if s in DOWN:
        return 0
    return None


# --------------------------------------------------------------------------- Aruba


def from_aruba(snap: ArubaSnapshot) -> list[ApStatus]:
    out = []
    for ap in snap.aps:
        radios = []
        for r in snap.radios.get(ap.serial, []):
            band = band_from_name(r.band) or band_from_name(r.band_range)
            channel = to_int(r.channel)
            radios.append(
                RadioStatus(
                    band=band_from_channel(channel, band),
                    channel=channel,
                    channel_width_mhz=width_mhz(r.bandwidth),
                    tx_power_dbm=to_float(r.power),
                    noise_floor_dbm=to_float(r.noise_floor),
                    util_pct=to_float(r.channel_utilization),
                    # new Central also has tx / rx / non-Wi-Fi utilisation (raw keys)
                    util_tx_pct=to_float(r.raw.get("txUtilization")),
                    util_rx_pct=to_float(r.raw.get("rxUtilization")),
                    util_non_wifi_pct=to_float(r.raw.get("nonWifiInterference")),
                    clients=r.client_count,
                    radio_mac=normalize_mac(r.mac),
                    bssids=[normalize_mac(b) for b in r.raw.get("bssids", []) if normalize_mac(b)],
                )
            )
        out.append(
            ApStatus(
                ts=snap.ts,
                source=Source.ARUBA_CENTRAL,
                vendor=Vendor.ARUBA,
                site=ap.site_name or snap.site_name,
                site_id=ap.site_id,
                hostname=ap.name,
                serial=ap.serial,
                model=ap.model,
                ap_mac=normalize_mac(ap.mac),
                up=up_from_status(ap.status),
                clients=ap.client_count,
                uptime_s=None if ap.uptime_millis is None else ap.uptime_millis // 1000,
                cpu_pct=to_float(ap.raw.get("cpuUtilization")),
                mem_free_bytes=to_int(ap.raw.get("memoryFree")),
                radios=radios,
            )
        )
    return out


CLASSIC_BANDS = {0: Band.B2_4, 1: Band.B5, 2: Band.B6}


def from_aruba_classic(snap: ClassicSnapshot) -> list[ApStatus]:
    out = []
    for ap in snap.aps:
        radios = [
            RadioStatus(
                band=CLASSIC_BANDS.get(r.band) if r.band is not None else band_from_channel(to_int(r.channel)),
                channel=to_int(r.channel),
                channel_width_mhz=_width_from_classic_channel(r.channel),
                tx_power_dbm=r.tx_power,
                util_pct=r.utilization,
                radio_mac=normalize_mac(r.macaddr),
            )
            for r in ap.radios
        ]
        out.append(
            ApStatus(
                ts=snap.ts,
                source=Source.ARUBA_CLASSIC,
                vendor=Vendor.ARUBA,
                site=ap.site,
                hostname=ap.name,
                serial=ap.serial,
                model=ap.model,
                ap_mac=normalize_mac(ap.macaddr),
                up=up_from_status(ap.status),
                clients=ap.client_count,
                uptime_s=ap.uptime,
                cpu_pct=ap.cpu_utilization,
                mem_free_bytes=ap.mem_free,
                radios=radios,
            )
        )
    return out


def _width_from_classic_channel(channel: str | None) -> int | None:
    """Classic Central encodes width in the channel string: "36E" = 80 MHz, "149+" = 40 MHz (I)."""
    if not channel:
        return None
    if channel.endswith("S"):
        return 160
    if channel.endswith("E"):
        return 80
    if channel.endswith(("+", "-")):
        return 40
    return 20


# --------------------------------------------------------------------------- Mist


def from_mist(snap: MistSnapshot) -> list[ApStatus]:
    out = []
    for ap in snap.aps:
        radios = []
        for key, r in ap.radio_stat.items():
            band = band_from_name(key)
            if band is None:
                continue
            rx = None
            if r.util_rx_in_bss is not None or r.util_rx_other_bss is not None:
                rx = float((r.util_rx_in_bss or 0) + (r.util_rx_other_bss or 0))
            radios.append(
                RadioStatus(
                    band=band,
                    channel=r.channel,
                    channel_width_mhz=r.bandwidth,
                    tx_power_dbm=to_float(r.power),
                    noise_floor_dbm=to_float(r.noise_floor),
                    util_pct=to_float(r.util_all),
                    util_tx_pct=to_float(r.util_tx),
                    util_rx_pct=rx,
                    util_non_wifi_pct=to_float(r.util_non_wifi),
                    clients=r.num_clients,
                    radio_mac=normalize_mac(r.mac),
                )
            )
        mem_free = None
        if ap.mem_total_kb is not None and ap.mem_used_kb is not None:
            mem_free = (ap.mem_total_kb - ap.mem_used_kb) * 1024
        out.append(
            ApStatus(
                ts=snap.ts,
                source=Source.MIST,
                vendor=Vendor.MIST,
                site=snap.site_names.get(ap.site_id, ap.site_id),
                site_id=ap.site_id,
                hostname=ap.name,
                serial=ap.serial,
                model=ap.model,
                ap_mac=normalize_mac(ap.mac),
                up=up_from_status(ap.status),
                clients=ap.num_clients,
                uptime_s=to_int(ap.uptime),
                cpu_pct=to_float(ap.cpu_util),
                mem_free_bytes=mem_free,
                radios=radios,
            )
        )
    return out


# --------------------------------------------------------------------------- OpenWiFi


def from_ucentral(snap: UcentralSnapshot) -> ApStatus:
    st = snap.state
    radio_bssids: dict[int, list[str]] = {}
    radio_clients: dict[int, int] = {}
    for iface in st.interfaces:
        for ssid in iface.ssids:
            m = re.search(r"(\d+)$", ssid.radio.ref) if ssid.radio else None
            if not m:
                continue
            idx = int(m.group(1))
            if normalize_mac(ssid.bssid):
                radio_bssids.setdefault(idx, []).append(normalize_mac(ssid.bssid))
            radio_clients[idx] = radio_clients.get(idx, 0) + len(ssid.associations)

    radios = []
    for idx, r in enumerate(st.radios):
        bands = r.band if isinstance(r.band, list) else [r.band] if r.band else []
        band = next((b for b in (band_from_name(x) for x in bands) if b), None)
        band = band or band_from_frequency(r.frequency[0] if r.frequency else None)
        band = band_from_channel(r.channel, band)
        noise, util = _ucentral_survey(r)
        radios.append(
            RadioStatus(
                band=band,
                channel=r.channel,
                channel_width_mhz=width_mhz(r.channel_width),
                tx_power_dbm=to_float(r.tx_power),
                noise_floor_dbm=noise,
                util_pct=util,
                clients=radio_clients.get(idx, 0),
                bssids=radio_bssids.get(idx, []),
            )
        )
    clients = sum(radio_clients.values())
    return ApStatus(
        ts=snap.ts,
        source=Source.UCENTRAL,
        vendor=Vendor.OPENWIFI,
        site=snap.venue,
        hostname=snap.hostname,
        serial=st.serial,
        model=snap.model,
        ap_mac=normalize_mac(st.serial),  # uCentral serial is the base MAC
        up=None if snap.connected is None else int(snap.connected),
        clients=clients,
        uptime_s=st.unit.uptime,
        cpu_pct=st.unit.cpu_load[0] if st.unit.cpu_load else None,
        mem_free_bytes=st.unit.memory.free,
        radios=radios,
    )


def _ucentral_survey(r) -> tuple[float | None, float | None]:
    """Noise and utilisation of the current channel. Utilisation = busy / time (I)."""
    if r.survey:
        cur = next((s for s in r.survey if s.frequency in r.frequency), r.survey[0])
        util = round(100.0 * cur.busy / cur.time, 1) if cur.time and cur.busy is not None else None
        return to_float(cur.noise), util
    util = round(100.0 * r.busy_ms / r.active_ms, 1) if r.active_ms and r.busy_ms is not None else None
    return to_float(r.noise), util


def from_netexperience(snap: NetexperienceSnapshot) -> list[ApStatus]:
    out = []
    for ap in snap.aps:
        clients, util, noise = ap.per_band("clients"), ap.per_band("channelUtil"), ap.per_band("noiseFlr")
        channels = {"2G": ap.channel_2G, "5G": ap.channel_5G, "6G": ap.channel_6G}
        radios = []
        for suffix in sorted(set(clients) | set(util) | set(noise) | {k for k, v in channels.items() if v}):
            band = band_from_name(suffix)
            if band is None:
                continue
            radios.append(
                RadioStatus(
                    band=band,
                    channel=channels.get(suffix),
                    noise_floor_dbm=to_float(noise.get(suffix)),
                    util_pct=to_float(util.get(suffix)),
                    clients=to_int(clients.get(suffix)),
                )
            )
        out.append(
            ApStatus(
                ts=snap.ts,
                source=Source.NETEXPERIENCE,
                vendor=Vendor.OPENWIFI,
                site=ap.locationName or ap.locationId,
                site_id=ap.locationId,
                hostname=ap.hostName,
                serial=ap.serialId,
                model=ap.model,
                ap_mac=normalize_mac(ap.macAddress),
                up=None if ap.connected is None else int(ap.connected),
                clients=sum(r.clients or 0 for r in radios) if radios else None,
                uptime_s=ap.upTime,
                mem_free_bytes=ap.freeMemory,
                radios=radios,
            )
        )
    return out
