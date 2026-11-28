"""HPE Aruba (raw vendor layer).

New Central (``network-monitoring/v1``): reuse the pydantic models of the Workflow Orchestrator
aruba-client (``AccessPoint``, ``Radio``), so this prototype parses exactly what the
orchestrator will receive. One pull or push is an ``ArubaSnapshot``: the APs of one
site plus the radios per AP serial.

Classic Central (``/monitoring/v2/aps``) is the API behind the current ``arubav2``
table. Field names here are from the classic API reference (I, not checked on a
live tenant).
"""

from datetime import datetime
from typing import Any

from aruba_client.schema import AccessPoint, Radio
from pydantic import BaseModel, ConfigDict, field_validator

from wireless_stats.normalized.units import parse_ts


class ArubaSnapshot(BaseModel):
    """APs of one Central site at one moment (new Central)."""

    ts: datetime
    site_name: str = ""
    aps: list[AccessPoint] = []
    radios: dict[str, list[Radio]] = {}

    @field_validator("ts", mode="before")
    @classmethod
    def _ts(cls, v):
        return parse_ts(v)


class ClassicRadio(BaseModel):
    model_config = ConfigDict(extra="allow")

    band: int | None = None  # 0 = 2.4 GHz, 1 = 5 GHz, 2 = 6 GHz (I)
    channel: str | None = None
    macaddr: str = ""
    tx_power: float | None = None
    utilization: float | None = None
    status: str = ""


class ClassicAp(BaseModel):
    model_config = ConfigDict(extra="allow")

    serial: str
    name: str = ""
    macaddr: str = ""
    model: str = ""
    status: str = ""  # "Up" / "Down"
    site: str = ""
    client_count: int | None = None
    cpu_utilization: float | None = None
    mem_free: int | None = None
    uptime: int | None = None  # seconds (I)
    radios: list[ClassicRadio] = []


class ClassicSnapshot(BaseModel):
    ts: datetime
    aps: list[ClassicAp] = []

    @field_validator("ts", mode="before")
    @classmethod
    def _ts(cls, v):
        return parse_ts(v)


def parse_new_central(payload: dict[str, Any]) -> ArubaSnapshot:
    """``{"ts", "site_name", "aps": [raw], "radios": {serial: [raw]}}`` with raw Central rows."""
    return ArubaSnapshot(
        ts=payload.get("ts"),
        site_name=payload.get("site_name", ""),
        aps=AccessPoint.list_from_raw(payload.get("aps", [])),
        radios={serial: Radio.list_from_raw(rows) for serial, rows in (payload.get("radios") or {}).items()},
    )


def parse_classic(payload: dict[str, Any]) -> ClassicSnapshot:
    return ClassicSnapshot.model_validate(payload)
