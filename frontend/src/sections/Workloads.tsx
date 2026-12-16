import { Activity, Eye } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, CardHeader, Empty, ErrorNote, Segmented, Select, Skeleton, Table, Td, Th } from "../components/ui";
import type { Origin, Status, Work } from "../lib/api";
import { bytes, seconds } from "../lib/format";
import type { Selection } from "../lib/selection";

export const STATUS_TONE = { running: "accent", queued: "warn", completed: "ok", failed: "bad", cancelled: "neutral" } as const;
const ORIGIN_LABEL: Record<Origin, string> = { managed: "ModelDock", external: "Detected", unknown: "Unknown process" };
const ORIGIN_HINT: Record<Origin, string> = {
  managed: "Started through ModelDock. It can be queued, limited and cancelled.",
  external: "Seen from outside ModelDock. Shown for visibility only; ModelDock cannot control it.",
  unknown: "A process using GPU memory that ModelDock cannot identify. It cannot be controlled.",
};

export function OriginBadge({ origin }: { origin: Origin }) {
  return <span title={ORIGIN_HINT[origin]}><Badge tone={origin === "managed" ? "accent" : origin === "external" ? "neutral" : "warn"} icon={false}>{ORIGIN_LABEL[origin]}</Badge></span>;
}

const rank = (w: Work) => (w.status === "running" ? 0 : w.status === "queued" ? 1 : 2);
const pct = (v: number | null | undefined) => (v == null ? "—" : `${v.toFixed(0)}%`);

export function WorkloadsTable({ workloads, error, inspect, compact = false, openTab }: {
  workloads?: Work[]; error: string; inspect: (s: Selection) => void; compact?: boolean; openTab?: () => void;
}) {
  const [origin, setOrigin] = useState<"all" | Origin>("all");
  const [status, setStatus] = useState<"" | Status>("");
  let rows = [...(workloads ?? [])].reverse().sort((a, b) => rank(a) - rank(b));
  const counts = (s: Status) => (workloads ?? []).filter((w) => w.status === s).length;
  if (compact) rows = rows.filter((w) => w.status === "running" || w.status === "queued").slice(0, 8);
  else rows = rows.filter((w) => (origin === "all" || w.origin === origin) && (!status || w.status === status)).slice(0, 200);
  return (
    <Card>
      <CardHeader title={compact ? "Active workloads" : "Workloads"} icon={<Activity size={14} />}
        note={workloads ? (["running", "queued", "completed", "failed", "cancelled"] as Status[]).map((s) => `${counts(s)} ${s}`).join(" · ") : undefined}>
        {compact ? openTab && <Button size="sm" variant="ghost" onClick={openTab}>All workloads</Button> : (
          <>
            <Segmented label="Origin" value={origin} onChange={setOrigin} options={[{ value: "all", label: "All" }, { value: "managed", label: "ModelDock" }, { value: "external", label: "Detected" }, { value: "unknown", label: "Unknown" }]} />
            <Select value={status} onChange={(e) => setStatus(e.target.value as Status | "")} aria-label="Filter by status"><option value="">Any status</option>{["running", "queued", "completed", "failed", "cancelled"].map((s) => <option key={s}>{s}</option>)}</Select>
          </>
        )}
      </CardHeader>
      {error && <ErrorNote>{error}</ErrorNote>}
      {!workloads ? <div className="space-y-2 p-3"><Skeleton className="h-8" /><Skeleton className="h-8" /></div> : rows.length === 0 ? (
        <Empty title={compact ? "Nothing is running" : "No workloads match"} icon={<Activity size={18} />}>
          {workloads.length === 0 ? <>Wrap your code with <code>dock.workload("name")</code> to queue, limit and track it. Runs started elsewhere appear here as <em>Detected</em> when a runtime reports them; ModelDock never controls those.</> : compact ? "Queued and running workloads appear here." : "Change the filters to see other workloads."}
        </Empty>
      ) : (
        <Table>
          <thead><tr><Th>ID</Th><Th>Name</Th>{!compact && <Th>Origin</Th>}<Th>Model</Th><Th>Runtime</Th><Th>Status</Th>{!compact && <Th className="text-right">Priority</Th>}<Th className="text-right">Duration</Th>
            <Th className="text-right">CPU</Th><Th className="text-right">RAM</Th>{!compact && <><Th className="text-right">GPU</Th><Th className="text-right">VRAM</Th></>}<Th><span className="sr-only">Inspect</span></Th></tr></thead>
          <tbody>{rows.map((w) => (
            <tr key={w.id} className="cursor-pointer hover:bg-surface2/40" onClick={() => inspect({ kind: "work", id: w.id })}>
              <Td className="font-mono text-xs text-muted">{w.origin === "managed" ? w.id.slice(0, 8) : w.id.split(":").slice(1).join(":") || "—"}</Td>
              <Td className="max-w-48 truncate font-medium" title={w.name}>{w.name}</Td>
              {!compact && <Td><OriginBadge origin={w.origin} /></Td>}
              <Td className="max-w-40 truncate text-muted">{w.model ?? "—"}</Td><Td className="text-muted">{w.runtime ?? "—"}</Td>
              <Td><Badge tone={STATUS_TONE[w.status]}>{w.status}</Badge></Td>
              {!compact && <Td className="text-right tabular-nums">{w.origin === "managed" ? w.priority : "—"}</Td>}
              <Td className="text-right tabular-nums">{seconds(w.duration_seconds)}</Td>
              <Td className="text-right tabular-nums">{pct(w.usage?.cpu_percent)}</Td>
              <Td className="text-right tabular-nums">{w.usage?.rss_bytes != null ? bytes(w.usage.rss_bytes) : "—"}</Td>
              {!compact && <><Td className="text-right tabular-nums">{pct(w.usage?.gpu_percent)}</Td><Td className="text-right tabular-nums">{w.usage?.vram_bytes != null ? bytes(w.usage.vram_bytes) : "—"}</Td></>}
              <Td><Button size="sm" variant="ghost" aria-label={`Inspect ${w.name}`}><Eye size={12} /></Button></Td>
            </tr>
          ))}</tbody>
        </Table>
      )}
      {!compact && workloads && workloads.length > 0 && <p className="border-t border-line px-3 py-1.5 text-xs text-muted">CPU, RAM, GPU and VRAM are measured for the process that owns each workload and show only while it runs. “—” means not measured.</p>}
    </Card>
  );
}
