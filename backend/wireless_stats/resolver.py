"""Attach subscription keys to vendor data.

Hierarchy: customer (institution) -> locations (campus, exactly one AP vendor each) ->
buildings (wireless subscriptions) -> APs and sensors.

* Building key (site, venue, UXI group) -> subscription, from config/*.yaml.
* Sensor BSSID -> AP -> subscription, through the MAC index the AP ingest maintains
  in ThingsDB. Nothing found: ``subscription_id = unassigned`` (rows are kept).
"""

from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from wireless_stats.normalized.models import UNASSIGNED, SubscriptionTags, Vendor
from wireless_stats.normalized.units import mac_to_int, normalize_mac


class ConfigError(ValueError):
    pass


@dataclass
class SubscriptionConfig:
    subscription_id: str
    location_id: str = UNASSIGNED
    location_ref: str = ""
    location_name: str = ""
    vendor: Vendor = Vendor.UNKNOWN
    sites: list[str] = field(default_factory=list)

    @property
    def tags(self) -> SubscriptionTags:
        return SubscriptionTags(
            subscription_id=self.subscription_id,
            vendor=self.vendor,
            location_ref=self.location_ref,
            location_name=self.location_name,
        )


@dataclass
class LocationConfig:
    location_id: str
    name: str
    vendor: Vendor
    subscriptions: list[SubscriptionConfig] = field(default_factory=list)
    customer_id: str = UNASSIGNED


@dataclass
class CustomerConfig:
    customer_id: str
    name: str
    locations: list[LocationConfig] = field(default_factory=list)


UNASSIGNED_LOCATION = LocationConfig(
    location_id=UNASSIGNED,
    name="Unassigned",
    vendor=Vendor.UNKNOWN,
    subscriptions=[SubscriptionConfig(subscription_id=UNASSIGNED)],
)
UNASSIGNED_CUSTOMER = CustomerConfig(customer_id=UNASSIGNED, name="Unassigned", locations=[UNASSIGNED_LOCATION])


def _location(raw: dict, source: Path, customer_id: str) -> LocationConfig:
    vendor = Vendor(raw.get("vendor", "unknown"))
    loc = LocationConfig(location_id=str(raw["location_id"]), name=str(raw.get("name", "")), vendor=vendor,
                         customer_id=customer_id)
    for s in raw.get("subscriptions", []):
        if "vendor" in s and Vendor(s["vendor"]) != vendor:
            raise ConfigError(
                f"{source.name}: subscription {s['subscription_id']} has vendor {s['vendor']}, "
                f"but location {loc.location_id} is {vendor.value}; a location has one AP vendor"
            )
        loc.subscriptions.append(
            SubscriptionConfig(
                subscription_id=str(s["subscription_id"]),
                location_id=loc.location_id,
                location_ref=str(s.get("location_ref", "")),
                location_name=str(s.get("location_name", "")),
                vendor=vendor,
                sites=[str(x) for x in s.get("sites", [])],
            )
        )
    return loc


def config_files(path: Path) -> list[Path]:
    """A directory means every *.yaml in it; a file means just that file."""
    if path.is_dir():
        return sorted(path.glob("*.yaml"))
    return [path] if path.exists() else []


def load_customers(paths: Iterable[Path]) -> list[CustomerConfig]:
    """``customers: [{customer_id, name, locations: [...]}]``. Locations at the top level
    (``locations:``) belong to the customer ``unassigned``."""
    customers: list[CustomerConfig] = []
    seen_loc: set[str] = set()
    seen_cust: set[str] = set()

    def add_locations(raws: list[dict], cust: CustomerConfig, path: Path) -> None:
        for raw in raws:
            loc = _location(raw, path, cust.customer_id)
            if loc.location_id in seen_loc:
                raise ConfigError(f"{path.name}: duplicate location_id {loc.location_id}")
            seen_loc.add(loc.location_id)
            cust.locations.append(loc)

    loose = CustomerConfig(customer_id=UNASSIGNED, name="Unassigned")
    for path in paths:
        data = yaml.safe_load(path.read_text()) or {}
        for raw in data.get("customers", []):
            cust = CustomerConfig(customer_id=str(raw["customer_id"]), name=str(raw.get("name", "")))
            if cust.customer_id in seen_cust:
                raise ConfigError(f"{path.name}: duplicate customer_id {cust.customer_id}")
            seen_cust.add(cust.customer_id)
            add_locations(raw.get("locations", []), cust, path)
            customers.append(cust)
        add_locations(data.get("locations", []), loose, path)
    if loose.locations:
        customers.append(loose)
    return customers


def load_locations(paths: Iterable[Path]) -> list[LocationConfig]:
    return [loc for c in load_customers(paths) for loc in c.locations]


def bssid_candidates(bssid: str) -> list[str]:
    """MACs under which the AP of a BSSID can be indexed, most specific first.

    1. the BSSID itself (uCentral ssids[].bssid, Aruba BSSID list)
    2. the radio base MAC: Mist documents up to 16 BSSIDs per radio MAC (low 4 bits);
       Aruba derives BSSIDs from the radio MAC the same way (I, to test on real data).
    """
    mac = normalize_mac(bssid)
    if not mac:
        return []
    out = [mac]
    base = normalize_mac(f"{mac_to_int(mac) & ~0xF:012x}")
    if base not in out:
        out.append(base)
    return out


class Resolver:
    def __init__(self, customers: list[CustomerConfig], config_path: Path | None = None) -> None:
        self.config_path = config_path
        self._mtimes = self._stat()
        self._build(customers)

    @classmethod
    def from_config(cls, path: Path) -> "Resolver":
        return cls(load_customers(config_files(path)), config_path=path)

    def _stat(self) -> dict[Path, float]:
        if self.config_path is None:
            return {}
        return {p: p.stat().st_mtime for p in config_files(self.config_path)}

    def _build(self, customers: list[CustomerConfig]) -> None:
        loose = next((c for c in customers if c.customer_id == UNASSIGNED), None)
        if loose is None:
            customers = [*customers, UNASSIGNED_CUSTOMER]
        elif UNASSIGNED_LOCATION not in loose.locations:
            loose.locations.append(UNASSIGNED_LOCATION)
        self.customers = customers
        locations = [loc for c in customers for loc in c.locations if loc is not UNASSIGNED_LOCATION]
        self.locations = [*locations, UNASSIGNED_LOCATION]
        self.subscriptions = [s for loc in locations for s in loc.subscriptions]
        self._by_site = {site.lower(): s for s in self.subscriptions for site in s.sites}
        self._by_id = {s.subscription_id: s for s in self.subscriptions}

    def reload_if_changed(self) -> bool:
        """Pick up edited or new config files without a restart."""
        if self.config_path is None:
            return False
        current = self._stat()
        if current == self._mtimes:
            return False
        self._build(load_customers(config_files(self.config_path)))
        self._mtimes = current
        return True

    def by_site(self, site: str) -> SubscriptionTags:
        sub = self._by_site.get((site or "").strip().lower())
        return sub.tags if sub else SubscriptionTags()

    def by_site_ref(self, site_id: str, site: str) -> SubscriptionTags:
        """Building by vendor site id first (survives a rename), then by site name."""
        if site_id and site_id.strip().lower() in self._by_site:
            return self.by_site(site_id)
        return self.by_site(site)

    def by_id(self, subscription_id: str) -> SubscriptionTags:
        sub = self._by_id.get(subscription_id)
        return sub.tags if sub else SubscriptionTags()

    async def by_bssid(
        self,
        bssid: str,
        mac_lookup: Callable[[list[str]], Awaitable[dict | None]],
    ) -> tuple[SubscriptionTags, dict | None]:
        """``mac_lookup`` returns the stored AP (serial, hostname, subscription_id) or None."""
        candidates = bssid_candidates(bssid)
        ap = await mac_lookup(candidates) if candidates else None
        if not ap or ap.get("subscription_id", UNASSIGNED) == UNASSIGNED:
            return SubscriptionTags(), ap
        return self.by_id(ap["subscription_id"]), ap
