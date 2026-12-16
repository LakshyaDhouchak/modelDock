import { Box, Moon, Settings as Gear, Sun } from "lucide-react";
import { ago } from "../lib/format";
import { useNow } from "../lib/hooks";
import { TABS, type Overview, type Tab } from "../lib/api";
import { cn } from "../lib/utils";
import { Badge, Button, Hint } from "../components/ui";

const TONE = { healthy: "ok", attention: "warn", critical: "bad", starting: "neutral" } as const;
const LABEL = { healthy: "Healthy", attention: "Needs attention", critical: "Critical", starting: "Starting" } as const;

export function Header({ overview, online, tab, setTab, light, toggleTheme, openSettings }: {
  overview?: Overview; online: boolean; tab: Tab; setTab: (t: Tab) => void; light: boolean; toggleTheme: () => void; openSettings: () => void;
}) {
  const now = useNow();
  const status = overview?.status ?? "starting";
  const counts = overview?.counts;
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface/95 backdrop-blur-0">
      <div className="mx-auto flex max-w-[88rem] flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2">
        <div className="flex items-center gap-2">
          <span className="grid h-6 w-6 place-items-center rounded-md bg-accent text-white" aria-hidden><Box size={14} /></span>
          <strong className="text-sm tracking-tight">ModelDock</strong>
          {overview && <span className="hidden text-xs text-muted sm:inline" title={overview.environment.platform}>{overview.environment.name} · Python {overview.environment.python}</span>}
        </div>
        <nav aria-label="Sections" className="order-last flex w-full gap-0.5 overflow-x-auto sm:order-none sm:w-auto">
          {TABS.map((t) => (
            <button key={t} onClick={() => setTab(t)} aria-current={tab === t ? "page" : undefined}
              className={cn("h-8 cursor-pointer rounded-md px-3 text-sm font-medium capitalize", tab === t ? "bg-surface2 text-ink" : "text-muted hover:text-ink")}>{t}</button>
          ))}
        </nav>
        <div className="ml-auto flex flex-wrap items-center gap-2 text-xs">
          <Hint text={overview?.reasons.join(". ") || "All systems normal"}><span><Badge tone={TONE[status]}>{LABEL[status]}</Badge></span></Hint>
          <span className="hidden text-muted md:inline">
            {counts ? `${counts.runtimes_connected}/${counts.runtimes_total} runtimes` : "Checking runtimes"}
          </span>
          <span role="status" className={cn("flex items-center gap-1.5", online ? "text-muted" : "text-warn")} title={online ? "Receiving live updates" : "Reconnecting; values may be out of date"}>
            <span className={cn("h-1.5 w-1.5 rounded-full", online ? "bg-ok" : "bg-warn")} aria-hidden />
            {online ? "Live" : "Disconnected. Retrying…"}
          </span>
          <span className="hidden text-muted lg:inline">Telemetry {ago(overview?.telemetry.last_sample_at, now)}</span>
          <Button variant="ghost" size="icon" onClick={toggleTheme} aria-label="Toggle theme">{light ? <Moon size={15} /> : <Sun size={15} />}</Button>
          <Button variant="ghost" size="icon" onClick={openSettings} aria-label="Settings"><Gear size={15} /></Button>
        </div>
      </div>
    </header>
  );
}
