import { useCallback, useState } from "react";
import { useData, useLive, useTab, type Model, type Overview, type Protection, type Runtime, type Work } from "./lib/api";
import { useTheme } from "./lib/hooks";
import type { Selection } from "./lib/selection";
import { ActivityFeed } from "./sections/Activity";
import { AnalyticsSection } from "./sections/Analytics";
import { Header } from "./sections/Header";
import { InspectorDrawer } from "./sections/Inspectors";
import { ModelsTable } from "./sections/Models";
import { PolicyDrawer, ProtectionPanel, ProtectionSummary } from "./sections/Protection";
import { ResourcePanel } from "./sections/Resources";
import { RuntimesPanel } from "./sections/Runtimes";
import { SettingsDrawer } from "./sections/SettingsDrawer";
import { Summary } from "./sections/Summary";
import { WorkloadsTable } from "./sections/Workloads";

export function App() {
  const [light, toggleTheme] = useTheme();
  const [tab, setTab] = useTab();
  const { online, snapshot, history, events } = useLive();
  const tick = events[0]?.id ?? 0; // any new event refreshes the lists
  const overview = useData<Overview>("/api/overview", tick, 5000);
  const runtimes = useData<Runtime[]>("/api/runtimes", tick, 5000);
  const models = useData<{ models: Model[]; errors: Record<string, string> }>("/api/models", tick, 10000);
  const workloads = useData<Work[]>("/api/workloads", tick, 3000);
  const protection = useData<Protection>("/api/protection", tick, 5000);
  const [selection, select] = useState<Selection>();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [policyOpen, setPolicyOpen] = useState(false);
  const close = useCallback(() => select(undefined), []);
  const refresh = () => { models.reload(); workloads.reload(); runtimes.reload(); protection.reload(); overview.reload(); };
  const policy = protection.data?.policy;
  const processes = () => select({ kind: "processes" });
  const runtimePanel = <RuntimesPanel runtimes={runtimes.data} error={runtimes.error} reload={refresh} inspect={select} />;
  // A runtime that is simply not running is already shown in the runtimes panel.
  const quiet = new Set((runtimes.data ?? []).filter((r) => r.health?.state === "disconnected").map((r) => r.name));
  const modelErrors = Object.fromEntries(Object.entries(models.data?.errors ?? {}).filter(([k]) => !quiet.has(k)));
  const modelList = (compact: boolean) => <ModelsTable models={models.data?.models} errors={modelErrors} error={models.error} inspect={select} compact={compact} openTab={() => setTab("models")} />;
  const workList = (compact: boolean) => <WorkloadsTable workloads={workloads.data} error={workloads.error} inspect={select} compact={compact} openTab={() => setTab("workloads")} />;

  return (
    <div className="min-h-screen overflow-x-hidden text-sm">
      <Header overview={overview.data} online={online} tab={tab} setTab={setTab} light={light} toggleTheme={toggleTheme} openSettings={() => setSettingsOpen(true)} />
      <main className="mx-auto max-w-[88rem] space-y-3 p-4">
        {overview.data && !overview.data.storage_ok && <p role="alert" className="rounded-md border border-bad/40 bg-bad/10 px-3 py-2 text-bad">Local storage is unavailable. Workloads and history cannot be saved until it is fixed. Check permissions on {overview.data.environment.data_dir}.</p>}
        {overview.data?.recovered_database && <p role="status" className="rounded-md border border-warn/40 bg-warn/10 px-3 py-2 text-warn">A damaged database was set aside as {overview.data.recovered_database} and a new one was created. Your old file was kept.</p>}
        <Summary overview={overview.data} snapshot={snapshot} models={models.data?.models} policy={policy} openProcesses={processes} />
        {tab === "overview" && (
          <>
            <div className="grid items-start gap-3 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
              <ResourcePanel snapshot={snapshot} history={history} openProcesses={processes} />
              <ProtectionSummary protection={protection.data} openTab={() => setTab("protection")} configure={() => setPolicyOpen(true)} />
            </div>
            {runtimePanel}
            <div className="grid gap-3 lg:grid-cols-2">{modelList(true)}{workList(true)}</div>
            <ActivityFeed events={events} />
          </>
        )}
        {tab === "models" && <>{runtimePanel}{modelList(false)}</>}
        {tab === "workloads" && <>{workList(false)}<ActivityFeed events={events.filter((e) => e.type.startsWith("workload."))} limit={20} /></>}
        {tab === "analytics" && <AnalyticsSection tick={tick} />}
        {tab === "protection" && <ProtectionPanel protection={protection.data} events={events} configure={() => setPolicyOpen(true)} />}
      </main>
      <InspectorDrawer selection={selection} models={models.data?.models ?? []} workloads={workloads.data ?? []} snapshot={snapshot} tick={tick} close={close} open={select} changed={refresh} />
      <SettingsDrawer open={settingsOpen} onClose={() => setSettingsOpen(false)} changed={refresh} />
      <PolicyDrawer open={policyOpen} onClose={() => setPolicyOpen(false)} policy={policy} saved={refresh} />
    </div>
  );
}
