import Link from "next/link";
import { notFound } from "next/navigation";
import { Status } from "@/components/Status";
import { SubId } from "@/components/SubId";
import { api, type Ap } from "@/lib/api";
import { BAND_COLORS, BANDS, duration, num, time } from "@/lib/format";
import { getT } from "@/lib/lang";

type Res = { location_id: string; name: string; vendor: string; customer_id: string; customer: string; aps: Ap[] };

export default async function LocationAps({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { lang, t } = await getT();
  const res = await api<Res>(`/locations/${id}/aps`);
  if (!res) notFound();
  const labels = { up: t("up"), down: t("down"), unknown: t("unknown") };
  const up = res.aps.filter((a) => a.latest?.up === 1).length;

  return (
    <>
      <p className="crumbs"><Link href="/customers">{t("customers")}</Link> / {res.customer_id ? <><Link href={`/customers/${res.customer_id}`}>{res.customer}</Link> / </> : null}<Link href={`/locations/${id}`}>{res.name}</Link> /</p>
      <h1>{t("aps")}</h1>
      <p className="sub"><span className="pill">{res.vendor}</span> {up} / {res.aps.length} {t("up")} · {t("latestPerAp")}</p>
      {res.aps.length ? (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>{t("ap")}</th><th>{t("building")}</th><th>{t("model")}</th><th>{t("status")}</th>
                <th className="num">{t("clients")}</th><th className="num">{t("uptime")}</th><th className="num">{t("cpu")}</th>
                {BANDS.map((b) => <th key={b} className="num"><span className="legend" style={{ margin: 0 }}><span><i style={{ background: BAND_COLORS[b] }} />{b} {t("util")}</span></span></th>)}
                <th>{t("lastSeen")}</th>
              </tr>
            </thead>
            <tbody>
              {res.aps.map((a) => {
                const l = a.latest;
                return (
                  <tr key={a.serial}>
                    <td><Link href={`/aps/${a.serial}`}>{a.hostname || a.serial}</Link><div className="muted" style={{ fontSize: 12 }}>{a.serial}</div></td>
                    <td><Link href={`/buildings/${a.subscription_id}`}>{a.building}</Link><div><SubId id={a.subscription_id} compact copyLabel={t("copy")} copiedLabel={t("copied")} /></div></td>
                    <td>{a.model}</td>
                    <td><Status up={l?.up} labels={labels} /></td>
                    <td className="num">{l?.clients ?? ""}</td>
                    <td className="num">{duration(l?.uptime_s)}</td>
                    <td className="num">{num(l?.cpu_pct, 1, lang)}</td>
                    {BANDS.map((b) => <td key={b} className="num">{num(l?.radios.find((r) => r.band === b)?.util_pct, 0, lang)}</td>)}
                    <td>{time(a.last_seen, lang)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : <p className="muted">{t("noAps")}</p>}
    </>
  );
}
