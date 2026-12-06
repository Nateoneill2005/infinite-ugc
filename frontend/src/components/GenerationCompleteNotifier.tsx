/**
 * Global listener: toast (+ optional OS notification) when a video generation finishes.
 * Works while on UGC Studio (SSE), on Episodes (polling), or any tab while build flag is set.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "@/components/ui";
import {
  episodes as episodesApi,
  isUgcBuildActive,
  UGC_BUILD_ACTIVE_KEY,
  type Episode,
} from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";
import { useAuthPoll } from "@/hooks/useAuthPoll";
import { useUgcBuildActive } from "@/hooks/useUgcBuildActive";
import {
  GENERATION_COMPLETE_EVENT,
  notifyGenerationComplete,
  requestBrowserNotificationPermission,
  showBrowserNotification,
  type GenerationCompleteDetail,
} from "@/lib/generationNotify";

function terminalStatus(status: string): "done" | "error" | null {
  if (status === "done") return "done";
  if (status === "error" || status === "failed" || status === "cancelled") {
    return "error";
  }
  return null;
}

export function GenerationCompleteNotifier() {
  const { user } = useAuth();
  const ugcBuilding = useUgcBuildActive();
  const statusById = useRef<Map<number, string>>(new Map());
  const [pollActive, setPollActive] = useState(false);
  const permissionRequested = useRef(false);

  const present = useCallback((detail: GenerationCompleteDetail) => {
    const isDone = detail.status === "done";
    const title = detail.title?.trim() || `Episode #${detail.episodeId}`;
    const toastTitle = isDone ? "Video ready" : "Generation failed";
    const toastDesc = isDone
      ? `${title} — open My Videos to view or download`
      : `${title} did not finish successfully`;

    toast({
      title: toastTitle,
      description: toastDesc,
      tone: isDone ? "emerald" : "rose",
    });

    if (typeof document !== "undefined" && document.hidden) {
      showBrowserNotification(
        toastTitle,
        isDone ? `${title} is ready to view` : toastDesc,
        detail.episodeId,
      );
    }
  }, []);

  useEffect(() => {
    const onEvent = (ev: Event) => {
      const detail = (ev as CustomEvent<GenerationCompleteDetail>).detail;
      if (!detail?.episodeId) return;
      present(detail);
    };
    window.addEventListener(GENERATION_COMPLETE_EVENT, onEvent);
    return () => window.removeEventListener(GENERATION_COMPLETE_EVENT, onEvent);
  }, [present]);

  const poll = useCallback(async () => {
    if (!user) return;
    let list: Episode[];
    try {
      list = await episodesApi.list();
    } catch {
      return;
    }

    const prev = statusById.current;
    const next = new Map<number, string>();
    const buildStarted = isUgcBuildActive()
      ? Number(sessionStorage.getItem(UGC_BUILD_ACTIVE_KEY) || 0)
      : 0;
    const buildWindow = buildStarted > 0 ? buildStarted - 120_000 : 0;

    for (const ep of list) {
      const id = ep.id;
      const status = ep.status;
      const prevStatus = prev.get(id);
      next.set(id, status);

      const terminal = terminalStatus(status);
      if (!terminal) continue;

      const wasRunning =
        prevStatus === "running" || prevStatus === "queued";
      const newlyTerminal =
        wasRunning || (prevStatus != null && prevStatus !== status);
      const appearedDoneWhileBuilding =
        ugcBuilding &&
        buildWindow > 0 &&
        ep.created_at * 1000 >= buildWindow &&
        (prevStatus == null || prevStatus === "running" || prevStatus === "queued");

      if (newlyTerminal || appearedDoneWhileBuilding) {
        notifyGenerationComplete({
          episodeId: id,
          title: ep.title,
          status: terminal,
        });
      }
    }

    statusById.current = next;
    setPollActive(
      ugcBuilding ||
        list.some((e) => e.status === "running" || e.status === "queued"),
    );
  }, [user, ugcBuilding]);

  useEffect(() => {
    if (!user) {
      statusById.current = new Map();
      return;
    }
    void poll();
  }, [user, poll]);

  useAuthPoll(poll, 4000, !!user && pollActive);

  useEffect(() => {
    if (!pollActive || permissionRequested.current) return;
    permissionRequested.current = true;
    void requestBrowserNotificationPermission();
  }, [pollActive]);

  return null;
}
