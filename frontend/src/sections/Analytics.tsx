import { BarChart3 } from "lucide-react";
import { useState } from "react";
import { BarsChart, ChartFrame, ShareBars, TimeChart } from "../components/charts";
import { Card, CardHeader, Empty, ErrorNote, Select, Segmented, Skeleton } from "../components/ui";
import { useData, type Analytics as Data, type Peak } from "../lib/api";
import { bytes, percent, rate, seconds, stamp } from "../lib/format";

const RANGES = [{ value: "1h", label: "1h" }, { value: "6h", label: "6h" }, { value: "24h", label: "24h" }, { value: "7d", label: "7d" }, { value: "30d", label: "30d" }, { value: "all", label: "All" }] as const;

function Tile({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="min-w-0 rounded-lg border border-line bg-surface p-3">
      <p className="text-xs text-muted">{label}</p>
      <p className="mt-0.5 text-xl font-semibold tabular-nums">{value}</p>
      <p className="truncate text-xs text-muted">{sub ?? " "}</p>
    </div>
  );
}
const peak = (p: Peak, f: (n: number) => string) => (p ? f(p.value) : "No data");
const peakAt = (p: Peak) => (p ? stamp(p.at) : "Not measured in this period");

export function AnalyticsSection({ tick }: { tick: number }) {
  const [range, setRange] = useState<(typeof RANGES)[number]["value"]>("24h");
  const [model, setModel] = useState("");
  const [runtime, setRuntime] = useState("");
  const [status, setStatus] = useState("");
  const q = new URLSearchParams({ range });
  if (model) q.set("model", model);
  if (runtime) q.set("runtime", runtime);
  if (status) q.set("status", status);
  const { data: a, error, loading } = useData<Data>(`/api/analytics?${q}`, tick, 15000);
  const empty = a && a.totals.workloads === 0;
  const t = a?.totals;
  return (
    <div className="space-y-3">
      <Card>
        <CardHeader title="Analytics" icon={<BarChart3 size={14} />}
          note={a ? (a.collected_since ? `Data collected since ${stamp(a.collected_since)}` : "Nothing collected yet") : undefined}>
          <Segmented label="Time range" value={range} onChange={setRange} options={RANGES} />
          <Select value={model} onChange={(e) => setModel(e.target.value)} aria-label="Filter by model"><option value="">All models</option>{a?.models.map((m) => <option key={m}>{m}</option>)}</Select>
          <Select value={runtime} onChange={(e) => setRuntime(e.target.value)} aria-label="Filter by runtime"><option value="">All runtimes</option>{a?.runtimes.map((m) => <option key={m}>{m}</option>)}</Select>
          <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by workload status"><option value="">Any status</option>{["completed", "failed", "cancelled", "running", "queued"].map((s) => <option key={s}>{s}</option>)}</Select>
        </CardHeader>
        {error && <ErrorNote>{error}</ErrorNote>}
        <p className="px-3 py-2 text-xs text-muted">Computed from workloads and resource readings ModelDock stored on this machine. Periods before ModelDock was running have no data and are not estimated.</p>
      </Card>
      {loading && !a ? <Skeleton className="h-64" /> : a && (
        <>
          <section aria-label="Key figures" className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
            <Tile label="Workloads" value={String(t!.workloads)} sub={`${t!.completed} completed · ${t!.failed} failed · ${t!.cancelled} cancelled`} />
            <Tile label="Success rate" value={t!.success_rate == null ? "—" : percent(100 * t!.success_rate)} sub={t!.failure_rate == null ? "No finished workloads" : `${percent(100 * t!.failure_rate)} failed`} />
            <Tile label="Average duration" value={seconds(a.duration.average)} sub={`median ${seconds(a.duration.median)} · p95 ${seconds(a.duration.p95)}`} />
            <Tile label="Token throughput" value={rate(a.throughput.average_tokens_per_second)} sub={a.throughput.samples ? `${a.throughput.samples} workload(s) with token counts` : "No token counts recorded"} />
            <Tile label="Time to first token" value={seconds(a.throughput.average_ttft_seconds)} sub="average" />
            <Tile label="Pressure incidents" value={String(a.incident_count)} sub="warnings and rejections" />
          </section>
          {empty ? (
            <Card><Empty title="No workloads in this period" icon={<BarChart3 size={18} />}>Workloads run through <code>dock.workload()</code> are recorded here with their outcome, duration and token counts. Widen the range or clear the filters.</Empty></Card>
          ) : (
            <div className="grid gap-3 lg:grid-cols-2">
              <Card><div className="p-3"><ChartFrame title="Workloads over time" columns={["From", "Completed", "Failed", "Cancelled"]}
                rows={a.timeline.map((p) => [new Date(p.start).toLocaleString(), p.completed, p.failed, p.cancelled])}>
                <BarsChart stacked data={a.timeline.map((p) => ({ label: new Date(p.start).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), completed: p.completed, failed: p.failed, cancelled: p.cancelled }))}
                  series={[{ key: "completed", label: "Completed", color: "var(--ok)" }, { key: "failed", label: "Failed", color: "var(--bad)" }, { key: "cancelled", label: "Cancelled", color: "var(--muted)" }]} />
              </ChartFrame></div></Card>
              <Card><div className="p-3"><ChartFrame title="Latency distribution" hint="execution time" columns={["Duration", "Workloads"]} rows={a.latency_distribution.map((b) => [b.label, b.count])}
                empty={a.duration.samples ? undefined : <Empty title="No finished workloads with a duration" />}>
                <BarsChart data={a.latency_distribution.map((b) => ({ label: b.label, count: b.count }))} series={[{ key: "count", label: "Workloads", color: "var(--c1)" }]} />
              </ChartFrame></div></Card>
              <Card><div className="p-3"><ChartFrame title="Token throughput" hint="tokens per second per workload" columns={["Finished", "Tokens/s"]} rows={a.throughput.series.map((p) => [new Date(p.at).toLocaleString(), p.tokens_per_second.toFixed(1)])}
                empty={a.throughput.series.length ? undefined : <Empty title="No token counts recorded">Call <code>session.set_tokens()</code> with your runtime's real counts to see throughput.</Empty>}>
                <TimeChart long unit="" domain={[0, "auto"]} data={a.throughput.series.map((p) => ({ t: new Date(p.at).getTime(), tps: p.tokens_per_second }))} series={[{ key: "tps", label: "Tokens/s", color: "var(--c2)", format: (v) => `${v.toFixed(1)} tok/s` }]} />
              </ChartFrame></div></Card>
              <Card><CardHeader title="Peak memory consumption" note={`${a.peaks.samples_in_range} stored reading(s)`} />
                <dl className="grid grid-cols-2 gap-3 p-3 text-sm">
                  {([["System RAM", peak(a.peaks.ram_percent, (n) => percent(n, 1)), peakAt(a.peaks.ram_percent)], ["VRAM", peak(a.peaks.vram_bytes, bytes), peakAt(a.peaks.vram_bytes)],
                    ["GPU utilization", peak(a.peaks.gpu_percent, (n) => percent(n)), peakAt(a.peaks.gpu_percent)], ["CPU", peak(a.peaks.cpu_percent, (n) => percent(n)), peakAt(a.peaks.cpu_percent)]] as const).map(([k, v, at]) => (
                    <div key={k}><dt className="text-xs text-muted">{k}</dt><dd className="text-lg font-semibold tabular-nums">{v}</dd><dd className="text-xs text-muted">{at}</dd></div>))}
                </dl></Card>
              <Card><CardHeader title="Model usage" />
                <div className="p-3">{a.by_model.length ? <ShareBars label="Workloads by model" rows={a.by_model.map((m) => ({ name: m.name, value: m.workloads, detail: `${m.workloads} · ${seconds(m.average_duration)}${m.failed ? ` · ${m.failed} failed` : ""}` }))} /> : <p className="text-xs text-muted">No workloads name a model. Pass <code>model=</code> to <code>dock.workload()</code>.</p>}</div></Card>
              <Card><CardHeader title="Runtime usage" />
                <div className="p-3">{a.by_runtime.length ? <ShareBars label="Workloads by runtime" rows={a.by_runtime.map((m) => ({ name: m.name, value: m.workloads, detail: `${m.workloads} · ${seconds(m.average_duration)}${m.failed ? ` · ${m.failed} failed` : ""}` }))} /> : <p className="text-xs text-muted">No workloads name a runtime. Pass <code>runtime=</code> to <code>dock.workload()</code>.</p>}</div></Card>
            </div>
          )}
          <Card><CardHeader title="Resource pressure incidents" note={`${a.incident_count} in this period`} />
            {a.incidents.length === 0 ? <Empty title="No pressure incidents recorded" /> : (
              <ul className="max-h-56 divide-y divide-line/60 overflow-y-auto">{[...a.incidents].reverse().map((i, n) => <li key={n} className="flex gap-2 px-3 py-1.5 text-xs"><time className="shrink-0 tabular-nums text-muted">{stamp(i.at)}</time><span className="font-medium">{i.type.split(".")[1]}</span><span className="text-muted">{i.message}</span></li>)}</ul>
            )}</Card>
        </>
      )}
    </div>
  );
}
