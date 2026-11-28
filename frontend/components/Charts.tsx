// Chart panel shared by location, building and sensor pages. Follows the filter:
// "all" shows AP and UXI charts, "ap" only AP charts, "uxi" only UXI charts.
import { LineChart, type Series } from "@/components/LineChart";
import type { ApPoint, KpiPoint } from "@/lib/api";
import { BAND_COLORS, BANDS, bandLabel } from "@/lib/format";
import { locale, type Key, type Lang, dict } from "@/lib/i18n";

export type Filter = "all" | "ap" | "uxi";

export function parseFilter(v?: string): Filter {
  return v === "ap" || v === "uxi" ? v : "all";
}

function bandSeries<T extends { ts: string }>(rows: T[], value: (r: T, band: string) => number | null, bands = BANDS): Series[] {
  return bands
    .map((b) => ({ name: bandLabel(b), color: BAND_COLORS[b], points: rows.map((r) => ({ t: r.ts, v: value(r, b) })) }))
    .filter((s) => s.points.some((p) => p.v !== null && p.v !== 0));
}

export function ApCharts({ rows, lang }: { rows: ApPoint[]; lang: Lang }) {
  const t = dict(lang);
  const loc = locale(lang);
  const clientsKey = { "2.4": "clients_2_4ghz", "5": "clients_5ghz", "6": "clients_6ghz" } as const;
  const utilKey = { "2.4": "util_2_4_pct", "5": "util_5_pct", "6": "util_6_pct" } as const;
  return (
    <>
      <h2>{t("apCharts")}</h2>
      <div className="grid2">
        <div className="card">
          <h3>{t("chartClients")}</h3>
          <LineChart locale={loc} unit="" digits={0} minZero emptyText={t("noHistory")}
                     series={[
                       ...bandSeries(rows, (r, b) => r[clientsKey[b as keyof typeof clientsKey]]),
                       { name: t("total"), color: "var(--axis-strong)", dashed: true, points: rows.map((r) => ({ t: r.ts, v: r.clients_total })) },
                     ]} />
        </div>
        <div className="card">
          <h3>{t("chartApsUp")}</h3>
          <LineChart locale={loc} unit="" digits={0} minZero emptyText={t("noHistory")} series={[
            { name: t("apsUp"), color: "var(--series-1)", points: rows.map((r) => ({ t: r.ts, v: r.aps_up })) },
            { name: t("apsTotal"), color: "var(--axis-strong)", dashed: true, points: rows.map((r) => ({ t: r.ts, v: r.aps_total })) },
          ]} />
        </div>
        <div className="card">
          <h3>{t("chartUtil")}</h3>
          <LineChart locale={loc} unit="%" digits={0} minZero emptyText={t("noHistory")}
                     series={bandSeries(rows, (r, b) => r[utilKey[b as keyof typeof utilKey]])} />
        </div>
      </div>
    </>
  );
}

const KPI_CHARTS: [keyof KpiPoint, Key, string, number, number][] = [
  // field, label, unit, factor, digits
  ["assoc_time_s", "kpiAssoc", "ms", 1000, 0],
  ["radius_time_s", "kpiRadius", "ms", 1000, 0],
  ["dhcp_time_s", "kpiDhcp", "ms", 1000, 0],
  ["dns_time_s", "kpiDns", "ms", 1000, 1],
  ["mos", "kpiMos", "", 1, 2],
  ["http_dl_mbps", "kpiIperfDl", "Mbit/s", 1, 1],
  ["http_ul_mbps", "kpiIperfUl", "Mbit/s", 1, 1],
  ["internet_dl_mbps", "kpiInternet", "Mbit/s", 1, 0],
];

export function UxiCharts({ rows, lang, title = true }: { rows: KpiPoint[]; lang: Lang; title?: boolean }) {
  const t = dict(lang);
  const loc = locale(lang);
  const times = Array.from(new Set(rows.map((r) => r.ts))).sort();
  return (
    <>
      {title ? <h2>{t("uxiCharts")}</h2> : null}
      <p className="muted">{t("kpiIntro")}</p>
      <div className="grid3">
        {KPI_CHARTS.map(([field, label, unit, factor, digits]) => {
          const series: Series[] = BANDS.map((b) => {
            const byTs = new Map(rows.filter((r) => r.band === b).map((r) => [r.ts, r[field] as number | null]));
            return {
              name: bandLabel(b), color: BAND_COLORS[b],
              points: times.map((ts) => {
                const v = byTs.get(ts);
                return { t: ts, v: v === undefined || v === null ? null : v * factor };
              }),
            };
          }).filter((s) => s.points.some((p) => p.v !== null));
          return (
            <div className="card" key={field}>
              <h3>{t(label)}{unit ? <span className="muted"> ({unit})</span> : null}</h3>
              <LineChart locale={loc} unit={unit} digits={digits} height={180} emptyText={t("noHistory")} series={series} />
            </div>
          );
        })}
      </div>
    </>
  );
}

export function ChartPanel({ filter, ap, kpi, lang }: { filter: Filter; ap: ApPoint[]; kpi: KpiPoint[]; lang: Lang }) {
  return (
    <>
      {filter !== "uxi" ? <ApCharts rows={ap} lang={lang} /> : null}
      {filter !== "ap" ? <UxiCharts rows={kpi} lang={lang} /> : null}
    </>
  );
}
