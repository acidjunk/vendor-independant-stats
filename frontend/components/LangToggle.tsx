"use client";

import { useRouter } from "next/navigation";
import type { Lang } from "@/lib/i18n";

export function LangToggle({ lang }: { lang: Lang }) {
  const router = useRouter();
  function set(l: Lang) {
    document.cookie = `lang=${l}; path=/; max-age=31536000; samesite=lax`;
    router.refresh();
  }
  return (
    <span className="seg" role="group" aria-label="Taal / Language">
      {(["nl", "en"] as Lang[]).map((l) => (
        <button key={l} type="button" className={l === lang ? "active" : ""} aria-pressed={l === lang} onClick={() => set(l)}>
          {l.toUpperCase()}
        </button>
      ))}
    </span>
  );
}
