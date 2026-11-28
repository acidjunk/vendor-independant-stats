import { locale, type Lang } from "./i18n";

const TZ = "Europe/Amsterdam";

export function num(v: number | null | undefined, digits = 1, lang: Lang = "nl"): string {
  if (v === null || v === undefined) return "";
  return v.toLocaleString(locale(lang), { maximumFractionDigits: digits, minimumFractionDigits: 0 });
}

export function ms(v: number | null | undefined, lang: Lang = "nl"): string {
  // KPI times are stored in seconds; shown in ms because that is how NOC reads them
  return v === null || v === undefined ? "" : `${num(v * 1000, 0, lang)} ms`;
}

export function time(iso: string | null | undefined, lang: Lang = "nl"): string {
  if (!iso) return "";
  return new Date(iso).toLocaleString(locale(lang), {
    weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: TZ,
  });
}

export function duration(s: number | null | undefined): string {
  if (s === null || s === undefined) return "";
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  return d ? `${d}d ${h}h` : `${h}h ${Math.floor((s % 3600) / 60)}m`;
}

export function bandLabel(b: string | null | undefined): string {
  return b ? `${b} GHz` : "";
}

export const BAND_COLORS: Record<string, string> = { "2.4": "var(--band-24)", "5": "var(--band-5)", "6": "var(--band-6)" };
export const BANDS = ["2.4", "5", "6"] as const;
