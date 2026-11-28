import { LocationsTable } from "@/components/LocationsTable";
import { QuerySelect } from "@/components/QuerySelect";
import { Tile } from "@/components/Status";
import { api, type CustomerRow, type LocationRow } from "@/lib/api";
import { getT } from "@/lib/lang";

export default async function Locations({ searchParams }: { searchParams: Promise<{ klant?: string }> }) {
  const { klant } = await searchParams;
  const { lang, t } = await getT();
  const [rows, customers] = await Promise.all([
    api<LocationRow[]>(`/locations${klant ? `?customer=${encodeURIComponent(klant)}` : ""}`),
    api<CustomerRow[]>("/customers"),
  ]);
  const all = rows ?? [];
  const real = all.filter((r) => r.location_id !== "unassigned");
  const sum = (f: (r: LocationRow) => number) => real.reduce((a, r) => a + f(r), 0);

  return (
    <>
      <h1>{t("locations")}</h1>
      <p className="sub">{t("locationsIntro")}</p>
      <div className="toolbar" style={{ marginTop: 0, marginBottom: 16 }}>
        <QuerySelect param="klant" current={klant ?? ""} label={t("customer")} options={[
          { value: "", label: t("allCustomers") },
          ...(customers ?? []).map((c) => ({ value: c.customer_id, label: c.customer_id === "unassigned" ? t("unassigned") : c.name })),
        ]} />
      </div>
      <div className="tiles">
        <Tile label={t("locations")} value={real.length} hint={`${sum((r) => r.buildings)} ${t("buildings").toLowerCase()}`} />
        <Tile label={t("apsUp")} value={`${sum((r) => r.summary.aps_up)} / ${sum((r) => r.summary.aps_total)}`} />
        <Tile label={t("uxisOnline")} value={`${sum((r) => r.uxis_online)} / ${sum((r) => r.uxis_total)}`} />
        <Tile label={t("clients")} value={sum((r) => r.summary.clients_total).toLocaleString(lang === "nl" ? "nl-NL" : "en-GB")} />
      </div>
      <h2>{t("locations")}</h2>
      <LocationsTable rows={all} lang={lang} showCustomer={!klant} />
    </>
  );
}
