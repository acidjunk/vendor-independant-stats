"use client";

import { usePathname, useRouter } from "next/navigation";

// A select that writes its value to one URL parameter (empty value removes it).
export function QuerySelect({ param, options, current, label, keep = {} }: {
  param: string; options: { value: string; label: string }[]; current: string; label: string;
  keep?: Record<string, string | undefined>;
}) {
  const router = useRouter();
  const path = usePathname();
  return (
    <label className="device-select">
      <span className="muted">{label}</span>
      <span className="select-wrap">
      <select value={current} onChange={(e) => {
        const q = new URLSearchParams(Object.entries({ ...keep, [param]: e.target.value }).filter((x): x is [string, string] => !!x[1]));
        router.push(q.size ? `${path}?${q}` : path);
      }}>
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
      </span>
    </label>
  );
}
