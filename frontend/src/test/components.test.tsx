import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import type { Overview, Snapshot, Work } from "../lib/api";
import { Header } from "../sections/Header";
import { Summary } from "../sections/Summary";
import { WorkloadsTable } from "../sections/Workloads";

const overview = (status: Overview["status"]): Overview => ({
  status, reasons: [], pressure: "ok",
  environment: { name: "devbox", hostname: "devbox", platform: "Linux", python: "3.12.1", version: "1.0.0", data_dir: "/tmp" },
  telemetry: { monitoring: true, last_sample_at: new Date().toISOString(), age_seconds: 1, interval_seconds: 2, sources: ["psutil"], errors: {} },
  counts: { running_workloads: 1, queued_workloads: 2, detected_workloads: 3, runtimes_total: 5, runtimes_connected: 2, runtimes_failing: 0 },
  storage_ok: true, recovered_database: null,
});

const snapshot: Snapshot = {
  timestamp: new Date().toISOString(), cpu: { name: null, logical_cores: 8, physical_cores: 4, percent: 12, temperature_c: null },
  memory: { total_bytes: 16 * 1024 ** 3, available_bytes: 8 * 1024 ** 3, percent: 50 }, disk: null, gpus: [], processes: [], sources: ["psutil"], errors: {}, workload_usage: [], interval_seconds: 2,
};

const work = (over: Partial<Work>): Work => ({
  id: "abcdef1234567890", name: "job", origin: "managed", status: "running", model: null, runtime: null, priority: 0, created_at: null, started_at: null, finished_at: null,
  decision: null, error: null, cancel_requested: false, duration_seconds: null, tokens_per_second: null, ttft_seconds: null, input_tokens: null, output_tokens: null,
  request_id: null, metadata: {}, note: null, pid: null, queue_seconds: null, controllable: true, usage: null, ram_estimate_bytes: null, vram_estimate_bytes: null,
  system_peak_ram_percent: null, system_peak_vram_bytes: null, ...over,
});

describe("Header", () => {
  it("shows overall status with a text label, the environment and live state", () => {
    render(<Header overview={overview("attention")} online tab="overview" setTab={() => {}} light={false} toggleTheme={() => {}} openSettings={() => {}} />);
    expect(screen.getByText("Needs attention")).toBeInTheDocument();
    expect(screen.getByText(/devbox/)).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Live");
    expect(screen.getByText("2/5 runtimes")).toBeInTheDocument();
  });
  it("offers exactly the five sections and no account controls", async () => {
    const setTab = vi.fn();
    render(<Header overview={overview("healthy")} online={false} tab="models" setTab={setTab} light={false} toggleTheme={() => {}} openSettings={() => {}} />);
    const nav = within(screen.getByRole("navigation", { name: "Sections" }));
    expect(nav.getAllByRole("button").map((b) => b.textContent)).toEqual(["overview", "models", "workloads", "analytics", "protection"]);
    expect(nav.getByText("models")).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("status")).toHaveTextContent("Disconnected");
    expect(screen.queryByText(/log ?in|sign ?in|account/i)).toBeNull();
    await userEvent.click(nav.getByText("analytics"));
    expect(setTab).toHaveBeenCalledWith("analytics");
  });
});

describe("Summary", () => {
  it("marks GPU values unavailable instead of inventing them", () => {
    render(<Summary overview={overview("healthy")} snapshot={snapshot} models={[]} openProcesses={() => {}} />);
    expect(screen.getByText("GPU utilization").parentElement).toHaveTextContent("Unavailable");
    expect(screen.getByText("GPU utilization").parentElement).toHaveTextContent("No GPU detected");
    expect(screen.getByText("VRAM").parentElement).toHaveTextContent("Unavailable");
    expect(screen.getByText("System RAM").parentElement).toHaveTextContent("50%");
  });
  it("shows unavailable before the first reading", () => {
    render(<Summary openProcesses={() => {}} />);
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThanOrEqual(5);
  });
});

describe("WorkloadsTable", () => {
  it("labels who controls each workload and never shows numbers it did not measure", () => {
    const rows = [
      work({ id: "a1", name: "mine", usage: { workload_id: "a1", pid: 1, cpu_percent: 40, rss_bytes: 1024 ** 3, vram_bytes: null, gpu_percent: null } }),
      work({ id: "ext:ollama", name: "ollama: 1 request(s) in flight", origin: "external", controllable: false }),
      work({ id: "unk:77", name: "python (77)", origin: "unknown", controllable: false }),
    ];
    render(<WorkloadsTable workloads={rows} error="" inspect={() => {}} />);
    const rowOf = (text: RegExp | string) => screen.getByText(text).closest("tr")!;
    expect(rowOf("mine")).toHaveTextContent("ModelDock");
    expect(rowOf(/ollama: 1 request/)).toHaveTextContent("Detected");
    expect(rowOf(/python \(77\)/)).toHaveTextContent("Unknown process");
    const mine = screen.getByText("mine").closest("tr")!;
    expect(mine).toHaveTextContent("40%");
    expect(mine).toHaveTextContent("1.0 GiB");
    const external = screen.getByText(/ollama: 1 request/).closest("tr")!;
    expect(within(external).queryByText(/%/)).toBeNull();
  });
  it("opens the inspector for a row", async () => {
    const inspect = vi.fn();
    render(<WorkloadsTable workloads={[work({ id: "z9", name: "clickme" })]} error="" inspect={inspect} />);
    await userEvent.click(screen.getByText("clickme"));
    expect(inspect).toHaveBeenCalledWith({ kind: "work", id: "z9" });
  });
  it("explains how to create workloads when there are none", () => {
    render(<WorkloadsTable workloads={[]} error="" inspect={() => {}} />);
    expect(screen.getByText(/dock\.workload/)).toBeInTheDocument();
  });
});
