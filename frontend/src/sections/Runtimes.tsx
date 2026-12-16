import { PlugZap, RefreshCw, Search, Unplug, Zap } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, CardHeader, Empty, ErrorNote, Skeleton, Table, Td, Th } from "../components/ui";
import { send, type ConnectionTest, type Runtime } from "../lib/api";
import { ago } from "../lib/format";
import { useNow } from "../lib/hooks";
import type { Selection } from "../lib/selection";

const TONE = { connected: "ok", disconnected: "neutral", error: "bad" } as const;

export function RuntimesPanel({ runtimes, error, reload, inspect }: { runtimes?: Runtime[]; error: string; reload: () => void; inspect: (s: Selection) => void }) {
  const [busy, setBusy] = useState("");
  const [failed, setFailed] = useState("");
  const [tests, setTests] = useState<Record<string, ConnectionTest>>({});
  const now = useNow(5000);
  const act = async (name: string, action: "connect" | "disconnect" | "reconnect" | "test") => {
    setBusy(`${name}:${action}`); setFailed("");
    try {
      const result = await send<ConnectionTest | undefined>(`/api/runtimes/${encodeURIComponent(name)}/${action}`);
      if (action === "test" && result) setTests((t) => ({ ...t, [name]: result }));
      reload();
    } catch (e) { setFailed((e as Error).message); }
    setBusy("");
  };
  const none = runtimes && runtimes.every((r) => !r.enabled || r.health?.state !== "connected");
  return (
    <Card>
      <CardHeader title="Runtimes" icon={<PlugZap size={14} />} note={runtimes ? `${runtimes.filter((r) => r.health?.state === "connected").length} of ${runtimes.length} connected` : undefined} />
      {(error || failed) && <ErrorNote>{failed || error}</ErrorNote>}
      {!runtimes ? <div className="space-y-2 p-3"><Skeleton className="h-8" /><Skeleton className="h-8" /><Skeleton className="h-8" /></div> : (
        <>
          {none && (
            <div className="border-b border-line bg-surface2/50 px-3 py-2 text-xs text-muted">
              <strong className="text-ink">No runtime is connected.</strong> Start one you already use — Ollama (<code>ollama serve</code>), LM Studio (turn on its local server),
              llama.cpp (<code>llama-server</code>) or vLLM — and it appears here within a few seconds. ModelDock only connects to runtimes on this machine.
            </div>
          )}
          <Table>
            <thead><tr><Th>Runtime</Th><Th>Status</Th><Th>Version</Th><Th>Endpoint</Th><Th className="text-right">Models</Th><Th>Checked</Th><Th><span className="sr-only">Actions</span></Th></tr></thead>
            <tbody>
              {runtimes.map((r) => {
                const test = tests[r.name];
                const state = !r.enabled ? null : r.health?.state ?? null;
                return (
                  <tr key={r.name} className="align-top">
                    <Td><span className="font-medium">{r.name}</span><span className="block text-xs text-muted">{r.description}</span></Td>
                    <Td>
                      {!r.enabled ? <Badge>Turned off</Badge> : state ? <Badge tone={TONE[state]}>{state[0].toUpperCase() + state.slice(1)}</Badge> : <Badge>Checking</Badge>}
                      {r.enabled && r.health?.error && <span className="mt-1 block max-w-64 break-words text-xs text-warn" title={r.health.error}>{r.health.error}</span>}
                      {r.activity?.active_requests ? <span className="mt-1 block text-xs text-muted">{r.activity.active_requests} request(s) in flight</span> : null}
                      {test && <span role="status" className={`mt-1 block text-xs ${test.ok ? "text-ok" : "text-warn"}`}>Test: {test.ok ? `OK in ${test.latency_ms?.toFixed(0)} ms, ${test.model_count ?? 0} model(s)` : test.error ?? test.state}</span>}
                    </Td>
                    <Td className="text-muted">{r.health?.version ?? "—"}</Td>
                    <Td className="max-w-44 truncate text-muted" title={r.endpoint ?? ""}>{r.endpoint ?? "In-process"}</Td>
                    <Td className="text-right tabular-nums">{r.model_count ?? "—"}</Td>
                    <Td className="whitespace-nowrap text-muted">{r.enabled ? ago(r.health?.checked_at, now) : "—"}</Td>
                    <Td>
                      <div className="flex justify-end gap-1">
                        {r.enabled
                          ? <Button size="sm" busy={busy === `${r.name}:disconnect`} onClick={() => act(r.name, "disconnect")} aria-label={`Disconnect ${r.name}`}><Unplug size={12} />Disconnect</Button>
                          : <Button size="sm" variant="primary" busy={busy === `${r.name}:connect`} onClick={() => act(r.name, "connect")} aria-label={`Connect ${r.name}`}>Connect</Button>}
                        <Button size="sm" variant="ghost" busy={busy === `${r.name}:reconnect`} disabled={!r.enabled} onClick={() => act(r.name, "reconnect")} aria-label={`Reconnect ${r.name}`}><RefreshCw size={12} /></Button>
                        <Button size="sm" variant="ghost" busy={busy === `${r.name}:test`} onClick={() => act(r.name, "test")} aria-label={`Test connection to ${r.name}`}><Zap size={12} /></Button>
                        <Button size="sm" variant="ghost" onClick={() => inspect({ kind: "runtime", name: r.name })} aria-label={`Inspect ${r.name} capabilities`}><Search size={12} /></Button>
                      </div>
                    </Td>
                  </tr>
                );
              })}
            </tbody>
          </Table>
          {runtimes.length === 0 && <Empty title="No runtime adapters registered" />}
        </>
      )}
    </Card>
  );
}
