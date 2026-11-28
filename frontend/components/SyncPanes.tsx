"use client";

import { useEffect, useRef, useState } from "react";
import type { FieldMapRow } from "@/lib/api";

// Two scrollable JSON panes.
// * Sync: scrolling one pane moves the other to the same relative position.
// * Select: clicking a line ("key": value) highlights its counterpart in the other pane, using the
//   backend field map (vendor key -> normalized keys), narrowed to the same device (AP serial,
//   UXI test, Orb) and, where known, the same band. The first hit is scrolled into view.
// * "Mark changes" only toggles a class; the marks are rendered on the server.

type Labels = {
  sync: string; marks: string; hint: string; noMatch: string; found: string; sameDevice: string; clear: string;
};
type Selection = { key: string; side: "raw" | "norm"; targets: string[]; note: string; hits: number; scoped: boolean };

const match = (pattern: string, key: string) =>
  pattern.endsWith("*") ? key.startsWith(pattern.slice(0, -1)) : pattern === key;

export function SyncPanes({ left, right, labels, fieldMap }: {
  left: React.ReactNode; right: React.ReactNode; labels: Labels; fieldMap: FieldMapRow[];
}) {
  const a = useRef<HTMLDivElement>(null);
  const b = useRef<HTMLDivElement>(null);
  const lock = useRef(false);
  const [sync, setSync] = useState(true);
  const [marks, setMarks] = useState(true);
  const [sel, setSel] = useState<Selection | null>(null);

  useEffect(() => {
    try {
      const s = localStorage.getItem("vendorSync");
      const m = localStorage.getItem("vendorMarks");
      if (s !== null) setSync(s === "1");
      if (m !== null) setMarks(m === "1");
    } catch { /* defaults */ }
  }, []);

  useEffect(() => {
    const pa = a.current?.querySelector("pre");
    const pb = b.current?.querySelector("pre");
    if (!pa || !pb || !sync) return;
    let active: HTMLElement | null = null;
    const follow = (from: HTMLElement, to: HTMLElement) => () => {
      if (lock.current || (active && active !== from)) return;
      active = from;
      const max = from.scrollHeight - from.clientHeight;
      to.scrollTop = (max > 0 ? from.scrollTop / max : 0) * (to.scrollHeight - to.clientHeight);
      requestAnimationFrame(() => { active = null; });
    };
    const fa = follow(pa, pb), fb = follow(pb, pa);
    pa.addEventListener("scroll", fa, { passive: true });
    pb.addEventListener("scroll", fb, { passive: true });
    return () => { pa.removeEventListener("scroll", fa); pb.removeEventListener("scroll", fb); };
  }, [sync]);

  function clear() {
    for (const root of [a.current, b.current]) {
      root?.querySelectorAll(".j-sel, .j-hit").forEach((e) => e.classList.remove("j-sel", "j-hit"));
    }
    setSel(null);
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") clear(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function scrollTo(pre: HTMLElement, el: HTMLElement) {
    const top = el.getBoundingClientRect().top - pre.getBoundingClientRect().top + pre.scrollTop;
    lock.current = true; // a jump to a match must not drag the other pane along
    pre.scrollTop = Math.max(0, top - pre.clientHeight / 2);
    setTimeout(() => { lock.current = false; }, 150);
  }

  function onClick(e: React.MouseEvent, side: "raw" | "norm") {
    const pair = (e.target as HTMLElement).closest<HTMLElement>(".j-pair");
    if (!pair) return;
    clear();
    const key = pair.dataset.k ?? "";
    const rows = side === "raw" ? fieldMap.filter((r) => match(r.raw, key)) : fieldMap.filter((r) => r.normalized.includes(key));
    const targets = side === "raw" ? [...new Set(rows.flatMap((r) => r.normalized))] : rows.map((r) => r.raw);
    const note = rows.map((r) => r.note).filter(Boolean).join("; ");
    pair.classList.add("j-sel");

    const other = (side === "raw" ? b : a).current?.querySelector<HTMLElement>("pre");
    if (!other || !targets.length) {
      setSel({ key, side, targets, note, hits: 0, scoped: false });
      return;
    }
    const id = pair.closest<HTMLElement>("[data-id]")?.dataset.id;
    const band = pair.dataset.band ?? pair.closest<HTMLElement>("[data-band]")?.dataset.band;
    let hits = [...other.querySelectorAll<HTMLElement>(".j-pair")].filter((p) => targets.some((t) => match(t, p.dataset.k ?? "")));
    let scoped = false;
    if (id) {
      const same = hits.filter((p) => p.closest<HTMLElement>("[data-id]")?.dataset.id === id);
      if (same.length) { hits = same; scoped = true; }
    }
    if (band) {
      const sameBand = hits.filter((p) => (p.dataset.band ?? p.closest<HTMLElement>("[data-band]")?.dataset.band) === band);
      if (sameBand.length) hits = sameBand;
    }
    hits.forEach((h) => h.classList.add("j-hit"));
    if (hits[0]) scrollTo(other, hits[0]);
    setSel({ key, side, targets, note, hits: hits.length, scoped });
  }

  const toggle = (key: string, v: boolean, set: (v: boolean) => void) => {
    set(v);
    try { localStorage.setItem(key, v ? "1" : "0"); } catch { /* session only */ }
  };

  return (
    <div className={marks ? "panes" : "panes no-marks"}>
      <div className="pane-tools">
        <label><input type="checkbox" checked={sync} onChange={(e) => toggle("vendorSync", e.target.checked, setSync)} /> {labels.sync}</label>
        <label><input type="checkbox" checked={marks} onChange={(e) => toggle("vendorMarks", e.target.checked, setMarks)} /> {labels.marks}</label>
      </div>
      <div className="pane-info" aria-live="polite">
        {sel ? (
          <>
            <code>{sel.key}</code> → {sel.targets.length ? sel.targets.map((t) => <code key={t}>{t}</code>) : <em>{labels.noMatch}</em>}
            {sel.targets.length ? <span className="muted"> · {sel.hits} {labels.found}{sel.scoped ? `, ${labels.sameDevice}` : ""}</span> : null}
            {sel.note ? <span className="muted"> · {sel.note}</span> : null}
            <button type="button" onClick={clear}>{labels.clear}</button>
          </>
        ) : <span className="muted">{labels.hint}</span>}
      </div>
      <div className="split">
        <div ref={a} onClick={(e) => onClick(e, "raw")}>{left}</div>
        <div ref={b} onClick={(e) => onClick(e, "norm")}>{right}</div>
      </div>
    </div>
  );
}
