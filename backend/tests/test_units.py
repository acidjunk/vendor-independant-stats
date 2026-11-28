from datetime import UTC, datetime

from wireless_stats.normalized.models import Band
from wireless_stats.normalized.units import (
    band_from_channel,
    band_from_frequency,
    band_from_name,
    bucket,
    clean_text,
    normalize_mac,
    parse_ts,
    to_float,
    width_mhz,
)


def test_band_names_from_all_vendors():
    for name in ["2.4GHz", "2.4 GHz", "24GHz", "2GHz", "band_24", "2G"]:
        assert band_from_name(name) == Band.B2_4, name
    for name in ["5GHz", "5 GHz", "band_5", "5G"]:
        assert band_from_name(name) == Band.B5, name
    for name in ["6GHz", "band_6", "6G"]:
        assert band_from_name(name) == Band.B6, name
    assert band_from_name("garbage") is None


def test_band_from_frequency_ghz_and_mhz():
    assert band_from_frequency(2.437) == Band.B2_4
    assert band_from_frequency(5180) == Band.B5
    assert band_from_frequency(6.115) == Band.B6
    assert band_from_frequency(0) is None


def test_band_from_channel_hint_wins():
    assert band_from_channel(37, Band.B6) == Band.B6
    assert band_from_channel(6) == Band.B2_4
    assert band_from_channel(149) == Band.B5


def test_strings_to_numbers():
    assert to_float("-95") == -95.0
    assert to_float("12.5 %") == 12.5
    assert to_float("") is None
    assert to_float(True) is None
    assert width_mhz("80 MHz") == 80
    assert width_mhz("0") is None  # Orb on Windows 6 GHz


def test_clean_text_and_mac():
    assert clean_text("Unknown") == ""
    assert normalize_mac("5C5B350001A0") == "5c:5b:35:00:01:a0"
    assert normalize_mac("5c-5b-35-00-01-a0") == "5c:5b:35:00:01:a0"
    assert normalize_mac("nope") == ""


def test_timestamps():
    assert parse_ts("2026-11-12T18:01:00") == datetime(2026, 11, 12, 18, 1, tzinfo=UTC)
    assert parse_ts(1794506460.0) == datetime(2026, 11, 12, 18, 1, tzinfo=UTC)
    assert parse_ts(1794506460000) == datetime(2026, 11, 12, 18, 1, tzinfo=UTC)
    assert bucket(datetime(2026, 11, 12, 18, 14, 59, tzinfo=UTC)) == datetime(2026, 11, 12, 18, 0, tzinfo=UTC)
