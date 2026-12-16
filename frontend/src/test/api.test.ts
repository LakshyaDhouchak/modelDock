import { afterEach, vi } from "vitest";
import { describe as explain, get, send } from "../lib/api";

afterEach(() => vi.restoreAllMocks());

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("api", () => {
  it("turns validation errors into readable text", () => {
    expect(explain([{ loc: ["body", "max_ram_percent"], msg: "must be <= 100" }], "x")).toBe("max_ram_percent: must be <= 100");
    expect(explain(undefined, "fallback")).toBe("fallback");
  });
  it("reports server errors by their detail", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ detail: "Storage unavailable" }, 503)));
    await expect(get("/api/x")).rejects.toThrow("Storage unavailable");
  });
  it("sends the per-process token and retries once if it changed", async () => {
    const calls: { url: string; headers?: Record<string, string> }[] = [];
    let tokens = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, headers: init?.headers as Record<string, string> });
      if (url === "/api/session") return json({ token: `t${++tokens}` });
      return tokens === 1 ? json({ detail: "Missing or invalid token" }, 403) : json({ ok: true });
    }));
    await expect(send("/api/runtimes/ollama/test")).resolves.toEqual({ ok: true });
    const posts = calls.filter((c) => c.url !== "/api/session");
    expect(posts.map((p) => p.headers?.["X-ModelDock-Token"])).toEqual(["t1", "t2"]);
  });
});
