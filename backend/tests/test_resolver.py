from pathlib import Path

import pytest

from wireless_stats.normalized import ap
from wireless_stats.normalized.models import UNASSIGNED, Vendor
from wireless_stats.normalized.summary import summarize
from wireless_stats.resolver import ConfigError, Resolver, bssid_candidates, config_files, load_locations
from wireless_stats.vendors.mist.models import parse as parse_mist

CONFIG = Path(__file__).parents[2] / "config"


def resolver():
    return Resolver.from_config(CONFIG)


def test_locations_loaded_with_vendor():
    r = resolver()
    demo = next(loc for loc in r.locations if loc.location_id == "demo-mist")
    assert demo.vendor == Vendor.MIST
    assert all(s.vendor == Vendor.MIST and s.location_id == "demo-mist" for s in demo.subscriptions)
    assert r.locations[-1].location_id == UNASSIGNED


def test_customers_group_locations(tmp_path):
    from wireless_stats.resolver import load_customers

    (tmp_path / "a.yaml").write_text(
        "customers:\n  - customer_id: c1\n    name: C1\n    locations:\n"
        "      - location_id: l1\n        vendor: aruba\n      - location_id: l2\n        vendor: mist\n"
        "locations:\n  - location_id: l3\n    vendor: mist\n"
    )
    customers = load_customers(config_files(tmp_path))
    c1 = customers[0]
    assert [loc.location_id for loc in c1.locations] == ["l1", "l2"]
    assert {loc.customer_id for loc in c1.locations} == {"c1"}
    assert customers[-1].customer_id == UNASSIGNED and customers[-1].locations[0].location_id == "l3"
    r = Resolver(customers)
    assert r.customers[-1].locations[-1].location_id == UNASSIGNED


def test_site_id_wins_over_name(tmp_path):
    (tmp_path / "a.yaml").write_text(
        "customers:\n  - customer_id: c\n    locations:\n      - location_id: l\n        vendor: aruba\n"
        "        subscriptions:\n          - subscription_id: s1\n            sites: [site-123, Old Name]\n"
    )
    r = Resolver.from_config(tmp_path)
    assert r.by_site_ref("site-123", "Renamed Site").subscription_id == "s1"
    assert r.by_site_ref("", "old name").subscription_id == "s1"
    assert r.by_site_ref("other", "nope").subscription_id == UNASSIGNED


def test_site_lookup_case_insensitive():
    tags = resolver().by_site("demo hogeschool padualaan")
    assert tags.vendor == Vendor.ARUBA and tags.location_ref == "100001"
    assert resolver().by_site("nowhere").subscription_id == UNASSIGNED


def test_location_has_one_vendor(tmp_path):
    (tmp_path / "x.yaml").write_text(
        "locations:\n"
        "  - location_id: l1\n    vendor: aruba\n    subscriptions:\n"
        "      - subscription_id: s1\n        vendor: mist\n"
    )
    with pytest.raises(ConfigError, match="one AP vendor"):
        load_locations(config_files(tmp_path))


def test_duplicate_location(tmp_path):
    body = "locations:\n  - location_id: l1\n    vendor: aruba\n"
    (tmp_path / "a.yaml").write_text(body)
    (tmp_path / "b.yaml").write_text(body)
    with pytest.raises(ConfigError, match="duplicate"):
        load_locations(config_files(tmp_path))


def test_reload_on_change(tmp_path):
    f = tmp_path / "a.yaml"
    f.write_text("locations:\n  - location_id: l1\n    vendor: aruba\n    subscriptions:\n"
                 "      - subscription_id: s1\n        sites: [Site A]\n")
    r = Resolver.from_config(tmp_path)
    assert r.by_site("site a").subscription_id == "s1"
    assert not r.reload_if_changed()
    (tmp_path / "b.yaml").write_text("locations:\n  - location_id: l2\n    vendor: mist\n    subscriptions:\n"
                                     "      - subscription_id: s2\n        sites: [Site B]\n")
    assert r.reload_if_changed()
    assert r.by_site("site b").vendor == Vendor.MIST


def test_bssid_candidates():
    assert bssid_candidates("5C:5B:35:00:01:A3") == ["5c:5b:35:00:01:a3", "5c:5b:35:00:01:a0"]
    assert bssid_candidates("5c:5b:35:00:01:a0") == ["5c:5b:35:00:01:a0"]
    assert bssid_candidates("") == []


async def test_bssid_to_subscription():
    index = {"5c:5b:35:00:01:a0": {"serial": "A07122301", "hostname": "mist-lab-ap-1",
                                   "subscription_id": "0b6f4c1e-0000-4000-8000-000000000002"}}

    async def lookup(macs):
        return next((index[m] for m in macs if m in index), None)

    tags, found = await resolver().by_bssid("5C:5B:35:00:01:A3", lookup)
    assert tags.vendor == Vendor.MIST and found["hostname"] == "mist-lab-ap-1"
    tags, found = await resolver().by_bssid("02:00:5e:10:00:01", lookup)
    assert tags.subscription_id == UNASSIGNED and found is None


def test_summary(fixture):
    rows = ap.from_mist(parse_mist(fixture("mist/mist_stats_devices_synthetic.json")))
    s = summarize(rows[0].ts, resolver().by_site("Demo MBO Mist Lab"), rows, [True, False, None])
    assert (s.aps_total, s.aps_up) == (2, 1)
    assert (s.clients_2_4ghz, s.clients_5ghz, s.clients_6ghz) == (6, 21, 0)
    assert s.clients_total == 27
    assert (s.sensors_total, s.sensors_up) == (3, 1)
    # utilisation only from the AP that is up
    assert (s.util_2_4_pct, s.util_5_pct, s.util_6_pct) == (52.0, 21.0, 3.0)
