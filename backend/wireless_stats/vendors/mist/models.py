"""Juniper Mist (raw vendor layer).

``GET /api/v1/orgs/{org_id}/stats/devices?type=ap`` returns a list of ``stats_ap``
(Mist OpenAPI v2509.1.1, notes/vendor-mist-metrics.md). Radios are an object keyed
by band (``band_24``, ``band_5``, ``band_6``), not a list.
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator

from wireless_stats.normalized.units import parse_ts


class _Mist(BaseModel):
    model_config = ConfigDict(extra="allow")


class ApRadioStat(_Mist):
    channel: int | None = None
    bandwidth: int | None = None  # MHz
    power: int | None = None  # dBm
    noise_floor: int | None = None  # dBm
    num_clients: int | None = None
    mac: str = ""  # radio base MAC, covers up to 16 BSSIDs
    util_all: int | None = None
    util_tx: int | None = None
    util_rx_in_bss: int | None = None
    util_rx_other_bss: int | None = None
    util_non_wifi: int | None = None
    util_undecodable_wifi: int | None = None
    util_unknown_wifi: int | None = None


class StatsAp(_Mist):
    id: str = ""
    mac: str = ""
    name: str = ""
    serial: str = ""
    model: str = ""
    site_id: str = ""
    status: str = ""  # connected / disconnected
    uptime: float | None = None  # seconds (I)
    last_seen: float | None = None  # epoch seconds
    num_clients: int | None = None
    cpu_util: int | None = None
    mem_used_kb: int | None = None
    mem_total_kb: int | None = None
    radio_stat: dict[str, ApRadioStat] = {}


class MistSnapshot(BaseModel):
    ts: datetime
    org_id: str = ""
    site_names: dict[str, str] = {}  # site_id -> name, from /orgs/{id}/sites
    aps: list[StatsAp] = []

    @field_validator("ts", mode="before")
    @classmethod
    def _ts(cls, v):
        return parse_ts(v)


def parse(payload: dict[str, Any] | list[dict[str, Any]]) -> MistSnapshot:
    """A bare stats list (as the API returns it) or ``{"ts", "org_id", "site_names", "aps"}``."""
    if isinstance(payload, list):
        payload = {"ts": None, "aps": payload}
    return MistSnapshot.model_validate(payload)
