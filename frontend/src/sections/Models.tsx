import { Box, Eye, Layers, Power } from "lucide-react";
import { useMemo, useState } from "react";
import { Badge, Button, Card, CardHeader, Empty, ErrorNote, Input, Select, Skeleton, Table, Td, Th } from "../components/ui";
import type { Model } from "../lib/api";
import { ago, bytes } from "../lib/format";
import type { Selection } from "../lib/selection";

export function memoryOf(m: Model): string {
  if (m.loaded === false) return "—";
  const parts = [m.memory_bytes != null && `RAM ${bytes(m.memory_bytes)}`, m.vram_bytes != null && `VRAM ${bytes(m.vram_bytes)}`].filter(Boolean);
  return parts.length ? parts.join(" · ") : m.loaded ? "Not reported" : "—";
}

export function ModelsTable({ models, errors, error, inspect, compact = false, openTab }: {
  models?: Model[]; errors: Record<string, string>; error: string; inspect: (s: Selection) => void; compact?: boolean; openTab?: () => void;
}) {
  const [search, setSearch] = useState("");
  const [runtime, setRuntime] = useState("");
  const [state, setState] = useState<"" | "loaded" | "unloaded">("");
  const runtimes = useMemo(() => [...new Set((models ?? []).map((m) => m.runtime))], [models]);
  let shown = (models ?? []).filter((m) =>
    m.name.toLowerCase().includes(search.toLowerCase()) && (!runtime || m.runtime === runtime)
    && (!state || (state === "loaded") === !!m.loaded));
  shown = [...shown].sort((a, b) => Number(!!b.loaded) - Number(!!a.loaded) || a.name.localeCompare(b.name));
  if (compact) shown = shown.slice(0, 6);
  const problems = Object.entries(errors);
  return (
    <Card>
      <CardHeader title="Models" icon={<Box size={14} />} note={models ? `${models.filter((m) => m.loaded).length} loaded of ${models.length}` : undefined}>
        {compact ? openTab && <Button size="sm" variant="ghost" onClick={openTab}>All models</Button> : (
          <>
            <Input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search models" aria-label="Search models" className="w-44" />
            <Select value={runtime} onChange={(e) => setRuntime(e.target.value)} aria-label="Filter by runtime"><option value="">All runtimes</option>{runtimes.map((r) => <option key={r}>{r}</option>)}</Select>
            <Select value={state} onChange={(e) => setState(e.target.value as typeof state)} aria-label="Filter by state"><option value="">Any state</option><option value="loaded">Loaded</option><option value="unloaded">Not loaded</option></Select>
          </>
        )}
      </CardHeader>
      {error && <ErrorNote>{error}</ErrorNote>}
      {problems.map(([k, v]) => <ErrorNote key={k}>{v.startsWith(k) ? v : `${k}: ${v}`}</ErrorNote>)}
      {!models ? <div className="space-y-2 p-3"><Skeleton className="h-8" /><Skeleton className="h-8" /></div> : shown.length === 0 ? (
        <Empty title={models.length ? "No models match your filters" : "No models found"} icon={<Layers size={18} />}>
          {models.length ? "Clear the search or filters to see every model." : "Connect a runtime such as Ollama, LM Studio, llama.cpp or vLLM. ModelDock lists the models those runtimes report and never invents any."}
        </Empty>
      ) : (
        <Table>
          <thead><tr><Th>Model</Th><Th>Runtime</Th>{!compact && <><Th>Parameters</Th><Th>Quantization</Th></>}<Th>State</Th><Th>Memory</Th><Th className="text-right">Workloads</Th>{!compact && <Th>Last used</Th>}<Th><span className="sr-only">Actions</span></Th></tr></thead>
          <tbody>{shown.map((m) => (
            <tr key={`${m.runtime}/${m.name}`} className="hover:bg-surface2/40">
              <Td className="max-w-56 truncate font-medium" title={m.name}>{m.name}</Td>
              <Td className="text-muted">{m.runtime}</Td>
              {!compact && <><Td className="tabular-nums text-muted">{m.parameter_size ?? "—"}</Td><Td className="text-muted">{m.quantization ?? "—"}</Td></>}
              <Td>{m.loaded == null ? <Badge>Unknown</Badge> : m.loaded ? <Badge tone="ok">Loaded</Badge> : <Badge>Not loaded</Badge>}</Td>
              <Td className="whitespace-nowrap text-xs tabular-nums text-muted">{memoryOf(m)}</Td>
              <Td className="text-right tabular-nums">{m.active_workloads}</Td>
              {!compact && <Td className="whitespace-nowrap text-muted" title="Latest managed workload, or last seen loaded by ModelDock">{ago(m.last_used_at ?? m.last_seen_loaded)}</Td>}
              <Td><div className="flex justify-end gap-1">
                <Button size="sm" variant="ghost" onClick={() => inspect({ kind: "model", runtime: m.runtime, name: m.name })} aria-label={`Inspect ${m.name}`}><Eye size={12} />{compact ? "" : "Inspect"}</Button>
                {!compact && (m.operations.includes("load_model") && !m.loaded || m.operations.includes("unload_model") && m.loaded) && (
                  <Button size="sm" variant="ghost" onClick={() => inspect({ kind: "model", runtime: m.runtime, name: m.name })} aria-label={`${m.loaded ? "Unload" : "Load"} ${m.name}`}><Power size={12} />{m.loaded ? "Unload" : "Load"}</Button>)}
              </div></Td>
            </tr>
          ))}</tbody>
        </Table>
      )}
    </Card>
  );
}
