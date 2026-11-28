import Link from "next/link";

// Segmented control as links: filters live in the URL, so pages stay server rendered and shareable.
export function Seg({ label, options, current, param, params }: {
  label: string;
  options: { value: string; label: string }[];
  current: string;
  param: string;
  params: Record<string, string | undefined>;
}) {
  return (
    <span className="seg-wrap">
      <span className="muted">{label}</span>
      <span className="seg" role="group" aria-label={label}>
        {options.map((o) => {
          const q = new URLSearchParams(Object.entries({ ...params, [param]: o.value }).filter((e): e is [string, string] => !!e[1]));
          return (
            <Link key={o.value} href={`?${q}`} className={o.value === current ? "active" : ""} aria-current={o.value === current}>
              {o.label}
            </Link>
          );
        })}
      </span>
    </span>
  );
}
