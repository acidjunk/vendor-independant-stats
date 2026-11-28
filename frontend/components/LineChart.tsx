"use client";

import { useRef, useState } from "react";

export type Point = { t: string; v: number | null };
export type Series = { name: string; color: string; points: Point[]; dashed?: boolean };

const TZ = "Europe/Amsterdam";

function parts(t: number) {
  const p = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
    .formatToParts(new Date(t));
  return { h: Number(p.find((x) => x.type === "hour")?.value), m: Number(p.find((x) => x.type === "minute")?.value) };
}

// Time series with a crosshair tooltip. One y-axis; gaps where a value is missing.
// Labels are formatted with an explicit time zone so server and browser render the same.
export function LineChart({
  series, unit, locale, height = 190, digits = 1, emptyText, minZero = false,
}: {
  series: Series[]; unit: string; locale: string; height?: number; digits?: number; emptyText: string; minZero?: boolean;
}) {
  const ref = useRef<SVGSVGElement>(null);
  const [hoverT, setHoverT] = useState<number | null>(null);
  const W = 420, H = height, L = 40, R = 8, T = 8, B = 22;
  const times = Array.from(new Set(series.flatMap((s) => s.points.map((p) => +new Date(p.t))))).sort((a, b) => a - b);
  const vals = series.flatMap((s) => s.points.map((p) => p.v)).filter((v): v is number => v !== null);
  const enough = series.some((s) => s.points.filter((p) => p.v !== null).length >= 2);
  if (!enough) return <p className="muted">{emptyText}</p>;

  const t0 = times[0], t1 = times[times.length - 1];
  let lo = Math.min(...vals), hi = Math.max(...vals);
  if (minZero) lo = Math.min(0, lo);
  if (lo === hi) { lo -= 1; hi += 1; }
  const pad = (hi - lo) * 0.08;
  hi += pad;
  if (!minZero) lo -= pad;
  const x = (t: number) => L + ((t - t0) / (t1 - t0)) * (W - L - R);
  const y = (v: number) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  const fmt = (v: number) => v.toLocaleString(locale, { maximumFractionDigits: digits });
  const yTicks = [lo + (hi - lo) * 0.1, lo + (hi - lo) * 0.5, lo + (hi - lo) * 0.9];

  // x ticks: local midnight for long spans, every 6 hours for short ones
  const long = t1 - t0 > 36 * 3600e3;
  const xTicks = times.filter((t) => {
    const { h, m } = parts(t);
    return m === 0 && (long ? h === 0 : h % 6 === 0);
  });
  const xLabel = (t: number) =>
    new Date(t).toLocaleString(locale, long
      ? { weekday: "short", day: "numeric", timeZone: TZ }
      : { hour: "2-digit", minute: "2-digit", timeZone: TZ });
  const tipTime = (t: number) =>
    new Date(t).toLocaleString(locale, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: TZ });

  function onMove(e: React.MouseEvent) {
    const box = ref.current!.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    let best = times[0];
    for (const t of times) if (Math.abs(x(t) - px) < Math.abs(x(best) - px)) best = t;
    setHoverT(best);
  }

  const showMarkers = times.length <= 30;
  return (
    <div className="chart">
      {series.length > 1 ? (
        <div className="legend">
          {series.map((s) => (
            <span key={s.name}>
              <i style={{ background: s.dashed ? "transparent" : s.color, border: s.dashed ? `2px dashed ${s.color}` : undefined }} />
              {s.name}
            </span>
          ))}
        </div>
      ) : null}
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} onMouseMove={onMove} onMouseLeave={() => setHoverT(null)} role="img"
           aria-label={`${series.map((s) => s.name).join(", ")} (${unit})`}>
        {yTicks.map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="var(--grid)" strokeWidth={1} />
            <text x={L - 6} y={y(v) + 4} textAnchor="end" fontSize={11} fill="var(--text-muted)">{fmt(v)}</text>
          </g>
        ))}
        <line x1={L} x2={W - R} y1={H - B} y2={H - B} stroke="var(--axis)" />
        {xTicks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={H - B} y2={H - B + 4} stroke="var(--axis)" />
            <text x={x(t)} y={H - 6} fontSize={11} textAnchor="middle" fill="var(--text-muted)">{xLabel(t)}</text>
          </g>
        ))}
        {series.map((s) => {
          const pts = s.points.filter((p) => p.v !== null).sort((a, b) => +new Date(a.t) - +new Date(b.t));
          const d = pts.map((p, i) => `${i ? "L" : "M"}${x(+new Date(p.t)).toFixed(1)},${y(p.v!).toFixed(1)}`).join(" ");
          return (
            <g key={s.name}>
              <path d={d} fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round"
                    strokeDasharray={s.dashed ? "5 4" : undefined} />
              {showMarkers && !s.dashed ? pts.map((p) => (
                <circle key={p.t} cx={x(+new Date(p.t))} cy={y(p.v!)} r={4} fill={s.color} stroke="var(--surface-1)" strokeWidth={2} />
              )) : null}
            </g>
          );
        })}
        {hoverT !== null ? (
          <g>
            <line x1={x(hoverT)} x2={x(hoverT)} y1={T} y2={H - B} stroke="var(--axis)" />
            {series.map((s) => {
              const p = s.points.find((q) => +new Date(q.t) === hoverT && q.v !== null);
              return p ? <circle key={s.name} cx={x(hoverT)} cy={y(p.v!)} r={4} fill={s.color} stroke="var(--surface-1)" strokeWidth={2} /> : null;
            })}
          </g>
        ) : null}
      </svg>
      {hoverT !== null ? (
        <div className="tooltip" style={{
          left: `${(x(hoverT) / W) * 100}%`, top: 0,
          transform: x(hoverT) > W * 0.65 ? "translateX(calc(-100% - 8px))" : "translateX(8px)",
        }}>
          <div className="muted">{tipTime(hoverT)}</div>
          {series.map((s) => {
            const p = s.points.find((q) => +new Date(q.t) === hoverT);
            return (
              <div key={s.name}>
                {s.name}: <strong>{p?.v === null || p === undefined ? "n/a" : `${fmt(p.v)} ${unit}`}</strong>
              </div>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
