import { useCallback, useEffect, useMemo, useState } from "react";
import {
  episodes,
  isSessionExpired,
  operatorApi,
  ugcStudio,
  type BatchJob,
  type Episode,
  type OperatorRun,
  type VideoIdea,
} from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";
import { useAuthPoll } from "@/hooks/useAuthPoll";
import { useUgcBuildActive } from "@/hooks/useUgcBuildActive";
import { mapToCanvasStatus } from "./mapStatus";
import { shouldShowOperatorRunOnCanvas } from "./operatorUtils";
import type { CanvasTile, CanvasTileStatus } from "./types";

function episodeTile(ep: Episode): CanvasTile {
  const concept =
    typeof ep.config?.concept === "string"
      ? ep.config.concept
      : typeof ep.config?.hook === "string"
        ? ep.config.hook
        : undefined;
  const playback =
    ep.playback_url ||
    (typeof ep.config?.storage_output_url === "string"
      ? ep.config.storage_output_url
      : undefined);
  return {
    id: `ep-${ep.id}`,
    kind: "episode",
    sourceId: ep.id,
    title: ep.title || `Episode #${ep.id}`,
    subtitle: concept?.slice(0, 80),
    status: mapToCanvasStatus(ep.status),
    href: `/episodes/${ep.id}`,
    createdAt: ep.created_at,
    meta: ep.status,
    studioMode: "build",
    thumbnailUrl: playback || undefined,
  };
}

function operatorTile(run: OperatorRun): CanvasTile {
  const epId = run.result?.episode_id as number | undefined;
  return {
    id: `op-${run.id}`,
    kind: "operator_run",
    sourceId: run.id,
    title: run.action_name || `Operator #${run.id}`,
    subtitle: run.prompt?.slice(0, 100),
    status: mapToCanvasStatus(
      run.requires_approval && !run.approved_at ? "requires_approval" : run.status,
    ),
    href: epId ? `/episodes/${epId}` : undefined,
    createdAt: run.created_at,
    meta: run.status,
    studioMode: "ask",
  };
}

function batchTile(batch: BatchJob): CanvasTile {
  const progress = batch.progress as { completed?: number; total?: number } | undefined;
  const sub =
    progress?.total != null
      ? `${progress.completed ?? 0}/${progress.total} clips`
      : undefined;
  return {
    id: `batch-${batch.id}`,
    kind: "batch",
    sourceId: batch.id,
    title: batch.name || `Batch #${batch.id}`,
    subtitle: sub,
    status: mapToCanvasStatus(batch.status),
    createdAt: batch.created_at,
    meta: batch.status,
    studioMode: "build",
  };
}

function ideaTile(idea: VideoIdea, status: CanvasTileStatus = "about_to_start"): CanvasTile {
  return {
    id: `idea-${idea.id}`,
    kind: "idea",
    sourceId: idea.id,
    title: idea.title,
    subtitle: idea.hook,
    status,
    createdAt: Date.now(),
    meta: idea.angle,
    studioMode: "ask",
  };
}

export function useStudioCanvas(opts?: {
  extraIdeas?: VideoIdea[];
  modeFilter?: string | null;
  /** Poll episode list while a UGC build may be in flight (SSE or operator thread). */
  pollWhileBuilding?: boolean;
}) {
  const { user } = useAuth();
  const ugcBuilding = useUgcBuildActive();
  const [tiles, setTiles] = useState<CanvasTile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (isSessionExpired()) return;
    setError(null);
    try {
      const [eps, runs, batches] = await Promise.all([
        episodes.list().catch(() => [] as Episode[]),
        operatorApi.listRuns(40).catch(() => [] as OperatorRun[]),
        ugcStudio.listBatches().catch(() => [] as BatchJob[]),
      ]);

      const merged: CanvasTile[] = [
        ...eps.slice(0, 24).map(episodeTile),
        ...runs.slice(0, 20).filter(shouldShowOperatorRunOnCanvas).map(operatorTile),
        ...batches.slice(0, 8).map(batchTile),
      ];

      const seen = new Set<string>();
      const deduped = merged.filter((t) => {
        if (seen.has(t.id)) return false;
        seen.add(t.id);
        return true;
      });

      deduped.sort((a, b) => b.createdAt - a.createdAt);
      setTiles(deduped);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    const onChanged = () => void refresh();
    window.addEventListener("ds:episodes-changed", onChanged);
    return () => window.removeEventListener("ds:episodes-changed", onChanged);
  }, [refresh]);

  const hasRunning = useMemo(
    () => tiles.some((t) => t.status === "running"),
    [tiles],
  );

  const pollActive =
    (opts?.pollWhileBuilding || hasRunning || ugcBuilding) && !!user;
  useAuthPoll(refresh, 4000, pollActive);

  const ideaTiles = useMemo(
    () => (opts?.extraIdeas ?? []).map((i) => ideaTile(i)),
    [opts?.extraIdeas],
  );

  const allTiles = useMemo(() => {
    const byId = new Map<string, CanvasTile>();
    for (const t of [...ideaTiles, ...tiles]) {
      if (!byId.has(t.id)) byId.set(t.id, t);
    }
    let list = Array.from(byId.values());
    list.sort((a, b) => b.createdAt - a.createdAt);
    if (opts?.modeFilter) {
      list = list.filter(
        (t) => !t.studioMode || t.studioMode === opts.modeFilter || t.kind === "episode",
      );
    }
    return list;
  }, [tiles, ideaTiles, opts?.modeFilter]);

  const addLocalTile = useCallback((tile: Omit<CanvasTile, "id" | "createdAt" | "kind">) => {
    const id = `local-${Date.now()}`;
    setTiles((prev) => [
      {
        ...tile,
        id,
        kind: "local",
        createdAt: Date.now(),
      },
      ...prev,
    ]);
    return id;
  }, []);

  const clearLocalTiles = useCallback(() => {
    setTiles((prev) => prev.filter((t) => t.kind !== "local"));
  }, []);

  const upsertIdeas = useCallback((ideas: VideoIdea[]) => {
    setTiles((prev) => {
      const map = new Map(prev.map((t) => [t.id, t]));
      for (const idea of ideas) {
        map.set(`idea-${idea.id}`, ideaTile(idea));
      }
      return Array.from(map.values()).sort((a, b) => b.createdAt - a.createdAt);
    });
  }, []);

  const upsertEpisode = useCallback((ep: Episode) => {
    const tile = episodeTile(ep);
    setTiles((prev) => {
      const rest = prev.filter((t) => t.id !== tile.id);
      return [tile, ...rest].sort((a, b) => b.createdAt - a.createdAt);
    });
  }, []);

  return {
    tiles: allTiles,
    loading,
    error,
    refresh,
    addLocalTile,
    clearLocalTiles,
    upsertIdeas,
    upsertEpisode,
  };
}
