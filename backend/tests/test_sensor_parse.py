"""Sensors: UXI test results and Orb datasets."""

from datetime import UTC, datetime

import pytest

from wireless_stats.normalized import sensor
from wireless_stats.normalized.kpi import aggregate
from wireless_stats.normalized.models import Band, NetworkType, SubscriptionTags
from wireless_stats.vendors.orb.models import Scores, WifiLink
from wireless_stats.vendors.orb.models import parse as parse_orb
from wireless_stats.vendors.uxi.models import parse as parse_uxi


@pytest.fixture
def uxi_tests(fixture):
    return parse_uxi(fixture("uxi/uxi_datapush_synthetic.json")["records"])


def test_uxi_parse(uxi_tests):
    first = uxi_tests[0]
    assert first.code == "AP_ASSOC"
    assert first.timestamp == datetime(2026, 11, 12, 18, 1, tzinfo=UTC)  # epoch float
    assert first.context.wifi_frequency == 5.18
    assert first.channel_utilisation.utilisation == 0.23
    # the duplicate delivery has the same dedup key
    assert uxi_tests[-1].dedup_key == uxi_tests[2].dedup_key


def test_uxi_to_sensor_tests(uxi_tests):
    rows = [r for r in (sensor.from_uxi(t) for t in uxi_tests) if r]
    assert not any(r.test_code == "AP_SCAN" for r in rows)
    dhcp = next(r for r in rows if r.test_code == "DHCP")
    assert dhcp.dhcp_time_s == pytest.approx(0.0362)
    assert dhcp.band == Band.B5 and dhcp.group == "Demo Hogeschool Padualaan"
    iperf = next(r for r in rows if r.test_code == "IPERF3")
    assert (iperf.http_dl_mbps, iperf.http_ul_mbps) == (49.6, 48.9)
    ping = next(r for r in rows if r.test_code == "PING")
    assert ping.packet_loss_pct == 10.0
    lan = [r for r in rows if r.network_type == NetworkType.LAN]
    assert len(lan) == 1 and lan[0].band is None
    assert "bssid" not in dhcp.model_dump()  # never stored


def test_kpi_aggregation(uxi_tests):
    rows = [r for r in (sensor.from_uxi(t) for t in uxi_tests) if r]
    rows = list({r.test_uid: r for r in rows}.values())  # dedup as ThingsDB does
    kpis = aggregate(rows, SubscriptionTags(subscription_id="s1"))
    keys = {(k.band, k.network_type) for k in kpis}
    assert keys == {(Band.B5, NetworkType.WIFI), (Band.B2_4, NetworkType.WIFI), (Band.B6, NetworkType.WIFI), (None, NetworkType.LAN)}
    k5 = next(k for k in kpis if k.band == Band.B5)
    assert k5.tests == 14  # 7 KPI tests x 2 sensors
    assert k5.mos == pytest.approx(4.38)
    assert k5.internet_dl_mbps == pytest.approx(312.0)
    lan = next(k for k in kpis if k.network_type == NetworkType.LAN)
    assert lan.http_dl_mbps == 50.0 and lan.dhcp_time_s is None


def test_orb_parse(fixture):
    recs = parse_orb(fixture("orb/orb_testvm_records.json"))
    assert len(recs) == 20
    assert {type(r).__name__ for r in recs} == {"Scores", "Responsiveness", "WebResponsiveness", "Speed", "WifiLink"}
    s = next(r for r in recs if isinstance(r, Scores))
    assert s.network_type == "1" and s.is_wifi
    assert s.timestamp.tzinfo is not None


def test_orb_local_api_shape():
    recs = parse_orb([{"timestamp": 1794506400000, "orb_id": "x", "rssi_avg": -60.0, "channel_band": "5GHz",
                       "channel_width": "0", "phy_mode": "Unknown", "network_type": 1.0}], dataset="wifi_link_1s")
    assert isinstance(recs[0], WifiLink) and recs[0].network_type == "1"
    exp = sensor.from_orb(recs)[0]
    assert exp.band == Band.B5 and exp.channel_width_mhz is None and exp.phy_mode == ""


def test_orb_unsupported_dataset_skipped():
    assert parse_orb([{"dataset": "system_telemetry", "time": "2026-11-12T18:00:00", "orb_id": "x"}]) == []


def test_orb_to_experience(fixture):
    rows = sensor.from_orb(parse_orb(fixture("orb/orb_testvm_records.json")))
    by = {(r.sensor_id, r.ts.hour, r.ts.minute): r for r in rows}
    o1 = by[("orb-test-01", 18, 0)]
    assert o1.orb_score is not None and 0 <= o1.orb_score <= 100
    assert o1.latency_ms is not None and o1.latency_ms < 1000  # us -> ms
    assert o1.dns_time_s is not None and o1.dns_time_s < 5  # us -> s
    assert o1.internet_dl_mbps is not None  # kbps -> Mbit/s
    assert o1.bssid == "5c:5b:35:00:01:a3" and o1.ap_changes == 0
    assert o1.mos_est is None
    assert "bssid" not in o1.model_dump()
