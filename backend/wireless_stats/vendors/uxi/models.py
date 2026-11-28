"""UXI Data Push test results (raw vendor layer).

Shape (help.capenetworks.com "Data Push destinations: test result schema", checked
2026-11-12): every record has ``code``, ``timestamp`` and a flat ``context`` object;
metrics are flat on the top level with the unit in the name. There is no unique id
per result, so the dedup key is built from sensor, code, service, target and time.

Timestamps are "YYYY-MM-DDThh:mm:ss" UTC without zone, sometimes an epoch float.
``context.wifi_frequency`` is in GHz; ``frequency`` inside AP_SCAN / WIFI_STATS is MHz.
"""

import hashlib
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator

from wireless_stats.normalized.units import parse_ts


class _Uxi(BaseModel):
    model_config = ConfigDict(extra="allow")


class Qbss(_Uxi):
    available_admission_capacity: int | None = None
    channel_utilisation: float | None = None
    station_count: int | None = None


class UxiContext(_Uxi):
    category: str | None = None
    customer_uid: str | None = None
    hierarchy_node_name: str | None = None
    hierarchy_node_path: str | None = None
    sensor_name: str | None = None
    sensor_serial: str | None = None
    sensor_uid: str | None = None
    interface_name: str | None = None
    interface_type: str | None = None
    mac_address: str | None = None
    network_name: str | None = None
    network_uid: str | None = None
    service_name: str | None = None
    service_uid: str | None = None
    ip_address: str | None = None
    dhcp_server: str | None = None
    default_gateway: str | None = None
    primary_dns: str | None = None
    secondary_dns: str | None = None
    wifi_bssid: str | None = None
    wifi_channel: int | None = None
    wifi_frequency: float | None = None  # GHz
    wifi_signal_level: float | None = None  # dBm
    wifi_ssid: str | None = None
    qbss: Qbss | None = None
    ethernet_duplex_mode: str | None = None
    ethernet_link_speed_bps: float | None = None


class ChannelUtilisation(_Uxi):
    active: float | None = None
    busy: float | None = None
    frequency: int | None = None  # MHz
    utilisation: float | None = None  # ratio 0..1


class Mcs(_Uxi):
    index: int | None = None
    bandwidth: int | None = None
    spatial_streams: int | None = None
    guard_interval: float | None = None
    datarate_bps: float | None = None
    mean_datarate_bps: float | None = None


class TestResult(_Uxi):
    """One test execution. Fields that do not belong to ``code`` stay None."""

    code: str
    timestamp: datetime
    context: UxiContext = UxiContext()
    target: str | None = None
    protocol: str | None = None
    server: str | None = None

    # AP_ASSOC, IEEE8021X_AUTH, TELNET
    connect_time_milliseconds: float | None = None
    eap_time_seconds: float | None = None
    channel_utilisation: ChannelUtilisation | None = None
    # DHCP
    dora_time_milliseconds: float | None = None
    lease_time_milliseconds: float | None = None
    # DNS_RESOLVE
    resolve_time_milliseconds: float | None = None
    # HTTP_GET, CAPTIVE_PORTAL
    request_time_milliseconds: float | None = None
    load_time_milliseconds: float | None = None
    # PING, VOIP_MOS
    latency_milliseconds: float | None = None
    jitter_milliseconds: float | None = None
    packets_sent: int | None = None
    packets_received: int | None = None
    packets_dropped: int | None = None
    mean_opinion_score: float | None = None
    # IPERF2/3, SPEED, LIBRESPEED, DROPBOX
    speed_download_bps: float | None = None
    speed_upload_bps: float | None = None
    # WIFI_STATS
    frequency: int | None = None
    overall_mcs: Mcs | None = None
    receive_mcs: Mcs | None = None
    retry_rate: float | None = None
    # AP_SCAN
    aps: list[dict[str, Any]] | None = None

    @field_validator("timestamp", mode="before")
    @classmethod
    def _ts(cls, v):
        return parse_ts(v)

    @property
    def dedup_key(self) -> str:
        c = self.context
        parts = [c.sensor_uid or c.sensor_serial or "", self.code, c.service_uid or "", self.target or "",
                 c.network_uid or "", self.timestamp.isoformat()]
        return hashlib.sha1("|".join(parts).encode()).hexdigest()[:20]

    @property
    def sensor_id(self) -> str:
        return self.context.sensor_serial or self.context.sensor_uid or ""


def parse(payload: Any) -> list[TestResult]:
    """Data Push sends one record or a list (HTTP batch, S3 file with JSON lines)."""
    if isinstance(payload, dict):
        payload = [payload]
    return [TestResult.model_validate(r) for r in payload]
