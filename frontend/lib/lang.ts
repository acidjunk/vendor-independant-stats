import { cookies } from "next/headers";
import { dict, type Lang } from "./i18n";

export async function getLang(): Promise<Lang> {
  const v = (await cookies()).get("lang")?.value;
  return v === "en" ? "en" : "nl";
}

export async function getT() {
  const lang = await getLang();
  return { lang, t: dict(lang) };
}
