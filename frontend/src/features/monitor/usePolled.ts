import { useCallback, useEffect, useRef, useState } from "react";

// Loads something now and again every `everyMs`, while the page is open and the browser tab is in
// view. A failed load keeps the last good data and reports the error, so one slow answer does not
// blank the screen. `reload` fetches immediately. A changed `resetKey` (a filter, say) fetches again
// at once.
export function usePolled<T>(
  load: () => Promise<T>,
  everyMs: number,
  enabled = true,
  resetKey = "",
) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const loader = useRef(load);
  loader.current = load;

  const reload = useCallback(async () => {
    try {
      setData(await loader.current());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load this.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!enabled) return;
    void reload();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void reload();
    }, everyMs);
    return () => window.clearInterval(timer);
    // `resetKey` is read only to trigger the effect again.
  }, [reload, everyMs, enabled, resetKey]);

  return { data, error, loading, reload };
}
