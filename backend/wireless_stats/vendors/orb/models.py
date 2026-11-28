"""Orb datasets (raw vendor layer).

Field names follow the Orb dataset documentation and the columns seen on the Orb
test VM (notes/orb-columns.json, 2026-11-10). Orb sends every number as a float,
counts included. Units are in the names: ``_us``, ``_kbps``, ``_mbps``, ``_ms``.

A record comes from Data Push (one dataset per push), the Local API
(``/api/v2/datasets/<dataset>.json``) or, in the fixtures, from the InfluxDB rows of
the test VM, where Telegraf renamed ``timestamp`` (epoch ms) to ``time`` (ISO) and
added ``dataset``. Both are accepted.

``network_type``: Orb sends a number; 1 = Wi-Fi, 2 = Ethernet (I, to check).
"""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from wireless_stats.normalized.units import parse_ts

DATASET_ALIASES = {
    "scores_1m": "scores",
    "responsiveness_1s": "responsiveness",
    "responsiveness_15s": "responsiveness",
    "responsiveness_1m": "responsiveness",
    "wifi_link_1s": "wifi_link",
    "wifi_link_1m": "wifi_link",
    "speed_results": "speed",
    "web_responsiveness_results": "web_responsiveness",
}


class _OrbBase(BaseModel):
    model_config = ConfigDict(extra="allow")

    dataset: str
    timestamp: datetime
    orb_id: str
    orb_name: str = ""
    device_name: str = ""
    orb_version: str = ""
    network_type: str = ""
    network_state: str = ""
    bssid: str = ""
    interval_ms: float | None = None

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            ts = data.pop("timestamp", None) or data.pop("time", None)
            data["timestamp"] = parse_ts(ts)
            for k in ("network_type", "network_state"):
                if k in data and data[k] is not None:
                    v = data[k]
                    data[k] = str(int(v)) if isinstance(v, float) else str(v)
            data["dataset"] = DATASET_ALIASES.get(data.get("dataset", ""), data.get("dataset", ""))
        return data

    @property
    def is_wifi(self) -> bool:
        return self.network_type in {"1", "wifi"}


class Scores(_OrbBase):
    dataset: Literal["scores"]
    orb_score: float | None = None
    responsiveness_score: float | None = None
    reliability_score: float | None = None
    speed_score: float | None = None
    download_avg_kbps: float | None = None
    upload_avg_kbps: float | None = None
    lag_avg_us: float | None = None
    unresponsive_ms: float | None = None


class Responsiveness(_OrbBase):
    dataset: Literal["responsiveness"]
    latency_avg_us: float | None = None
    jitter_avg_us: float | None = None
    packet_loss_pct: float | None = None
    lag_avg_us: float | None = None
    router_latency_avg_us: float | None = None
    router_jitter_avg_us: float | None = None
    router_packet_loss_pct: float | None = None


class WebResponsiveness(_OrbBase):
    dataset: Literal["web_responsiveness"]
    dns_us: float | None = None
    ttfb_us: float | None = None


class Speed(_OrbBase):
    dataset: Literal["speed"]
    download_kbps: float | None = None
    upload_kbps: float | None = None
    test_uuid: str = ""


class WifiLink(_OrbBase):
    dataset: Literal["wifi_link"]
    rssi_avg: float | None = None
    tx_rate_mbps: float | None = None
    rx_rate_mbps: float | None = None
    channel_band: str = ""
    channel_number: float | None = None
    channel_width: str = ""
    frequency_mhz: float | None = None
    phy_mode: str = ""
    mcs: float | None = None
    nss: float | None = None


OrbRecord = Annotated[
    Scores | Responsiveness | WebResponsiveness | Speed | WifiLink,
    Field(discriminator="dataset"),
]
_adapter = TypeAdapter(OrbRecord)
SUPPORTED = {"scores", "responsiveness", "web_responsiveness", "speed", "wifi_link"}


def parse(payload: Any, dataset: str | None = None) -> list[Scores | Responsiveness | WebResponsiveness | Speed | WifiLink]:
    """Accepts a list of records, {"records": [...]}, or one record.

    ``dataset`` is used when the records do not carry it (Local API, Data Push per dataset).
    Datasets that are not supported (system_telemetry, nearby_ap, setup_test) are skipped.
    """
    if isinstance(payload, dict):
        payload = payload.get("records", [payload])
    out = []
    for r in payload:
        r = dict(r)
        if dataset and not r.get("dataset"):
            r["dataset"] = dataset
        name = DATASET_ALIASES.get(r.get("dataset", ""), r.get("dataset", ""))
        if name not in SUPPORTED:
            continue
        r["dataset"] = name
        out.append(_adapter.validate_python(r))
    return out
