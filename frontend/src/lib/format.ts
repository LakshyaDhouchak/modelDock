/** Formatting helpers. null/undefined always render as "Unavailable", never as zero. */
export const UNAVAILABLE = "Unavailable";

export function bytes(n: number | null | undefined, digits = 1): string {
  if (n == null) return UNAVAILABLE;
  const units = ["B", "KiB", "MiB", "GiB", "TiB"];
  let v = n, i = 0;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${i === 0 ? v.toFixed(0) : v.toFixed(digits)} ${units[i]}`;
}

export const gib = (n: number | null | undefined) => (n == null ? UNAVAILABLE : `${(n / 1024 ** 3).toFixed(1)} GiB`);

export function percent(n: number | null | undefined, digits = 0): string {
  return n == null ? UNAVAILABLE : `${n.toFixed(digits)}%`;
}

export function seconds(n: number | null | undefined): string {
  if (n == null) return "—";
  if (n < 1) return `${Math.round(n * 1000)} ms`;
  if (n < 60) return `${n.toFixed(1)} s`;
  const m = Math.floor(n / 60), s = Math.round(n % 60);
  if (m < 60) return `${m}m ${s}s`;
  return `${Math.floor(m / 60)}h ${m % 60}m`;
}

export function rate(n: number | null | undefined): string {
  return n == null ? "—" : `${n.toFixed(1)} tok/s`;
}

export function ago(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return "never";
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 5) return "just now";
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

export const clock = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
export const stamp = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleString() : "—");
