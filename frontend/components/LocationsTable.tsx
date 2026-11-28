import Link from "next/link";
import { BandBar, BandLegend } from "@/components/BandBar";
import type { CustomerRow, LocationRow } from "@/lib/api";
import { time } from "@/lib/format";
import { dict, type Lang } from "@/lib/i18n";

function cells(r: { summary: LocationRow["summary"]; uxis_online: number; uxis_total: number }, max: number, lang: Lang,
               apsHref?: string, uxisHref?: string) {
  const t = dict(lang);
  const s = r.summary;
  return (
    <>
      <td className="num">{s.aps_total ? (apsHref ? <Link href={apsHref}>{s.aps_up} / {s.aps_total}</Link> : `${s.aps_up} / ${s.aps_total}`) : ""}</td>
      <td className="num">{r.uxis_total ? (uxisHref ? <Link href={uxisHref}>{r.uxis_online} / {r.uxis_total}</Link> : `${r.uxis_online} / ${r.uxis_total}`) : ""}</td>
      <td>{s.ts ? <BandBar values={[s.clients_2_4ghz, s.clients_5ghz, s.clients_6ghz]} max={max} total={s.clients_total}
                          unit={t("clients").toLowerCase()} unknownLabel={t("bandUnknown")} /> : null}</td>
      <td>{time(s.ts, lang)}</td>
    </>
  );
}

// Locations, optionally grouped under their customer (customer row with totals, then its locations).
export function LocationsTable({ rows, lang, showCustomer = true, groups }: {
  rows: LocationRow[]; lang: Lang; showCustomer?: boolean; groups?: CustomerRow[];
}) {
  const t = dict(lang);
  const max = Math.max(1, ...(groups ?? rows).map((r) => r.summary.clients_total));
  const locRow = (r: LocationRow, nested = false) => (
    <tr key={r.location_id} className={nested ? "child" : ""}>
      <td><Link href={`/locations/${r.location_id}`}>{r.location_id === "unassigned" ? t("unassigned") : r.name}</Link></td>
      {showCustomer ? <td>{r.customer_id ? <Link href={`/customers/${r.customer_id}`}>{r.customer}</Link> : null}</td> : null}
      <td><span className="pill">{r.vendor}</span></td>
      <td className="num">{r.buildings}</td>
      {cells(r, max, lang, r.aps ? `/locations/${r.location_id}/aps` : undefined, r.uxis_total ? `/locations/${r.location_id}/uxis` : undefined)}
    </tr>
  );
  return (
    <>
      <BandLegend unknownLabel={t("bandUnknown")} />
      <div className="scroll">
        <table className={groups ? "grouped" : ""}>
          <thead>
            <tr>
              <th>{groups ? `${t("customer")} / ${t("location").toLowerCase()}` : t("location")}</th>
              {showCustomer ? <th>{t("customer")}</th> : null}
              <th>{groups ? t("vendors") : t("vendor")}</th><th className="num">{t("buildings")}</th>
              <th className="num">{t("apsUp")}</th><th className="num">{t("uxisOnline")}</th>
              <th>{t("clientsPerBand")}</th><th>{t("updated")}</th>
            </tr>
          </thead>
          <tbody>
            {groups
              ? groups.flatMap((c) => [
                  <tr key={`c-${c.customer_id}`} className="group">
                    <td><Link href={`/customers/${c.customer_id}`}><strong>{c.customer_id === "unassigned" ? t("unassigned") : c.name}</strong></Link>
                      <span className="muted"> · {c.locations} {t("locations").toLowerCase()}</span></td>
                    <td>{c.vendors.map((v) => <span key={v} className="pill" style={{ marginRight: 4 }}>{v}</span>)}</td>
                    <td className="num">{c.buildings}</td>
                    {cells(c, max, lang)}
                  </tr>,
                  ...rows.filter((r) => r.customer_id === c.customer_id).map((r) => locRow(r, true)),
                ])
              : rows.map((r) => locRow(r))}
          </tbody>
        </table>
      </div>
    </>
  );
}
