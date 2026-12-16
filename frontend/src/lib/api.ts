import { useCallback, useEffect, useRef, useState } from "react";

export type Level = "ok" | "warning" | "critical" | "unknown";
export type Health = { state: "connected" | "disconnected" | "error"; checked_at: string; version: string | null; error: string | null };
export type Activity = { active_requests: number | null; waiting_requests: number | null; source: string };
export type Runtime = { name: string; enabled: boolean; endpoint: string | null; capabilities: string[]; health: Health | null; model_count: number | null; latency_ms: number | null; activity: Activity | null; description: string };
export type Inspection = { name: string; description: string; endpoint: string | null; enabled: boolean; version: string | null; capabilities: { name: string; supported: boolean; note: string }[]; limitations: string[]; health: Health | null };
export type ConnectionTest = { runtime: string; ok: boolean; state: string; latency_ms: number | null; version: string | null; model_count: number | null; error: string | null; endpoint: string | null };
export type Model = { name: string; runtime: string; loaded: boolean | null; size_bytes: number | null; memory_bytes: number | null; vram_bytes: number | null; parameter_size: string | null; quantization: string | null; context_length: number | null; family: string | null; format: string | null; operations: string[]; active_workloads: number; last_seen_loaded: string | null; last_used_at: string | null };
export type Usage = { workload_id: string; pid: number | null; cpu_percent: number | null; rss_bytes: number | null; vram_bytes: number | null; gpu_percent: number | null };
export type Origin = "managed" | "external" | "unknown";
export type Status = "queued" | "running" | "completed" | "failed" | "cancelled";
export type Work = {
  id: string; name: string; origin: Origin; status: Status; model: string | null; runtime: string | null; priority: number;
  created_at: string | null; started_at: string | null; finished_at: string | null; decision: string | null; error: string | null;
  cancel_requested: boolean; duration_seconds: number | null; tokens_per_second: number | null; ttft_seconds: number | null;
  input_tokens: number | null; output_tokens: number | null; request_id: string | null; metadata: Record<string, string>;
  note: string | null; pid: number | null; queue_seconds: number | null; controllable: boolean; usage: Usage | null;
  ram_estimate_bytes: number | null; vram_estimate_bytes: number | null; system_peak_ram_percent: number | null; system_peak_vram_bytes: number | null;
};
export type Gpu = { index: number; name: string | null; percent: number | null; vram_total_bytes: number | null; vram_used_bytes: number | null; temperature_c: number | null };
export type Proc = { pid: number; name: string; cpu_percent: number | null; rss_bytes: number | null; vram_bytes: number | null };
export type Snapshot = {
  timestamp: string; cpu: { name: string | null; logical_cores: number | null; physical_cores: number | null; percent: number | null; temperature_c: number | null } | null;
  memory: { total_bytes: number; available_bytes: number; percent: number } | null;
  disk: { path: string; total_bytes: number; free_bytes: number; percent: number } | null;
  gpus: Gpu[]; processes: Proc[]; sources: string[]; errors: Record<string, string>; workload_usage: Usage[]; interval_seconds: number | null;
};
export type Event = { id: number; created_at: string; type: string; message: string };
export type Policy = {
  max_concurrent_workloads: number; max_queue_length: number; max_vram_percent: number; max_ram_percent: number; warning_margin_percent: number;
  max_workload_ram_bytes: number | null; max_workload_vram_bytes: number | null; on_pressure: "queue" | "reject"; on_unknown_telemetry: "allow" | "reject"; queue_order: "priority" | "fifo";
};
export type Protection = { policy: Policy; pressure: Level; usage: { resource: string; used_bytes: number; total_bytes: number; budget_bytes: number }[]; running: number; queued: number; warnings: string[]; admission_summary: string[] };
export type Decision = { action: "allow" | "queue" | "reject"; reasons: string[]; warnings: string[] };
export type Overview = {
  status: "starting" | "healthy" | "attention" | "critical"; reasons: string[]; pressure: Level;
  environment: { name: string; hostname: string; platform: string; python: string; version: string; data_dir: string };
  telemetry: { monitoring: boolean; last_sample_at: string | null; age_seconds: number | null; interval_seconds: number; sources: string[]; errors: Record<string, string> };
  counts: { running_workloads: number; queued_workloads: number; detected_workloads: number; runtimes_total: number; runtimes_connected: number; runtimes_failing: number };
  storage_ok: boolean; recovered_database: string | null;
};
export type Settings = {
  monitoring_interval: number; history_retention_days: number; event_retention: number; persist_interval: number; process_limit: number;
  capture_content: boolean; environment_name: string; data_dir: string; host: string; port: number; version: string;
  runtime_endpoints: Record<string, string>; stored_samples: number; history_since: string | null;
};
export type TrendPoint = { ts: number; cpu: number | null; ram_percent: number | null; ram_percent_max: number | null; ram_used: number | null; ram_total: number | null; gpu_percent: number | null; vram_used: number | null; vram_total: number | null; gpu_temp: number | null; disk_percent: number | null };
export type Trends = { range: string; points: TrendPoint[]; first_sample_at: string | null; interval_seconds: number };
export type Peak = { value: number; at: string } | null;
export type UsageRow = { name: string; workloads: number; failed: number; average_duration: number | null; average_tokens_per_second: number | null };
export type Analytics = {
  range: string; start: string | null; end: string; collected_since: string | null;
  totals: { workloads: number; completed: number; failed: number; cancelled: number; queued: number; running: number; success_rate: number | null; failure_rate: number | null };
  duration: { samples: number; average: number | null; median: number | null; p95: number | null; maximum: number | null };
  latency_distribution: { label: string; count: number }[];
  throughput: { samples: number; average_tokens_per_second: number | null; input_tokens: number | null; output_tokens: number | null; average_ttft_seconds: number | null; series: { at: string; tokens_per_second: number }[] };
  timeline: { start: string; completed: number; failed: number; cancelled: number }[];
  by_model: UsageRow[]; by_runtime: UsageRow[];
  peaks: { ram_percent: Peak; vram_bytes: Peak; gpu_percent: Peak; cpu_percent: Peak; samples_in_range: number };
  incidents: { at: string; type: string; message: string }[]; incident_count: number; models: string[]; runtimes: string[];
};
export type Detail = {
  workload: Work; logs: { created_at: string; level: string; message: string }[]; cancellable: boolean;
  usage_history: { ts: number; cpu: number | null; rss: number | null; vram: number | null; gpu: number | null }[];
  timeline: { at: string; kind: string; label: string }[]; content_capture: boolean; notes: string[];
};

export class ApiError extends Error {}

export function describe(detail: unknown, fallback: string): string {
  if (Array.isArray(detail)) return detail.map((d) => `${(d.loc ?? []).at(-1)}: ${d.msg}`).join("; ");
  return typeof detail === "string" ? detail : fallback;
}

export async function get<T>(url: string, signal?: AbortSignal): Promise<T> {
  const r = await fetch(url, { signal: signal ?? AbortSignal.timeout(15000) });
  if (!r.ok) throw new ApiError(describe((await r.json().catch(() => null))?.detail, `Request failed (${r.status})`));
  return r.json();
}

/** State-changing request. Fetches the per-process token first; retries once if the token changed. */
export async function send<T = unknown>(url: string, body?: object, method = "POST"): Promise<T> {
  const attempt = async () => {
    const { token } = await get<{ token: string }>("/api/session");
    return fetch(url, { method, headers: { "X-ModelDock-Token": token, "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(330000) });
  };
  let r = await attempt();
  if (r.status === 403) r = await attempt();
  if (!r.ok) throw new ApiError(describe((await r.json().catch(() => null))?.detail, `Request failed (${r.status})`));
  return r.status === 204 || r.headers.get("content-length") === "0" ? (undefined as T) : r.json().catch(() => undefined as T);
}

/** Refetches when `key` changes and every `every` ms; keeps the last good value on error. */
export function useData<T>(url: string | null, key: unknown = 0, every = 10000) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [n, setN] = useState(0);
  useEffect(() => {
    if (url === null) return;
    let live = true;
    const load = () => get<T>(url).then(
      (d) => { if (live) { setData(d); setError(""); setLoading(false); } },
      (e: Error) => { if (live) { setError(e.message); setLoading(false); } });
    const soon = setTimeout(load, 120); // collapses bursts of events into one request
    const timer = every > 0 ? setInterval(load, every) : undefined;
    return () => { live = false; clearTimeout(soon); if (timer) clearInterval(timer); };
  }, [url, key, every, n]);
  useEffect(() => { setLoading(true); }, [url]);
  return { data, error, loading, reload: useCallback(() => setN((v) => v + 1), []) };
}

export const HISTORY = 150;

export function useLive() {
  const [online, setOnline] = useState(false);
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [history, setHistory] = useState<Snapshot[]>([]);
  const [events, setEvents] = useState<Event[]>([]);
  const pending = useRef<{ snap?: Snapshot; events: Event[] }>({ events: [] });
  useEffect(() => {
    let socket: WebSocket | undefined, retry: number | undefined, cursor: number | undefined, stopped = false, delay = 1000;
    // Updates are applied at most twice a second however fast messages arrive.
    const flush = window.setInterval(() => {
      const p = pending.current;
      if (p.snap) { const s = p.snap; p.snap = undefined; setSnapshot(s); setHistory((h) => [...h.slice(-(HISTORY - 1)), s]); }
      if (p.events.length) { const e = p.events; p.events = []; setEvents((old) => [...e.reverse(), ...old].slice(0, 100)); }
    }, 500);
    const connect = () => {
      const query = cursor === undefined ? "" : `?after=${cursor}`;
      socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/ws${query}`);
      socket.onmessage = (m) => {
        const msg = JSON.parse(m.data);
        if (msg.type === "hello") { cursor = msg.cursor; delay = 1000; setOnline(true); }
        if (msg.type === "resources") pending.current.snap = msg.data;
        if (msg.type === "event") { cursor = msg.data.id; pending.current.events.push(msg.data); }
      };
      socket.onclose = () => { setOnline(false); if (!stopped) { retry = window.setTimeout(connect, delay); delay = Math.min(delay * 2, 15000); } };
    };
    Promise.all([get<Event[]>("/api/events?limit=100"), get<Snapshot[]>("/api/resources/history")]).then(([e, h]) => {
      if (stopped) return;
      setEvents(e); cursor = e[0]?.id ?? 0;
      setHistory(h.slice(-HISTORY)); if (h.length) setSnapshot(h[h.length - 1]);
    }).catch(() => undefined).finally(() => { if (!stopped) connect(); });
    return () => { stopped = true; clearInterval(flush); clearTimeout(retry); socket?.close(); };
  }, []);
  return { online, snapshot, history, events };
}

export const TABS = ["overview", "models", "workloads", "analytics", "protection"] as const;
export type Tab = (typeof TABS)[number];

export function useTab(): [Tab, (t: Tab) => void] {
  const read = (): Tab => { const h = location.hash.slice(1) as Tab; return TABS.includes(h) ? h : "overview"; };
  const [tab, setTab] = useState<Tab>(read);
  useEffect(() => { const f = () => setTab(read()); addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  return [tab, (t) => { location.hash = t; }];
}
