"use client";

import { useRouter } from "next/navigation";

export function DeviceSelect({ devices, current, label }: {
  devices: { device_key: string; count: number }[]; current: string; label: string;
}) {
  const router = useRouter();
  return (
    <label className="device-select">
      <span className="muted">{label}</span>
      <span className="select-wrap">
      <select value={current} onChange={(e) => router.push(`?apparaat=${encodeURIComponent(e.target.value)}`)}>
        {devices.map((d) => (
          <option key={d.device_key} value={d.device_key}>{d.device_key} ({d.count})</option>
        ))}
      </select>
      </span>
    </label>
  );
}
