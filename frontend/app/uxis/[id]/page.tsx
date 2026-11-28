import Link from "next/link";
import { notFound } from "next/navigation";
import { UxiCharts } from "@/components/Charts";
import { Seg } from "@/components/Seg";
import { SmileyGrid } from "@/components/Smileys";
import { SubId } from "@/components/SubId";
import { Status, Tile } from "@/components/Status";
import { api, type SensorTest, type UxiDetail } from "@/lib/api";
import { bandLabel, ms, num, time } from "@/lib/format";
import { getT } from "@/lib/lang";

type Props = { params: Promise<{ id: string }>; searchParams: Promise<{ uren?: string }> };

function testValue(r: SensorTest, lang: "nl" | "en"): string {
  const parts: string[] = [];
  if (r.assoc_time_s !== null) parts.push(`assoc ${ms(r.assoc_time_s, lang)}`);
  if (r.radius_time_s !== null) parts.push(`eap ${ms(r.radius_time_s, lang)}`);
  if (r.dhcp_time_s !== null) parts.push(ms(r.dhcp_time_s, lang));
  if (r.dns_time_s !== null) parts.push(ms(r.dns_time_s, lang));
  if (r.mos !== null) parts.push(`MOS ${num(r.mos, 2, lang)}`);
  if (r.http_dl_mbps !== null) parts.push(`↓ ${num(r.http_dl_mbps, 1, lang)} Mbit/s`);
  if (r.http_ul_mbps !== null) parts.push(`↑ ${num(r.http_ul_mbps, 1, lang)} Mbit/s`);
  if (r.internet_dl_mbps !== null) parts.push(`↓ ${num(r.internet_dl_mbps, 0, lang)} Mbit/s`);
  if (r.test_code === "PING" && r.latency_ms !== null) parts.push(`${num(r.latency_ms, 1, lang)} ms, ${num(r.packet_loss_pct ?? 0, 1, lang)} %`);
  return parts.join(" · ");
}

export default async function UxiPage({ params, searchParams }: Props) {
  const { id } = await params;
  const sp = await searchParams;
  const hours = sp.uren === "24" ? 24 : 48;
  const { lang, t } = await getT();
  const u = await api<UxiDetail>(`/uxis/${id}?hours=${hours}`);
  if (!u) notFound();
  const last5 = [...u.kpi_series].reverse().find((k) => k.band === "5");

  return (
    <>
      <p className="crumbs">
        <Link href="/customers">{t("customers")}</Link> / {u.customer_id ? <><Link href={`/customers/${u.customer_id}`}>{u.customer}</Link> / </> : null}<Link href={`/locations/${u.location_id}`}>{u.location}</Link> /{" "}
        <Link href={`/locations/${u.location_id}/uxis`}>{t("uxis")}</Link> /
      </p>
      <h1>{u.name || u.sensor_id}</h1>
      <p className="sub">
        <span className="pill">uxi</span> {u.sensor_id} · {t("building")} <Link href={`/buildings/${u.subscription_id}`}>{u.building}</Link> · group {u.group}
      </p>
      <p className="idline"><SubId id={u.subscription_id} copyLabel={t("copy")} copiedLabel={t("copied")} /></p>
      <div className="tiles">
        <Tile label={t("status")} value={<Status up={u.online} labels={{ up: "online", down: "offline", unknown: t("fromData") }} />} hint={time(u.last_seen, lang)} />
        <Tile label="DHCP 5 GHz" value={ms(last5?.dhcp_time_s, lang)} />
        <Tile label="MOS 5 GHz" value={num(last5?.mos, 2, lang)} />
        <Tile label={t("tests")} value={u.tests_total} hint="48 h" />
      </div>
      <div className="toolbar">
        <Seg label={t("period")} param="uren" current={String(hours)} params={{ uren: sp.uren }} options={[
          { value: "24", label: t("hours24") }, { value: "48", label: t("hours48") },
        ]} />
      </div>
      <h2>{t("smileyGridTitle")}</h2>
      <p className="muted">{t("smileyGridIntro")}</p>
      <SmileyGrid grid={u.grid} lang={lang} />
      <h2>{t("uxiCharts")}</h2>
      <p className="muted">{t("uxiIntro")}</p>
      <UxiCharts rows={u.kpi_series} lang={lang} title={false} />
      <h2>{t("recentTests")}</h2>
      <div className="scroll">
        <table>
          <thead><tr><th>{t("time")}</th><th>{t("test")}</th><th>{t("band")}</th><th className="num">{t("rssi")}</th><th>{t("value")}</th></tr></thead>
          <tbody>
            {u.recent.map((r, i) => (
              <tr key={i}>
                <td>{time(r.ts, lang)}</td>
                <td><code>{r.test_code}</code></td>
                <td>{r.network_type === "lan" ? "LAN" : bandLabel(r.band)}</td>
                <td className="num">{num(r.rssi_dbm, 0, lang)}</td>
                <td>{testValue(r, lang)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
