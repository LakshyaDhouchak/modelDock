import { CheckCircle2, MinusCircle } from "lucide-react";
import { useState, type FormEvent } from "react";
import { TimeChart, SERIES } from "../components/charts";
import { Badge, Button, Drawer, ErrorNote, Facts, Input, Skeleton, Table, Td, Th } from "../components/ui";
import { send, useData, type Detail, type Inspection, type Model, type Snapshot, type Work } from "../lib/api";
import { bytes, clock, rate, seconds, stamp } from "../lib/format";
import type { Selection } from "../lib/selection";
import { OriginBadge, STATUS_TONE } from "./Workloads";

function ModelView({ model, workloads, changed, open }: { model: Model; workloads: Work[]; changed: () => void; open: (s: Selection) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sure, setSure] = useState(false);
  const q = new URLSearchParams({ runtime: model.runtime, model: model.name });
  const details = useData<Record<string, unknown>>(`/api/models/details?${q}`, null, 0);
  const actions = (["load", "unload"] as const).filter((a) => model.operations.includes(`${a}_model`) && model.loaded !== (a === "load"));
  const related = workloads.filter((w) => w.model === model.name && w.runtime === model.runtime);
  const run = async (action: "load" | "unload") => {
    if (action === "unload" && !sure) return setSure(true);
    setBusy(true); setError("");
    try { await send(`/api/models/${action}`, { runtime: model.runtime, model: model.name }); changed(); } catch (e) { setError((e as Error).message); }
    setBusy(false); setSure(false);
  };
  return (
    <>
      <Facts rows={[
        ["Runtime", model.runtime], ["State", model.loaded == null ? "Unknown" : model.loaded ? "Loaded" : "Not loaded"],
        ["Parameters", model.parameter_size], ["Quantization", model.quantization], ["Family", model.family], ["Format", model.format],
        ["Context length", model.context_length], ["Size on disk", model.size_bytes != null ? bytes(model.size_bytes) : null],
        ["RAM in use", model.loaded ? (model.memory_bytes != null ? bytes(model.memory_bytes) : "Not reported") : "—"],
        ["VRAM in use", model.loaded ? (model.vram_bytes != null ? bytes(model.vram_bytes) : "Not reported") : "—"],
        ["Running workloads", model.active_workloads],
      ]} />
      <div className="flex flex-wrap items-center gap-2">
        {actions.map((a) => (
          <Button key={a} variant={a === "load" ? "primary" : sure ? "danger" : "outline"} busy={busy} onClick={() => run(a)}>
            {a === "unload" && sure ? "Confirm unload" : a === "load" ? "Load model" : "Unload model"}
          </Button>
        ))}
        {sure && <Button variant="ghost" onClick={() => setSure(false)}>Keep loaded</Button>}
        {!actions.length && <p className="text-xs text-muted">This runtime offers no {model.loaded ? "unload" : "load"} action for this model through its API.</p>}
      </div>
      {sure && model.active_workloads > 0 && <p role="alert" className="text-sm text-warn">{model.active_workloads} running workload(s) are using this model.</p>}
      {error && <p role="alert" className="text-sm text-warn">{error}</p>}
      <section><h3 className="mb-1 text-xs font-semibold text-muted">Associated workloads</h3>
        {related.length === 0 ? <p className="text-xs text-muted">No ModelDock workload has used this model.</p> : (
          <ul className="divide-y divide-line/60 rounded border border-line">{related.slice(-8).reverse().map((w) => (
            <li key={w.id}><button className="flex w-full cursor-pointer items-center gap-2 px-2 py-1.5 text-left text-sm hover:bg-surface2" onClick={() => open({ kind: "work", id: w.id })}>
              <span className="min-w-0 flex-1 truncate">{w.name}</span><Badge tone={STATUS_TONE[w.status]}>{w.status}</Badge></button></li>))}</ul>)}
      </section>
      <section><h3 className="mb-1 text-xs font-semibold text-muted">Runtime details</h3>
        {details.loading ? <Skeleton className="h-16" /> : details.error ? <p className="text-xs text-muted">The runtime offered no further details: {details.error}</p>
          : Object.keys(details.data ?? {}).length ? <pre className="max-h-64 overflow-auto rounded bg-bg p-2 text-xs">{JSON.stringify(details.data, null, 2).slice(0, 6000)}</pre> : <p className="text-xs text-muted">This runtime reports no extra metadata.</p>}
      </section>
    </>
  );
}

function WorkView({ id, tick, changed }: { id: string; tick: number; changed: () => void }) {
  const { data, error, reload } = useData<Detail>(`/api/workloads/${encodeURIComponent(id)}`, tick, 3000);
  const [failed, setFailed] = useState("");
  if (!data) return error ? <ErrorNote>{error}</ErrorNote> : <Skeleton className="h-40" />;
  const w = data.workload;
  const active = w.status === "queued" || w.status === "running";
  const history = data.usage_history.map((p) => ({ t: p.ts * 1000, cpu: p.cpu, ram: p.rss, vram: p.vram }));
  const memHistory = data.usage_history.map((p) => ({ t: p.ts * 1000, ram: p.rss == null ? null : p.rss / 1024 ** 3, vram: p.vram == null ? null : p.vram / 1024 ** 3 }));
  return (
    <>
      <div className="flex flex-wrap items-center gap-2"><Badge tone={STATUS_TONE[w.status]}>{w.status}</Badge><OriginBadge origin={w.origin} /></div>
      {data.notes.map((n) => <p key={n} className="rounded border border-line bg-surface2/50 p-2 text-xs text-muted">{n}</p>)}
      {w.note && <p className="rounded border border-line bg-surface2/50 p-2 text-xs text-muted">{w.note}</p>}
      <Facts rows={[
        ["Workload ID", <span className="font-mono text-xs" key="i">{w.id}</span>], ["Request ID", w.request_id], ["Name", w.name], ["Model", w.model], ["Runtime", w.runtime],
        ["Priority", w.origin === "managed" ? w.priority : null], ["Queued", w.created_at ? stamp(w.created_at) : null], ["Started", w.started_at ? stamp(w.started_at) : null],
        ["Completed", w.finished_at ? stamp(w.finished_at) : null], ["Queue wait", w.queue_seconds != null ? seconds(w.queue_seconds) : null], ["Execution", seconds(w.duration_seconds)],
        ["Why waiting / warned", w.decision],
      ]} />
      {w.error && <p role="alert" className="rounded border border-bad/40 bg-bad/10 p-2 text-sm text-bad">Error: {w.error}</p>}
      <section><h3 className="mb-1 text-xs font-semibold text-muted">Performance</h3>
        <Facts rows={[["Time to first token", w.ttft_seconds != null ? seconds(w.ttft_seconds) : null], ["Tokens per second", w.tokens_per_second != null ? rate(w.tokens_per_second) : null],
          ["Input tokens", w.input_tokens], ["Output tokens", w.output_tokens]]} />
        {w.origin === "managed" && w.input_tokens == null && w.output_tokens == null && <p className="mt-1 text-xs text-muted">Token counts are recorded only when your code calls <code>session.set_tokens()</code>.</p>}
      </section>
      <section><h3 className="mb-1 text-xs font-semibold text-muted">Resource usage {w.usage ? "(now)" : ""}</h3>
        <Facts rows={[["CPU", w.usage?.cpu_percent != null ? `${w.usage.cpu_percent.toFixed(0)}% of a core` : null], ["RAM", w.usage?.rss_bytes != null ? bytes(w.usage.rss_bytes) : null],
          ["GPU", w.usage?.gpu_percent != null ? `${w.usage.gpu_percent.toFixed(0)}%` : null], ["VRAM", w.usage?.vram_bytes != null ? bytes(w.usage.vram_bytes) : null],
          ["Peak system RAM", w.system_peak_ram_percent != null ? `${w.system_peak_ram_percent.toFixed(0)}% (whole machine)` : null], ["Peak system VRAM", w.system_peak_vram_bytes != null ? `${bytes(w.system_peak_vram_bytes)} (whole machine)` : null]]} />
        {history.length > 1 ? (<div className="mt-2 space-y-2">
          <TimeChart height={110} data={history} domain={[0, "auto"]} unit="%" series={[{ key: "cpu", label: "CPU % of a core", color: SERIES.cpu }]} />
          <TimeChart height={110} data={memHistory} domain={[0, "auto"]} unit=" GiB" series={[{ key: "ram", label: "RAM", color: SERIES.ram, format: (v) => `${v.toFixed(2)} GiB` }, { key: "vram", label: "VRAM", color: SERIES.vram, format: (v) => `${v.toFixed(2)} GiB` }]} /></div>)
          : <p className="mt-1 text-xs text-muted">{w.origin === "managed" ? "Usage history is recorded while the workload runs." : "ModelDock does not record history for workloads it does not control."}</p>}
      </section>
      <section><h3 className="mb-1 text-xs font-semibold text-muted">Execution timeline</h3>
        {data.timeline.length ? <ol className="space-y-1 border-l border-line pl-3">{data.timeline.map((e, i) => <li key={i} className="text-sm"><span className="text-muted tabular-nums">{clock(e.at)}</span> {e.label}</li>)}</ol> : <p className="text-xs text-muted">No timeline for detected workloads.</p>}
      </section>
      {Object.keys(w.metadata).length > 0 && <section><h3 className="mb-1 text-xs font-semibold text-muted">Metadata</h3><Facts rows={Object.entries(w.metadata)} /></section>}
      <section><h3 className="mb-1 text-xs font-semibold text-muted">Logs</h3>
        {data.logs.length ? <ul className="max-h-56 space-y-0.5 overflow-y-auto rounded bg-bg p-2 font-mono text-xs">{data.logs.map((l, i) => <li key={i} className="break-all"><span className="text-muted">{clock(l.created_at)}</span> {l.level === "content" ? <span className="text-warn">[captured content] </span> : null}{l.message}</li>)}</ul>
          : <p className="text-xs text-muted">No log lines. Add them with <code>session.log()</code>.</p>}
        {!data.content_capture && w.origin === "managed" && <p className="mt-1 text-xs text-muted">Prompts and responses are never stored unless you turn on content capture in Settings.</p>}
      </section>
      {active && w.origin === "managed" && !data.cancellable && <p className="text-xs text-muted">Another process owns this workload, so it can only be cancelled from there.</p>}
      {data.cancellable && active && <Button variant="danger" disabled={w.cancel_requested} onClick={() => send(`/api/workloads/${w.id}/cancel`).then(() => { reload(); changed(); }, (e: Error) => setFailed(e.message))}>
        {w.cancel_requested ? "Cancellation requested" : "Cancel workload"}</Button>}
      {data.cancellable && active && w.status === "running" && <p className="text-xs text-muted">Running code stops only when it calls <code>session.check_cancelled()</code>.</p>}
      {failed && <p role="alert" className="text-sm text-warn">{failed}</p>}
    </>
  );
}

function ProcessView({ snapshot }: { snapshot?: Snapshot }) {
  if (!snapshot) return <Skeleton className="h-32" />;
  return (
    <>
      <p className="text-xs text-muted">Sorted by VRAM, then RAM. Measured {stamp(snapshot.timestamp)} through {snapshot.sources.join(", ")}. Command lines are never read.</p>
      <Table><thead><tr><Th>Process</Th><Th>PID</Th><Th className="text-right">CPU</Th><Th className="text-right">RAM</Th><Th className="text-right">VRAM</Th></tr></thead>
        <tbody>{snapshot.processes.map((p) => <tr key={p.pid}><Td className="max-w-40 truncate">{p.name}</Td><Td className="text-muted tabular-nums">{p.pid}</Td>
          <Td className="text-right tabular-nums">{p.cpu_percent == null ? "—" : `${p.cpu_percent.toFixed(0)}%`}</Td><Td className="text-right tabular-nums">{bytes(p.rss_bytes)}</Td><Td className="text-right tabular-nums">{p.vram_bytes == null ? "—" : bytes(p.vram_bytes)}</Td></tr>)}</tbody></Table>
    </>
  );
}

function RuntimeView({ name, changed }: { name: string; changed: () => void }) {
  const { data, error, reload } = useData<Inspection>(`/api/runtimes/${encodeURIComponent(name)}/inspect`, null, 0);
  const [message, setMessage] = useState("");
  const save = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    try { await send(`/api/runtimes/${encodeURIComponent(name)}/endpoint`, { endpoint: new FormData(e.currentTarget).get("endpoint") }, "PUT"); setMessage("Endpoint saved."); reload(); changed(); }
    catch (err) { setMessage((err as Error).message); }
  };
  if (!data) return error ? <ErrorNote>{error}</ErrorNote> : <Skeleton className="h-40" />;
  return (
    <>
      <p className="text-sm text-muted">{data.description}</p>
      <Facts rows={[["Connection", data.enabled ? data.health?.state ?? "checking" : "Turned off"], ["Version", data.version], ["Endpoint", data.endpoint ?? "In-process"], ["Last error", data.health?.error]]} />
      <section><h3 className="mb-1 text-xs font-semibold text-muted">Capabilities</h3>
        <ul className="space-y-1">{data.capabilities.map((c) => (
          <li key={c.name} className="flex items-start gap-2 text-sm">{c.supported ? <CheckCircle2 size={14} className="mt-0.5 text-ok" aria-label="Supported" /> : <MinusCircle size={14} className="mt-0.5 text-muted" aria-label="Not supported" />}
            <span><span className="font-medium">{c.name.replace("_", " ")}</span><span className="block text-xs text-muted">{c.supported ? c.note : `Not available. ${c.note}`}</span></span></li>))}</ul></section>
      {data.limitations.length > 0 && <section><h3 className="mb-1 text-xs font-semibold text-muted">Limitations</h3><ul className="list-disc space-y-1 pl-4 text-xs text-muted">{data.limitations.map((l) => <li key={l}>{l}</li>)}</ul></section>}
      {data.endpoint && (
        <form onSubmit={save} className="space-y-1.5"><label className="block text-xs font-semibold text-muted" htmlFor="endpoint">Endpoint (this machine only)</label>
          <div className="flex gap-2"><Input id="endpoint" name="endpoint" defaultValue={data.endpoint} className="flex-1" /><Button type="submit">Save</Button></div>
          {message && <p role="status" className="text-xs text-muted">{message}</p>}</form>)}
    </>
  );
}

export function InspectorDrawer({ selection, models, workloads, snapshot, tick, close, open, changed }: {
  selection?: Selection; models: Model[]; workloads: Work[]; snapshot?: Snapshot; tick: number; close: () => void; open: (s: Selection) => void; changed: () => void;
}) {
  const model = selection?.kind === "model" ? models.find((m) => m.runtime === selection.runtime && m.name === selection.name) : undefined;
  const title = !selection ? "" : selection.kind === "model" ? selection.name : selection.kind === "work" ? (workloads.find((w) => w.id === selection.id)?.name ?? "Workload") : selection.kind === "runtime" ? selection.name : "Processes";
  const sub = !selection ? undefined : { model: "Model", work: "Session inspector", runtime: "Runtime capabilities", processes: "Resource consumers" }[selection.kind];
  return (
    <Drawer open={!!selection} onClose={close} title={title} subtitle={sub} width="max-w-xl">
      {selection?.kind === "model" && (model ? <ModelView key={`${model.runtime}/${model.name}`} model={model} workloads={workloads} changed={changed} open={open} /> : <p className="text-sm">This model is no longer listed.</p>)}
      {selection?.kind === "work" && <WorkView key={selection.id} id={selection.id} tick={tick} changed={changed} />}
      {selection?.kind === "runtime" && <RuntimeView key={selection.name} name={selection.name} changed={changed} />}
      {selection?.kind === "processes" && <ProcessView snapshot={snapshot} />}
    </Drawer>
  );
}
