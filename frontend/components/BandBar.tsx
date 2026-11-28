"use client";

import { useState } from "react";

const BANDS = [
  { key: "2.4", label: "2.4 GHz", color: "var(--band-24)" },
  { key: "5", label: "5 GHz", color: "var(--band-5)" },
  { key: "6", label: "6 GHz", color: "var(--band-6)" },
];
const UNKNOWN = { key: "?", color: "var(--axis)" };

// Clients per band as one stacked bar: 2px surface gaps, rounded ends, the total next to
// the bar and a hover tooltip per segment. When a vendor does not report clients per radio
// (Aruba classic), the rest of `total` is a grey "band unknown" segment.
export function BandBar({ values, max, total, unit = "clients", unknownLabel = "band unknown" }: {
  values: [number, number, number]; max: number; total?: number; unit?: string; unknownLabel?: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const known = values.reduce((a, b) => a + b, 0);
  const sum = Math.max(total ?? known, known);
  const segs = [...values, sum - known];
  const meta = [...BANDS.map((b) => ({ label: b.label, color: b.color })), { label: unknownLabel, color: UNKNOWN.color }];
  const width = 220;
  const scale = max > 0 ? width / max : 0;
  let x = 0;
  return (
    <div className="chart" style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
      <svg width={width} height={14} viewBox={`0 0 ${width} 14`} style={{ width, height: 14 }} role="img"
           aria-label={segs.map((v, i) => `${meta[i].label}: ${v}`).join(", ")}>
        <rect x={0} y={6} width={width} height={2} fill="var(--grid)" />
        {segs.map((v, i) => {
          if (!v) return null;
          const w = Math.max(v * scale - 2, 2);
          const r = <rect key={i} x={x} y={1} width={w} height={12} rx={3} fill={meta[i].color}
                          opacity={hover === null || hover === i ? 1 : 0.45}
                          onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} />;
          x += w + 2;
          return r;
        })}
      </svg>
      <span style={{ fontVariantNumeric: "tabular-nums" }}>{sum}</span>
      {hover !== null ? (
        <div className="tooltip" style={{ left: 0, top: 18, zIndex: 2 }}>
          {meta[hover].label}: <strong>{segs[hover]}</strong> {unit}
        </div>
      ) : null}
    </div>
  );
}

export function BandLegend({ unknownLabel }: { unknownLabel?: string }) {
  return (
    <div className="legend">
      {BANDS.map((b) => (
        <span key={b.key}><i style={{ background: b.color }} />{b.label}</span>
      ))}
      {unknownLabel ? <span><i style={{ background: UNKNOWN.color }} />{unknownLabel}</span> : null}
    </div>
  );
}
