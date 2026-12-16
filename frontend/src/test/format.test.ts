import { ago, bytes, percent, rate, seconds, UNAVAILABLE } from "../lib/format";

describe("format", () => {
  it("never turns a missing value into a number", () => {
    expect(bytes(null)).toBe(UNAVAILABLE);
    expect(bytes(undefined)).toBe(UNAVAILABLE);
    expect(percent(null)).toBe(UNAVAILABLE);
    expect(seconds(null)).toBe("—");
    expect(rate(undefined)).toBe("—");
  });
  it("formats sizes and durations", () => {
    expect(bytes(0)).toBe("0 B");
    expect(bytes(1536)).toBe("1.5 KiB");
    expect(bytes(5 * 1024 ** 3)).toBe("5.0 GiB");
    expect(seconds(0.25)).toBe("250 ms");
    expect(seconds(75)).toBe("1m 15s");
    expect(percent(41.6)).toBe("42%");
  });
  it("describes how old a reading is", () => {
    const now = Date.parse("2026-01-01T00:10:00Z");
    expect(ago("2026-01-01T00:09:59Z", now)).toBe("just now");
    expect(ago("2026-01-01T00:09:30Z", now)).toBe("30s ago");
    expect(ago("2026-01-01T00:05:00Z", now)).toBe("5m ago");
    expect(ago(null, now)).toBe("never");
  });
});
