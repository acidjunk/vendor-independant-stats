// Status as a face, like the UXI dashboard: the shape of the mouth carries the meaning
// (smile / flat / frown), so the status never depends on colour alone.
export type Status = "good" | "warning" | "critical" | null;

const FILL: Record<string, string> = { good: "var(--good)", warning: "var(--warning)", critical: "var(--critical)" };
const MOUTH: Record<string, string> = {
  good: "M5 10.2 Q9 14.2 13 10.2",
  warning: "M5.5 11.6 L12.5 11.6",
  critical: "M5 13.2 Q9 9.4 13 13.2",
};

export function Smiley({ status, label, size = 18 }: { status: Status; label: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 18 18" role="img" aria-label={label} className="smiley">
      <title>{label}</title>
      {status ? (
        <>
          <circle cx="9" cy="9" r="8" fill={FILL[status]} />
          <circle cx="6.3" cy="7" r="1.2" fill="var(--face-ink)" />
          <circle cx="11.7" cy="7" r="1.2" fill="var(--face-ink)" />
          <path d={MOUTH[status]} stroke="var(--face-ink)" strokeWidth="1.6" fill="none" strokeLinecap="round" />
        </>
      ) : (
        <circle cx="9" cy="9" r="7.2" fill="none" stroke="var(--axis)" strokeWidth="1.4" strokeDasharray="2.5 2" />
      )}
    </svg>
  );
}
