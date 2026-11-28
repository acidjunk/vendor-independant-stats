import Link from "next/link";
import { notFound } from "next/navigation";
import { BandBar, BandLegend } from "@/components/BandBar";
import { ChartPanel, parseFilter } from "@/components/Charts";
import { Seg } from "@/components/Seg";
import { SensorMatrix } from "@/components/Smileys";
import { SubId } from "@/components/SubId";
import { Tile } from "@/components/Status";
import { api, type LocationDetail, type Uxi } from "@/lib/api";
import { ms, num, time } from "@/lib/format";
import { getT } from "@/lib/lang";

type Props = { params: Promise<{ id: string }>; searchParams: Promise<{ toon?: string; uren?: string }> };

export default async function LocationPage({ params, searchParams }: Props) {
  const { id } = await params;
  const sp = await searchParams;
  const filter = parseFilter(sp.toon);
  const hours = sp.uren === "168" ? 168 : 24;
  const { lang, t } = await getT();
  const loc = await api<LocationDetail>(`/locations/${id}?hours=${hours}`);
  if (!loc) notFound();
  const ux = filter !== "ap" ? await api<{ uxis: Uxi[]; thresholds_version: string }>(`/locations/${id}/uxis`) : null;
  const s = loc.summary;
  const max = Math.max(1, ...loc.buildings.map((b) => b.summary?.clients_total ?? 0));
  const uxisOnline = loc.ap_series.at(-1)?.sensors_up;

  return (
    <>
      <p className="crumbs"><Link href="/customers">{t("customers")}</Link> / {loc.customer_id ? <><Link href={`/customers/${loc.customer_id}`}>{loc.customer}</Link> / </> : null}</p>
      <h1>{loc.name}</h1>
      <p className="sub"><span className="pill">{loc.vendor}</span> {loc.buildings.length} {t("buildings").toLowerCase()} · {time(s.ts, lang)}</p>
      <div className="tiles">
        <Tile label={t("buildings")} value={loc.buildings.length} />
        <Tile label={t("aps")} value={`${s.aps_up} / ${s.aps_total}`} hint={t("apsUp")} href={`/locations/${id}/aps`} />
        <Tile label={t("uxis")} value={uxisOnline !== undefined ? `${uxisOnline} / ${loc.uxis}` : loc.uxis} hint={t("uxisOnline")} href={`/locations/${id}/uxis`} />
        <Tile label={t("clients")} value={s.clients_total} hint={`2.4: ${s.clients_2_4ghz} · 5: ${s.clients_5ghz} · 6: ${s.clients_6ghz}`} />
      </div>

      <div className="toolbar">
        <Seg label={t("show")} param="toon" current={filter} params={{ toon: sp.toon, uren: sp.uren }} options={[
          { value: "all", label: t("filterAll") }, { value: "ap", label: t("filterAps") }, { value: "uxi", label: t("filterUxis") },
        ]} />
        <Seg label={t("period")} param="uren" current={String(hours)} params={{ toon: sp.toon, uren: sp.uren }} options={[
          { value: "24", label: t("hours24") }, { value: "168", label: t("days7") },
        ]} />
      </div>
      {ux && ux.uxis.length ? (
        <>
          <h2>{t("smileyTitle")}</h2>
          <p className="muted">{t("smileyIntro")}</p>
          <SensorMatrix uxis={ux.uxis} lang={lang} version={ux.thresholds_version} />
        </>
      ) : null}
      <ChartPanel filter={filter} ap={loc.ap_series} kpi={loc.kpi_series} lang={lang} />

      <h2>{t("buildings")}</h2>
      <BandLegend unknownLabel={t("bandUnknown")} />
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>{t("building")}</th><th>{t("wentzo")}</th><th className="num">{t("apsUp")}</th><th className="num">{t("uxis")}</th>
              <th>{t("clientsPerBand")}</th><th className="num">DHCP 5 GHz</th><th className="num">MOS 5 GHz</th><th>{t("updated")}</th>
            </tr>
          </thead>
          <tbody>
            {loc.buildings.map((b) => {
              const k5 = b.kpis.find((k) => k.band === "5" && k.network_type === "wifi");
              return (
                <tr key={b.subscription_id}>
                  <td><Link href={`/buildings/${b.subscription_id}`}>{b.location_name || b.subscription_id}</Link>
                    <div><SubId id={b.subscription_id} compact copyLabel={t("copy")} copiedLabel={t("copied")} /></div>
                    <div className="muted" style={{ fontSize: 12 }}>{b.sites.join(", ")}</div></td>
                  <td>{b.location_ref}</td>
                  <td className="num">{b.summary ? `${b.summary.aps_up} / ${b.summary.aps_total}` : b.aps}</td>
                  <td className="num">{b.uxis || ""}</td>
                  <td>{b.summary ? <BandBar values={[b.summary.clients_2_4ghz, b.summary.clients_5ghz, b.summary.clients_6ghz]} max={max} total={b.summary.clients_total} unit={t("clients").toLowerCase()} unknownLabel={t("bandUnknown")} /> : null}</td>
                  <td className="num">{ms(k5?.dhcp_time_s, lang)}</td>
                  <td className="num">{num(k5?.mos, 2, lang)}</td>
                  <td>{time(b.summary?.ts, lang)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}
