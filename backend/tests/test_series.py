from wireless_stats.api.series import ap_series, kpi_series, window


def test_window_is_relative_to_newest_row():
    rows = [{"ts": f"2026-11-01T{h:02d}:00:00Z"} for h in range(10)]
    assert [r["ts"][11:13] for r in window(rows, 3)] == ["07", "08", "09"]
    assert window([], 3) == []


def test_ap_series_sums_and_weights():
    rows = [
        {"ts": "t1", "aps_total": 10, "aps_up": 10, "clients_5ghz": 30, "util_5_pct": 10.0},
        {"ts": "t1", "aps_total": 5, "aps_up": 2, "clients_5ghz": 5, "util_5_pct": 40.0},
    ]
    (r,) = ap_series(rows)
    assert (r["aps_total"], r["aps_up"], r["clients_5ghz"]) == (15, 12, 35)
    assert r["util_5_pct"] == 15.0  # (10*10 + 40*2) / 12
    assert r["util_2_4_pct"] is None


def test_kpi_series_weighted_by_tests_wifi_only():
    rows = [
        {"ts": "t1", "band": "5", "network_type": "wifi", "tests": 3, "dhcp_time_s": 0.03},
        {"ts": "t1", "band": "5", "network_type": "wifi", "tests": 1, "dhcp_time_s": 0.07},
        {"ts": "t1", "band": None, "network_type": "lan", "tests": 1, "http_dl_mbps": 50.0},
    ]
    (r,) = kpi_series(rows)
    assert r["band"] == "5" and r["tests"] == 4 and r["dhcp_time_s"] == 0.04


def test_resample_hourly():
    from wireless_stats.api.series import resample_ap, resample_kpi, resample_samples, step_for

    assert step_for(24) == 900 and step_for(168) == 3600
    rows = [{"ts": f"2026-11-01T10:{m:02d}:00Z", "aps_up": up, "util_5_pct": u}
            for m, up, u in [(0, 10, 10.0), (15, 9, 20.0), (30, 10, None), (45, 10, 30.0)]]
    (r,) = resample_ap(rows, 3600)
    assert r["ts"] == "2026-11-01T10:00:00Z" and r["aps_up"] == 9.8 and r["util_5_pct"] == 20.0
    k = [{"ts": "2026-11-01T10:15:00Z", "band": "5", "tests": 1, "dhcp_time_s": 0.02},
         {"ts": "2026-11-01T10:45:00Z", "band": "5", "tests": 3, "dhcp_time_s": 0.06}]
    (kr,) = resample_kpi(k, 3600)
    assert kr["dhcp_time_s"] == 0.05 and kr["tests"] == 4
    s = [{"ts": "2026-11-01T10:00:00Z", "clients": 2, "radios": [{"band": "5", "util_pct": 10.0, "radio_mac": "x", "bssids": []}]},
         {"ts": "2026-11-01T10:15:00Z", "clients": 4, "radios": [{"band": "5", "util_pct": 20.0, "radio_mac": "x", "bssids": []}]}]
    (sr,) = resample_samples(s, 3600)
    assert sr["clients"] == 3.0 and sr["radios"] == [{"band": "5", "util_pct": 15.0}]


def test_smiley_grid(tmp_path):
    from wireless_stats.api.series import latest_cells, smiley_grid
    from wireless_stats.thresholds import Thresholds

    f = tmp_path / "t.yaml"
    f.write_text("version: v1\nkpis:\n  dhcp_time_s: {direction: lower, good: 0.1, warning: 0.3}\n")
    tests = [
        {"ts": "2026-11-01T10:05:00Z", "dhcp_time_s": 0.05},
        {"ts": "2026-11-01T10:50:00Z", "dhcp_time_s": 0.25},  # hour mean 0.15 -> warning
        {"ts": "2026-11-01T12:10:00Z", "dhcp_time_s": 0.5},  # critical
    ]
    g = smiley_grid(tests, Thresholds(f), hours=3)
    assert g["columns"] == ["2026-11-01T10:00:00Z", "2026-11-01T11:00:00Z", "2026-11-01T12:00:00Z"]
    dhcp = next(r for r in g["rows"] if r["field"] == "dhcp_time_s")
    assert [c["status"] for c in dhcp["cells"]] == ["warning", None, "critical"]
    assert [c["status"] for c in g["overall"]] == ["warning", None, "critical"]
    assert latest_cells(g)["dhcp_time_s"]["value"] == 0.5
    assert g["version"] == "v1"
