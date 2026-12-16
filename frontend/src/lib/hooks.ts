import { useEffect, useState } from "react";

/** Re-renders every `ms` so relative times stay current. */
export function useNow(ms = 1000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), ms); return () => clearInterval(t); }, [ms]);
  return now;
}

export function useTheme(): [boolean, () => void] {
  const [light, setLight] = useState(() => { try { return localStorage.getItem("theme") === "light"; } catch { return false; } });
  useEffect(() => {
    document.documentElement.dataset.theme = light ? "light" : "dark";
    try { localStorage.setItem("theme", light ? "light" : "dark"); } catch { /* storage blocked */ }
  }, [light]);
  return [light, () => setLight((v) => !v)];
}
