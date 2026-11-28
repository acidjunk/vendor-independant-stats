"""OpenWiFi via NetExperience (raw vendor layer, current production track).

The NetExperience API is not publicly documented (notes/vendor-openwifi-metrics.md, §5).
The current ``Netexperience`` table in the wireless stats database looks like a NetExperience aggregation:
per AP ``clients_*``, ``channelUtil_*``, ``noiseFlr_*``, ``rx/txBytes_*`` with band
suffixes 2G / 5G / 6G (I). This model accepts that flat shape until the real API is available.
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator

from wireless_stats.normalized.units import parse_ts


class NetexperienceAp(BaseModel):
    """Flat AP record. Band specific values stay in the extra fields (``clients_5G`` ...)."""

    model_config = ConfigDict(extra="allow")

    hostName: str = ""
    serialId: str
    model: str = ""
    macAddress: str = ""
    customerId: str = ""
    locationId: str = ""
    locationName: str = ""
    connected: bool | None = None
    upTime: int | None = None  # s
    freeMemory: int | None = None  # bytes (I)
    channel_2G: int | None = None
    channel_5G: int | None = None
    channel_6G: int | None = None

    def per_band(self, prefix: str) -> dict[str, Any]:
        """``per_band("noiseFlr")`` -> {"2G": -95, "5G": -92}."""
        out = {}
        for key, value in (self.model_extra or {}).items():
            if key.startswith(prefix + "_"):
                out[key[len(prefix) + 1 :]] = value
        return out


class NetexperienceSnapshot(BaseModel):
    ts: datetime
    aps: list[NetexperienceAp] = []

    @field_validator("ts", mode="before")
    @classmethod
    def _ts(cls, v):
        return parse_ts(v)


def parse(payload: dict[str, Any]) -> NetexperienceSnapshot:
    return NetexperienceSnapshot.model_validate(payload)
