import Link from "next/link";
import { notFound } from "next/navigation";
import { ChartPanel, parseFilter } from "@/components/Charts";
import { Seg } from "@/components/Seg";
import { SensorMatrix } from "@/components/Smileys";
import { SubId } from "@/components/SubId";
import { Status, Tile } from "@/components/Status";
import { api, KPI_FIELDS, type BuildingDetail, type Kpi, type Uxi } from "@/lib/api";
import { BAND_COLORS, bandLabel, duration, ms, num, time } from "@/lib/format";
import { getT } from "@/lib/lang";

type Props = { params: Promise<{ id: string }>; searchParams: Promise<{ toon?: string; uren?: string }> };

export default async function BuildingPage({ params, searchParams }: Props) {
  const { id } = await params;
  const sp = await searchParams;
  const filter = parseFilter(sp.toon);
  const hours = sp.uren === "168" ? 168 : 24;
  const { lang, t } = await getT();
  const b = await api<BuildingDetail>(`/buildings/${id}?hours=${hours}`);
  if (!b) notFound();
  const ux = filter !== "ap" && b.location_id
    ? await api<{ uxis: Uxi[]; thresholds_version: string }>(`/locations/${b.location_id}/uxis`) : null;
  const myUxis = (ux?.uxis ?? []).filter((u) => u.subscription_id === b.subscription_id);
  const s = b.summary;
  const labels = { up: t("up"), down: t("down"), unknown: t("unknown") };
  const uxis = b.sensors.filter((x) => x.source === "uxi");
  const kpiKey = (k: Kpi) => (k.network_type === "lan" ? "LAN" : bandLabel(k.band));
  const kpiValue = (f: string, v: number | null) => (f.endsWith("_s") ? ms(v, lang) : num(v, f === "mos" ? 2 : 1, lang));

  return (
    <>
      <p className="crumbs">
        <Link href="/customers">{t("customers")}</Link> / {b.customer_id ? <><Link href={`/customers/${b.customer_id}`}>{b.customer}</Link> / </> : null}{b.location_id ? <Link href={`/locations/${b.location_id}`}>{b.location}</Link> : null} /
      </p>
      <h1>{b.location_name || b.subscription_id}</h1>
      <p className="sub">
        <span className="pill">{b.vendor}</span>
        {b.location_ref ? <> {t("wentzo")} {b.location_ref} ·</> : null} {t("sites")}: {b.sites.join(", ")}
      </p>
      <p className="idline"><SubId id={b.subscription_id} copyLabel={t("copy")} copiedLabel={t("copied")} /></p>
      {s ? (
        <div className="tiles">
          <Tile label={t("apsUp")} value={`${s.aps_up} / ${s.aps_total}`} hint={time(s.ts, lang)} />
          <Tile label={t("clients")} value={s.clients_total} hint={`2.4: ${s.clients_2_4ghz} · 5: ${s.clients_5ghz} · 6: ${s.clients_6ghz}`} />
          <Tile label={t("uxisOnline")} value={`${uxis.filter((u) => u.online).length} / ${uxis.length}`} />
          <Tile label={t("orbs")} value={b.sensors.length - uxis.length} />
        </div>
      ) : null}

      <div className="toolbar">
        <Seg label={t("show")} param="toon" current={filter} params={{ toon: sp.toon, uren: sp.uren }} options={[
          { value: "all", label: t("filterAll") }, { value: "ap", label: t("filterAps") }, { value: "uxi", label: t("filterUxis") },
        ]} />
        <Seg label={t("period")} param="uren" current={String(hours)} params={{ toon: sp.toon, uren: sp.uren }} options={[
          { value: "24", label: t("hours24") }, { value: "168", label: t("days7") },
        ]} />
      </div>
      {myUxis.length ? (
        <>
          <h2>{t("smileyTitle")}</h2>
          <p className="muted">{t("smileyIntro")}</p>
          <SensorMatrix uxis={myUxis} lang={lang} version={ux?.thresholds_version} />
        </>
      ) : null}
      <ChartPanel filter={filter} ap={b.ap_series} kpi={b.kpi_series} lang={lang} />

      {filter !== "uxi" ? (
        <>
          <h2>{t("aps")} ({b.aps.length})</h2>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>{t("ap")}</th><th>{t("source")}</th><th>{t("status")}</th><th className="num">{t("clients")}</th>
                  <th className="num">{t("uptime")}</th><th className="num">{t("cpu")}</th><th>{t("band")}</th><th className="num">{t("channel")}</th>
                  <th className="num">{t("width")}</th><th className="num">{t("noise")}</th><th className="num">{t("util")}</th><th className="num">{t("radioClients")}</th>
                </tr>
              </thead>
              <tbody>
                {b.aps.flatMap((ap) => {
                  const l = ap.latest;
                  const radios = l?.radios ?? [];
                  return [
                    <tr key={ap.serial}>
                      <td><Link href={`/aps/${ap.serial}`}><strong>{ap.hostname || ap.serial}</strong></Link><div className="muted" style={{ fontSize: 12 }}>{ap.serial} · {ap.model}</div></td>
                      <td>{ap.source}</td>
                      <td><Status up={l?.up} labels={labels} /></td>
                      <td className="num">{l?.clients ?? ""}</td>
                      <td className="num">{duration(l?.uptime_s)}</td>
                      <td className="num">{num(l?.cpu_pct, 1, lang)}</td>
                      <td colSpan={6} className="muted">{radios.length ? "" : t("noRadio")}</td>
                    </tr>,
                    ...radios.map((r, i) => (
                      <tr key={`${ap.serial}-${i}`} className="nested">
                        <td colSpan={6}></td>
                        <td><span className="legend" style={{ margin: 0 }}><span><i style={{ background: BAND_COLORS[r.band ?? ""] ?? "var(--axis)" }} />{bandLabel(r.band)}</span></span></td>
                        <td className="num">{r.channel ?? ""}</td>
                        <td className="num">{r.channel_width_mhz ? `${r.channel_width_mhz} MHz` : ""}</td>
                        <td className="num">{num(r.noise_floor_dbm, 0, lang)}</td>
                        <td className="num">{num(r.util_pct, 0, lang)}</td>
                        <td className="num">{r.clients ?? ""}</td>
                      </tr>
                    )),
                  ];
                })}
              </tbody>
            </table>
          </div>
        </>
      ) : null}

      {filter !== "ap" ? (
        <>
          <h2>{t("uxiCharts")}</h2>
          {b.kpis.length ? (
            <div className="scroll">
              <table>
                <thead><tr><th>KPI</th>{b.kpis.map((k) => <th key={kpiKey(k)} className="num">{kpiKey(k)}</th>)}</tr></thead>
                <tbody>
                  {KPI_FIELDS.map(([f, label, unit]) => (
                    <tr key={f}>
                      <td>{t(label)} {unit && unit !== "s" ? <span className="muted">{unit}</span> : null}</td>
                      {b.kpis.map((k) => <td key={kpiKey(k)} className="num">{kpiValue(f, k[f])}</td>)}
                    </tr>
                  ))}
                  <tr><td className="muted">{t("tests")}</td>{b.kpis.map((k) => <td key={kpiKey(k)} className="num muted">{k.tests}</td>)}</tr>
                </tbody>
              </table>
            </div>
          ) : <p className="muted">{t("noData")}</p>}
          <h2>{t("sensors")} ({b.sensors.length})</h2>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>{t("sensor")}</th><th>{t("source")}</th><th>{t("status")}</th><th>{t("lastSeen")}</th><th>{t("measuredVia")}</th>
                  <th className="num">{t("orbScore")}</th><th className="num">{t("latency")}</th><th className="num">{t("rssi")}</th>
                </tr>
              </thead>
              <tbody>
                {b.sensors.map((x) => (
                  <tr key={x.sensor_id}>
                    <td><Link href={x.source === "uxi" ? `/uxis/${x.sensor_id}` : `/sensors/${x.sensor_id}`}>{x.name || x.sensor_id}</Link>
                      <div className="muted" style={{ fontSize: 12 }}>{x.sensor_id}</div></td>
                    <td>{x.source}</td>
                    <td>{x.online === null ? <span className="muted">{t("fromData")}</span> : <Status up={x.online} labels={{ up: "online", down: "offline", unknown: "" }} />}</td>
                    <td>{time(x.last_seen, lang)}</td>
                    <td>{x.latest?.ap_name ?? ""}</td>
                    <td className="num">{num(x.latest?.orb_score, 1, lang)}</td>
                    <td className="num">{num(x.latest?.latency_ms, 1, lang)}</td>
                    <td className="num">{num(x.latest?.rssi_dbm, 0, lang)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}
    </>
  );
}
