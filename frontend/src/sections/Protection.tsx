import { CheckCircle2, ShieldCheck, SlidersHorizontal } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Badge, Button, Card, CardHeader, Drawer, Empty, Input, Meter, Select, Skeleton } from "../components/ui";
import { get, send, type Decision, type Event, type Level, type Policy, type Protection } from "../lib/api";
import { bytes } from "../lib/format";

const TONE: Record<Level, "ok" | "warn" | "bad" | "neutral"> = { ok: "ok", warning: "warn", critical: "bad", unknown: "neutral" };
const LEVEL_LABEL: Record<Level, string> = { ok: "Within budget", warning: "Near budget", critical: "Over budget", unknown: "Unknown" };
const GIB = 1024 ** 3;

function Budgets({ p }: { p: Protection }) {
  return (
    <div className="space-y-2.5">
      {p.usage.length === 0 && <p className="text-xs text-muted">Memory usage cannot be measured right now, so budgets cannot be checked.</p>}
      {p.usage.map((u) => {
        const used = (100 * u.used_bytes) / u.total_bytes;
        const budget = (100 * u.budget_bytes) / u.total_bytes;
        return (
          <div key={u.resource}>
            <div className="mb-1 flex items-baseline justify-between text-xs">
              <span className="font-medium">{u.resource === "ram" ? "System RAM" : `VRAM · GPU ${u.resource.split(":")[1]}`}</span>
              <span className="tabular-nums text-muted">{bytes(u.used_bytes)} measured · budget {bytes(u.budget_bytes)} ({budget.toFixed(0)}%)</span>
            </div>
            <Meter percent={used} budget={budget} />
          </div>
        );
      })}
    </div>
  );
}

function Limits({ p }: { p: Protection }) {
  const rows: [string, string][] = [
    ["Concurrent workloads", `${p.running} of ${p.policy.max_concurrent_workloads}`],
    ["Queue", `${p.queued} of ${p.policy.max_queue_length}`],
    ["When over budget", p.policy.on_pressure === "queue" ? "Queue" : "Reject"],
    ["Queue order", p.policy.queue_order === "priority" ? "Priority, then oldest" : "Oldest first"],
  ];
  return <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-4">{rows.map(([k, v]) => <div key={k}><dt className="text-muted">{k}</dt><dd className="font-medium tabular-nums">{v}</dd></div>)}</dl>;
}

export function ProtectionSummary({ protection, openTab, configure }: { protection?: Protection; openTab: () => void; configure: () => void }) {
  return (
    <Card>
      <CardHeader title="Resource protection" icon={<ShieldCheck size={14} />}>
        {protection && <Badge tone={TONE[protection.pressure]}>{LEVEL_LABEL[protection.pressure]}</Badge>}
        <Button size="sm" variant="ghost" onClick={configure} aria-label="Configure limits"><SlidersHorizontal size={12} />Configure</Button>
      </CardHeader>
      {!protection ? <div className="p-3"><Skeleton className="h-24" /></div> : (
        <div className="space-y-3 p-3">
          <Budgets p={protection} /><Limits p={protection} />
          {protection.warnings.length ? <ul className="space-y-1 text-xs text-warn">{protection.warnings.map((w) => <li key={w}>• {w}</li>)}</ul> : <p className="flex items-center gap-1 text-xs text-ok"><CheckCircle2 size={12} />No active warnings</p>}
          <Button size="sm" variant="ghost" onClick={openTab}>Admission policy and checks →</Button>
        </div>
      )}
    </Card>
  );
}

function AdmissionCheck() {
  const [ram, setRam] = useState("");
  const [vram, setVram] = useState("");
  const [result, setResult] = useState<Decision>();
  const [error, setError] = useState("");
  const run = async (e: FormEvent) => {
    e.preventDefault(); setError("");
    const q = new URLSearchParams();
    if (ram) q.set("ram_estimate", String(Math.round(Number(ram) * GIB)));
    if (vram) q.set("vram_estimate", String(Math.round(Number(vram) * GIB)));
    try { setResult(await get<Decision>(`/api/protection/check?${q}`)); } catch (err) { setError((err as Error).message); }
  };
  return (
    <form onSubmit={run} className="space-y-2">
      <p className="text-xs text-muted">Ask what would happen to a new workload right now. Estimates are yours; measurements come from live telemetry.</p>
      <div className="flex flex-wrap items-end gap-2">
        <label className="text-xs">RAM estimate (GiB)<Input type="number" min="0" step="0.1" value={ram} onChange={(e) => setRam(e.target.value)} className="mt-1 block w-28" /></label>
        <label className="text-xs">VRAM estimate (GiB)<Input type="number" min="0" step="0.1" value={vram} onChange={(e) => setVram(e.target.value)} className="mt-1 block w-28" /></label>
        <Button type="submit" variant="primary">Check admission</Button>
      </div>
      {error && <p role="alert" className="text-xs text-warn">{error}</p>}
      {result && (
        <div role="status" className="rounded-md border border-line bg-surface2/50 p-2 text-sm">
          <Badge tone={result.action === "allow" ? "ok" : result.action === "queue" ? "warn" : "bad"}>{result.action === "allow" ? "Would start now" : result.action === "queue" ? "Would wait in the queue" : "Would be rejected"}</Badge>
          <ul className="mt-1 space-y-0.5 text-xs text-muted">{[...result.reasons, ...result.warnings].map((r) => <li key={r}>• {r}</li>)}{!result.reasons.length && !result.warnings.length && <li>Within every budget on measured values.</li>}</ul>
        </div>
      )}
    </form>
  );
}

const DECISION_TYPES = ["workload.rejected", "workload.queued", "resource.warning", "resource.recovered"];

export function ProtectionPanel({ protection, events, configure }: { protection?: Protection; events: Event[]; configure: () => void }) {
  const decisions = events.filter((e) => DECISION_TYPES.includes(e.type)).slice(0, 10);
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <div className="space-y-3">
        <ProtectionSummary protection={protection} openTab={() => undefined} configure={configure} />
        <Card><CardHeader title="Can I start another workload?" /><div className="p-3"><AdmissionCheck /></div></Card>
      </div>
      <div className="space-y-3">
        <Card>
          <CardHeader title="Admission policy" note="How ModelDock decides" />
          {!protection ? <div className="p-3"><Skeleton className="h-24" /></div> : (
            <ol className="list-decimal space-y-1 p-3 pl-7 text-xs">
              <li className="text-muted">Read current RAM and VRAM; unreadable values are flagged, never guessed.</li>
              <li className="text-muted">Add the estimates you supplied, marked as estimates.</li>
              {protection.admission_summary.map((l) => <li key={l}>{l}</li>)}
              <li className="text-muted">ModelDock never terminates other processes and never unloads models by itself.</li>
            </ol>
          )}
        </Card>
        <Card>
          <CardHeader title="Recent decisions and warnings" />
          {decisions.length === 0 ? <Empty title="No protection events yet" /> : (
            <ul className="divide-y divide-line/60">{decisions.map((e) => <li key={e.id} className="px-3 py-1.5 text-xs"><span className="font-medium">{e.type.replace("workload.", "").replace("resource.", "")}</span> <span className="text-muted">{e.message}</span></li>)}</ul>
          )}
        </Card>
      </div>
    </div>
  );
}

const NUM: { key: keyof Policy; label: string; step: string; min: string; max?: string }[] = [
  { key: "max_concurrent_workloads", label: "Concurrent workloads", step: "1", min: "1" },
  { key: "max_queue_length", label: "Queue length limit", step: "1", min: "0" },
  { key: "max_ram_percent", label: "RAM budget (%)", step: "1", min: "1", max: "100" },
  { key: "max_vram_percent", label: "VRAM budget (%)", step: "1", min: "1", max: "100" },
  { key: "warning_margin_percent", label: "Warning margin (%)", step: "1", min: "0", max: "50" },
];

export function PolicyDrawer({ open, onClose, policy, saved }: { open: boolean; onClose: () => void; policy?: Policy; saved: () => void }) {
  const [message, setMessage] = useState("");
  const [ok, setOk] = useState(false);
  const save = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const gib = (k: string) => (f.get(k) ? Math.round(Number(f.get(k)) * GIB) : null);
    const next = {
      ...policy, ...Object.fromEntries(NUM.map((n) => [n.key, Number(f.get(n.key))])),
      max_workload_ram_bytes: gib("ram_limit"), max_workload_vram_bytes: gib("vram_limit"),
      on_pressure: f.get("on_pressure"), queue_order: f.get("queue_order"), on_unknown_telemetry: f.get("on_unknown_telemetry"),
    };
    try { await send("/api/protection/policy", next, "PUT"); setOk(true); setMessage("Limits saved. They apply to the next admission check and are kept across restarts."); saved(); }
    catch (err) { setOk(false); setMessage((err as Error).message); }
  };
  return (
    <Drawer open={open} onClose={onClose} title="Protection limits" subtitle="Budgets and admission rules for managed workloads">
      {!policy ? <Skeleton className="h-40" /> : (
        <form key={JSON.stringify(policy)} onSubmit={save} className="space-y-3">
          {NUM.map((n) => (
            <label key={n.key} className="flex items-center justify-between gap-3 text-sm">{n.label}
              <Input name={n.key} type="number" step={n.step} min={n.min} max={n.max} required defaultValue={String(policy[n.key])} className="w-24 text-right" /></label>
          ))}
          <label className="flex items-center justify-between gap-3 text-sm">Per-workload RAM limit (GiB)
            <Input name="ram_limit" type="number" step="0.1" min="0" placeholder="None" defaultValue={policy.max_workload_ram_bytes ? (policy.max_workload_ram_bytes / GIB).toString() : ""} className="w-24 text-right" /></label>
          <label className="flex items-center justify-between gap-3 text-sm">Per-workload VRAM limit (GiB)
            <Input name="vram_limit" type="number" step="0.1" min="0" placeholder="None" defaultValue={policy.max_workload_vram_bytes ? (policy.max_workload_vram_bytes / GIB).toString() : ""} className="w-24 text-right" /></label>
          <label className="flex items-center justify-between gap-3 text-sm">When over budget
            <Select name="on_pressure" defaultValue={policy.on_pressure}><option value="queue">Queue work</option><option value="reject">Reject work</option></Select></label>
          <label className="flex items-center justify-between gap-3 text-sm">Queue order
            <Select name="queue_order" defaultValue={policy.queue_order}><option value="priority">Priority first</option><option value="fifo">Oldest first</option></Select></label>
          <label className="flex items-center justify-between gap-3 text-sm">Unmeasurable usage
            <Select name="on_unknown_telemetry" defaultValue={policy.on_unknown_telemetry}><option value="allow">Allow with warning</option><option value="reject">Reject</option></Select></label>
          <Button type="submit" variant="primary">Save limits</Button>
          {message && <p role="status" className={ok ? "text-sm text-ok" : "text-sm text-warn"}>{message}</p>}
        </form>
      )}
    </Drawer>
  );
}
