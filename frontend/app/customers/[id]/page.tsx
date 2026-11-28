import Link from "next/link";
import { notFound } from "next/navigation";
import { ChartPanel, parseFilter } from "@/components/Charts";
import { LocationsTable } from "@/components/LocationsTable";
import { Seg } from "@/components/Seg";
import { Tile } from "@/components/Status";
import { api, type CustomerDetail } from "@/lib/api";
import { time } from "@/lib/format";
import { getT } from "@/lib/lang";

type Props = { params: Promise<{ id: string }>; searchParams: Promise<{ toon?: string; uren?: string }> };

export default async function CustomerPage({ params, searchParams }: Props) {
  const { id } = await params;
  const sp = await searchParams;
  const filter = parseFilter(sp.toon);
  const hours = sp.uren === "168" ? 168 : 24;
  const { lang, t } = await getT();
  const c = await api<CustomerDetail>(`/customers/${id}?hours=${hours}`);
  if (!c) notFound();
  const s = c.summary;
  return (
    <>
      <p className="crumbs"><Link href="/customers">{t("customers")}</Link> /</p>
      <h1>{c.customer_id === "unassigned" ? t("unassigned") : c.name}</h1>
      <p className="sub">
        {c.vendors.map((v) => <span key={v} className="pill" style={{ marginRight: 4 }}>{v}</span>)} {c.locations.length} {t("locations").toLowerCase()} · {c.buildings} {t("buildings").toLowerCase()} · {time(s.ts, lang)}
      </p>
      <div className="tiles">
        <Tile label={t("locations")} value={c.locations.length} />
        <Tile label={t("apsUp")} value={`${s.aps_up} / ${s.aps_total}`} />
        <Tile label={t("uxisOnline")} value={`${c.uxis_online} / ${c.uxis_total}`} />
        <Tile label={t("clients")} value={s.clients_total} hint={`2.4: ${s.clients_2_4ghz} · 5: ${s.clients_5ghz} · 6: ${s.clients_6ghz}`} />
      </div>
      <h2>{t("locations")}</h2>
      <LocationsTable rows={c.locations} lang={lang} showCustomer={false} />
      <div className="toolbar">
        <Seg label={t("show")} param="toon" current={filter} params={{ toon: sp.toon, uren: sp.uren }} options={[
          { value: "all", label: t("filterAll") }, { value: "ap", label: t("filterAps") }, { value: "uxi", label: t("filterUxis") },
        ]} />
        <Seg label={t("period")} param="uren" current={String(hours)} params={{ toon: sp.toon, uren: sp.uren }} options={[
          { value: "24", label: t("hours24") }, { value: "168", label: t("days7") },
        ]} />
      </div>
      <ChartPanel filter={filter} ap={c.ap_series} kpi={c.kpi_series} lang={lang} />
    </>
  );
}
