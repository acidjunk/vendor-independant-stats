"""The seed generator: reproducible, realistic over time, and every payload parses with the vendor models."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from wireless_stats.normalized import sensor as sensor_map
from wireless_stats.normalized.models import UNASSIGNED, Source
from wireless_stats.pipeline import AP_SOURCES
from wireless_stats.resolver import Resolver, bssid_candidates
from wireless_stats.seed import (
    ap_payloads, ap_state, build_config, channel, last_boot, load_inventory, occupancy, orb_records, plan_incidents,
    uxi_records,
)
from wireless_stats.vendors.orb.models import parse as parse_orb
from wireless_stats.vendors.uxi.models import parse as parse_uxi

CONFIG = Path(__file__).parents[2] / "config"
END = datetime(2026, 11, 12, 18, 0, tzinfo=UTC)  # Thursday


def test_config_is_reproducible_and_committed():
    import yaml

    committed = yaml.safe_load((CONFIG / "locations.seed.yaml").read_text())
    assert build_config() == committed
    locations = [loc for c in committed["customers"] for loc in c["locations"]]
    assert len(committed["customers"]) == 10 and len(locations) == 20
    assert {loc["vendor"] for loc in locations} == {"aruba", "mist", "openwifi"}
    # some customers mix AP vendors over their locations; a location never does
    assert any(len({loc["vendor"] for loc in c["locations"]}) > 1 for c in committed["customers"])


def test_every_source_parses_and_resolves():
    resolver = Resolver.from_config(CONFIG)
    sources = set()
    for loc in load_inventory(CONFIG):
        sources.add(loc.source)
        rows = [r for payload, _ in ap_payloads(loc, END) for r in AP_SOURCES[loc.source](payload)]
        assert len(rows) == sum(len(b.aps) for b in loc.buildings)
        for r in rows:
            tags = resolver.by_site_ref(r.site_id, r.site)
            assert tags.subscription_id != UNASSIGNED, (loc.location_id, r.site)
            assert tags.vendor == loc.vendor
    assert sources == {Source.ARUBA_CENTRAL, Source.ARUBA_CLASSIC, Source.MIST, Source.UCENTRAL, Source.NETEXPERIENCE}


def test_same_device_is_continuous_between_intervals():
    """Consecutive raw payloads of one device differ in measurements, not in identity."""
    loc = load_inventory(CONFIG)[0]
    (a, key_a), (b, key_b) = ap_payloads(loc, END)[0], ap_payloads(loc, END - timedelta(minutes=15))[0]
    assert key_a == key_b
    assert [x["serialNumber"] for x in a["aps"]] == [x["serialNumber"] for x in b["aps"]]
    assert ap_payloads(loc, END) == ap_payloads(loc, END)  # deterministic


def test_uptime_grows_and_resets_on_reboot():
    loc = load_inventory(CONFIG)[0]
    b = loc.buildings[0]
    ap = b.aps[0]
    t1, t2 = END, END + timedelta(minutes=15)
    s1, s2 = ap_state(loc, b, 0, ap, t1), ap_state(loc, b, 0, ap, t2)
    if last_boot(ap.serial, t2) <= t1:
        assert s2.uptime_s - s1.uptime_s == 900
    # find a reboot within 60 days for some AP and check the uptime goes back to zero
    for ap in b.aps:
        for d in range(60):
            ts = END - timedelta(days=d)
            boot = last_boot(ap.serial, ts)
            if ts - boot < timedelta(days=1):
                assert ap_state(loc, b, 0, ap, boot).uptime_s == 0
                return
    raise AssertionError("no reboot found in 60 days")


def test_channel_holds_within_half_day():
    r = load_inventory(CONFIG)[0].buildings[0].aps[0].radios[1]
    morning = END.replace(hour=7)  # 08:00 local
    assert channel(r, morning) == channel(r, morning + timedelta(hours=2))


def test_incidents_and_uxi_records():
    loc = load_inventory(CONFIG)[0]
    loc.incidents = plan_incidents(loc, END)
    assert len(loc.incidents) == 2 and loc.incidents[0].kind != loc.incidents[1].kind
    recs = uxi_records(loc, loc.buildings[1], END)
    tests = [t for t in (sensor_map.from_uxi(r) for r in parse_uxi(recs)) if t]
    assert {t.test_code for t in tests} >= {"AP_ASSOC", "DHCP", "DNS_RESOLVE", "VOIP_MOS", "IPERF3", "SPEED"}


def test_orb_records_parse_and_roam_between_known_aps():
    inv = load_inventory(CONFIG)
    loc, b = next((l, b) for l in inv for b in l.buildings if b.orbs)
    orb = b.orbs[0]
    macs = {f"{r.mac:012x}" for ap in b.aps for r in ap.radios}
    seen = set()
    for h in range(0, 48, 2):
        recs = orb_records(loc, b, orb, END - timedelta(hours=h))
        exp = sensor_map.from_orb(parse_orb(recs))
        assert len(exp) == 1 and exp[0].orb_score is not None and exp[0].latency_ms is not None
        base = bssid_candidates(exp[0].bssid)[-1].replace(":", "")
        assert base in macs
        seen.add(base)
    assert len(seen) > 1  # it roamed


def test_school_day_pattern():
    noon = datetime(2026, 11, 12, 11, 30, tzinfo=UTC)  # 12:30 local, Thursday
    night = noon - timedelta(hours=12)
    sunday = noon + timedelta(days=3)
    assert occupancy(noon) > 0.9 > 0.2 > occupancy(sunday) > occupancy(night)
