"""Unit and naming conversions shared by all vendor mappers."""

import re
from datetime import UTC, datetime

from wireless_stats.normalized.models import Band


def ms_to_s(v: float | None) -> float | None:
    return None if v is None else v / 1000.0


def us_to_s(v: float | None) -> float | None:
    return None if v is None else v / 1_000_000.0


def us_to_ms(v: float | None) -> float | None:
    return None if v is None else v / 1000.0


def bps_to_mbps(v: float | None) -> float | None:
    return None if v is None else v / 1_000_000.0


def kbps_to_mbps(v: float | None) -> float | None:
    return None if v is None else v / 1000.0


def to_float(v) -> float | None:
    """Parse numbers that some vendors send as strings ("-95", "12.5 %", "")."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int | float):
        return float(v)
    m = re.search(r"-?\d+(?:\.\d+)?", str(v))
    return float(m.group()) if m else None


def to_int(v) -> int | None:
    f = to_float(v)
    return None if f is None else int(round(f))


def band_from_frequency(freq: float | None) -> Band | None:
    """Frequency in MHz or GHz to a band."""
    if freq is None or freq <= 0:
        return None
    mhz = freq * 1000 if freq < 100 else freq
    if 2400 <= mhz < 2500:
        return Band.B2_4
    if 4900 <= mhz < 5925:
        return Band.B5
    if 5925 <= mhz <= 7125:
        return Band.B6
    return None


def band_from_name(name) -> Band | None:
    """Normalize the many band spellings: 2.4GHz, 24GHz, 2GHz, band_24, 5G, 6GHz, 2g ..."""
    if name is None:
        return None
    s = str(name).lower().replace("band_", "").replace("ghz", "").replace("g", "").strip()
    if s in {"2.4", "24", "2", "2,4"}:
        return Band.B2_4
    if s in {"5", "5.0", "50"}:
        return Band.B5
    if s in {"6", "6.0", "60", "6e"}:
        return Band.B6
    return None


def band_from_channel(channel: int | None, hint: Band | None = None) -> Band | None:
    """Fallback when only the channel is known. 6 GHz channels overlap with 2.4/5, so a hint wins."""
    if hint is not None:
        return hint
    if channel is None:
        return None
    if 1 <= channel <= 14:
        return Band.B2_4
    if 32 <= channel <= 177:
        return Band.B5
    return None


def width_mhz(v) -> int | None:
    """Channel width: 20, "40MHz", "HT80", "0" (Orb on Windows 6 GHz means unknown)."""
    w = to_int(v)
    return w if w and w > 0 else None


def clean_text(v) -> str:
    """Empty for missing or "Unknown" values."""
    if v is None:
        return ""
    s = str(v).strip()
    return "" if s.lower() in {"unknown", "none", "null", "n/a"} else s


def normalize_mac(v) -> str:
    """aa:bb:cc:dd:ee:ff, lower case. Accepts 5c5b350001a0, 5C-5B-..., 5c5b.3500.01a0."""
    if not v:
        return ""
    hexdigits = re.sub(r"[^0-9a-fA-F]", "", str(v)).lower()
    if len(hexdigits) != 12:
        return ""
    return ":".join(hexdigits[i : i + 2] for i in range(0, 12, 2))


def mac_to_int(mac: str) -> int | None:
    m = normalize_mac(mac)
    return int(m.replace(":", ""), 16) if m else None


def parse_ts(v) -> datetime:
    """ISO string, epoch seconds or epoch milliseconds to an aware UTC datetime."""
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=UTC)
    if isinstance(v, int | float):
        secs = v / 1000 if v > 1e11 else v
        return datetime.fromtimestamp(secs, tz=UTC)
    if isinstance(v, str) and v:
        if v.isdigit():
            return parse_ts(int(v))
        return datetime.fromisoformat(v.replace("Z", "+00:00")).astimezone(UTC)
    return datetime.now(tz=UTC)


def bucket(ts: datetime, interval_s: int = 900) -> datetime:
    """Start of the interval, so rows from different sources share one time grid."""
    epoch = int(ts.timestamp())
    return datetime.fromtimestamp(epoch - epoch % interval_s, tz=UTC)
