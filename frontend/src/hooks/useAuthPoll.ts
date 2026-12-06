/**
 * Interval polling. Self-hosted builds have no session to expire, so this
 * only respects the caller's `enabled` flag.
 */
import { useEffect, useRef } from "react";

export function useAuthPoll(
  fn: () => void | Promise<void>,
  intervalMs: number,
  enabled = true,
) {
  const fnRef = useRef(fn);
  fnRef.current = fn;

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    let timer: ReturnType<typeof setInterval> | null = null;

    const tick = async () => {
      if (cancelled) return;
      try {
        await fnRef.current();
      } catch {
        /* transient API failure; keep polling */
      }
    };

    void tick();
    timer = setInterval(() => void tick(), intervalMs);

    return () => {
      cancelled = true;
      if (timer) clearInterval(timer);
    };
  }, [enabled, intervalMs]);
}
