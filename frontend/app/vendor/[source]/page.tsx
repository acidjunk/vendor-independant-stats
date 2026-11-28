import Link from "next/link";
import { DeviceSelect } from "@/components/DeviceSelect";
import { JsonDiff, diffCount } from "@/components/JsonDiff";
import { SyncPanes } from "@/components/SyncPanes";
import { api, SOURCES, type Compare } from "@/lib/api";
import { time } from "@/lib/format";
import { getT } from "@/lib/lang";

type Props = { params: Promise<{ source: string }>; searchParams: Promise<{ i?: string; apparaat?: string }> };

export default async function VendorPage({ params, searchParams }: Props) {
  const { source } = await params;
  const sp = await searchParams;
  const i = Math.max(0, Number(sp.i ?? 0) || 0);
  const { lang, t } = await getT();
  const q = new URLSearchParams({ index: String(i), ...(sp.apparaat ? { device: sp.apparaat } : {}) });
  const cmp = await api<Compare>(`/compare/${source}?${q}`);
  const link = (idx: number) => `?${new URLSearchParams({ apparaat: cmp?.device_key ?? "", i: String(idx) })}`;
  const rawCount = cmp?.previous ? diffCount(cmp.raw, cmp.previous.raw) : { changed: 0, added: 0 };
  const normCount = cmp?.previous ? diffCount(cmp.normalized, cmp.previous.normalized) : { changed: 0, added: 0 };
  const left = cmp ? <JsonDiff side="raw" value={cmp.raw} previous={cmp.previous?.raw} /> : null;
  const right = cmp ? <JsonDiff side="norm" value={cmp.normalized} previous={cmp.previous?.normalized} /> : null;

  return (
    <>
      <h1>{t("vendorTitle")}</h1>
      <p className="sub">{t("vendorIntro")}</p>
      <div className="tabs" style={{ flexWrap: "wrap" }}>
        {SOURCES.map((s) => <Link key={s} className={s === source ? "active" : ""} href={`/vendor/${s}`}>{s}</Link>)}
      </div>
      {cmp ? (
        <>
          <div className="toolbar" style={{ marginTop: 0 }}>
            <DeviceSelect devices={cmp.devices} current={cmp.device_key} label={t("device")} />
            <span className="seg" role="group" aria-label={t("measurement")}>
              {i < cmp.total - 1 ? <Link href={link(i + 1)}>← {t("older")}</Link> : <a aria-disabled className="disabled">← {t("older")}</a>}
              {i > 0 ? <Link href={link(i - 1)}>{t("newer")} →</Link> : <a aria-disabled className="disabled">{t("newer")} →</a>}
            </span>
            <span>
              <strong>{time(cmp.received_at, lang)}</strong>{" "}
              <span className="muted">· {t("measurement")} {cmp.total - i} / {cmp.total}</span>
            </span>
          </div>
          <p className="muted" style={{ margin: "4px 0 10px" }}>
            {cmp.previous
              ? `${t("comparedWith")} ${time(cmp.previous.received_at, lang)}: ${t("raw").toLowerCase()} ${rawCount.changed} ${t("changed")}${rawCount.added ? `, ${rawCount.added} ${t("added")}` : ""} · ${t("normalized").toLowerCase()} ${normCount.changed} ${t("changed")}${normCount.added ? `, ${normCount.added} ${t("added")}` : ""}`
              : t("noPrevious")}
          </p>
          <SyncPanes fieldMap={cmp.field_map}
            labels={{ sync: t("syncScroll"), marks: t("markChanges"), hint: t("selectHint"), noMatch: t("noCounterpart"),
                      found: t("counterparts"), sameDevice: t("sameDevice"), clear: t("clearSelection") }}
            left={<><h3>{t("raw")} ({source})</h3>{left}</>}
            right={<><h3>{t("normalized")} ({cmp.normalized.length} {t("rows")})</h3>{right}</>} />
        </>
      ) : (
        <p className="muted">{t("noRaw")} {source}.</p>
      )}
    </>
  );
}
