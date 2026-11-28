"use client";

import { useState } from "react";

// subscription_id, the key of a building in the orchestrator and in all normalized data.
export function SubId({ id, copyLabel = "copy", copiedLabel = "copied", compact = false }: {
  id: string; copyLabel?: string; copiedLabel?: string; compact?: boolean;
}) {
  const [done, setDone] = useState(false);
  if (!id) return null;
  return (
    <span className={compact ? "subid compact" : "subid"}>
      {compact ? null : <span className="subid-label">subscription_id</span>}
      <code>{id}</code>
      <button type="button" onClick={() => {
        navigator.clipboard?.writeText(id).then(() => { setDone(true); setTimeout(() => setDone(false), 1200); });
      }} aria-label={`${copyLabel} ${id}`}>{done ? copiedLabel : copyLabel}</button>
    </span>
  );
}
