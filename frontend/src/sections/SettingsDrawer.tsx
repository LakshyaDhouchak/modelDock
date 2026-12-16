import { Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Button, Drawer, Input, Skeleton, Switch } from "../components/ui";
import { send, useData, type Settings } from "../lib/api";
import { stamp } from "../lib/format";

const PURGE = [
  { scope: "history", label: "Resource history", note: "Stored CPU, RAM and GPU readings" },
  { scope: "content", label: "Captured content", note: "Prompts and responses, if capture was ever on" },
  { scope: "workloads", label: "Finished workloads", note: "Workload records, logs and usage history" },
  { scope: "events", label: "Activity events", note: "The activity feed" },
] as const;

export function SettingsDrawer({ open, onClose, changed }: { open: boolean; onClose: () => void; changed: () => void }) {
  const { data, error, reload } = useData<Settings>(open ? "/api/settings" : null, open, 0);
  const [message, setMessage] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const apply = async (changes: object, note = "Saved.") => {
    setMessage("");
    try { await send("/api/settings", changes, "PUT"); setMessage(note); reload(); changed(); } catch (e) { setMessage((e as Error).message); }
  };
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    void apply({ monitoring_interval: Number(f.get("monitoring_interval")), persist_interval: Number(f.get("persist_interval")), history_retention_days: Number(f.get("history_retention_days")),
      event_retention: Number(f.get("event_retention")), process_limit: Number(f.get("process_limit")), environment_name: String(f.get("environment_name") ?? "") });
  };
  const purge = async (scope: string) => {
    if (confirm !== scope) return setConfirm(scope);
    setBusy(true);
    try { const r = await send<{ removed: number }>("/api/data/purge", { scope }); setMessage(`Deleted ${r?.removed ?? 0} stored item(s).`); reload(); changed(); } catch (e) { setMessage((e as Error).message); }
    setBusy(false); setConfirm("");
  };
  return (
    <Drawer open={open} onClose={onClose} title="Settings" subtitle="Everything stays on this machine">
      {!data ? (error ? <p role="alert" className="text-sm text-warn">{error}</p> : <Skeleton className="h-48" />) : (
        <>
          <form key={JSON.stringify([data.monitoring_interval, data.persist_interval, data.history_retention_days, data.event_retention, data.process_limit, data.environment_name])} onSubmit={submit} className="space-y-2.5">
            <h3 className="text-xs font-semibold text-muted">Monitoring</h3>
            <Row label="Polling interval (seconds)"><Input name="monitoring_interval" type="number" step="0.5" min="0.5" max="60" required defaultValue={data.monitoring_interval} className="w-24 text-right" /></Row>
            <Row label="Store a reading every (seconds)"><Input name="persist_interval" type="number" step="1" min="1" max="600" required defaultValue={data.persist_interval} className="w-24 text-right" /></Row>
            <Row label="Processes shown"><Input name="process_limit" type="number" min="1" max="100" required defaultValue={data.process_limit} className="w-24 text-right" /></Row>
            <Row label="Environment name"><Input name="environment_name" maxLength={64} placeholder="hostname" defaultValue={data.environment_name} className="w-40" /></Row>
            <h3 className="pt-2 text-xs font-semibold text-muted">Retention</h3>
            <Row label="Keep resource history (days)"><Input name="history_retention_days" type="number" min="1" max="365" required defaultValue={data.history_retention_days} className="w-24 text-right" /></Row>
            <Row label="Keep activity events (count)"><Input name="event_retention" type="number" min="100" max="1000000" required defaultValue={data.event_retention} className="w-28 text-right" /></Row>
            <Button type="submit" variant="primary">Save settings</Button>
          </form>
          <section className="space-y-2 border-t border-line pt-3">
            <h3 className="text-xs font-semibold text-muted">Privacy</h3>
            <div className="flex items-start gap-3">
              <Switch label="Capture prompts and responses" checked={data.capture_content} onCheckedChange={(v) => apply({ capture_content: v }, v ? "Content capture is on." : "Content capture is off.")} />
              <div className="text-sm"><p className="font-medium">Capture prompts and responses</p>
                <p className="text-xs text-muted">Off by default. When on, text your code passes to <code>session.record_content()</code> is stored locally with the workload, with obvious secrets redacted. Nothing is ever sent anywhere.</p></div>
            </div>
            <p className="text-xs text-muted">ModelDock sends no telemetry, needs no account and talks only to runtimes on this machine.</p>
          </section>
          <section className="space-y-2 border-t border-line pt-3">
            <h3 className="text-xs font-semibold text-muted">Stored data</h3>
            <p className="text-xs text-muted">{data.stored_samples} resource reading(s) stored{data.history_since ? ` since ${stamp(data.history_since)}` : ""}. Folder: <code className="break-all">{data.data_dir}</code></p>
            <ul className="space-y-1.5">{PURGE.map((p) => (
              <li key={p.scope} className="flex items-center gap-2 text-sm"><span className="min-w-0 flex-1"><span className="font-medium">{p.label}</span><span className="block text-xs text-muted">{p.note}</span></span>
                <Button size="sm" variant="danger" busy={busy && confirm === p.scope} onClick={() => purge(p.scope)} aria-label={`Delete ${p.label}`}><Trash2 size={12} />{confirm === p.scope ? "Confirm delete" : "Delete"}</Button></li>))}</ul>
          </section>
          <section className="border-t border-line pt-3 text-xs text-muted">
            <p>ModelDock {data.version} · listening on {data.host}:{data.port} (this machine only). Runtime endpoints are edited from each runtime’s inspector.</p>
          </section>
          {message && <p role="status" className="text-sm">{message}</p>}
        </>
      )}
    </Drawer>
  );
}
const Row = ({ label, children }: { label: string; children: React.ReactNode }) => <label className="flex items-center justify-between gap-3 text-sm">{label}{children}</label>;
