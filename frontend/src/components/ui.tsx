import * as Dialog from "@radix-ui/react-dialog";
import * as SwitchPrimitive from "@radix-ui/react-switch";
import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import { cva, type VariantProps } from "class-variance-authority";
import { AlertTriangle, CheckCircle2, CircleSlash, Info, Loader2, X, XCircle } from "lucide-react";
import { forwardRef, type ButtonHTMLAttributes, type HTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TdHTMLAttributes, type ThHTMLAttributes } from "react";
import { cn } from "../lib/utils";

const button = cva(
  "inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md border text-sm font-medium transition-colors disabled:pointer-events-none disabled:opacity-50 cursor-pointer",
  {
    variants: {
      variant: {
        primary: "border-accent bg-accent text-white hover:brightness-110",
        outline: "border-line bg-transparent text-ink hover:bg-surface2",
        ghost: "border-transparent bg-transparent text-muted hover:bg-surface2 hover:text-ink",
        danger: "border-bad/60 bg-transparent text-bad hover:bg-bad/10",
      },
      size: { sm: "h-7 px-2.5", md: "h-8 px-3", icon: "h-8 w-8" },
    },
    defaultVariants: { variant: "outline", size: "md" },
  },
);
export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof button> & { busy?: boolean };
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, busy, children, disabled, ...p }, ref) => (
  <button ref={ref} className={cn(button({ variant, size }), className)} disabled={disabled || busy} {...p}>
    {busy && <Loader2 size={13} className="animate-spin" aria-hidden />}{children}
  </button>
));

export const Card = ({ className, ...p }: HTMLAttributes<HTMLElement>) => <section className={cn("min-w-0 rounded-lg border border-line bg-surface", className)} {...p} />;

export function CardHeader({ title, icon, children, note }: { title: string; icon?: ReactNode; children?: ReactNode; note?: ReactNode }) {
  return (
    <header className="flex min-h-10 flex-wrap items-center gap-2 border-b border-line px-3 py-1.5">
      {icon && <span className="text-muted" aria-hidden>{icon}</span>}
      <h2 className="text-sm font-semibold">{title}</h2>
      {note && <span className="text-xs text-muted">{note}</span>}
      <div className="ml-auto flex flex-wrap items-center justify-end gap-2">{children}</div>
    </header>
  );
}

type Tone = "neutral" | "ok" | "warn" | "bad" | "accent";
const TONES: Record<Tone, string> = {
  neutral: "border-line text-muted", ok: "border-ok/40 bg-ok/10 text-ok", warn: "border-warn/40 bg-warn/10 text-warn",
  bad: "border-bad/40 bg-bad/10 text-bad", accent: "border-accent/40 bg-accent/10 text-accent-ink",
};
const ICONS: Record<Tone, ReactNode> = {
  neutral: <CircleSlash size={11} />, ok: <CheckCircle2 size={11} />, warn: <AlertTriangle size={11} />, bad: <XCircle size={11} />, accent: <Info size={11} />,
};
/** Status is always icon + label, never colour alone. */
export const Badge = ({ tone = "neutral", icon = true, children, className }: { tone?: Tone; icon?: boolean; children: ReactNode; className?: string }) => (
  <span className={cn("inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-xs font-medium leading-none", TONES[tone], className)}>
    {icon && <span aria-hidden>{ICONS[tone]}</span>}{children}
  </span>
);

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(({ className, ...p }, ref) => (
  <input ref={ref} className={cn("h-8 rounded-md border border-line bg-bg px-2.5 text-sm placeholder:text-muted/70", className)} {...p} />
));
export const Select = ({ className, ...p }: SelectHTMLAttributes<HTMLSelectElement>) => (
  <select className={cn("h-8 rounded-md border border-line bg-bg px-2 text-sm", className)} {...p} />
);

export function Switch({ checked, onCheckedChange, label }: { checked: boolean; onCheckedChange: (v: boolean) => void; label: string }) {
  return (
    <SwitchPrimitive.Root checked={checked} onCheckedChange={onCheckedChange} aria-label={label}
      className="relative h-5 w-9 shrink-0 cursor-pointer rounded-full border border-line bg-surface2 data-[state=checked]:border-accent data-[state=checked]:bg-accent">
      <SwitchPrimitive.Thumb className="block h-3.5 w-3.5 translate-x-0.5 rounded-full bg-white transition-transform data-[state=checked]:translate-x-[18px]" />
    </SwitchPrimitive.Root>
  );
}

export function Hint({ text, children }: { text: string; children: ReactNode }) {
  return (
    <TooltipPrimitive.Provider delayDuration={250}>
      <TooltipPrimitive.Root>
        <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
        <TooltipPrimitive.Portal>
          <TooltipPrimitive.Content sideOffset={6} className="z-50 max-w-xs rounded-md border border-line bg-surface2 px-2 py-1 text-xs text-ink shadow-md">{text}</TooltipPrimitive.Content>
        </TooltipPrimitive.Portal>
      </TooltipPrimitive.Root>
    </TooltipPrimitive.Provider>
  );
}

/** Right-hand drawer used for inspectors and settings. */
export function Drawer({ open, onClose, title, subtitle, children, width = "max-w-md" }: { open: boolean; onClose: () => void; title: string; subtitle?: string; children: ReactNode; width?: string }) {
  return (
    <Dialog.Root open={open} onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/40" />
        <Dialog.Content aria-describedby={undefined} className={cn("fixed inset-y-0 right-0 z-50 flex w-full flex-col border-l border-line bg-surface shadow-xl", width)}>
          <header className="flex items-start gap-2 border-b border-line px-4 py-3">
            <div className="min-w-0 flex-1">
              <Dialog.Title className="break-all text-base font-semibold">{title}</Dialog.Title>
              {subtitle && <p className="text-xs text-muted">{subtitle}</p>}
            </div>
            <Dialog.Close asChild><Button variant="ghost" size="icon" aria-label="Close"><X size={16} /></Button></Dialog.Close>
          </header>
          <div className="flex-1 space-y-4 overflow-y-auto p-4">{children}</div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export const Table = ({ className, ...p }: HTMLAttributes<HTMLTableElement>) => (
  <div className="relative overflow-x-auto"><table className={cn("w-full border-collapse text-left text-sm", className)} {...p} /></div>
);
export const Th = ({ className, ...p }: ThHTMLAttributes<HTMLTableCellElement>) => <th scope="col" className={cn("whitespace-nowrap border-b border-line px-3 py-1.5 text-xs font-medium text-muted", className)} {...p} />;
export const Td = ({ className, ...p }: TdHTMLAttributes<HTMLTableCellElement>) => <td className={cn("border-b border-line/60 px-3 py-1.5 align-middle", className)} {...p} />;

export const Skeleton = ({ className }: { className?: string }) => <div aria-hidden className={cn("animate-pulse rounded bg-surface2", className)} />;

export function Empty({ title, children, icon }: { title: string; children?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-1 px-4 py-8 text-center">
      {icon && <span className="text-muted" aria-hidden>{icon}</span>}
      <p className="text-sm font-medium">{title}</p>
      {children && <div className="max-w-md text-xs text-muted">{children}</div>}
    </div>
  );
}

export const ErrorNote = ({ children }: { children: ReactNode }) => (
  <p role="alert" className="flex items-start gap-1.5 border-b border-line px-3 py-2 text-xs text-warn"><AlertTriangle size={13} className="mt-0.5 shrink-0" aria-hidden />{children}</p>
);

export function Segmented<T extends string>({ value, options, onChange, label }: { value: T; options: readonly { value: T; label: string }[]; onChange: (v: T) => void; label: string }) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-md border border-line p-0.5">
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={value === o.value} onClick={() => onChange(o.value)}
          className={cn("h-6 cursor-pointer rounded px-2 text-xs font-medium", value === o.value ? "bg-surface2 text-ink" : "text-muted hover:text-ink")}>{o.label}</button>
      ))}
    </div>
  );
}

export function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[8.5rem_1fr] gap-x-3 gap-y-1.5 text-sm">
      {rows.map(([k, v]) => <div key={k} className="contents"><dt className="text-muted">{k}</dt><dd className="min-w-0 break-words">{v ?? "—"}</dd></div>)}
    </dl>
  );
}

export function Meter({ percent, budget, tone }: { percent: number | null | undefined; budget?: number; tone?: Tone }) {
  const over = budget !== undefined && percent != null && percent >= budget;
  return (
    <div className="relative h-1.5 rounded-full bg-surface2" role="meter" aria-valuenow={percent ?? undefined} aria-valuemin={0} aria-valuemax={100}>
      <div className={cn("h-full rounded-full", over || tone === "warn" ? "bg-warn" : "bg-accent")} style={{ width: `${Math.min(percent ?? 0, 100)}%` }} />
      {budget !== undefined && <div title={`Budget ${budget}%`} className="absolute -top-0.5 h-2.5 w-0.5 rounded bg-ink/80" style={{ left: `${Math.min(budget, 99.5)}%` }} />}
    </div>
  );
}
