import { Activity as Pulse } from "lucide-react";
import { useMemo, useState } from "react";
import { ChartFrame, SERIES, TimeChart } from "../components/charts";
import { Button, Card, CardHeader, Empty, ErrorNote, Segmented, Skeleton, Table, Td, Th } from "../components/ui";
import { useData, type Snapshot, type Trends } from "../lib/api";
import { bytes, percent, stamp, UNAVAILABLE } from "../lib/format";

type Range = "live" | "1h" | "6h" | "24h" | "7d";
const RANGES = [{ value: "live", label: "Live" }, { value: "1h", label: "1h" }, { value: "6h", label: "6h" }, { value: "24h", label: "24h" }, { value: "7d", label: "7d" }] as const;

const pct = (v: number) => `${v.toFixed(0)}%`;

export function ResourcePanel({ snapshot, history, openProcesses }: { snapshot?: Snapshot; history: Snapshot[]; openProcesses: () => void }) {
  const [range, setRange] = useState<Range>("live");
  const trends = useData<Trends>(range === "live" ? null : `/api/resources/trends?range=${range}`, range, 30000);

  const rows = useMemo(() => {
    if (range === "live") {
      return history.map((s) => {
        const used = s.gpus.reduce((a, g) => a + (g.vram_used_bytes ?? 0), 0);
        const total = s.gpus.reduce((a, g) => a + (g.vram_total_bytes ?? 0), 0);
        const util = s.gpus.map((g) => g.percent).filter((v): v is number => v != null);
        return { t: new Date(s.timestamp).getTime(), cpu: s.cpu?.percent ?? null, ram: s.memory?.percent ?? null,
          gpu: util.length ? Math.max(...util) : null, vram: total ? (100 * used) / total : null };
      });
    }
    return (trends.data?.points ?? []).map((p) => ({
      t: p.ts * 1000, cpu: p.cpu, ram: p.ram_percent, gpu: p.gpu_percent,
      vram: p.vram_total ? (100 * (p.vram_used ?? 0)) / p.vram_total : null,
    }));
  }, [range, history, trends.data]);

  const hasGpuData = rows.some((r) => r.gpu != null || r.vram != null);
  const noGpu = snapshot && snapshot.gpus.length === 0;
  const long = range !== "live" && range !== "1h";
  const waiting = range === "live" ? rows.length < 2 : !trends.data;
  const none = range !== "live" && trends.data && rows.length === 0;
  const gap = (what: string) => (
    <Empty title={waiting ? "Collecting readings…" : none ? "No history stored for this period" : what} icon={<Pulse size={18} />}>
      {none ? "ModelDock stores readings only while it is running. Nothing is filled in for earlier periods." : undefined}
    </Empty>
  );
  const table = (keys: ("cpu" | "ram" | "gpu" | "vram")[]) => rows.map((r) => [new Date(r.t).toLocaleTimeString(), ...keys.map((k) => (r[k] == null ? UNAVAILABLE : `${r[k]!.toFixed(1)}%`))]);
  const cpu = snapshot?.cpu;
  return (
    <Card>
      <CardHeader title="Resource utilization" note={snapshot ? `Measured ${new Date(snapshot.timestamp).toLocaleTimeString()} · every ${snapshot.interval_seconds ?? "?"} s via ${snapshot.sources.join(", ") || "no source"}` : undefined}>
        <Segmented label="Time range" value={range} onChange={setRange} options={RANGES} />
      </CardHeader>
      {trends.error && <ErrorNote>{trends.error}</ErrorNote>}
      {snapshot && Object.entries(snapshot.errors).filter(([k]) => k !== "prime").map(([k, v]) => <ErrorNote key={k}>Telemetry for {k} is unavailable: {v}</ErrorNote>)}
      <div className="grid gap-4 p-3 lg:grid-cols-2">
        <ChartFrame title="CPU and system RAM" columns={["Time", "CPU", "RAM"]} rows={table(["cpu", "ram"])} empty={waiting || none ? gap("") : undefined}>
          <TimeChart data={rows} long={long} unit="%" series={[{ key: "cpu", label: "CPU", color: SERIES.cpu, format: pct }, { key: "ram", label: "RAM", color: SERIES.ram, format: pct }]} />
        </ChartFrame>
        <ChartFrame title="GPU and VRAM" columns={["Time", "GPU", "VRAM"]} rows={table(["gpu", "vram"])}
          empty={noGpu ? <Empty title={snapshot?.errors.gpu ? "GPU telemetry unavailable" : "No GPU detected"} icon={<Pulse size={18} />}>{snapshot?.errors.gpu ?? "ModelDock reads NVIDIA GPUs through NVML. CPU and RAM monitoring is unaffected."}</Empty> : waiting || none ? gap("") : !hasGpuData ? <Empty title="GPU readings unavailable for this period" /> : undefined}>
          <TimeChart data={rows} long={long} unit="%" series={[{ key: "gpu", label: "GPU", color: SERIES.gpu, format: pct }, { key: "vram", label: "VRAM", color: SERIES.vram, format: pct }]} />
        </ChartFrame>
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 border-t border-line px-3 py-2 text-xs sm:grid-cols-3 lg:grid-cols-6">
        <Fact k="CPU" v={cpu ? `${cpu.physical_cores ?? "?"} cores / ${cpu.logical_cores ?? "?"} threads` : UNAVAILABLE} sub={cpu?.name || undefined} />
        <Fact k="CPU temperature" v={cpu?.temperature_c != null ? `${cpu.temperature_c.toFixed(0)} °C` : UNAVAILABLE} />
        <Fact k="RAM available" v={snapshot?.memory ? bytes(snapshot.memory.available_bytes) : UNAVAILABLE} />
        <Fact k="Disk (data folder)" v={snapshot?.disk ? `${percent(snapshot.disk.percent)} used` : UNAVAILABLE} sub={snapshot?.disk ? `${bytes(snapshot.disk.free_bytes)} free` : undefined} />
        <Fact k="GPU temperature" v={snapshot?.gpus.some((g) => g.temperature_c != null) ? `${Math.max(...snapshot.gpus.map((g) => g.temperature_c ?? 0))} °C` : UNAVAILABLE} />
        <Fact k="Telemetry" v={snapshot ? stamp(snapshot.timestamp) : UNAVAILABLE} />
      </dl>
      <Processes snapshot={snapshot} openAll={openProcesses} />
    </Card>
  );
}

const Fact = ({ k, v, sub }: { k: string; v: string; sub?: string }) => (
  <div className="min-w-0"><dt className="text-muted">{k}</dt><dd className="truncate font-medium tabular-nums" title={sub ? `${v} — ${sub}` : v}>{v}</dd>{sub && <dd className="truncate text-muted">{sub}</dd>}</div>
);

function Processes({ snapshot, openAll }: { snapshot?: Snapshot; openAll: () => void }) {
  if (!snapshot) return <div className="p-3"><Skeleton className="h-16" /></div>;
  const top = snapshot.processes.slice(0, 5);
  return (
    <div className="border-t border-line">
      <div className="flex items-center px-3 py-1.5"><h3 className="text-xs font-medium">Top processes</h3><Button variant="ghost" size="sm" className="ml-auto" onClick={openAll}>View all</Button></div>
      <Table>
        <thead><tr><Th>Process</Th><Th>PID</Th><Th className="text-right">CPU</Th><Th className="text-right">RAM</Th><Th className="text-right">VRAM</Th></tr></thead>
        <tbody>{top.map((p) => (
          <tr key={p.pid}><Td className="max-w-48 truncate">{p.name}</Td><Td className="tabular-nums text-muted">{p.pid}</Td>
            <Td className="text-right tabular-nums">{p.cpu_percent == null ? "—" : `${p.cpu_percent.toFixed(0)}%`}</Td>
            <Td className="text-right tabular-nums">{bytes(p.rss_bytes)}</Td><Td className="text-right tabular-nums">{p.vram_bytes == null ? "—" : bytes(p.vram_bytes)}</Td></tr>
        ))}</tbody>
      </Table>
    </div>
  );
}
