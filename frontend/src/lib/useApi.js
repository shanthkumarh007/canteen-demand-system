import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";

// Load `path` on mount (and every `pollMs` if given). Returns { data, error, loading, reload, setData }.
export function useApi(path, { pollMs } = {}) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(Boolean(path));
  const ctrl = useRef(null);

  const reload = useCallback(
    async ({ quiet = false } = {}) => {
      if (!path) return;
      ctrl.current?.abort();
      const c = new AbortController();
      ctrl.current = c;
      if (!quiet) setLoading(true);
      try {
        setData(await api(path, { signal: c.signal }));
        setError(null);
      } catch (e) {
        if (e.name !== "AbortError") setError(e);
      } finally {
        if (!c.signal.aborted) setLoading(false);
      }
    },
    [path]
  );

  useEffect(() => {
    reload();
    if (!pollMs) return () => ctrl.current?.abort();
    const t = setInterval(() => document.visibilityState === "visible" && reload({ quiet: true }), pollMs);
    return () => {
      clearInterval(t);
      ctrl.current?.abort();
    };
  }, [reload, pollMs]);

  return { data, error, loading, reload, setData };
}
