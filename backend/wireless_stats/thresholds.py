"""KPI value -> status for the smiley view. Thresholds live in config/thresholds.yaml (versioned)."""

from dataclasses import dataclass
from pathlib import Path

import yaml

GOOD, WARNING, CRITICAL = "good", "warning", "critical"
ORDER = {GOOD: 0, WARNING: 1, CRITICAL: 2}


@dataclass(frozen=True)
class Threshold:
    direction: str  # "lower" or "higher" is better
    good: float
    warning: float

    def status(self, value: float | None) -> str | None:
        if value is None:
            return None
        if self.direction == "lower":
            return GOOD if value <= self.good else WARNING if value <= self.warning else CRITICAL
        return GOOD if value >= self.good else WARNING if value >= self.warning else CRITICAL


class Thresholds:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._mtime: float | None = None
        self.version = ""
        self.kpis: dict[str, Threshold] = {}
        self.reload()

    def reload(self) -> None:
        """Re-read when the file changed, so the operator can tune thresholds without a restart."""
        if not self.path.exists():
            return
        mtime = self.path.stat().st_mtime
        if mtime == self._mtime:
            return
        data = yaml.safe_load(self.path.read_text()) or {}
        self.version = str(data.get("version", ""))
        self.kpis = {k: Threshold(v["direction"], float(v["good"]), float(v["warning"]))
                     for k, v in (data.get("kpis") or {}).items()}
        self._mtime = mtime

    def status(self, field: str, value: float | None) -> str | None:
        t = self.kpis.get(field)
        return t.status(value) if t else None

    def as_dict(self) -> dict:
        return {"version": self.version,
                "kpis": {k: {"direction": t.direction, "good": t.good, "warning": t.warning} for k, t in self.kpis.items()}}


def worst(statuses) -> str | None:
    vals = [s for s in statuses if s]
    return max(vals, key=ORDER.__getitem__) if vals else None
