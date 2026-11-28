"""AP vendors: raw parse and mapping to ApStatus / RadioStatus."""

from wireless_stats.normalized import ap
from wireless_stats.normalized.models import Band, Source, Vendor
from wireless_stats.vendors.aruba.models import parse_classic, parse_new_central
from wireless_stats.vendors.mist.models import parse as parse_mist
from wireless_stats.vendors.openwifi.netexperience import parse as parse_ne
from wireless_stats.vendors.openwifi.ucentral import parse as parse_uc


def radio(status, band):
    return next(r for r in status.radios if r.band == band)


def test_aruba_new_central(fixture):
    snap = parse_new_central(fixture("aruba/aruba_new_central_synthetic.json"))
    assert len(snap.aps) == 3 and snap.aps[0].serial == "CNARB00001"
    rows = ap.from_aruba(snap)
    a1 = rows[0]
    assert (a1.source, a1.vendor, a1.up, a1.uptime_s) == (Source.ARUBA_CENTRAL, Vendor.ARUBA, 1, 864000)
    assert a1.site == "Demo Hogeschool Padualaan"
    r5 = radio(a1, Band.B5)
    assert (r5.channel, r5.channel_width_mhz, r5.noise_floor_dbm, r5.util_pct, r5.util_non_wifi_pct) == (36, 80, -95.0, 18.0, 1.0)
    assert r5.bssids == ["00:0b:86:aa:01:10", "00:0b:86:aa:01:11"]
    assert rows[2].up == 0 and rows[2].radios == []


def test_aruba_classic(fixture):
    rows = ap.from_aruba_classic(parse_classic(fixture("aruba/aruba_classic_synthetic.json")))
    a = rows[0]
    assert (a.up, a.uptime_s, a.source) == (1, 864000, Source.ARUBA_CLASSIC)
    assert radio(a, Band.B5).channel_width_mhz == 80  # "36E"
    assert radio(a, Band.B2_4).util_pct == 41


def test_mist(fixture):
    rows = ap.from_mist(parse_mist(fixture("mist/mist_stats_devices_synthetic.json")))
    m1, m2 = rows
    assert (m1.vendor, m1.up, m1.site, m1.ap_mac) == (Vendor.MIST, 1, "Demo MBO Mist Lab", "5c:5b:35:00:01:10")
    assert m2.up == 0
    assert m1.mem_free_bytes == 700000 * 1024
    r24 = radio(m1, Band.B2_4)
    assert (r24.util_pct, r24.util_rx_pct, r24.util_non_wifi_pct) == (52, 37, 5)
    assert {r.band for r in m1.radios} == {Band.B2_4, Band.B5, Band.B6}


def test_mist_bare_list(fixture):
    raw = fixture("mist/mist_stats_devices_synthetic.json")["aps"]
    assert len(parse_mist(raw).aps) == 2


def test_ucentral(fixture):
    st = ap.from_ucentral(parse_uc(fixture("openwifi/ucentral_state_synthetic.json")))
    assert (st.vendor, st.source, st.serial, st.ap_mac) == (Vendor.OPENWIFI, Source.UCENTRAL, "903cb3bb2401", "90:3c:b3:bb:24:01")
    assert (st.up, st.clients, st.uptime_s, st.mem_free_bytes) == (1, 3, 123456, 310000000)
    r24, r5 = radio(st, Band.B2_4), radio(st, Band.B5)
    assert r24.util_pct == 45.0 and r24.noise_floor_dbm == -92
    assert r5.clients == 2 and r5.bssids == ["5c:5b:35:00:01:b2"] and r5.channel_width_mhz == 80


def test_ucentral_bare_state(fixture):
    state = fixture("openwifi/ucentral_state_synthetic.json")["state"]
    snap = parse_uc(state)
    assert snap.state.serial == "903cb3bb2401" and snap.ts.year == 2026


def test_netexperience(fixture):
    st = ap.from_netexperience(parse_ne(fixture("openwifi/netexperience_synthetic.json")))[0]
    assert (st.source, st.site, st.clients) == (Source.NETEXPERIENCE, "netexp-loc-42", 15)
    assert radio(st, Band.B5).channel == 149 and radio(st, Band.B2_4).util_pct == 38
