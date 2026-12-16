import { useState, type ReactNode } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { clock } from "../lib/format";
import { cn } from "../lib/utils";
import { Segmented, Table, Td, Th } from "./ui";

/** Fixed series order; colour follows the entity, never its rank. */
export const SERIES = { cpu: "var(--c1)", ram: "var(--c2)", gpu: "var(--c3)", vram: "var(--c4)" } as const;

export type Series = { key: string; label: string; color: string; format?: (v: number) => string };
type Row = { t: number } & Record<string, number | null>;

const axisTime = (t: number) => new Date(t).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
const axisDay = (t: number) => new Date(t).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });

function Tip({ active, payload, label, series, long }: { active?: boolean; payload?: { dataKey: string; value: number | null }[]; label?: number; series: Series[]; long?: boolean }) {
  if (!active || !payload?.length || label == null) return null;
  return (
    <div className="rounded-md border border-line bg-surface2 px-2.5 py-1.5 text-xs shadow-md">
      <p className="mb-1 text-muted">{long ? axisDay(label) : clock(new Date(label).toISOString())}</p>
      {series.map((s) => {
        const v = payload.find((p) => p.dataKey === s.key)?.value;
        return (
          <p key={s.key} className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-sm" style={{ background: s.color }} aria-hidden />
            <span className="text-muted">{s.label}</span>
            <span className="ml-auto font-medium tabular-nums">{v == null ? "Unavailable" : (s.format ? s.format(v) : v.toFixed(1))}</span>
          </p>
        );
      })}
    </div>
  );
}

/** Line chart with crosshair tooltip. Gaps stay gaps: missing readings are never drawn as zero. */
export function TimeChart({ data, series, domain = [0, 100], unit = "%", height = 150, long = false, area = false }: { data: Row[]; series: Series[]; domain?: [number | "auto", number | "auto"]; unit?: string; height?: number; long?: boolean; area?: boolean }) {
  const Chart = area ? AreaChart : LineChart;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <Chart data={data} margin={{ top: 6, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid vertical={false} strokeDasharray="2 4" />
        <XAxis dataKey="t" type="number" scale="time" domain={["dataMin", "dataMax"]} tickFormatter={long ? axisDay : axisTime} tickLine={false} axisLine={false} minTickGap={48} />
        <YAxis domain={domain} tickFormatter={(v) => `${v}${unit}`} tickLine={false} axisLine={false} width={44} allowDecimals={false} />
        <Tooltip content={<Tip series={series} long={long} />} cursor={{ stroke: "var(--muted)", strokeDasharray: "3 3" }} isAnimationActive={false} />
        {series.length > 1 && <Legend iconType="plainline" wrapperStyle={{ fontSize: 11, paddingTop: 4 }} />}
        {series.map((s) => area
          ? <Area key={s.key} dataKey={s.key} name={s.label} stroke={s.color} fill={s.color} fillOpacity={0.12} strokeWidth={2} dot={false} isAnimationActive={false} connectNulls={false} />
          : <Line key={s.key} dataKey={s.key} name={s.label} stroke={s.color} strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--surface)" }} isAnimationActive={false} connectNulls={false} />)}
      </Chart>
    </ResponsiveContainer>
  );
}

export type BarRow = { label: string } & Record<string, string | number>;
export function BarsChart({ data, series, height = 150, stacked = false }: { data: BarRow[]; series: Series[]; height?: number; stacked?: boolean }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 6, right: 8, bottom: 0, left: 0 }} barCategoryGap="22%">
        <CartesianGrid vertical={false} strokeDasharray="2 4" />
        <XAxis dataKey="label" tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={16} />
        <YAxis allowDecimals={false} tickLine={false} axisLine={false} width={40} />
        <Tooltip content={({ active, payload, label }) => active && payload?.length ? (
          <div className="rounded-md border border-line bg-surface2 px-2.5 py-1.5 text-xs shadow-md">
            <p className="mb-1 text-muted">{label}</p>
            {series.map((s) => <p key={s.key} className="flex items-center gap-2"><span className="h-2 w-2 rounded-sm" style={{ background: s.color }} aria-hidden /><span className="text-muted">{s.label}</span><span className="ml-auto font-medium tabular-nums">{String(payload.find((p) => p.dataKey === s.key)?.value ?? 0)}</span></p>)}
          </div>) : null} cursor={{ fill: "var(--surface2)" }} isAnimationActive={false} />
        {series.length > 1 && <Legend iconType="square" wrapperStyle={{ fontSize: 11, paddingTop: 4 }} />}
        {series.map((s) => <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} stackId={stacked ? "s" : undefined} radius={stacked ? 0 : [3, 3, 0, 0]} stroke="var(--surface)" strokeWidth={stacked ? 2 : 0} isAnimationActive={false} />)}
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Wraps a chart with a Chart/Table switch so every figure has a text alternative. */
export function ChartFrame({ title, hint, children, columns, rows, empty }: { title: string; hint?: ReactNode; children: ReactNode; columns: string[]; rows: (string | number)[][]; empty?: ReactNode }) {
  const [view, setView] = useState<"chart" | "table">("chart");
  return (
    <figure className="min-w-0 space-y-1">
      <figcaption className="flex items-center gap-2">
        <span className="text-xs font-medium">{title}</span>{hint && <span className="text-xs text-muted">{hint}</span>}
        {!empty && <span className="ml-auto"><Segmented label={`${title} view`} value={view} onChange={setView} options={[{ value: "chart", label: "Chart" }, { value: "table", label: "Table" }]} /></span>}
      </figcaption>
      {empty ?? (view === "chart" ? children : (
        <div className="max-h-40 overflow-y-auto rounded border border-line">
          <Table><thead><tr>{columns.map((c) => <Th key={c}>{c}</Th>)}</tr></thead>
            <tbody>{rows.slice(-60).map((r, i) => <tr key={i}>{r.map((c, j) => <Td key={j} className="tabular-nums">{c}</Td>)}</tr>)}</tbody></Table>
        </div>
      ))}
    </figure>
  );
}

/** Horizontal share bars for usage breakdowns. */
export function ShareBars({ rows, label }: { rows: { name: string; value: number; detail?: string }[]; label: string }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul aria-label={label} className="space-y-1.5">
      {rows.map((r) => (
        <li key={r.name} className="grid grid-cols-[minmax(0,9rem)_1fr_auto] items-center gap-2 text-xs">
          <span className="truncate" title={r.name}>{r.name}</span>
          <span className="h-2 rounded-sm bg-surface2"><span className={cn("block h-full rounded-sm")} style={{ width: `${(r.value / max) * 100}%`, background: "var(--c1)" }} /></span>
          <span className="tabular-nums text-muted">{r.detail ?? r.value}</span>
        </li>
      ))}
    </ul>
  );
}
