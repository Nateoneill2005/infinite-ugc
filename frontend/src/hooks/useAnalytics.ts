/**
 * useAnalytics — auto-tracks page views and provides a `track()` function
 * for manual event logging. Batches events and flushes every 5 seconds.
 */
import { useEffect, useRef, useCallback } from "react";
import { useLocation } from "react-router-dom";
import { analytics } from "@/lib/api";

const SESSION_KEY = "ds_session_id";
const FLUSH_INTERVAL_MS = 5_000;
const MAX_QUEUE = 50;

function getSessionId(): string {
  let sid = sessionStorage.getItem(SESSION_KEY);
  if (!sid) {
    sid = `s_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
    sessionStorage.setItem(SESSION_KEY, sid);
  }
  return sid;
}

interface QueuedEvent {
  session_id: string;
  event_type: string;
  event_name: string;
  page?: string;
  feature?: string;
  metadata?: Record<string, unknown>;
  duration_ms?: number;
  created_at: number;
}

const queue: QueuedEvent[] = [];
let flushTimer: ReturnType<typeof setInterval> | null = null;

async function flush() {
  if (queue.length === 0) return;
  const batch = queue.splice(0, MAX_QUEUE);
  try {
    await analytics.track(batch);
  } catch {
    queue.unshift(...batch);
  }
}

function flushSync() {
  if (queue.length === 0) return;
  const batch = queue.splice(0, MAX_QUEUE);
  const blob = new Blob(
    [JSON.stringify({ events: batch })],
    { type: "application/json" },
  );
  navigator.sendBeacon("/api/analytics/events", blob);
}

function ensureFlushTimer() {
  if (flushTimer) return;
  flushTimer = setInterval(flush, FLUSH_INTERVAL_MS);
  window.addEventListener("beforeunload", flushSync);
}

function enqueue(event: QueuedEvent) {
  queue.push(event);
  if (queue.length >= MAX_QUEUE) flush();
  ensureFlushTimer();
}

/** Fire-and-forget product event (usable outside React components). */
export function trackProductEvent(
  eventName: string,
  opts: {
    type?: string;
    feature?: string;
    metadata?: Record<string, unknown>;
    duration_ms?: number;
    page?: string;
  } = {},
) {
  enqueue({
    session_id: getSessionId(),
    event_type: opts.type ?? "action",
    event_name: eventName,
    page: opts.page ?? (typeof window !== "undefined" ? window.location.pathname : ""),
    feature: opts.feature ?? "",
    metadata: opts.metadata,
    duration_ms: opts.duration_ms,
    created_at: Math.floor(Date.now() / 1000),
  });
}

export function useAnalytics() {
  const location = useLocation();
  const pageEnterRef = useRef<number>(Date.now());
  const prevPathRef = useRef<string>("");
  const sid = getSessionId();

  const track = useCallback(
    (
      eventName: string,
      opts: {
        type?: string;
        feature?: string;
        metadata?: Record<string, unknown>;
        duration_ms?: number;
      } = {},
    ) => {
      enqueue({
        session_id: sid,
        event_type: opts.type ?? "action",
        event_name: eventName,
        page: location.pathname,
        feature: opts.feature ?? "",
        metadata: opts.metadata,
        duration_ms: opts.duration_ms,
        created_at: Math.floor(Date.now() / 1000),
      });
    },
    [sid, location.pathname],
  );

  useEffect(() => {
    const now = Date.now();
    if (prevPathRef.current && prevPathRef.current !== location.pathname) {
      const durationMs = now - pageEnterRef.current;
      enqueue({
        session_id: sid,
        event_type: "page_view",
        event_name: `view:${prevPathRef.current}`,
        page: prevPathRef.current,
        feature: prevPathRef.current.split("/")[1] || "home",
        duration_ms: durationMs,
        created_at: Math.floor(pageEnterRef.current / 1000),
      });
    }
    prevPathRef.current = location.pathname;
    pageEnterRef.current = now;

    enqueue({
      session_id: sid,
      event_type: "page_view",
      event_name: `navigate:${location.pathname}`,
      page: location.pathname,
      feature: location.pathname.split("/")[1] || "home",
      duration_ms: 0,
      created_at: Math.floor(now / 1000),
    });
  }, [location.pathname, sid]);

  return { track, sessionId: sid };
}
