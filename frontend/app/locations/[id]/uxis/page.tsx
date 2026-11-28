import Link from "next/link";
import { notFound } from "next/navigation";
import { SensorMatrix } from "@/components/Smileys";
import { Status } from "@/components/Status";
import { SubId } from "@/components/SubId";
import { api, type Uxi } from "@/lib/api";
import { bandLabel, ms, num, time } from "@/lib/format";
import { getT } from "@/lib/lang";

type Res = { location_id: string; name: string; vendor: string; customer_id: string; customer: string; uxis: Uxi[]; thresholds_version: string };

export default async function LocationUxis({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { lang, t } = await getT();
  const res = await api<Res>(`/locations/${id}/uxis`);
  if (!res) notFound();
  const labels = { up: "online", down: "offline", unknown: t("fromData") };

  return (
    <>
      <p className="crumbs"><Link href="/customers">{t("customers")}</Link> / {res.customer_id ? <><Link href={`/customers/${res.customer_id}`}>{res.customer}</Link> / </> : null}<Link href={`/locations/${id}`}>{res.name}</Link> /</p>
      <h1>{t("uxis")}</h1>
      <p className="sub"><span className="pill">{res.vendor}</span> {res.uxis.filter((u) => u.online).length} / {res.uxis.length} online</p>
      <h2>{t("smileyTitle")}</h2>
      <p className="muted">{t("smileyIntro")}</p>
      <SensorMatrix uxis={res.uxis} lang={lang} version={res.thresholds_version} />
      <h2>{t("uxis")}</h2>
      {res.uxis.length ? (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>{t("sensor")}</th><th>{t("building")}</th><th>{t("status")}</th><th>{t("lastSeen")}</th><th>{t("band")}</th>
                <th className="num">DHCP</th><th className="num">DNS</th><th className="num">MOS</th>
                <th className="num">{t("kpiIperfDl")}</th><th className="num">{t("tests")} (48 h)</th>
              </tr>
            </thead>
            <tbody>
              {res.uxis.map((u) => (
                <tr key={u.sensor_id}>
                  <td><Link href={`/uxis/${u.sensor_id}`}>{u.name || u.sensor_id}</Link><div className="muted" style={{ fontSize: 12 }}>{u.sensor_id}</div></td>
                  <td>{u.building}<div><SubId id={u.subscription_id} compact copyLabel={t("copy")} copiedLabel={t("copied")} /></div></td>
                  <td><Status up={u.online} labels={labels} /></td>
                  <td>{time(u.last_seen, lang)}</td>
                  <td>{bandLabel(u.last.band)}</td>
                  <td className="num">{ms(u.last.dhcp_time_s, lang)}</td>
                  <td className="num">{ms(u.last.dns_time_s, lang)}</td>
                  <td className="num">{num(u.last.mos, 2, lang)}</td>
                  <td className="num">{num(u.last.http_dl_mbps, 1, lang)}</td>
                  <td className="num">{u.tests}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="muted">{t("noUxis")}</p>}
    </>
  );
}
