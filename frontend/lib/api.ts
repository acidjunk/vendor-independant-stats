// Server-side fetches to the FastAPI backend. Pages are server components, so the
// browser never talks to the backend directly (no CORS, backend can stay internal).

const BACKEND = process.env.BACKEND_URL ?? "http://localhost:8000";

export async function api<T>(path: string): Promise<T | null> {
  const res = await fetch(`${BACKEND}${path}`, { cache: "no-store" });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`${path}: ${res.status} ${await res.text()}`);
  return (await res.json()) as T;
}

export type LatestSum = {
  ts: string | null;
  aps_total: number;
  aps_up: number;
  clients_2_4ghz: number;
  clients_5ghz: number;
  clients_6ghz: number;
  clients_total: number;
};

export type Summary = LatestSum & {
  ts: string;
  interval_s: number;
  sensors_total: number;
  sensors_up: number;
  util_2_4_pct: number | null;
  util_5_pct: number | null;
  util_6_pct: number | null;
};

export type ApPoint = Summary;

export const KPI_FIELDS = [
  ["assoc_time_s", "kpiAssoc", "s"],
  ["radius_time_s", "kpiRadius", "s"],
  ["dhcp_time_s", "kpiDhcp", "s"],
  ["dns_time_s", "kpiDns", "s"],
  ["mos", "kpiMos", ""],
  ["http_ul_mbps", "kpiIperfUl", "Mbit/s"],
  ["http_dl_mbps", "kpiIperfDl", "Mbit/s"],
  ["internet_dl_mbps", "kpiInternet", "Mbit/s"],
] as const;
export type KpiField = (typeof KPI_FIELDS)[number][0];

export type KpiPoint = { ts: string; band: string | null; tests: number } & Record<KpiField, number | null>;
export type Kpi = KpiPoint & { network_type: string; source: string; interval_s: number };

export type LocationRow = {
  location_id: string;
  name: string;
  vendor: string;
  customer_id: string;
  customer: string;
  buildings: number;
  aps: number;
  orbs: number;
  uxis_total: number;
  uxis_online: number;
  summary: LatestSum;
};

export type BuildingRow = {
  subscription_id: string;
  location_name: string;
  location_ref: string;
  sites: string[];
  aps: number;
  uxis: number;
  orbs: number;
  summary: Summary | null;
  kpis: Kpi[];
};

export type CustomerRow = {
  customer_id: string;
  name: string;
  locations: number;
  vendors: string[];
  buildings: number;
  aps: number;
  orbs: number;
  uxis_total: number;
  uxis_online: number;
  summary: LatestSum;
};

export type CustomerDetail = Omit<CustomerRow, "locations" | "orbs"> & {
  hours: number;
  locations: LocationRow[];
  ap_series: ApPoint[];
  kpi_series: KpiPoint[];
};

export type Crumbs = { customer_id?: string; customer?: string };

export type LocationDetail = {
  location_id: string;
  name: string;
  vendor: string;
  customer_id: string;
  customer: string;
  hours: number;
  aps: number;
  uxis: number;
  orbs: number;
  summary: LatestSum;
  buildings: BuildingRow[];
  ap_series: ApPoint[];
  kpi_series: KpiPoint[];
};

export type Radio = {
  band: string | null;
  channel: number | null;
  channel_width_mhz: number | null;
  tx_power_dbm: number | null;
  noise_floor_dbm: number | null;
  util_pct: number | null;
  util_tx_pct: number | null;
  util_rx_pct: number | null;
  util_non_wifi_pct: number | null;
  clients: number | null;
  radio_mac: string;
  bssids: string[];
};

export type ApSample = {
  ts: string;
  up: number | null;
  clients: number | null;
  uptime_s: number | null;
  cpu_pct: number | null;
  mem_free_bytes: number | null;
  radios: Radio[];
};

export type Ap = {
  serial: string;
  hostname: string;
  model: string;
  ap_mac: string;
  vendor: string;
  source: string;
  site: string;
  last_seen: string;
  subscription_id: string;
  building: string;
  latest: ApSample | null;
};

export type ApDetail = Omit<Ap, "latest"> & Crumbs & {
  location_id: string;
  location: string;
  hours: number;
  latest: ApSample | null;
  samples: ApSample[];
};

export type SensorTest = {
  ts: string;
  test_code: string;
  band: string | null;
  network_type: string;
  rssi_dbm: number | null;
} & Record<KpiField | "latency_ms" | "jitter_ms" | "packet_loss_pct" | "web_time_s", number | null>;

export type Cell = { ts: string; value: number | null; status: "good" | "warning" | "critical" | null };
export type Grid = {
  columns: string[];
  rows: { field: KpiField; cells: Cell[] }[];
  overall: { ts: string; status: Cell["status"] }[];
  version: string;
};

export type Uxi = {
  sensor_id: string;
  name: string;
  source: string;
  group: string;
  online: boolean | null;
  last_seen: string | null;
  subscription_id: string;
  building: string;
  tests: number;
  last: {
    ts: string | null;
    band: string | null;
    dhcp_time_s: number | null;
    dns_time_s: number | null;
    mos: number | null;
    http_dl_mbps: number | null;
  };
  strip: { ts: string; status: Cell["status"] }[];
  matrix: Partial<Record<KpiField, Cell | null>>;
};

export type UxiDetail = Omit<Uxi, "tests" | "last" | "strip" | "matrix"> & Crumbs & {
  grid: Grid;
  location_id: string;
  location: string;
  hours: number;
  tests_total: number;
  kpi_series: KpiPoint[];
  recent: SensorTest[];
};

export type Experience = {
  ts: string;
  subscription_id: string;
  ap_name: string;
  ap_serial: string;
  band: string | null;
  network_type: string;
  phy_mode: string;
  orb_score: number | null;
  responsiveness_score: number | null;
  reliability_score: number | null;
  speed_score: number | null;
  dns_time_s: number | null;
  internet_dl_mbps: number | null;
  internet_ul_mbps: number | null;
  web_ttfb_s: number | null;
  latency_ms: number | null;
  jitter_ms: number | null;
  packet_loss_pct: number | null;
  router_latency_ms: number | null;
  router_packet_loss_pct: number | null;
  rssi_dbm: number | null;
  tx_phy_mbps: number | null;
  rx_phy_mbps: number | null;
  channel: number | null;
  channel_width_mhz: number | null;
  ap_changes: number | null;
};

export type SensorRow = {
  sensor_id: string;
  name: string;
  source: string;
  group: string;
  online: boolean | null;
  last_seen: string | null;
  building: string;
  samples: number;
  latest: Experience | null;
};

export type BuildingDetail = Crumbs & {
  subscription_id: string;
  vendor: string;
  location_ref: string;
  location_name: string;
  sites: string[];
  location_id: string;
  location: string;
  hours: number;
  summary: Summary | null;
  kpis: Kpi[];
  ap_series: ApPoint[];
  kpi_series: KpiPoint[];
  aps: Ap[];
  sensors: SensorRow[];
};

export type Sensor = {
  sensor_id: string;
  name: string;
  source: string;
  subscription_id: string;
  samples: Experience[];
};

export type Compare = {
  source: string;
  device_key: string;
  index: number;
  total: number;
  devices: { device_key: string; count: number; newest: string | null; oldest: string | null }[];
  received_at: string;
  raw: unknown;
  normalized: Record<string, unknown>[];
  previous: { received_at: string; raw: unknown; normalized: Record<string, unknown>[] } | null;
  field_map: FieldMapRow[];
};

export type FieldMapRow = { raw: string; normalized: string[]; note: string };

export const SOURCES = ["aruba_central", "aruba_classic", "mist", "ucentral", "netexperience", "uxi", "orb"] as const;
