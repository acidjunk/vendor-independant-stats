"""Vendor independent layer.

Two families, because APs and sensors deliver very different data:

* AP side (Aruba, Mist, OpenWiFi): ``ApStatus`` with ``RadioStatus`` per band,
  aggregated per building into ``Summary``. Matches ``wireless_ap_status`` and
  ``wireless_summaries`` of the Wireless statistieken v2 design.
* Sensor side: UXI delivers one result per test (``SensorTest``), aggregated
  into ``WirelessKpi`` (the 7 NWD KPIs, ``wireless_kpis``). Orb delivers
  experience data per sensor (``SensorExperience``,
  ``wireless_sensor_experience``).

Conventions from the design: unit in the field name, times in seconds (``_s``),
throughput in Mbit/s (``_mbps``), band and vendor are values, not part of a
field name. ``None`` means "this source does not deliver it".
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

UNASSIGNED = "unassigned"


class Band(StrEnum):
    B2_4 = "2.4"
    B5 = "5"
    B6 = "6"


class Vendor(StrEnum):
    """Always the AP vendor of the building, also on sensor rows."""

    ARUBA = "aruba"
    AEROHIVE = "aerohive"
    OPENWIFI = "openwifi"
    MIST = "mist"
    UNKNOWN = "unknown"


class Source(StrEnum):
    """Where a measurement comes from (provenance)."""

    UXI = "uxi"
    ORB = "orb"
    ARUBA_CENTRAL = "aruba_central"
    ARUBA_CLASSIC = "aruba_classic"
    MIST = "mist"
    UCENTRAL = "ucentral"
    NETEXPERIENCE = "netexperience"


class NetworkType(StrEnum):
    WIFI = "wifi"
    LAN = "lan"


class SubscriptionTags(BaseModel):
    """Common tags on every normalized row. Filled by the resolver."""

    subscription_id: str = UNASSIGNED
    servicetype: str = "Wireless"
    vendor: Vendor = Vendor.UNKNOWN
    location_ref: str = ""
    location_name: str = ""


# --------------------------------------------------------------------------- AP side


class RadioStatus(BaseModel):
    band: Band | None = None
    channel: int | None = None
    channel_width_mhz: int | None = None
    tx_power_dbm: float | None = None
    noise_floor_dbm: float | None = None
    util_pct: float | None = None
    util_tx_pct: float | None = None
    util_rx_pct: float | None = None
    util_non_wifi_pct: float | None = None
    clients: int | None = None
    radio_mac: str = ""
    # Used by the resolver to map a sensor BSSID to this AP. Not a metric.
    bssids: list[str] = []


class ApStatus(BaseModel):
    ts: datetime
    source: Source
    vendor: Vendor
    site: str = Field("", description="Building key at the vendor: Aruba/Mist site name, uCentral venue")
    site_id: str = Field("", description="Vendor id of that key: Aruba siteId, Mist site_id, NetExperience locationId")
    tags: SubscriptionTags = SubscriptionTags()
    hostname: str = ""
    serial: str
    model: str = ""
    ap_mac: str = ""
    up: int | None = Field(None, description="1 = up, 0 = down")
    clients: int | None = None
    uptime_s: int | None = None
    cpu_pct: float | None = None
    mem_free_bytes: int | None = None
    radios: list[RadioStatus] = []


class Summary(BaseModel):
    ts: datetime
    tags: SubscriptionTags
    interval_s: int = 900
    aps_total: int = 0
    aps_up: int = 0
    clients_2_4ghz: int = 0
    clients_5ghz: int = 0
    clients_6ghz: int = 0
    clients_total: int = 0
    sensors_total: int = 0
    sensors_up: int = 0
    # mean channel utilisation of the radios per band (APs that are up)
    util_2_4_pct: float | None = None
    util_5_pct: float | None = None
    util_6_pct: float | None = None


# --------------------------------------------------------------------------- sensor side


class SensorTest(BaseModel):
    """One UXI test execution, converted to target units.

    Only the field that belongs to ``test_code`` is set. ``bssid`` is kept for
    the resolver and is excluded when the row is stored.
    """

    ts: datetime
    source: Source = Source.UXI
    test_uid: str = ""
    sensor_id: str
    sensor_name: str = ""
    group: str = Field("", description="UXI group / hierarchy node, named after the Aruba site")
    network_type: NetworkType = NetworkType.WIFI
    band: Band | None = None
    test_code: str
    bssid: str = Field("", exclude=True)
    rssi_dbm: float | None = None

    dhcp_time_s: float | None = None
    assoc_time_s: float | None = None
    dns_time_s: float | None = None
    radius_time_s: float | None = None
    http_dl_mbps: float | None = None
    http_ul_mbps: float | None = None
    mos: float | None = None
    internet_dl_mbps: float | None = None
    latency_ms: float | None = None
    jitter_ms: float | None = None
    packet_loss_pct: float | None = None
    web_time_s: float | None = None


KPI_FIELDS = (
    "dhcp_time_s",
    "assoc_time_s",
    "dns_time_s",
    "radius_time_s",
    "http_dl_mbps",
    "http_ul_mbps",
    "mos",
    "internet_dl_mbps",
)


class WirelessKpi(BaseModel):
    """The NWD KPIs per building, band and interval (``wireless_kpis``)."""

    ts: datetime
    tags: SubscriptionTags
    source: Source = Source.UXI
    network_type: NetworkType = NetworkType.WIFI
    band: Band | None = None
    interval_s: int = 900
    tests: int = 0
    dhcp_time_s: float | None = None
    assoc_time_s: float | None = None
    dns_time_s: float | None = None
    radius_time_s: float | None = None
    http_dl_mbps: float | None = None
    http_ul_mbps: float | None = None
    mos: float | None = None
    internet_dl_mbps: float | None = None


class SensorExperience(BaseModel):
    """Supplementary sensor data per sensor and interval (``wireless_sensor_experience``)."""

    ts: datetime
    source: Source = Source.ORB
    sensor_id: str
    sensor_name: str = ""
    tags: SubscriptionTags = SubscriptionTags()
    ap_name: str = ""
    ap_serial: str = ""
    floor: str = ""
    band: Band | None = None
    network_type: NetworkType = NetworkType.WIFI
    phy_mode: str = ""
    interval_s: int | None = None
    bssid: str = Field("", exclude=True)

    orb_score: float | None = None
    responsiveness_score: float | None = None
    reliability_score: float | None = None
    speed_score: float | None = None
    dns_time_s: float | None = None
    internet_dl_mbps: float | None = None
    internet_ul_mbps: float | None = None
    web_ttfb_s: float | None = None
    latency_ms: float | None = None
    jitter_ms: float | None = None
    packet_loss_pct: float | None = None
    router_latency_ms: float | None = None
    router_packet_loss_pct: float | None = None
    rssi_dbm: float | None = None
    tx_phy_mbps: float | None = None
    rx_phy_mbps: float | None = None
    channel: int | None = None
    channel_width_mhz: int | None = None
    ap_changes: int | None = None
    mos_est: float | None = None
