import { Activity, Box, Cpu, Gauge, HardDrive, MemoryStick, Server } from "lucide-react";
import type { ReactNode } from "react";
import { bytes, percent, UNAVAILABLE } from "../lib/format";
import type { Model, Overview, Policy, Snapshot } from "../lib/api";
import { cn } from "../lib/utils";
import { Meter } from "../components/ui";

function Card({ label, icon, value, detail, pct, budget, onClick }: { label: string; icon: ReactNode; value: string; detail?: string; pct?: number | null; budget?: number; onClick?: () => void }) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag onClick={onClick} className={cn("min-w-0 rounded-lg border border-line bg-surface p-3 text-left", onClick && "cursor-pointer hover:border-accent/60")}>
      <span className="flex items-center gap-1.5 text-xs text-muted"><span aria-hidden>{icon}</span>{label}</span>
      <strong className={cn("mt-1 block text-xl font-semibold tabular-nums leading-tight", value === UNAVAILABLE && "text-base text-muted")}>{value}</strong>
      <span className="mt-1 block truncate text-xs text-muted">{detail ?? " "}</span>
      {pct !== undefined && <span className="mt-1.5 block"><Meter percent={pct} budget={budget} /></span>}
    </Tag>
  );
}

export function Summary({ overview, snapshot, models, policy, openProcesses }: { overview?: Overview; snapshot?: Snapshot; models?: Model[]; policy?: Policy; openProcesses: () => void }) {
  const gpus = snapshot?.gpus ?? [];
  const util = gpus.map((g) => g.percent).filter((v): v is number => v != null);
  const used = gpus.reduce((a, g) => a + (g.vram_used_bytes ?? 0), 0);
  const total = gpus.reduce((a, g) => a + (g.vram_total_bytes ?? 0), 0);
  const haveVram = gpus.some((g) => g.vram_used_bytes != null && g.vram_total_bytes);
  const vramPct = haveVram && total ? (100 * used) / total : null;
  const noGpu = gpus.length === 0 ? (snapshot?.errors.gpu ? "No GPU telemetry" : "No GPU detected") : undefined;
  const ram = snapshot?.memory;
  const c = overview?.counts;
  const loaded = models?.filter((m) => m.loaded).length;
  return (
    <section aria-label="System summary" className="grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-7">
      <Card label="Active workloads" icon={<Activity size={13} />} value={c ? String(c.running_workloads) : UNAVAILABLE}
        detail={c ? `${c.queued_workloads} queued · ${c.detected_workloads} detected` : undefined} />
      <Card label="Loaded models" icon={<Box size={13} />} value={loaded == null ? UNAVAILABLE : String(loaded)} detail={models ? `${models.length} available` : undefined} />
      <Card label="Connected runtimes" icon={<Server size={13} />} value={c ? `${c.runtimes_connected}/${c.runtimes_total}` : UNAVAILABLE}
        detail={c?.runtimes_failing ? `${c.runtimes_failing} failing` : undefined} />
      <Card label="GPU utilization" icon={<Gauge size={13} />} value={util.length ? percent(Math.max(...util)) : UNAVAILABLE}
        detail={noGpu ?? (gpus.length && !util.length ? "Utilization not reported" : gpus[0]?.name ?? undefined)} pct={util.length ? Math.max(...util) : undefined} />
      <Card label="VRAM" icon={<HardDrive size={13} />} value={vramPct == null ? UNAVAILABLE : percent(vramPct)}
        detail={noGpu ?? (haveVram ? `${bytes(used)} of ${bytes(total)}` : undefined)} pct={vramPct ?? undefined} budget={policy?.max_vram_percent} onClick={openProcesses} />
      <Card label="System RAM" icon={<MemoryStick size={13} />} value={ram ? percent(ram.percent) : UNAVAILABLE}
        detail={ram ? `${bytes(ram.total_bytes - ram.available_bytes)} of ${bytes(ram.total_bytes)}` : snapshot?.errors.memory} pct={ram?.percent} budget={policy?.max_ram_percent} onClick={openProcesses} />
      <Card label="CPU" icon={<Cpu size={13} />} value={snapshot?.cpu?.percent != null ? percent(snapshot.cpu.percent) : UNAVAILABLE}
        detail={snapshot?.cpu?.logical_cores ? `${snapshot.cpu.logical_cores} logical cores` : undefined} pct={snapshot?.cpu?.percent} onClick={openProcesses} />
    </section>
  );
}
