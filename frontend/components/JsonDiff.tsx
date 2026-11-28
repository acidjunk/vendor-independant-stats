import { Fragment } from "react";

// Pretty printed JSON with syntax colouring. When `previous` is given, every leaf value that
// differs from the same path in `previous` is marked (title shows the old value); values that
// did not exist before are marked as new. Arrays are compared by position.
const MISSING = Symbol("missing");
type Prev = unknown | typeof MISSING;

export type DiffCount = { changed: number; added: number };
export type Side = "raw" | "norm";

// ---- identity and band of an object, so a selection can find "the same AP / test / radio"

function isoZ(v: unknown): string | undefined {
  if (typeof v === "number") return new Date(v > 1e11 ? v : v * 1000).toISOString().replace(".000Z", "Z");
  if (typeof v === "string") {
    const t = v.replace(/\.\d+/, "").replace("+00:00", "Z");
    return /Z$|[+-]\d\d:\d\d$/.test(t) ? t : `${t}Z`;
  }
  return undefined;
}

function identity(o: Record<string, unknown>, side: Side): string | undefined {
  const str = (x: unknown) => (typeof x === "string" && x ? x : undefined);
  if (side === "norm") {
    if (o.test_code && o.ts) return `${o.test_code}@${o.ts}`;
    return str(o.serial) ?? str(o.sensor_id);
  }
  const state = o.state as Record<string, unknown> | undefined;
  if (o.code && o.timestamp !== undefined) return `${o.code}@${isoZ(o.timestamp)}`;
  return str(o.serialNumber) ?? str(o.serial) ?? str(o.serialId) ?? str(state?.serial) ?? str(o.orb_id);
}

export function normBand(x: unknown): string | undefined {
  if (Array.isArray(x)) return normBand(x[0]);
  if (typeof x === "number") return x < 10 ? (["2.4", "5", "6"][x] as string | undefined) : undefined;
  if (typeof x !== "string") return undefined;
  const s = x.toLowerCase().replace("band_", "").replace("ghz", "").replace("g", "").trim();
  if (["2.4", "24", "2"].includes(s)) return "2.4";
  if (s === "5" || s === "6") return s;
  return undefined;
}

function bandOf(o: Record<string, unknown>, key: string | undefined, side: Side): string | undefined {
  if (key && /^band_(24|5|6)$/.test(key)) return normBand(key);
  const radioish = "channel" in o || "noise_floor_dbm" in o || "macaddr" in o || "noiseFloor" in o || "survey" in o;
  if ("band" in o && (radioish || side === "norm")) return normBand(o.band);
  return undefined;
}

function leaf(v: unknown) {
  if (v === null) return <span className="j-null">null</span>;
  if (typeof v === "string") return <span className="j-str">{JSON.stringify(v)}</span>;
  if (typeof v === "boolean") return <span className="j-bool">{String(v)}</span>;
  return <span className="j-num">{JSON.stringify(v)}</span>;
}

type Ctx = { side: Side; key?: string; mapKey?: string };

function render(v: unknown, prev: Prev, compare: boolean, depth: number, count: DiffCount, ctx: Ctx): React.ReactNode {
  const pad = (d: number) => "  ".repeat(d);
  if (Array.isArray(v)) {
    if (!v.length) return "[]";
    const p = Array.isArray(prev) ? prev : null;
    return (
      <span className="j-obj" data-id={ctx.mapKey}>
        {"[\n"}
        {v.map((x, i) => (
          <Fragment key={i}>
            {pad(depth + 1)}
            {render(x, p && i < p.length ? p[i] : MISSING, compare, depth + 1, count, { side: ctx.side })}
            {i < v.length - 1 ? ",\n" : "\n"}
          </Fragment>
        ))}
        {pad(depth)}]
      </span>
    );
  }
  if (v !== null && typeof v === "object") {
    const entries = Object.entries(v as Record<string, unknown>);
    if (!entries.length) return "{}";
    const o = v as Record<string, unknown>;
    const p = prev !== null && typeof prev === "object" && !Array.isArray(prev) ? (prev as Record<string, unknown>) : null;
    // Aruba new Central "radios": {serial: [...]}: each entry belongs to the AP with that serial
    const keyedBySerial = ctx.key === "radios";
    return (
      <span className="j-obj" data-id={identity(o, ctx.side) ?? ctx.mapKey} data-band={bandOf(o, ctx.key, ctx.side)}>
        {"{\n"}
        {entries.map(([k, x], i) => (
          <Fragment key={k}>
            {pad(depth + 1)}
            <span className="j-pair" data-k={k} data-band={/_(2|5|6)G$/.test(k) ? normBand(k.slice(k.lastIndexOf("_") + 1)) : undefined}>
              <span className="j-key">{JSON.stringify(k)}</span>
              {": "}
              {render(x, p && k in p ? p[k] : MISSING, compare, depth + 1, count,
                { side: ctx.side, key: k, mapKey: keyedBySerial ? k : undefined })}
            </span>
            {i < entries.length - 1 ? ",\n" : "\n"}
          </Fragment>
        ))}
        {pad(depth)}
        {"}"}
      </span>
    );
  }
  if (compare && prev === MISSING) {
    count.added++;
    return <mark className="j-added" title="new">{leaf(v)}</mark>;
  }
  if (compare && JSON.stringify(v) !== JSON.stringify(prev)) {
    count.changed++;
    return <mark className="j-changed" title={`was: ${JSON.stringify(prev)}`}>{leaf(v)}</mark>;
  }
  return leaf(v);
}

export function JsonDiff({ value, previous, side }: { value: unknown; previous?: unknown; side: Side }) {
  const c = { changed: 0, added: 0 };
  const compare = previous !== undefined;
  return <pre className="json" data-side={side}>{render(value, compare ? previous : MISSING, compare, 0, c, { side })}</pre>;
}

// Same comparison as the renderer, without rendering: for the summary line above the panes.
export function diffCount(v: unknown, prev: unknown): DiffCount {
  const c: DiffCount = { changed: 0, added: 0 };
  const walk = (x: unknown, p: Prev) => {
    if (Array.isArray(x)) {
      const pa = Array.isArray(p) ? p : null;
      x.forEach((y, i) => walk(y, pa && i < pa.length ? pa[i] : MISSING));
    } else if (x !== null && typeof x === "object") {
      const po = p !== null && typeof p === "object" && !Array.isArray(p) ? (p as Record<string, unknown>) : null;
      Object.entries(x as Record<string, unknown>).forEach(([k, y]) => walk(y, po && k in po ? po[k] : MISSING));
    } else if (p === MISSING) c.added++;
    else if (JSON.stringify(x) !== JSON.stringify(p)) c.changed++;
  };
  walk(v, prev);
  return c;
}
