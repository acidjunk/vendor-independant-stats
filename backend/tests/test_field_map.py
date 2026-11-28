"""The field map behind 'highlight the counterpart' must point at real fields on both sides."""

import fnmatch

from wireless_stats.normalized.field_map import FIELD_MAP
from wireless_stats.normalized.models import ApStatus, RadioStatus, SensorExperience, SensorTest, Source
from wireless_stats.vendors.aruba.models import ClassicAp, ClassicRadio, ClassicSnapshot
from wireless_stats.vendors.mist.models import ApRadioStat, MistSnapshot, StatsAp
from wireless_stats.vendors.openwifi.netexperience import NetexperienceAp
from wireless_stats.vendors.openwifi.ucentral import Association, Memory, Ssid, State, Survey, UcentralSnapshot, UcRadio, Unit
from wireless_stats.vendors.orb.models import Responsiveness, Scores, Speed, WebResponsiveness, WifiLink
from wireless_stats.vendors.uxi.models import TestResult, UxiContext

EXTRA = {"tags", "subscription", "bssid_for_resolver", "bssid"}  # added by the resolver / compare view
AP_FIELDS = set(ApStatus.model_fields) | set(RadioStatus.model_fields)
TARGETS = {
    Source.UXI: set(SensorTest.model_fields),
    Source.ORB: set(SensorExperience.model_fields),
}

# raw keys as the vendor sends them (Aruba new Central keys come from aruba_client's from_raw)
ARUBA_RAW = {"siteId", "serialNumber", "deviceName", "model", "macAddress", "status", "siteName", "site_name", "uptimeInMillis",
             "clientCount", "cpuUtilization", "memoryFree", "band", "bandwidth", "channel", "power", "noiseFloor",
             "channelUtilization", "txUtilization", "rxUtilization", "nonWifiInterference", "bssids", "ts"}


def fields(*models) -> set[str]:
    return {f for m in models for f in m.model_fields}


RAW = {
    Source.ARUBA_CENTRAL: ARUBA_RAW,
    Source.ARUBA_CLASSIC: fields(ClassicAp, ClassicRadio, ClassicSnapshot),
    Source.MIST: fields(StatsAp, ApRadioStat, MistSnapshot) | {"band_24", "band_5", "band_6"},
    Source.UCENTRAL: fields(UcentralSnapshot, State, Unit, Memory, UcRadio, Survey, Ssid, Association),
    Source.NETEXPERIENCE: fields(NetexperienceAp) | {"ts", "clients_5G", "channelUtil_5G", "noiseFlr_5G"},
    Source.UXI: fields(TestResult, UxiContext),
    Source.ORB: fields(Scores, Responsiveness, WebResponsiveness, Speed, WifiLink) | {"time"},
}


def test_every_target_exists():
    for source, rows in FIELD_MAP.items():
        allowed = TARGETS.get(source, AP_FIELDS) | EXTRA
        for raw, targets, _ in rows:
            missing = set(targets) - allowed
            assert not missing, (source, raw, missing)


def test_every_raw_key_exists_in_the_vendor_shape():
    for source, rows in FIELD_MAP.items():
        for raw, _, _ in rows:
            assert any(fnmatch.fnmatch(k, raw) for k in RAW[source]), (source, raw)


def test_every_source_has_a_map():
    assert set(FIELD_MAP) == set(Source)
