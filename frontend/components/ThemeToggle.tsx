"use client";

import { useEffect, useState } from "react";

// Light / Dark / Auto, like the orchestrator (same storage key and values as useColorModePreference).
// Auto follows the system: no data-theme attribute, the CSS media query decides.
type Mode = "LIGHT" | "DARK" | "AUTO";
const KEY = "colorModePreference";

export const THEME_SCRIPT = `try{var m=localStorage.getItem("${KEY}");if(m==="LIGHT")document.documentElement.dataset.theme="light";else if(m==="DARK")document.documentElement.dataset.theme="dark";}catch(e){}`;

function apply(mode: Mode) {
  const root = document.documentElement;
  if (mode === "AUTO") delete root.dataset.theme;
  else root.dataset.theme = mode === "DARK" ? "dark" : "light";
}

const ICONS: Record<Mode, React.ReactNode> = {
  LIGHT: (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
      <circle cx="8" cy="8" r="3" />
      <path d="M8 1v1.5M8 13.5V15M1 8h1.5M13.5 8H15M3 3l1 1M12 12l1 1M3 13l1-1M12 4l1-1" />
    </svg>
  ),
  DARK: (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round">
      <path d="M13.5 9.5A5.5 5.5 0 0 1 6.5 2.5a5.5 5.5 0 1 0 7 7Z" />
    </svg>
  ),
  AUTO: (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round">
      <rect x="1.5" y="2.5" width="13" height="9" rx="1" />
      <path d="M5.5 14h5M8 11.5V14" />
    </svg>
  ),
};

export function ThemeToggle({ labels }: { labels: Record<Mode, string> }) {
  const [mode, setMode] = useState<Mode>("AUTO");
  useEffect(() => {
    try {
      const m = localStorage.getItem(KEY);
      if (m === "LIGHT" || m === "DARK") setMode(m);
    } catch {
      /* no storage: follow the system */
    }
  }, []);
  function choose(m: Mode) {
    setMode(m);
    apply(m);
    try {
      localStorage.setItem(KEY, m);
    } catch {
      /* still works for this page view */
    }
  }
  return (
    <span className="seg" role="group" aria-label="Theme">
      {(["LIGHT", "DARK", "AUTO"] as Mode[]).map((m) => (
        <button key={m} type="button" className={m === mode ? "active" : ""} aria-pressed={m === mode}
                title={labels[m]} aria-label={labels[m]} onClick={() => choose(m)}>
          {ICONS[m]}
        </button>
      ))}
    </span>
  );
}
