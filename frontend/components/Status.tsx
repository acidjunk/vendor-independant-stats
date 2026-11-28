import Link from "next/link";

// Status never relies on color alone: icon + label.
export function Status({ up, labels }: { up: number | boolean | null | undefined; labels: { up: string; down: string; unknown: string } }) {
  if (up === null || up === undefined) return <span className="muted">{labels.unknown}</span>;
  const ok = up === 1 || up === true;
  return (
    <span className="status">
      <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden>
        {ok ? <circle cx="6" cy="6" r="5" fill="var(--good)" /> : <path d="M6 1 L11 10 L1 10 Z" fill="var(--critical)" />}
      </svg>
      {ok ? labels.up : labels.down}
    </span>
  );
}

export function Tile({ label, value, hint, href }: { label: string; value: React.ReactNode; hint?: string; href?: string }) {
  return (
    <div className="card tile">
      <div className="label">{label}</div>
      {href ? <Link className="value" href={href}>{value} →</Link> : <div className="value">{value}</div>}
      {hint ? <div className="hint">{hint}</div> : null}
    </div>
  );
}
