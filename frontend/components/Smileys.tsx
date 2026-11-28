import Link from "next/link";
import { Smiley, type Status } from "@/components/Smiley";
import { SubId } from "@/components/SubId";
import type { Grid, Uxi } from "@/lib/api";
import { KPI_FIELDS } from "@/lib/api";
import { ms, num } from "@/lib/format";
import { dict, locale, type Lang } from "@/lib/i18n";

const TZ = "Europe/Amsterdam";

export function statusLabel(lang: Lang, s: Status) {
  const t = dict(lang);
  return s === "good" ? t("statusGood") : s === "warning" ? t("statusWarning") : s === "critical" ? t("statusCritical") : t("statusNone");
}

function valueText(field: string, v: number | null | undefined, lang: Lang) {
  if (v === null || v === undefined) return "";
  return field.endsWith("_s") ? ms(v, lang) : field === "mos" ? num(v, 2, lang) : `${num(v, 1, lang)} Mbit/s`;
}

function hour(ts: string, lang: Lang) {
  return new Date(ts).toLocaleTimeString(locale(lang), { hour: "2-digit", timeZone: TZ });
}

export function SmileyLegend({ lang, version }: { lang: Lang; version?: string }) {
  const t = dict(lang);
  return (
    <div className="legend smiley-legend">
      {(["good", "warning", "critical", null] as Status[]).map((s) => (
        <span key={String(s)}><Smiley status={s} label={statusLabel(lang, s)} size={14} /> {statusLabel(lang, s)}</span>
      ))}
      {version ? <span className="muted">{t("thresholds")}: {version}</span> : null}
    </div>
  );
}

// KPI x hour grid for one UXI sensor.
export function SmileyGrid({ grid, lang }: { grid: Grid; lang: Lang }) {
  const t = dict(lang);
  if (!grid.columns.length) return <p className="muted">{t("noData")}</p>;
  const day = (ts: string) => new Date(ts).toLocaleDateString(locale(lang), { weekday: "short", day: "numeric", timeZone: TZ });
  return (
    <>
      <SmileyLegend lang={lang} version={grid.version} />
      <div className="scroll">
        <table className="smiley-grid">
          <thead>
            <tr>
              <th>KPI</th>
              {grid.columns.map((c, i) => (
                <th key={c} className="hour">{i === 0 || hour(c, lang) === "00" ? <span className="day">{day(c)}</span> : null}{hour(c, lang)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr className="overall">
              <td><strong>{t("overall")}</strong></td>
              {grid.overall.map((c) => <td key={c.ts}><Smiley status={c.status} label={`${hour(c.ts, lang)}: ${statusLabel(lang, c.status)}`} /></td>)}
            </tr>
            {grid.rows.map((r) => {
              const label = KPI_FIELDS.find(([f]) => f === r.field)?.[1];
              return (
                <tr key={r.field}>
                  <td>{label ? t(label) : r.field}</td>
                  {r.cells.map((c) => (
                    <td key={c.ts}>
                      <Smiley status={c.status} label={`${label ? t(label) : r.field} ${hour(c.ts, lang)}: ${statusLabel(lang, c.status)} ${valueText(r.field, c.value, lang)}`} />
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}

// Sensors x KPIs (latest hour) plus a 24 hour strip per sensor, for a location or building.
export function SensorMatrix({ uxis, lang, version }: { uxis: Uxi[]; lang: Lang; version?: string }) {
  const t = dict(lang);
  if (!uxis.length) return <p className="muted">{t("noUxis")}</p>;
  return (
    <>
      <SmileyLegend lang={lang} version={version} />
      <div className="scroll">
        <table className="smiley-grid">
          <thead>
            <tr>
              <th>{t("sensor")}</th><th>{t("building")}</th>
              {KPI_FIELDS.map(([f, label]) => <th key={f} className="kpi">{t(label)}</th>)}
              <th>{t("last24h")}</th>
            </tr>
          </thead>
          <tbody>
            {uxis.map((u) => (
              <tr key={u.sensor_id}>
                <td><Link href={`/uxis/${u.sensor_id}`}>{u.name || u.sensor_id}</Link></td>
                <td>{u.building}<div><SubId id={u.subscription_id} compact copyLabel={t("copy")} copiedLabel={t("copied")} /></div></td>
                {KPI_FIELDS.map(([f, label]) => {
                  const c = u.matrix[f];
                  return (
                    <td key={f}>
                      <Smiley status={c?.status ?? null} label={`${t(label)}: ${statusLabel(lang, c?.status ?? null)} ${valueText(f, c?.value, lang)}`} />
                    </td>
                  );
                })}
                <td className="strip">
                  {u.strip.map((c) => <Smiley key={c.ts} size={12} status={c.status} label={`${hour(c.ts, lang)}: ${statusLabel(lang, c.status)}`} />)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
