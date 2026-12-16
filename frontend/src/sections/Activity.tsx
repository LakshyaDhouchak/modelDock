import { AlertTriangle, CheckCircle2, Circle, Cog, Play, Plug, PlugZap, XCircle } from "lucide-react";
import type { ReactNode } from "react";
import { Card, CardHeader, Empty } from "../components/ui";
import type { Event } from "../lib/api";
import { clock } from "../lib/format";

function icon(type: string): [ReactNode, string] {
  if (type.startsWith("resource.warning") || type === "workload.rejected" || type.endsWith("failed") && type.startsWith("model")) return [<AlertTriangle size={13} />, "text-warn"];
  if (type === "workload.failed" || type === "runtime.disconnected" || type === "storage.recovered" || type === "config.invalid") return [<XCircle size={13} />, "text-bad"];
  if (type === "workload.completed" || type === "runtime.connected" || type === "resource.recovered" || type === "model.loaded") return [<CheckCircle2 size={13} />, "text-ok"];
  if (type.startsWith("workload.")) return [<Play size={13} />, "text-accent-ink"];
  if (type.startsWith("runtime.")) return [type.endsWith("disabled") ? <Plug size={13} /> : <PlugZap size={13} />, "text-muted"];
  if (type.startsWith("config.") || type.startsWith("data.")) return [<Cog size={13} />, "text-muted"];
  return [<Circle size={13} />, "text-muted"];
}

const LABEL: Record<string, string> = {
  "runtime.connected": "Runtime connected", "runtime.disconnected": "Runtime disconnected", "runtime.enabled": "Runtime turned on", "runtime.disabled": "Runtime turned off",
  "model.loaded": "Model loaded", "model.unloaded": "Model unloaded", "workload.started": "Workload started", "workload.completed": "Workload completed",
  "workload.failed": "Workload failed", "workload.queued": "Workload queued", "workload.cancelled": "Workload cancelled", "workload.rejected": "Workload rejected",
  "resource.warning": "Resource warning", "resource.recovered": "Resource recovered", "config.changed": "Configuration changed",
};

export function ActivityFeed({ events, limit = 12 }: { events: Event[]; limit?: number }) {
  return (
    <Card>
      <CardHeader title="Recent activity" note={events.length ? `${events.length} recent` : undefined} />
      {events.length === 0 ? <Empty title="No activity yet">Events appear here as runtimes connect, models load and workloads run.</Empty> : (
        <ol className="max-h-80 divide-y divide-line/60 overflow-y-auto">
          {events.slice(0, limit).map((e) => {
            const [glyph, tone] = icon(e.type);
            return (
              <li key={e.id} className="flex items-start gap-2 px-3 py-1.5 text-sm">
                <span className={`mt-0.5 ${tone}`} aria-hidden>{glyph}</span>
                <span className="min-w-0 flex-1"><span className="font-medium">{LABEL[e.type] ?? e.type}</span> <span className="break-words text-muted">{e.message}</span></span>
                <time dateTime={e.created_at} className="shrink-0 text-xs tabular-nums text-muted">{clock(e.created_at)}</time>
              </li>
            );
          })}
        </ol>
      )}
    </Card>
  );
}
