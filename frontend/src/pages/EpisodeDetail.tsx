import { useEffect, useState, useRef, useCallback } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import {
  Play,
  Square,
  Download,
  ArrowLeft,
  Loader2,
  CheckCircle2,
  XCircle,
  Clock,
  Sparkles,
  Copy,
  Bookmark,
  RefreshCw,
  Pencil,
  CopyPlus,
  Music2,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { cn } from "@/lib/utils";
import { PipelineDAG } from "@/components/PipelineDAG";
import { ViralityPanel } from "@/components/ViralityPanel";
import {
  episodes as api,
  settings as settingsApi,
  workflows as wfApi,
  type AutonomyMode,
  type Episode,
  type Job,
  type Scene,
  type EpisodeViralityScore,
} from "@/lib/api";
import { StoryboardEditor } from "@/components/StoryboardEditor";
import {
  Button,
  Card,
  SectionHeader,
  StatusPill,
  toast,
} from "@/components/ui";

export default function EpisodeDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const eid = Number(id);
  const [ep, setEp] = useState<(Episode & { jobs: Job[] }) | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const [editing, setEditing] = useState(false);
  const [editScenes, setEditScenes] = useState<Scene[]>([]);
  const [editTitle, setEditTitle] = useState("");
  const [autonomyMode, setAutonomyMode] = useState<AutonomyMode>("hitl");
  const [outputPlaybackFailed, setOutputPlaybackFailed] = useState(false);
  const [previewMode, setPreviewMode] = useState<"finished" | "raw">("finished");
  const [rawPlaybackFailed, setRawPlaybackFailed] = useState(false);

  useEffect(() => {
    if (!eid || Number.isNaN(eid)) {
      setLoading(false);
      setNotFound(true);
      setEp(null);
      return;
    }
    setLoading(true);
    setNotFound(false);
    setLoadError(null);
    api.get(eid)
      .then((data) => {
        setEp(data);
        setNotFound(false);
      })
      .catch((err: unknown) => {
        setEp(null);
        const msg = err instanceof Error ? err.message : String(err);
        if (/not found/i.test(msg)) {
          setNotFound(true);
        } else {
          setLoadError(msg || "Failed to load episode");
        }
      })
      .finally(() => setLoading(false));
  }, [eid]);

  useEffect(() => {
    setOutputPlaybackFailed(false);
    setRawPlaybackFailed(false);
    setPreviewMode("finished");
  }, [eid, ep?.output_path]);

  const musicSel = ep?.config?.music_selection as
    | { title?: string; artist?: string; source?: string; source_label?: string }
    | undefined;
  const showRawCompare =
    ep?.status === "done" &&
    Boolean(ep.config?.ugc_studio_build) &&
    ep.config?.auto_edit !== false;

  useEffect(() => {
    const cid = ep?.config?.client_id as number | undefined;
    settingsApi.get(cid).then((s) => {
      const m = (s.effective_autonomy_mode || s.autonomy_mode || "hitl") as AutonomyMode;
      if (m === "manual" || m === "hitl" || m === "autonomous") setAutonomyMode(m);
    }).catch(() => {});
  }, [ep?.config?.client_id]);

  useEffect(() => {
    if (!ep || ep.status !== "running") return;
    let es: EventSource | null = null;
    let cancelled = false;

    (async () => {
      const url = await api.streamUrlFresh(eid);
      if (cancelled) return;
      if (!url.includes("access_token=")) {
        console.debug("[episode] SSE skipped — no access token", { episodeId: eid });
        return;
      }
      console.debug("[episode] SSE connect", {
        episodeId: eid,
        hasToken: true,
        path: `/api/episodes/${eid}/stream`,
      });
      es = new EventSource(url);
      es.onmessage = (e) => {
        try {
          const data = JSON.parse(e.data);
          console.debug("[episode] SSE event", { episodeId: eid, type: data.type });
          if (data.type === "job") {
            setEp((prev) =>
              prev
                ? {
                    ...prev,
                    jobs: [
                      ...prev.jobs.filter((j) => j.id !== data.job.id),
                      data.job,
                    ].sort((a, b) => a.id - b.id),
                  }
                : prev,
            );
          }
          if (data.type === "status") {
            setEp((prev) => (prev ? { ...prev, status: data.status } : prev));
            if (["done", "error", "cancelled"].includes(data.status)) {
              es?.close();
              toast({
                title: `Episode ${data.status}`,
                description: ep?.title,
                tone: data.status === "done" ? "emerald" : "rose",
              });
              api.get(eid).then(setEp).catch(() => {});
            }
          }
        } catch {
          /* ignore malformed SSE payload */
        }
      };
      es.onerror = () => {
        console.debug("[episode] SSE error", { episodeId: eid });
      };
    })();

    return () => {
      cancelled = true;
      es?.close();
    };
  }, [ep?.status, eid, ep?.title]);

  useEffect(() => {
    logRef.current?.scrollTo(0, logRef.current.scrollHeight);
  }, [ep?.jobs.length]);

  if (loading) {
    return (
      <div className="px-6 py-12 max-w-4xl mx-auto flex items-center gap-2 text-zinc-500">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading...
      </div>
    );
  }

  if (notFound) {
    return (
      <div className="px-6 py-12 max-w-4xl mx-auto space-y-4">
        <div className="flex items-center gap-2 text-zinc-500">
          <XCircle className="h-5 w-5 text-rose-400" />
          <h1 className="text-lg font-semibold text-zinc-900">Episode not found</h1>
        </div>
        <p className="text-sm text-zinc-500">
          This episode may have been deleted or you may not have access to it.
        </p>
        <Link
          to="/episodes"
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#1e40af] hover:underline"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to My Videos
        </Link>
      </div>
    );
  }

  if (!ep) {
    return (
      <div className="px-6 py-12 max-w-4xl mx-auto space-y-3">
        <div className="flex items-center gap-2 text-rose-500">
          <XCircle className="h-5 w-5" />
          <span>{loadError || "Failed to load episode"}</span>
        </div>
        <Link
          to="/episodes"
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#1e40af] hover:underline"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to My Videos
        </Link>
      </div>
    );
  }

  async function handleApproveRender() {
    try {
      await api.approveRender(eid);
      setEp((prev) =>
        prev
          ? {
              ...prev,
              config: { ...prev.config, hitl_render_approved: true },
            }
          : prev,
      );
      toast({ title: "Render approved", tone: "emerald" });
    } catch (err) {
      toast({
        title: "Approve failed",
        description: err instanceof Error ? err.message : "",
        tone: "rose",
      });
    }
  }

  async function handleGenerate(force = false) {
    try {
      const clientId = ep?.config?.client_id as number | undefined;
      await api.generate(eid, {
        ...(force ? { force_generate: true } : {}),
        ...(clientId != null ? { client_id: clientId } : {}),
      });
      setEp((prev) => (prev ? { ...prev, status: "running" } : prev));
      toast({ title: "Started rendering", tone: "violet" });
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      if (!force && /virality score below threshold/i.test(msg)) {
        const ok = window.confirm(`${msg}\n\nRender anyway?`);
        if (ok) return handleGenerate(true);
      }
      toast({
        title: "Failed to start",
        description: msg,
        tone: "rose",
      });
    }
  }

  async function handleCancel() {
    try {
      await api.cancel(eid);
      const fresh = await api.get(eid);
      setEp(fresh);
      toast({ title: "Cancelled", tone: "amber" });
    } catch (err) {
      toast({
        title: "Cancel failed",
        description: err instanceof Error ? err.message : "",
        tone: "rose",
      });
    }
  }

  async function handleMarkRedo() {
    try {
      await api.markRedo(eid, true);
      setEp((prev) =>
        prev ? { ...prev, status: "draft", config: { ...prev.config, needs_redo: true } } : prev,
      );
      toast({ title: "Marked for redo", tone: "amber" });
    } catch (err) {
      toast({ title: "Failed", description: String(err), tone: "rose" });
    }
  }

  async function handleApprovePublish() {
    try {
      await api.approvePublish(eid);
      setEp((prev) => (prev ? { ...prev, publish_status: "approved" } : prev));
      toast({ title: "Approved for publish", tone: "emerald" });
    } catch (err) {
      toast({ title: "Approve failed", description: String(err), tone: "rose" });
    }
  }

  async function handleSaveAsWorkflow() {
    if (!ep) return;
    const name = prompt(`Save as workflow — name?`, ep.title);
    if (!name?.trim()) return;
    try {
      const wf = await wfApi.fromEpisode(eid, name.trim());
      toast({
        title: "Workflow saved",
        description: `"${wf.name}" is now in My Workflows`,
        tone: "violet",
      });
    } catch (e) {
      toast({
        title: "Save failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    }
  }

  return (
    <div className="px-6 py-6 max-w-[1200px] mx-auto space-y-6">
      {/* Header */}
      <BlurFade delay={0.05} inView>
      <div>
        <Link
          to="/episodes"
          className="inline-flex items-center gap-1.5 text-[12px] text-zinc-500 hover:text-zinc-800 mb-3 transition"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> My Videos
        </Link>

        <div className="flex items-start justify-between gap-4">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-1 flex-wrap">
              <span className="text-[11px] text-zinc-600 tnum">#{ep.id}</span>
              <StatusPill status={ep.status} />
              {ep.publish_status === "pending_review" && (
                <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-700">
                  Pending publish
                </span>
              )}
              {Boolean(ep.config?.needs_redo) && (
                <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-rose-500/15 text-rose-700">
                  Needs redo
                </span>
              )}
            </div>
            <h1 className="text-xl font-semibold tracking-tight text-zinc-900 text-balance">
              {ep.title}
            </h1>
            <p className="text-[12px] text-zinc-500 mt-1">
              Created {new Date(ep.created_at * 1000).toLocaleString()}
            </p>
          </div>

          <div className="flex items-center gap-2 shrink-0 flex-wrap justify-end">
            {autonomyMode === "hitl" &&
              ep.status === "draft" &&
              !ep.config?.hitl_render_approved &&
              !ep.config?.render_approved && (
                <Button
                  variant="secondary"
                  size="md"
                  icon={<CheckCircle2 className="h-3.5 w-3.5" />}
                  onClick={handleApproveRender}
                >
                  Approve render
                </Button>
              )}
            {ep.status === "draft" && (
              <Button
                variant="primary"
                size="md"
                icon={<Play className="h-3.5 w-3.5" />}
                onClick={() => void handleGenerate()}
              >
                Start render
              </Button>
            )}
            {ep.status === "running" && (
              <Button
                variant="danger"
                size="md"
                icon={<Square className="h-3.5 w-3.5" />}
                onClick={handleCancel}
              >
                Cancel
              </Button>
            )}
            {ep.status === "done" && ep.output_path && (
              <a href={api.outputUrl(eid)} download>
                <Button
                  variant="secondary"
                  size="md"
                  icon={<Download className="h-3.5 w-3.5" />}
                >
                  Download
                </Button>
              </a>
            )}
            {ep.publish_status === "pending_review" && (
              <Button
                variant="primary"
                size="md"
                icon={<CheckCircle2 className="h-3.5 w-3.5" />}
                onClick={handleApprovePublish}
              >
                Approve publish
              </Button>
            )}
            {ep.status === "done" && (
              <Button
                variant="secondary"
                size="md"
                icon={<RefreshCw className="h-3.5 w-3.5" />}
                onClick={handleMarkRedo}
              >
                Mark redo
              </Button>
            )}
            {(ep.status === "error" || ep.status === "cancelled") && (
              <Button
                variant="primary"
                size="md"
                icon={<Sparkles className="h-3.5 w-3.5" />}
                onClick={() => void handleGenerate()}
              >
                Retry
              </Button>
            )}
            {ep.status === "draft" && (
              <Button
                variant="secondary"
                size="md"
                icon={<Pencil className="h-3.5 w-3.5" />}
                onClick={() => {
                  const scenes = (ep.config?.scenes as Scene[]) || [];
                  setEditScenes(scenes);
                  setEditTitle(ep.title);
                  setEditing(true);
                }}
              >
                Edit script
              </Button>
            )}
            <Button
              variant="ghost"
              size="md"
              icon={<CopyPlus className="h-3.5 w-3.5" />}
              onClick={async () => {
                try {
                  const res = await api.duplicate(eid);
                  toast({ title: "Duplicated", description: res.title, tone: "violet" });
                  navigate(`/episodes/${res.id}`);
                } catch (e) {
                  toast({ title: "Duplicate failed", tone: "rose" });
                }
              }}
              title="Duplicate this episode as a new draft"
            >
              Duplicate
            </Button>
            <Button
              variant="ghost"
              size="md"
              icon={<Bookmark className="h-3.5 w-3.5" />}
              onClick={handleSaveAsWorkflow}
              title="Save this config as a reusable workflow"
            >
              Save workflow
            </Button>
          </div>
        </div>
      </div>
      </BlurFade>

      {/* Storyboard editor (draft editing) */}
      {editing && (
        <Card className="p-5">
          <StoryboardEditor
            scenes={editScenes}
            title={editTitle}
            onChange={(scenes, title) => {
              setEditScenes(scenes);
              setEditTitle(title);
            }}
          />
          <div className="flex items-center justify-end gap-2 mt-4 pt-4 border-t border-white/[0.04]">
            <Button
              variant="ghost"
              size="md"
              onClick={() => setEditing(false)}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              size="md"
              icon={<Pencil className="h-3.5 w-3.5" />}
              onClick={async () => {
                try {
                  const updatedConfig = { ...ep!.config, scenes: editScenes };
                  await api.update(eid, { title: editTitle, config: updatedConfig });
                  setEp((prev) =>
                    prev ? { ...prev, title: editTitle, config: updatedConfig } : prev,
                  );
                  setEditing(false);
                  toast({ title: "Script updated", tone: "emerald" });
                } catch (e) {
                  toast({ title: "Save failed", tone: "rose" });
                }
              }}
            >
              Save changes
            </Button>
          </div>
        </Card>
      )}

      {/* Two-column layout */}
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_360px] gap-6">
        {/* Left: video + log */}
        <div className="space-y-6 min-w-0">
          {/* Video preview */}
          {ep.status === "done" && ep.output_path && !outputPlaybackFailed ? (
            <Card className="p-0 overflow-hidden">
              {showRawCompare && (
                <div className="flex items-center gap-1 px-3 py-2 border-b border-zinc-100 bg-zinc-50">
                  <span className="text-[10px] text-zinc-500 font-medium mr-1">Preview</span>
                  <button
                    type="button"
                    onClick={() => setPreviewMode("finished")}
                    className={cn(
                      "rounded-md px-2.5 py-1 text-[10px] font-semibold transition",
                      previewMode === "finished"
                        ? "bg-zinc-900 text-white"
                        : "text-zinc-600 hover:bg-zinc-100",
                    )}
                  >
                    Finished (music + captions)
                  </button>
                  <button
                    type="button"
                    onClick={() => setPreviewMode("raw")}
                    className={cn(
                      "rounded-md px-2.5 py-1 text-[10px] font-semibold transition",
                      previewMode === "raw"
                        ? "bg-zinc-900 text-white"
                        : "text-zinc-600 hover:bg-zinc-100",
                    )}
                  >
                    Raw stitch
                  </button>
                </div>
              )}
              <div className="aspect-[9/16] max-h-[600px] mx-auto bg-black flex items-center justify-center">
                {previewMode === "raw" && showRawCompare && !rawPlaybackFailed ? (
                  <video
                    key="raw"
                    src={api.rawOutputUrl(eid)}
                    controls
                    className="h-full"
                    onError={() => setRawPlaybackFailed(true)}
                  />
                ) : (
                  <video
                    key="finished"
                    src={ep.playback_url || api.outputUrl(eid)}
                    controls
                    autoPlay
                    loop
                    className="h-full"
                    onError={() => setOutputPlaybackFailed(true)}
                  />
                )}
              </div>
              {previewMode === "raw" && rawPlaybackFailed && (
                <p className="text-[11px] text-amber-800 px-4 py-2 bg-amber-50 border-t border-amber-100">
                  Raw stitch file is not on the server (older builds). Switch to Finished preview.
                </p>
              )}
            </Card>
          ) : ep.status === "done" && (ep.output_path || outputPlaybackFailed) ? (
            <Card className="p-4 border-amber-500/30 bg-amber-500/5">
              <div className="text-[13px] font-medium text-amber-900">
                Video file not available on the server
              </div>
              <p className="text-[12px] text-zinc-600 mt-1 leading-relaxed">
                Generation may have completed on Atlas, but the local MP4 is missing
                (common after a Railway redeploy). Re-run Build or Generate to produce a
                new copy, or check episode config for{" "}
                <code className="text-[11px]">render_meta.atlas_prediction_id</code> to
                recover from the provider dashboard.
              </p>
            </Card>
          ) : ep.status === "running" ? (
            <Card className="p-0 overflow-hidden">
              <div className="aspect-[9/16] max-h-[600px] mx-auto bg-gradient-to-br from-ink-900 to-ink-950 flex items-center justify-center relative">
                <div className="text-center">
                  <div className="relative inline-flex">
                    <div className="absolute inset-0 bg-zinc-100 blur-2xl rounded-full" />
                    <div className="relative p-4 rounded-full bg-zinc-100 ring-1 ring-zinc-300">
                      <Loader2 className="h-6 w-6 text-[#1e40af] animate-spin" />
                    </div>
                  </div>
                  <div className="mt-4 text-[13px] font-medium text-zinc-800">
                    Rendering your video
                  </div>
                  <div className="text-[11px] text-zinc-500 mt-1">
                    This usually takes 2-5 minutes
                  </div>
                </div>
              </div>
            </Card>
          ) : null}

          {/* Pipeline DAG — visual flow */}
          <Card className="p-0 overflow-hidden">
            <div className="px-4 h-10 flex items-center border-b border-white/[0.04]">
              <div className="text-[12px] font-semibold text-zinc-700">
                Pipeline flow
              </div>
              <div className="flex-1" />
              <div className="text-[10.5px] text-zinc-500">
                Click <RefreshCw className="inline h-2.5 w-2.5" /> on a failed
                stage to retry
              </div>
            </div>
            <PipelineDAG
              jobs={ep.jobs}
              onRetryFromStage={async (stage: string) => {
                await api.retryFromStage(eid, stage);
                toast({
                  title: `Retrying from ${stage}`,
                  tone: "violet",
                });
              }}
            />
          </Card>

          {/* Pipeline log (text fallback) */}
          <Card className="p-0 overflow-hidden">
            <div className="px-4 h-10 flex items-center border-b border-white/[0.04]">
              <div className="text-[12px] font-semibold text-zinc-700">
                Detailed log
              </div>
              <div className="flex-1" />
              <div className="text-[11px] text-zinc-500 tnum">
                {ep.jobs.length} {ep.jobs.length === 1 ? "step" : "steps"}
              </div>
            </div>
            <div
              ref={logRef}
              className="max-h-96 overflow-y-auto divide-y divide-white/[0.03]"
            >
              {ep.jobs.length === 0 ? (
                <div className="px-4 py-8 text-center text-[12px] text-zinc-500">
                  No pipeline activity yet
                </div>
              ) : (
                ep.jobs.map((j) => <JobRow key={j.id} job={j} />)
              )}
            </div>
          </Card>
        </div>

        {/* Right: metadata */}
        <div className="space-y-6">
          {/* Virality pre-score — powered by mastertool prompt KB */}
          <ViralityPanel
            episodeId={eid}
            episodeStatus={ep.status}
            initial={(ep.config?.virality_score as EpisodeViralityScore | undefined) ?? null}
          />

          {musicSel?.title && (
            <Card className="p-4">
              <SectionHeader title="Music" />
              <div className="flex items-start gap-3">
                <div className="p-2 rounded-lg bg-violet-50 ring-1 ring-violet-200">
                  <Music2 className="h-4 w-4 text-violet-700" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-[13px] font-semibold text-zinc-900 truncate">
                    {musicSel.title}
                    {musicSel.artist ? (
                      <span className="font-normal text-zinc-500"> · {musicSel.artist}</span>
                    ) : null}
                  </div>
                  <div className="text-[11px] text-zinc-500 mt-0.5 capitalize">
                    {(musicSel.source_label || musicSel.source || "track").replace(/_/g, " ")}
                    {ep.config?.music_mux_applied === false && (
                      <span className="text-amber-700"> · mux not applied</span>
                    )}
                  </div>
                </div>
              </div>
            </Card>
          )}

          <Card className="p-4">
            <SectionHeader title="Config" />
            {Boolean(ep.config?.ugc_studio_build) && (
              <div className="mb-3 flex items-center justify-between gap-3 text-[12px] rounded-lg bg-zinc-50 ring-1 ring-zinc-200 px-3 py-2">
                <span className="text-zinc-500">Auto edit</span>
                <span className="text-zinc-800 font-medium">
                  {ep.config?.auto_edit === false ? "Off (raw video)" : "On (music + captions)"}
                </span>
              </div>
            )}
            <div className="space-y-2">
              {Object.entries(ep.config)
                .slice(0, 8)
                .map(([k, v]) => (
                  <div key={k} className="flex items-center justify-between gap-3 text-[12px]">
                    <span className="text-zinc-500 capitalize truncate">
                      {k.replace(/_/g, " ")}
                    </span>
                    <span className="text-zinc-700 font-medium truncate text-right">
                      {typeof v === "object" ? Array.isArray(v) ? `${v.length} items` : "—" : String(v)}
                    </span>
                  </div>
                ))}
            </div>
            <button
              onClick={() => {
                navigator.clipboard.writeText(JSON.stringify(ep.config, null, 2));
                toast({ title: "Config copied", tone: "emerald" });
              }}
              className="mt-3 flex items-center gap-1.5 text-[11px] text-zinc-500 hover:text-zinc-800 transition"
            >
              <Copy className="h-3 w-3" /> Copy full config
            </button>
          </Card>

          {ep.status === "done" && (
            <Card className="p-4">
              <SectionHeader title="Output" />
              <a
                href={api.outputUrl(eid)}
                target="_blank"
                rel="noreferrer"
                className="text-[11px] text-[#1e40af] hover:text-zinc-700 break-all font-mono"
              >
                {ep.output_path}
              </a>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

const JOB_STATUSES = new Set(["pending", "running", "done", "error", "cancelled"]);

function jobDisplayStatus(job: Job): "pending" | "running" | "done" | "error" | "cancelled" {
  const s = job.status.toLowerCase();
  if (JOB_STATUSES.has(s)) return s as "pending" | "running" | "done" | "error" | "cancelled";
  if (s.startsWith("done")) return "done";
  if (s.startsWith("err")) return "error";
  return "running";
}

function JobRow({ job }: { job: Job }) {
  const displayStatus = jobDisplayStatus(job);
  const detail =
    job.log ||
    (!JOB_STATUSES.has(job.status.toLowerCase()) ? job.status : "");

  const icon =
    displayStatus === "done" ? (
      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
    ) : displayStatus === "error" ? (
      <XCircle className="h-3.5 w-3.5 text-rose-400" />
    ) : displayStatus === "running" ? (
      <Loader2 className="h-3.5 w-3.5 text-[#1e40af] animate-spin" />
    ) : (
      <Clock className="h-3.5 w-3.5 text-zinc-600" />
    );

  return (
    <div className="flex items-start gap-3 px-4 py-2.5">
      <div className="mt-0.5">{icon}</div>
      <div className="flex-1 min-w-0">
        <div className="text-[12.5px] font-medium text-zinc-800 capitalize">
          {job.stage.replace(/_/g, " ")}
        </div>
        {detail && (
          <div className="text-[11px] text-zinc-500 mt-0.5 truncate font-mono">
            {detail}
          </div>
        )}
      </div>
      <div className="text-[10.5px] text-zinc-600 tnum shrink-0 mt-0.5">
        {new Date(job.updated_at * 1000).toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
        })}
      </div>
    </div>
  );
}