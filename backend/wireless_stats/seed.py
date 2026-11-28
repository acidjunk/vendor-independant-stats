"""Synthetic seed data: 20 locations, about 1000 APs, UXI and Orb sensors, 7 days of history.

Everything is generated in the vendor's own payload shape (Aruba new Central and classic,
Mist ``stats_ap``, uCentral state, NetExperience, UXI Data Push, Orb datasets) and then parsed
and normalized by the same code as live data, so the seed also exercises the vendor layer.

Behaviour over time (see .claude/skills/wireless-vendor-data for the rules):
* school day curve (night and weekend low), utilisation follows clients;
* per AP: reboots (uptime back to zero, down for one or two intervals), channel changes
  (RRM) that stay until the next change, a slow drifting noise floor;
* per location two incidents of different kinds and durations (2 hours to a day);
* UXI: rare test time-outs (very slow results), a sensor that is offline for hours;
* Orb: sensors in some buildings that roam between three nearby APs.

Raw vendor payloads are kept for the last ``raw_hours`` per device (site, organisation, AP,
sensor), so Vendor vs Normalized can step through one device over time.

Reproducible: inventory from ``config/locations.seed.yaml`` (``build_config``), and every value
comes from a ``random.Random`` seeded with the device and the timestamp. Not real production data.
"""

import json
import math
import random
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from wireless_stats.normalized import sensor as sensor_map
from wireless_stats.normalized.kpi import aggregate
from wireless_stats.normalized.models import ApStatus, Source, Vendor
from wireless_stats.normalized.summary import summarize
from wireless_stats.normalized.units import bucket
from wireless_stats.pipeline import AP_SOURCES, Pipeline, _json, split_by_device, tdb_time
from wireless_stats.vendors.orb.models import parse as parse_orb
from wireless_stats.vendors.uxi.models import parse as parse_uxi

TZ = ZoneInfo("Europe/Amsterdam")
SEED = 42
SEED_FILE = "locations.seed.yaml"

# customer_id -> name. A customer (institution) has one or more locations (campuses); a location has
# one AP vendor, a customer can mix vendors.
CUSTOMERS = {
    "hogeschool-noord": "Hogeschool Noord",
    "universiteit-oost": "Universiteit Oost",
    "mbo-westland": "MBO Westland",
    "roc-midden": "ROC Midden",
    "hogeschool-zuid": "Hogeschool Zuid",
    "universiteit-delta": "Universiteit Delta",
    "kunstenacademie": "Kunstenacademie",
    "technische-hogeschool": "Technische Hogeschool",
    "hogeschool-kust": "Hogeschool Kust",
    "hogeschool-stad": "Hogeschool Stad",
}

# customer_id, location_id, location name, vendor, source, building names
LOCATIONS = [
    ("hogeschool-noord", "hs-noord", "Campus Centrum", Vendor.ARUBA, Source.ARUBA_CENTRAL, ["Hoofdgebouw", "Bibliotheek", "Sporthal"]),
    ("universiteit-oost", "uni-oost", "Campus Oost", Vendor.ARUBA, Source.ARUBA_CENTRAL, ["Collegezalen", "Lab Noord", "Lab Zuid", "Studentenhuis"]),
    ("mbo-westland", "mbo-west", "Locatie West", Vendor.ARUBA, Source.ARUBA_CENTRAL, ["Leerplein", "Werkplaats"]),
    ("roc-midden", "roc-midden", "Hoofdlocatie", Vendor.ARUBA, Source.ARUBA_CLASSIC, ["Hoofdgebouw", "Dependance"]),
    ("hogeschool-zuid", "hs-zuid", "Campus Zuid", Vendor.MIST, Source.MIST, ["Atrium", "Toren", "Paviljoen"]),
    ("universiteit-delta", "uni-delta", "Deltacampus", Vendor.MIST, Source.MIST, ["Faculteit Bestuur", "Faculteit Techniek"]),
    ("kunstenacademie", "kunst-ac", "Kunstacademie", Vendor.MIST, Source.MIST, ["Ateliers", "Expositieruimte"]),
    ("technische-hogeschool", "tech-campus", "Technische Campus", Vendor.OPENWIFI, Source.UCENTRAL, ["Innovatielab", "Makerspace", "Kantoren"]),
    ("hogeschool-kust", "hs-kust", "Campus Kust", Vendor.OPENWIFI, Source.UCENTRAL, ["Haven", "Duin"]),
    ("mbo-westland", "mbo-polder", "Locatie Polder", Vendor.OPENWIFI, Source.NETEXPERIENCE, ["Polderhuis", "Kas"]),
    ("universiteit-oost", "uni-heuvel", "Heuvelcampus", Vendor.ARUBA, Source.ARUBA_CENTRAL, ["Aula", "Bètagebouw", "Medisch Centrum", "Bibliotheek", "Sportcentrum"]),
    ("hogeschool-noord", "hs-rivier", "Campus Rivier", Vendor.ARUBA, Source.ARUBA_CENTRAL, ["Kade", "Brug", "Sluis"]),
    ("kunstenacademie", "conserv", "Conservatorium", Vendor.ARUBA, Source.ARUBA_CENTRAL, ["Concertzaal", "Oefenruimtes"]),
    ("roc-midden", "roc-oever", "Locatie Oever", Vendor.ARUBA, Source.ARUBA_CLASSIC, ["Techniek", "Zorg", "Economie"]),
    ("universiteit-oost", "uni-park", "Parkcampus", Vendor.MIST, Source.MIST, ["Rechten", "Letteren", "Economie", "Studentencentrum"]),
    ("hogeschool-zuid", "hs-veld", "Campus Veld", Vendor.MIST, Source.MIST, ["Agro", "Food", "Groen"]),
    ("technische-hogeschool", "tech-noord", "Techniek Noord", Vendor.OPENWIFI, Source.UCENTRAL, ["Hal A", "Hal B"]),
    ("hogeschool-stad", "hs-stad", "Campus Stad", Vendor.OPENWIFI, Source.UCENTRAL, ["Centrum", "Oost", "West"]),
    ("mbo-westland", "mbo-dijk", "Locatie Dijk", Vendor.OPENWIFI, Source.NETEXPERIENCE, ["Dijkhuis", "Werkhal"]),
    ("hogeschool-kust", "acad-zee", "Academie Zee", Vendor.MIST, Source.MIST, ["Simulatoren", "Lesgebouw"]),
]

OUI = {Vendor.ARUBA: 0x000B86, Vendor.MIST: 0x5C5B35, Vendor.OPENWIFI: 0x903CB3}
MODEL = {
    Source.ARUBA_CENTRAL: ["AP-515", "AP-635", "AP-655"],
    Source.ARUBA_CLASSIC: ["AP-325", "AP-515"],
    Source.MIST: ["AP43", "AP45", "AP47"],
    Source.UCENTRAL: ["edgecore_eap101", "edgecore_eap102"],
    Source.NETEXPERIENCE: ["EAP101"],
}
SIX_GHZ_MODELS = {"AP-635", "AP-655", "AP45", "AP47"}  # tri-band (Wi-Fi 6E / 7)
CHANNELS = {"2.4": [1, 6, 11], "5": [36, 44, 52, 60, 100, 108, 116, 132, 149, 157], "6": [5, 37, 69, 101, 133]}

# kind -> (duration hours, start hour local); two per location, different kinds
INCIDENT_KINDS = {
    "dhcp_slow": (3, 13),
    "dns_slow": (4, 10),
    "radius_slow": (2, 9),
    "util_24_high": (24, 0),
    "ap_outage": (2, 14),
    "uxi_offline": (5, 8),
    "dhcp_timeouts": (6, 11),
}
KINDS = list(INCIDENT_KINDS)


# --------------------------------------------------------------------------- config


def build_config(seed: int = SEED) -> dict:
    """The seed customers and locations as config (``customers:``). Extra ``seed_*`` keys drive the
    generator; ``seed_index`` keeps MACs and serials stable when locations move between customers."""
    rng = random.Random(seed)
    by_customer: dict[str, list[dict]] = {cid: [] for cid in CUSTOMERS}
    ref = 200000
    for li, (cust_id, loc_id, name, vendor, source, buildings) in enumerate(LOCATIONS):
        subs = []
        for building in buildings:
            ref += rng.randint(3, 40)
            subs.append({
                "subscription_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
                "location_ref": str(ref),
                "location_name": building,
                "sites": [f"{CUSTOMERS[cust_id]} {name} {building}"],
                "seed_aps": rng.randint(6, 40),
                "seed_uxis": rng.choice([1, 1, 2]),
                "seed_orbs": rng.choice([0, 0, 1]),
            })
        by_customer[cust_id].append({
            "location_id": loc_id,
            "name": name,
            "vendor": vendor.value,
            "seed_index": li,
            "seed_source": source.value,
            # two different kinds per location
            "seed_incidents": [KINDS[li % len(KINDS)], KINDS[(li + 1 + li % (len(KINDS) - 1)) % len(KINDS)]],
            "subscriptions": subs,
        })
    return {"customers": [{"customer_id": cid, "name": f"{name} (seed)", "locations": by_customer[cid]}
                          for cid, name in CUSTOMERS.items()]}


def write_config(config_dir: Path) -> Path:
    path = config_dir / SEED_FILE
    header = (
        "# Generated by `scripts/seed.py --write-config`. Fictional customers and locations for the seed data.\n"
        "# seed_* keys are only read by the seeder; the resolver ignores them.\n"
    )
    path.write_text(header + yaml.safe_dump(build_config(), sort_keys=False, allow_unicode=True))
    return path


# --------------------------------------------------------------------------- inventory


@dataclass
class SeedRadio:
    band: str  # "2.4", "5", "6"
    index: int
    mac: int
    width: int
    power: int


@dataclass
class SeedAp:
    serial: str
    name: str
    model: str
    mac: int
    capacity: int
    radios: list[SeedRadio]


@dataclass
class SeedOrb:
    orb_id: str
    name: str
    aps: list[int]  # indexes of the three APs it roams between


@dataclass
class SeedBuilding:
    index: int
    subscription_id: str
    name: str
    site: str
    aps: list[SeedAp]
    uxis: list[tuple[str, str, str]]  # serial, uid, name
    orbs: list[SeedOrb] = field(default_factory=list)


@dataclass
class Incident:
    kind: str
    building: int
    start: datetime
    end: datetime


@dataclass
class SeedLocation:
    index: int
    location_id: str
    name: str
    vendor: Vendor
    source: Source
    incident_kinds: list[str]
    buildings: list[SeedBuilding] = field(default_factory=list)
    incidents: list[Incident] = field(default_factory=list)


def mac_str(n: int) -> str:
    h = f"{n:012x}"
    return ":".join(h[i : i + 2] for i in range(0, 12, 2))


def load_inventory(config_dir: Path) -> list[SeedLocation]:
    data = yaml.safe_load((config_dir / SEED_FILE).read_text())
    locations = []
    raws = sorted((loc for c in data["customers"] for loc in c["locations"]), key=lambda loc: loc["seed_index"])
    for li, raw in enumerate(raws):
        vendor, source = Vendor(raw["vendor"]), Source(raw["seed_source"])
        loc = SeedLocation(li, raw["location_id"], raw["name"], vendor, source, list(raw.get("seed_incidents", [])))
        short = raw["location_id"].split("-")[-1][:4]
        for bi, s in enumerate(raw["subscriptions"]):
            rng = random.Random(f"inv-{loc.location_id}-{bi}")
            aps = []
            for ai in range(s["seed_aps"]):
                base = (OUI[vendor] << 24) | ((0x10 + li) << 16) | ((bi * 48 + ai) << 8)
                model = rng.choice(MODEL[source])
                bands = ["2.4", "5"] + (["6"] if model in SIX_GHZ_MODELS else [])
                radios = [
                    SeedRadio(band=b, index=ri, mac=base | (ri * 16),
                              width={"2.4": 20, "5": rng.choice([40, 80]), "6": 160}[b],
                              power={"2.4": rng.randint(8, 14), "5": rng.randint(14, 20), "6": rng.randint(16, 22)}[b])
                    for ri, b in enumerate(bands)
                ]
                serial = {
                    Source.ARUBA_CENTRAL: f"CN{li:02d}{bi}{ai:02d}{rng.randint(1000, 9999)}",
                    Source.ARUBA_CLASSIC: f"CL{li:02d}{bi}{ai:02d}{rng.randint(1000, 9999)}",
                    Source.MIST: f"A0{li:02d}{bi}{ai:02d}{rng.randint(10000, 99999)}",
                    Source.UCENTRAL: f"{base:012x}",
                    Source.NETEXPERIENCE: f"NE{li:02d}{bi}{ai:02d}{rng.randint(100, 999)}",
                }[source]
                aps.append(SeedAp(serial, f"{short}-{s['location_name'][:6].lower()}-ap-{ai + 1:02d}", model,
                                  base, rng.randint(15, 45), radios))
            uxis = [(f"UXI{li:02d}{bi}{ui}{rng.randint(1000, 9999)}", f"uxi-uid-{li}-{bi}-{ui}",
                     f"UXI-{short.upper()}-{bi + 1}{ui + 1}") for ui in range(s["seed_uxis"])]
            orbs = []
            for oi in range(s.get("seed_orbs", 0)):
                first = rng.randrange(len(aps))
                orbs.append(SeedOrb(f"orb-{loc.location_id}-{bi}{oi}", f"ORB-{short.upper()}-{bi + 1}{oi + 1}",
                                    [(first + k) % len(aps) for k in range(3)]))
            loc.buildings.append(SeedBuilding(bi, s["subscription_id"], s["location_name"], s["sites"][0],
                                              aps, uxis, orbs))
        locations.append(loc)
    return locations


def plan_incidents(loc: SeedLocation, end: datetime) -> list[Incident]:
    """Two incidents per location, on weekdays 1 to 5 days ago, in different buildings."""
    out = []
    for n, kind in enumerate(loc.incident_kinds):
        hours, start_hour = INCIDENT_KINDS[kind]
        day = end.astimezone(TZ).date() - timedelta(days=1 + (loc.index + 2 * n) % 5)
        while day.weekday() >= 5:
            day -= timedelta(days=1)
        start = datetime(day.year, day.month, day.day, start_hour, 0, tzinfo=TZ)
        out.append(Incident(kind, n % len(loc.buildings), start, start + timedelta(hours=hours)))
    return out


# --------------------------------------------------------------------------- behaviour over time


def occupancy(ts: datetime) -> float:
    """0..1: night low, school day peak 10:00 to 15:00, weekend low."""
    local = ts.astimezone(TZ)
    h = local.hour + local.minute / 60
    weekend = local.weekday() >= 5
    day = math.exp(-(((h - 12.5) / 3.2) ** 2))
    if weekend:
        return 0.03 + 0.10 * day
    return 0.03 + 0.97 * day if 7 <= h <= 19 else 0.03 + 0.15 * day


def incident(loc: SeedLocation, building: SeedBuilding, ts: datetime, kind: str) -> bool:
    return any(i.kind == kind and i.building == building.index and i.start <= ts < i.end for i in loc.incidents)


def _day(ts: datetime) -> int:
    return int(ts.timestamp() // 86400)


@lru_cache(maxsize=200_000)
def reboot_at(serial: str, day: int) -> datetime | None:
    """About one reboot per AP per month, at a random moment of the day (firmware, PoE, crash)."""
    rng = random.Random(f"reboot-{serial}-{day}")
    if rng.random() > 0.035:
        return None
    return datetime.fromtimestamp(day * 86400 + rng.randrange(0, 86400, 900), tz=UTC)


@lru_cache(maxsize=500_000)
def _last_boot(serial: str, day: int, ts_epoch: int) -> datetime:
    for d in range(day, day - 40, -1):
        r = reboot_at(serial, d)
        if r is not None and r.timestamp() <= ts_epoch:
            return r
    return datetime.fromtimestamp((day - 40) * 86400, tz=UTC)


def last_boot(serial: str, ts: datetime) -> datetime:
    return _last_boot(serial, _day(ts), int(ts.timestamp()))


@lru_cache(maxsize=500_000)
def channel_at(mac: int, band: str, day: int, half: int) -> int:
    """RRM: a channel per day, and on about one day in four a change at midday that holds."""
    rng = random.Random(f"ch-{mac}-{day}")
    first = rng.choice(CHANNELS[band])
    if half and rng.random() < 0.25:
        return rng.choice([c for c in CHANNELS[band] if c != first])
    return first


def channel(r: SeedRadio, ts: datetime) -> int:
    return channel_at(r.mac, r.band, _day(ts), int(ts.astimezone(TZ).hour >= 12))


def ap_down(loc: SeedLocation, b: SeedBuilding, ai: int, ap: SeedAp, ts: datetime) -> bool:
    if loc.index % 4 == 1 and b.index == len(loc.buildings) - 1 and ai == 0:
        return True  # one AP that stays down (cable, PoE ...)
    if incident(loc, b, ts, "ap_outage") and ai < max(4, len(b.aps) // 3):
        return True  # a switch in the building fails
    boot = last_boot(ap.serial, ts)
    return boot <= ts < boot + timedelta(minutes=20)  # rebooting: down for one or two intervals


@dataclass
class ApState:
    up: bool
    clients: dict[str, int]
    util: dict[str, float]
    noise: dict[str, float]
    channel: dict[str, int]
    uptime_s: int
    cpu: float


def ap_state(loc: SeedLocation, b: SeedBuilding, ai: int, ap: SeedAp, ts: datetime) -> ApState:
    rng = random.Random(f"{ap.serial}-{int(ts.timestamp())}")
    up = not ap_down(loc, b, ai, ap, ts)
    occ = occupancy(ts)
    total = max(0, round(ap.capacity * occ * rng.uniform(0.7, 1.3))) if up else 0
    bands = [r.band for r in ap.radios]
    # each client picks a band; on tri-band APs 6 GHz capable laptops and phones use 6 GHz
    weights = {"2.4": 0.12, "5": 0.60, "6": 0.28} if "6" in bands else {"2.4": 0.15, "5": 0.85}
    clients = dict.fromkeys(bands, 0)
    for band in rng.choices(list(weights), weights=list(weights.values()), k=total):
        clients[band] += 1
    util = {"2.4": 22 + 45 * occ + rng.uniform(-6, 6), "5": 6 + 32 * occ + rng.uniform(-4, 4), "6": 1 + 9 * occ + rng.uniform(-1, 1)}
    if incident(loc, b, ts, "util_24_high"):
        util["2.4"] += 30  # interference on 2.4 GHz for a whole day
    util = {k: round(min(98.0, max(0.0, v)), 1) for k, v in util.items() if k in bands}
    drift = math.sin(ts.timestamp() / 3600 / 9 * 2 * math.pi + ai)
    noise = {"2.4": -92 + 1.5 * drift + rng.uniform(-0.4, 0.4), "5": -96 + 1.0 * drift + rng.uniform(-0.3, 0.3),
             "6": -97 + 0.6 * drift + rng.uniform(-0.3, 0.3)}
    if incident(loc, b, ts, "util_24_high"):
        noise["2.4"] += 6
    noise = {k: round(v) for k, v in noise.items() if k in bands}
    uptime = int((ts - last_boot(ap.serial, ts)).total_seconds())
    return ApState(up, clients if up else dict.fromkeys(bands, 0), util if up else {}, noise if up else {},
                   {r.band: channel(r, ts) for r in ap.radios}, uptime, round(4 + 25 * occ + rng.uniform(0, 5), 1))


# --------------------------------------------------------------------------- vendor payloads


def aruba_central_payload(loc, b, ts) -> dict:
    aps, radios = [], {}
    for ai, ap in enumerate(b.aps):
        st = ap_state(loc, b, ai, ap, ts)
        aps.append({
            "serialNumber": ap.serial, "deviceName": ap.name, "model": ap.model, "macAddress": mac_str(ap.mac),
            "status": "ONLINE" if st.up else "OFFLINE", "siteName": b.site, "siteId": f"site-{loc.index}-{b.index}",
            "uptimeInMillis": st.uptime_s * 1000 if st.up else None, "clientCount": sum(st.clients.values()),
            "cpuUtilization": st.cpu if st.up else None, "memoryFree": 480_000_000 if st.up else None,
        })
        if st.up:
            radios[ap.serial] = [{
                "radioNumber": r.index, "band": f"{r.band} GHz", "bandwidth": f"{r.width} MHz", "channel": str(st.channel[r.band]),
                "channelUtilization": st.util[r.band], "txUtilization": round(st.util[r.band] * 0.3, 1),
                "rxUtilization": round(st.util[r.band] * 0.6, 1), "nonWifiInterference": round(st.util[r.band] * 0.08, 1),
                "clientCount": st.clients[r.band], "macAddress": mac_str(r.mac), "noiseFloor": st.noise[r.band],
                "power": r.power, "status": "UP", "bssids": [mac_str(r.mac + k) for k in range(2)],
            } for r in ap.radios]
    return {"ts": ts.isoformat(), "site_name": b.site, "aps": aps, "radios": radios}


def aruba_classic_payload(loc, ts) -> dict:
    aps = []
    suffix = {40: "+", 80: "E", 160: "S"}
    for b in loc.buildings:
        for ai, ap in enumerate(b.aps):
            st = ap_state(loc, b, ai, ap, ts)
            aps.append({
                "serial": ap.serial, "name": ap.name, "macaddr": mac_str(ap.mac), "model": ap.model,
                "status": "Up" if st.up else "Down", "site": b.site, "client_count": sum(st.clients.values()),
                "cpu_utilization": st.cpu if st.up else None, "mem_free": 400_000_000 if st.up else None,
                "uptime": st.uptime_s if st.up else None,
                "radios": [{"band": {"2.4": 0, "5": 1, "6": 2}[r.band], "channel": f"{st.channel[r.band]}{suffix.get(r.width, '')}",
                            "macaddr": mac_str(r.mac), "tx_power": r.power, "utilization": st.util.get(r.band),
                            "status": "Up" if st.up else "Down"} for r in ap.radios],
            })
    return {"ts": ts.isoformat(), "aps": aps}


def mist_payload(loc, ts) -> dict:
    aps = []
    for b in loc.buildings:
        for ai, ap in enumerate(b.aps):
            st = ap_state(loc, b, ai, ap, ts)
            radio_stat = {}
            if st.up:
                for r in ap.radios:
                    u = st.util[r.band]
                    radio_stat[{"2.4": "band_24", "5": "band_5", "6": "band_6"}[r.band]] = {
                        "channel": st.channel[r.band], "bandwidth": r.width, "power": r.power, "noise_floor": st.noise[r.band],
                        "num_clients": st.clients[r.band], "mac": f"{r.mac:012x}", "util_all": round(u),
                        "util_tx": round(u * 0.3), "util_rx_in_bss": round(u * 0.4), "util_rx_other_bss": round(u * 0.2),
                        "util_non_wifi": round(u * 0.08),
                    }
            aps.append({
                "id": f"00000000-0000-0000-1000-{ap.mac:012x}", "mac": f"{ap.mac:012x}", "name": ap.name,
                "serial": ap.serial, "model": ap.model, "site_id": f"site-{loc.index}-{b.index}",
                "status": "connected" if st.up else "disconnected", "uptime": st.uptime_s if st.up else None,
                "num_clients": sum(st.clients.values()), "cpu_util": round(st.cpu) if st.up else None,
                "mem_used_kb": 280000, "mem_total_kb": 1000000, "radio_stat": radio_stat,
            })
    return {"ts": ts.isoformat(), "org_id": f"org-{loc.location_id}",
            "site_names": {f"site-{loc.index}-{b.index}": b.site for b in loc.buildings}, "aps": aps}


def ucentral_payloads(loc, b, ts) -> list[dict]:
    out = []
    for ai, ap in enumerate(b.aps):
        st = ap_state(loc, b, ai, ap, ts)
        radios, ssids = [], []
        for r in ap.radios:
            ch = st.channel[r.band]
            freq = {"2.4": 2407 + 5 * ch, "5": 5000 + 5 * ch, "6": 5950 + 5 * ch}[r.band]
            radios.append({"channel": ch, "channel_width": str(r.width), "tx_power": r.power,
                           "band": [{"2.4": "2G", "5": "5G", "6": "6G"}[r.band]], "frequency": [freq],
                           "survey": [{"frequency": freq, "noise": st.noise.get(r.band, -95), "time": 60000,
                                       "busy": int(600 * st.util.get(r.band, 0))}]})
            assoc = [{"bssid": mac_str(r.mac), "station": mac_str(0x020000000000 + ai * 4096 + r.index * 256 + k),
                      "rssi": -50 - (k * 7) % 25, "connected": 60 * (k + 1)} for k in range(st.clients.get(r.band, 0))]
            ssids.append({"bssid": mac_str(r.mac), "ssid": "eduroam", "band": r.band, "mode": "ap",
                          "radio": {"$ref": f"#/radios/{r.index}"}, "associations": assoc})
        state = {"serial": ap.serial, "unit": {"cpu_load": [st.cpu], "uptime": st.uptime_s,
                                               "memory": {"free": 300_000_000, "total": 512_000_000}},
                 "radios": radios if st.up else [], "interfaces": [{"name": "up0v0", "ssids": ssids if st.up else []}]}
        out.append({"ts": ts.isoformat(), "venue": b.site, "hostname": ap.name, "model": ap.model,
                    "connected": st.up, "state": state})
    return out


def netexperience_payload(loc, ts) -> dict:
    aps = []
    for b in loc.buildings:
        for ai, ap in enumerate(b.aps):
            st = ap_state(loc, b, ai, ap, ts)
            rec = {"hostName": ap.name, "serialId": ap.serial, "model": ap.model, "macAddress": mac_str(ap.mac),
                   "locationName": b.site, "connected": st.up, "upTime": st.uptime_s if st.up else None,
                   "freeMemory": 200_000_000}
            for r in ap.radios:
                suf = {"2.4": "2G", "5": "5G", "6": "6G"}[r.band]
                rec[f"channel_{suf}"] = st.channel[r.band]
                if st.up:
                    rec[f"clients_{suf}"] = st.clients[r.band]
                    rec[f"channelUtil_{suf}"] = st.util[r.band]
                    rec[f"noiseFlr_{suf}"] = st.noise[r.band]
            aps.append(rec)
    return {"ts": ts.isoformat(), "aps": aps}


def ap_payloads(loc: SeedLocation, ts: datetime) -> list[tuple[Any, str]]:
    """(payload, device_key) pairs for one interval of one location."""
    match loc.source:
        case Source.ARUBA_CENTRAL:
            return [(aruba_central_payload(loc, b, ts), b.site) for b in loc.buildings]
        case Source.ARUBA_CLASSIC:
            return [(aruba_classic_payload(loc, ts), loc.location_id)]
        case Source.MIST:
            return [(mist_payload(loc, ts), f"org-{loc.location_id}")]
        case Source.UCENTRAL:
            return [(p, p["state"]["serial"]) for b in loc.buildings for p in ucentral_payloads(loc, b, ts)]
        case Source.NETEXPERIENCE:
            return [(netexperience_payload(loc, ts), loc.location_id)]
    return []


def uxi_records(loc: SeedLocation, b: SeedBuilding, ts: datetime) -> list[dict]:
    """One UXI test cycle per sensor per interval, on a rotating band."""
    out = []
    occ = occupancy(ts)
    slow = lambda kind: incident(loc, b, ts, kind)  # noqa: E731
    six = any(r.band == "6" for ap in b.aps for r in ap.radios)
    for ui, (serial, uid, name) in enumerate(b.uxis):
        if slow("uxi_offline") and ui == 0:
            continue  # sensor offline: no results, the smileys show "no data"
        rng = random.Random(f"uxi-{serial}-{int(ts.timestamp())}")
        bands = ["5", "2.4"] + (["6"] if six else [])
        band = bands[(int(ts.timestamp()) // 900 + ui) % len(bands)]
        freq = {"2.4": 2.437, "5": 5.18, "6": 6.115}[band]
        ap = b.aps[(int(ts.timestamp()) // 900 + ui) % len(b.aps)]
        radio = next((r for r in ap.radios if r.band == band), ap.radios[0])
        ctx = {"category": "network", "hierarchy_node_name": b.site, "sensor_name": name, "sensor_serial": serial,
               "sensor_uid": uid, "interface_name": "wlan0", "interface_type": "wifi", "network_name": "eduroam",
               "network_uid": "ssid-1", "wifi_bssid": mac_str(radio.mac), "wifi_channel": channel(radio, ts),
               "wifi_frequency": freq, "wifi_signal_level": round(rng.uniform(-68, -45))}
        load = 1 + 0.6 * occ
        t = lambda s: (ts + timedelta(seconds=30 * ui + s)).strftime("%Y-%m-%dT%H:%M:%S")  # noqa: E731
        band_dl = {"2.4": 0.75, "5": 1.0, "6": 1.0}[band]
        timeout = lambda p=0.006: rng.random() < p  # noqa: E731  rare time-outs: result only after the retry window
        dhcp_ms = rng.uniform(18, 50) * load * (9 if slow("dhcp_slow") else 1)
        if timeout(0.25 if slow("dhcp_timeouts") else 0.006):
            dhcp_ms = rng.uniform(4000, 10000)
        dns_ms = rng.uniform(4, 14) * load * (12 if slow("dns_slow") else 1)
        if timeout():
            dns_ms = rng.uniform(2000, 5000)
        out += [
            {"code": "AP_ASSOC", "timestamp": t(0), "context": ctx,
             "connect_time_milliseconds": rng.uniform(4000, 8000) if timeout() else rng.uniform(140, 220) * load},
            {"code": "IEEE8021X_AUTH", "timestamp": t(3), "context": ctx,
             "eap_time_seconds": rng.uniform(0.07, 0.12) * load * (6 if slow("radius_slow") else 1)},
            {"code": "DHCP", "timestamp": t(6), "context": ctx, "dora_time_milliseconds": dhcp_ms, "server": "10.0.0.1"},
            {"code": "DNS_RESOLVE", "timestamp": t(9), "context": ctx, "target": "10.0.0.53", "resolve_time_milliseconds": dns_ms},
            {"code": "VOIP_MOS", "timestamp": t(12), "context": ctx, "latency_milliseconds": rng.uniform(6, 20) * load,
             "jitter_milliseconds": rng.uniform(0.5, 3), "packets_sent": 100, "packets_received": 100,
             "mean_opinion_score": round(4.42 - 0.18 * occ - rng.uniform(0, 0.08), 2)},
            {"code": "IPERF3", "timestamp": t(20), "context": ctx,
             "speed_download_bps": 50e6 * band_dl * rng.uniform(0.9, 1.0) / (1 + 0.15 * occ),
             "speed_upload_bps": 50e6 * band_dl * rng.uniform(0.88, 0.99) / (1 + 0.2 * occ)},
            {"code": "SPEED", "timestamp": t(40), "context": ctx, "target": "fast.com",
             "speed_download_bps": rng.uniform(250e6, 550e6) * band_dl / (1 + 0.8 * occ)},
            {"code": "PING", "timestamp": t(50), "context": ctx, "latency_milliseconds": rng.uniform(2, 8) * load,
             "jitter_milliseconds": rng.uniform(0.2, 1.5), "packets_sent": 10, "packets_received": 10},
        ]
    return out


def orb_ap(b: SeedBuilding, orb: SeedOrb, ts: datetime) -> SeedAp:
    """The AP the Orb is connected to: it roams between three nearby APs a few times a day."""
    rng = random.Random(f"roam-{orb.orb_id}-{int(ts.timestamp()) // 7200}")  # can change every two hours
    return b.aps[orb.aps[0] if rng.random() < 0.6 else rng.choice(orb.aps[1:])]


def orb_records(loc: SeedLocation, b: SeedBuilding, orb: SeedOrb, ts: datetime) -> list[dict]:
    """Orb datasets for one 15 minute interval, in the Data Push shape (epoch ms ``timestamp``)."""
    rng = random.Random(f"orb-{orb.orb_id}-{int(ts.timestamp())}")
    occ = occupancy(ts)
    ap = orb_ap(b, orb, ts)
    radio = next((r for r in ap.radios if r.band == "5"), ap.radios[0])
    base = {"orb_id": orb.orb_id, "orb_name": orb.name, "device_name": orb.name, "orb_version": "v1.6.5",
            "network_type": 1.0, "network_state": 1.0, "bssid": mac_str(radio.mac + 2).upper()}
    ms = lambda s: int((ts + timedelta(seconds=s)).timestamp() * 1000)  # noqa: E731
    lat_us = rng.uniform(4000, 9000) * (1 + 1.5 * occ) * (1.8 if incident(loc, b, ts, "dns_slow") else 1)
    resp = 100 - min(60, lat_us / 400) - rng.uniform(0, 5)
    out = []
    for m in (0, 5, 10):
        out.append(base | {"dataset": "scores_1m", "timestamp": ms(m * 60), "interval_ms": 60000.0,
                           "orb_score": round(min(100, (resp + 100 + rng.uniform(85, 100)) / 3), 2),
                           "responsiveness_score": round(resp, 2), "reliability_score": round(rng.uniform(97, 100), 2),
                           "speed_score": round(rng.uniform(85, 100) - 15 * occ, 2)})
        out.append(base | {"dataset": "responsiveness_1m", "timestamp": ms(m * 60 + 1), "interval_ms": 60000.0,
                           "latency_avg_us": lat_us * rng.uniform(0.9, 1.1), "jitter_avg_us": rng.uniform(600, 2500) * (1 + occ),
                           "packet_loss_pct": round(max(0.0, rng.gauss(0.05, 0.1)), 2),
                           "router_latency_avg_us": rng.uniform(1500, 4000) * (1 + occ), "router_packet_loss_pct": 0.0})
        out.append(base | {"dataset": "wifi_link_1m", "timestamp": ms(m * 60 + 2), "interval_ms": 60000.0,
                           "rssi_avg": float(rng.randint(-66, -48)), "tx_rate_mbps": float(rng.choice([576, 864, 1201])),
                           "rx_rate_mbps": float(rng.choice([432, 576, 864])), "channel_band": "5GHz",
                           "channel_number": float(channel(radio, ts)), "channel_width": str(radio.width), "phy_mode": "802.11ax"})
    out.append(base | {"dataset": "web_responsiveness_results", "timestamp": ms(420),
                       "dns_us": rng.uniform(5000, 15000) * (12 if incident(loc, b, ts, "dns_slow") else 1),
                       "ttfb_us": rng.uniform(60000, 140000) * (1 + occ)})
    if int(ts.timestamp()) % 3600 == 0:  # peak speed test about once an hour
        out.append(base | {"dataset": "speed_results", "timestamp": ms(600),
                           "download_kbps": rng.uniform(250e3, 600e3) / (1 + occ), "upload_kbps": rng.uniform(200e3, 500e3) / (1 + occ)})
    return out


# --------------------------------------------------------------------------- loader


async def seed(pipeline: Pipeline, config_dir: Path, days: int = 7, test_hours: int = 48, raw_hours: int = 24,
               log=print) -> dict:
    """Write ``days`` of history for every seed location. The last interval goes through the
    normal ingest path (raw records, resolver, summaries); history uses the bulk procedures."""
    db, interval = pipeline.db, pipeline.interval_s
    inventory = load_inventory(config_dir)
    end = bucket(datetime.now(tz=UTC), interval)
    steps = [end - timedelta(seconds=interval * i) for i in range(days * 86400 // interval - 1, 0, -1)]
    test_from = end - timedelta(hours=test_hours)
    raw_from = end - timedelta(hours=raw_hours)
    stats = defaultdict(int)
    t0 = time.monotonic()

    # MAC index of all seed APs, so Orb BSSIDs resolve without a round trip per row
    mac_index: dict[str, dict] = {}
    for loc in inventory:
        for b in loc.buildings:
            for ap in b.aps:
                for r in ap.radios:
                    mac_index[mac_str(r.mac)] = {"serial": ap.serial, "hostname": ap.name, "subscription_id": b.subscription_id}

    async def lookup(macs: list[str]) -> dict | None:
        return next((mac_index[m] for m in macs if m in mac_index), None)

    async def raw_batch(source: Source, rows: list[dict], size: int = 50) -> None:
        for i in range(0, len(rows), size):
            await db.run("add_raw_batch", source.value, rows[i : i + size])
        stats["raw_records"] += len(rows)

    for loc in inventory:
        tl = time.monotonic()
        loc.incidents = plan_incidents(loc, end)
        by_ap: dict[str, list[ApStatus]] = defaultdict(list)
        by_sub_aps: dict[tuple[str, datetime], list[ApStatus]] = defaultdict(list)
        raw_rows: list[dict] = []
        for ts in steps:
            for payload, key in ap_payloads(loc, ts):
                if ts >= raw_from:
                    raw_rows.append({"device_key": key, "received_at": tdb_time(ts), "payload": json.dumps(payload)})
                for row in AP_SOURCES[loc.source](payload):  # vendor parse + normalize, same as live
                    row.tags = pipeline.resolver.by_site_ref(row.site_id, row.site)
                    by_ap[row.serial].append(row)
                    by_sub_aps[(row.tags.subscription_id, ts)].append(row)

        await db.run("add_ap_samples", [_json(rows[0]) for rows in by_ap.values()])
        for serial, rows in by_ap.items():
            for i in range(1, len(rows), 400):
                await db.run("append_ap_samples", serial, [_json(r) for r in rows[i : i + 400]])
            stats["ap_samples"] += len(rows)
        await raw_batch(loc.source, raw_rows, 20)

        for b in loc.buildings:
            tags = pipeline.resolver.by_id(b.subscription_id)
            # UXI: tests -> KPIs, tests of the last 48 hours, raw per sensor
            records_by_ts = [(ts, uxi_records(loc, b, ts)) for ts in steps]
            tests = [t for t in (sensor_map.from_uxi(r) for r in parse_uxi([r for _, rs in records_by_ts for r in rs])) if t]
            stats["uxi_tests"] += len(tests)
            kpis = aggregate(tests, tags, interval)
            for i in range(0, len(kpis), 500):
                await db.run("append_kpis", b.subscription_id, [_json(k) for k in kpis[i : i + 500]])
            stats["kpis"] += len(kpis)
            recent = [t for t in tests if t.ts >= test_from]
            for i in range(0, len(recent), 1000):
                await db.run("add_sensor_tests", b.subscription_id, [_json(t) for t in recent[i : i + 1000]])
            await raw_batch(Source.UXI, [
                {"device_key": key, "received_at": tdb_time(ts), "payload": json.dumps(part)}
                for ts, recs in records_by_ts if ts >= raw_from
                for key, part in split_by_device(Source.UXI, recs).items()
            ], 100)
            for serial, _uid, name in b.uxis:
                await pipeline.upsert_uxi_sensor(serial, name, b.site, online=True, last_seen=steps[-1])

            # Orb: datasets -> experience per interval, resolved through the BSSID of the AP
            for orb in b.orbs:
                orb_by_ts = [(ts, orb_records(loc, b, orb, ts)) for ts in steps]
                exp = sensor_map.from_orb(parse_orb([r for _, rs in orb_by_ts for r in rs]), interval)
                for row in exp:
                    row.tags, ap = await pipeline.resolver.by_bssid(row.bssid, lookup)
                    if ap:
                        row.ap_serial, row.ap_name = ap["serial"], ap["hostname"]
                await db.run("upsert_sensor", {"sensor_id": orb.orb_id, "name": orb.name, "source": Source.ORB.value,
                                               "group": "", "subscription_id": b.subscription_id, "online": None,
                                               "last_seen": None})
                for i in range(0, len(exp), 300):
                    await db.run("append_experience", orb.orb_id, [_json(e) for e in exp[i : i + 300]])
                stats["orb_samples"] += len(exp)
                await raw_batch(Source.ORB, [{"device_key": orb.orb_id, "received_at": tdb_time(ts), "payload": json.dumps(recs)}
                                             for ts, recs in orb_by_ts if ts >= raw_from], 100)

            summaries = [
                summarize(ts, tags, by_sub_aps[(b.subscription_id, ts)], [True] * len(b.uxis), interval)
                for ts in steps if by_sub_aps.get((b.subscription_id, ts))
            ]
            for i in range(0, len(summaries), 500):
                await db.run("append_summaries", b.subscription_id, [_json(s) for s in summaries[i : i + 500]])
            stats["summaries"] += len(summaries)

        # last interval: the normal ingest path (raw record, resolver, summary)
        for payload, key in ap_payloads(loc, end):
            await pipeline.ingest_aps(loc.source, payload, device_key=key)
        for b in loc.buildings:
            recs = uxi_records(loc, b, end)
            if recs:
                await pipeline.ingest_uxi(recs)
            for orb in b.orbs:
                await pipeline.ingest_orb(orb_records(loc, b, orb, end))
        stats["aps"] += len(by_ap)
        stats["locations"] += 1
        log(f"{loc.location_id:12} {loc.source.value:14} buildings={len(loc.buildings)} aps={len(by_ap):3} "
            f"uxis={sum(len(b.uxis) for b in loc.buildings)} orbs={sum(len(b.orbs) for b in loc.buildings)} "
            f"incidents={','.join(i.kind for i in loc.incidents)} {time.monotonic() - tl:5.1f}s")

    stats["intervals"] = len(steps) + 1
    stats["seconds"] = round(time.monotonic() - t0, 1)
    stats["from"] = tdb_time(steps[0])
    stats["to"] = tdb_time(end)
    return dict(stats)
