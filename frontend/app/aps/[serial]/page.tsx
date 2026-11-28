import Link from "next/link";
import { notFound } from "next/navigation";
import { LineChart, type Series } from "@/components/LineChart";
import { Seg } from "@/components/Seg";
import { SubId } from "@/components/SubId";
import { Status, Tile } from "@/components/Status";
import { api, type ApDetail, type ApSample, type Radio } from "@/lib/api";
import { BAND_COLORS, BANDS, bandLabel, duration, num, time } from "@/lib/format";
import { locale } from "@/lib/i18n";
import { getT } from "@/lib/lang";

type Props = { params: Promise<{ serial: string }>; searchParams: Promise<{ uren?: string }> };

function perBand(samples: ApSample[], value: (r: Radio) => number | null): Series[] {
  return BANDS.map((b) => ({
    name: bandLabel(b), color: BAND_COLORS[b],
    points: samples.map((s) => {
      const r = s.radios.find((x) => x.band === b);
      return { t: s.ts, v: r ? value(r) : null };
    }),
  })).filter((s) => s.points.some((p) => p.v !== null));
}

export default async function ApPage({ params, searchParams }: Props) {
  const { serial } = await params;
  const sp = await searchParams;
  const hours = sp.uren === "168" ? 168 : 24;
  const { lang, t } = await getT();
  const ap = await api<ApDetail>(`/aps/${serial}?hours=${hours}`);
  if (!ap) notFound();
  const l = ap.latest;
  const loc = locale(lang);
  const labels = { up: t("up"), down: t("down"), unknown: t("unknown") };

  return (
    <>
      <p className="crumbs">
        <Link href="/customers">{t("customers")}</Link> / {ap.customer_id ? <><Link href={`/customers/${ap.customer_id}`}>{ap.customer}</Link> / </> : null}<Link href={`/locations/${ap.location_id}`}>{ap.location}</Link> /{" "}
        <Link href={`/locations/${ap.location_id}/aps`}>{t("aps")}</Link> /
      </p>
      <h1>{ap.hostname || ap.serial}</h1>
      <p className="sub">
        <span className="pill">{ap.vendor}</span> {t("apDetail")} · {t("serial")} {ap.serial} · {ap.model} · {ap.ap_mac} ·{" "}
        {t("building")} <Link href={`/buildings/${ap.subscription_id}`}>{ap.building}</Link> · {t("source")} {ap.source}
      </p>
      <p className="idline"><SubId id={ap.subscription_id} copyLabel={t("copy")} copiedLabel={t("copied")} /></p>
      <div className="tiles">
        <Tile label={t("status")} value={<Status up={l?.up} labels={labels} />} hint={time(l?.ts, lang)} />
        <Tile label={t("clients")} value={l?.clients ?? ""} />
        <Tile label={t("uptime")} value={duration(l?.uptime_s)} />
        <Tile label={t("cpu")} value={num(l?.cpu_pct, 1, lang)} />
      </div>
      <div className="toolbar">
        <Seg label={t("period")} param="uren" current={String(hours)} params={{ uren: sp.uren }} options={[
          { value: "24", label: t("hours24") }, { value: "168", label: t("days7") },
        ]} />
      </div>
      <div className="grid2" style={{ marginTop: 14 }}>
        <div className="card"><h3>{t("chartClients")}</h3>
          <LineChart locale={loc} unit="" digits={0} minZero emptyText={t("noHistory")} series={perBand(ap.samples, (r) => r.clients)} /></div>
        <div className="card"><h3>{t("chartUtil")}</h3>
          <LineChart locale={loc} unit="%" digits={0} minZero emptyText={t("noHistory")} series={perBand(ap.samples, (r) => r.util_pct)} /></div>
        <div className="card"><h3>{t("chartNoise")}</h3>
          <LineChart locale={loc} unit="dBm" digits={0} emptyText={t("noHistory")} series={perBand(ap.samples, (r) => r.noise_floor_dbm)} /></div>
      </div>
      <h2>{t("latestRadios")}</h2>
      {l?.radios.length ? (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>{t("band")}</th><th className="num">{t("channel")}</th><th className="num">{t("width")}</th><th className="num">{t("txPower")}</th>
                <th className="num">{t("noise")}</th><th className="num">{t("util")}</th><th className="num">Tx %</th><th className="num">Rx %</th>
                <th className="num">{t("nonWifi")}</th><th className="num">{t("radioClients")}</th><th>Radio MAC</th>
              </tr>
            </thead>
            <tbody>
              {l.radios.map((r, i) => (
                <tr key={i}>
                  <td><span className="legend" style={{ margin: 0 }}><span><i style={{ background: BAND_COLORS[r.band ?? ""] }} />{bandLabel(r.band)}</span></span></td>
                  <td className="num">{r.channel ?? ""}</td>
                  <td className="num">{r.channel_width_mhz ? `${r.channel_width_mhz} MHz` : ""}</td>
                  <td className="num">{num(r.tx_power_dbm, 0, lang)}</td>
                  <td className="num">{num(r.noise_floor_dbm, 0, lang)}</td>
                  <td className="num">{num(r.util_pct, 0, lang)}</td>
                  <td className="num">{num(r.util_tx_pct, 0, lang)}</td>
                  <td className="num">{num(r.util_rx_pct, 0, lang)}</td>
                  <td className="num">{num(r.util_non_wifi_pct, 0, lang)}</td>
                  <td className="num">{r.clients ?? ""}</td>
                  <td><code>{r.radio_mac}</code></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="muted">{t("noRadio")}</p>}
    </>
  );
}
