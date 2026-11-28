import { LocationsTable } from "@/components/LocationsTable";
import { Tile } from "@/components/Status";
import { api, type CustomerRow, type LocationRow } from "@/lib/api";
import { getT } from "@/lib/lang";

export default async function Customers() {
  const { lang, t } = await getT();
  const [customers, locations] = await Promise.all([api<CustomerRow[]>("/customers"), api<LocationRow[]>("/locations")]);
  const cs = customers ?? [];
  const real = cs.filter((c) => c.customer_id !== "unassigned");
  const sum = (f: (c: CustomerRow) => number) => real.reduce((a, c) => a + f(c), 0);
  return (
    <>
      <h1>{t("customers")}</h1>
      <p className="sub">{t("customersIntro")}</p>
      <div className="tiles">
        <Tile label={t("customers")} value={real.length} hint={`${sum((c) => c.locations)} ${t("locations").toLowerCase()}`} />
        <Tile label={t("apsUp")} value={`${sum((c) => c.summary.aps_up)} / ${sum((c) => c.summary.aps_total)}`} />
        <Tile label={t("uxisOnline")} value={`${sum((c) => c.uxis_online)} / ${sum((c) => c.uxis_total)}`} />
        <Tile label={t("clients")} value={sum((c) => c.summary.clients_total)} />
      </div>
      <h2>{t("customers")}</h2>
      <LocationsTable rows={locations ?? []} groups={cs} lang={lang} showCustomer={false} />
    </>
  );
}
