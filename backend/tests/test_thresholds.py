from pathlib import Path

from wireless_stats.thresholds import CRITICAL, GOOD, WARNING, Thresholds, worst

CONFIG = Path(__file__).parents[2] / "config" / "thresholds.yaml"


def test_lower_and_higher_is_better():
    t = Thresholds(CONFIG)
    assert t.version
    assert t.status("dhcp_time_s", 0.03) == GOOD
    assert t.status("dhcp_time_s", 0.2) == WARNING
    assert t.status("dhcp_time_s", 0.5) == CRITICAL
    assert t.status("mos", 4.3) == GOOD
    assert t.status("mos", 3.8) == WARNING
    assert t.status("mos", 3.0) == CRITICAL
    assert t.status("mos", None) is None
    assert t.status("unknown_field", 1) is None


def test_worst():
    assert worst([GOOD, None, WARNING]) == WARNING
    assert worst([GOOD, CRITICAL, WARNING]) == CRITICAL
    assert worst([None]) is None


def test_reload_on_change(tmp_path):
    f = tmp_path / "t.yaml"
    f.write_text("version: a\nkpis:\n  mos: {direction: higher, good: 4, warning: 3}\n")
    t = Thresholds(f)
    assert t.status("mos", 3.5) == WARNING
    f.write_text("version: b\nkpis:\n  mos: {direction: higher, good: 3, warning: 2}\n")
    import os
    os.utime(f, (1, 1))
    t.reload()
    assert t.version == "b" and t.status("mos", 3.5) == GOOD
