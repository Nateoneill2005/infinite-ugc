/** Client-side generation complete notifications (toast + optional browser). */

export const GENERATION_COMPLETE_EVENT = "ds:generation-complete";

export type GenerationCompleteDetail = {
  episodeId: number;
  title?: string;
  status: "done" | "error" | string;
};

const NOTIFIED_KEY = "ds:gen-notified-ids";

function readNotified(): Set<number> {
  if (typeof sessionStorage === "undefined") return new Set();
  try {
    const raw = sessionStorage.getItem(NOTIFIED_KEY);
    if (!raw) return new Set();
    return new Set(JSON.parse(raw) as number[]);
  } catch {
    return new Set();
  }
}

function writeNotified(ids: Set<number>) {
  if (typeof sessionStorage === "undefined") return;
  const trimmed = [...ids].slice(-80);
  sessionStorage.setItem(NOTIFIED_KEY, JSON.stringify(trimmed));
}

export function wasGenerationNotified(episodeId: number): boolean {
  return readNotified().has(episodeId);
}

export function markGenerationNotified(episodeId: number) {
  const ids = readNotified();
  ids.add(episodeId);
  writeNotified(ids);
}

/** Fire once per episode per session — listeners show toast / OS notification. */
export function notifyGenerationComplete(detail: GenerationCompleteDetail) {
  if (typeof window === "undefined") return;
  if (wasGenerationNotified(detail.episodeId)) return;
  markGenerationNotified(detail.episodeId);
  window.dispatchEvent(
    new CustomEvent(GENERATION_COMPLETE_EVENT, { detail }),
  );
}

export function showBrowserNotification(
  title: string,
  body: string,
  episodeId: number,
) {
  if (typeof window === "undefined" || typeof Notification === "undefined") return;
  if (Notification.permission !== "granted") return;
  try {
    const n = new Notification(title, {
      body,
      icon: "/favicon-32.png",
      tag: `episode-${episodeId}`,
    });
    n.onclick = () => {
      window.focus();
      window.location.assign(`/episodes/${episodeId}`);
      n.close();
    };
  } catch {
    /* ignore */
  }
}

export async function requestBrowserNotificationPermission(): Promise<boolean> {
  if (typeof Notification === "undefined") return false;
  if (Notification.permission === "granted") return true;
  if (Notification.permission === "denied") return false;
  const result = await Notification.requestPermission();
  return result === "granted";
}
