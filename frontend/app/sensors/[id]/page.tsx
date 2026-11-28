import Link from "next/link";
import { notFound } from "next/navigation";
import { LineChart } from "@/components/LineChart";
import { SubId } from "@/components/SubId";
import { api, type Experience, type Sensor } from "@/lib/api";
import { bandLabel, num, time } from "@/lib/format";
import { locale } from "@/lib/i18n";
import { getT } from "@/lib/lang";

const COLS: [keyof Experience, string, number][] = [
  ["orb_score", "Orb score", 1], ["responsiveness_score", "Resp.", 1], ["reliability_score", "Rel.", 1],
  ["speed_score", "Speed", 1], ["latency_ms", "Latency ms", 1], ["jitter_ms", "Jitter ms", 1],
  ["packet_loss_pct", "Loss %", 2], ["router_latency_ms", "First hop ms", 1], ["dns_time_s", "DNS s", 3],
  ["web_ttfb_s", "TTFB s", 3], ["internet_dl_mbps", "DL Mbit/s", 1], ["internet_ul_mbps", "UL Mbit/s", 1],
  ["rssi_dbm", "RSSI dBm", 1], ["tx_phy_mbps", "Tx PHY", 0], ["rx_phy_mbps", "Rx PHY", 0], ["ap_changes", "AP changes", 0],
];

export default async function SensorPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { lang, t } = await getT();
  const s = await api<Sensor>(`/sensors/${id}`);
  if (!s) notFound();
  return (
    <>
      <p className="crumbs"><Link href="/locations">{t("locations")}</Link> / <Link href={`/buildings/${s.subscription_id}`}>{t("building")}</Link> /</p>
      <h1>{s.name || s.sensor_id}</h1>
      <p className="sub"><span className="pill">{s.source}</span> {s.sensor_id} · {t("orbIntro")}</p>
      <p className="idline"><SubId id={s.subscription_id} copyLabel={t("copy")} copiedLabel={t("copied")} /></p>
      <h2>{t("orbScore")}</h2>
      <div className="card">
        <LineChart locale={locale(lang)} unit="" emptyText={t("noHistory")}
                   series={[{ name: t("orbScore"), color: "var(--series-1)", points: s.samples.map((x) => ({ t: x.ts, v: x.orb_score })) }]} />
      </div>
      <h2>{t("samples")}</h2>
      <div className="scroll">
        <table>
          <thead>
            <tr><th>{t("interval")}</th><th>{t("ap")}</th><th>{t("band")}</th>{COLS.map(([, l]) => <th key={l} className="num">{l}</th>)}</tr>
          </thead>
          <tbody>
            {[...s.samples].reverse().map((x) => (
              <tr key={x.ts}>
                <td>{time(x.ts, lang)}</td>
                <td>{x.ap_name}</td>
                <td>{bandLabel(x.band)}</td>
                {COLS.map(([k, l, d]) => <td key={l} className="num">{num(x[k] as number | null, d, lang)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
