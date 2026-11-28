"""OpenWiFi uCentral state message (raw vendor layer, in-house controller track).

Schema: Telecominfraproject/wlan-ucentral-schema, ``state/`` (notes/vendor-openwifi-metrics.md).
Read from owgw ``GET /api/v1/device/{serial}/statistics?lastOnly=true`` or from Kafka.
The serial is the base MAC of the AP. Survey times are cumulative counters in ms (I);
channel utilisation = busy / time.
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from wireless_stats.normalized.units import parse_ts


class _Uc(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class Memory(_Uc):
    free: int | None = None
    total: int | None = None
    cached: int | None = None
    buffered: int | None = None


class Unit(_Uc):
    load: list[float] = []
    cpu_load: list[float] = []
    localtime: int | None = None
    uptime: int | None = None  # s
    temperature: list[float] = []
    memory: Memory = Memory()


class Survey(_Uc):
    frequency: int | None = None
    noise: int | None = None
    time: int | None = None
    busy: int | None = None
    time_rx: int | None = None
    time_tx: int | None = None


class UcRadio(_Uc):
    channel: int | None = None
    channel_width: str | int | None = None
    tx_power: int | None = None
    phy: str = ""
    band: list[str] | str | None = None
    frequency: list[int] = []
    survey: list[Survey] = []
    # older firmware, flat
    noise: int | None = None
    active_ms: int | None = None
    busy_ms: int | None = None
    receive_ms: int | None = None
    transmit_ms: int | None = None


class Association(_Uc):
    bssid: str = ""
    station: str = ""
    rssi: int | None = None
    connected: int | None = None


class UcRadioRef(_Uc):
    ref: str = Field("", alias="$ref")


class Ssid(_Uc):
    bssid: str = ""
    ssid: str = ""
    band: str = ""
    mode: str = ""
    phy: str = ""
    radio: UcRadioRef | None = None
    associations: list[Association] = []


class Interface(_Uc):
    name: str = ""
    ssids: list[Ssid] = []


class State(_Uc):
    serial: str
    uuid: int | None = None
    unit: Unit = Unit()
    radios: list[UcRadio] = []
    interfaces: list[Interface] = []


class UcentralSnapshot(BaseModel):
    """One state message plus what owgw/owprov know about the device."""

    ts: datetime
    venue: str = ""
    hostname: str = ""
    model: str = ""
    connected: bool | None = None
    state: State

    @field_validator("ts", mode="before")
    @classmethod
    def _ts(cls, v):
        return parse_ts(v)


def parse(payload: dict[str, Any]) -> UcentralSnapshot:
    """``{"ts", "venue", "hostname", "model", "connected", "state": {...}}``.

    A bare state message is accepted too; ``unit.localtime`` is then the timestamp.
    """
    if "state" not in payload:
        state = payload
        payload = {"ts": (state.get("unit") or {}).get("localtime"), "state": state}
    return UcentralSnapshot.model_validate(payload)
