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
} from "lucide-react";
import { PipelineDAG } from "@/components/PipelineDAG";
import { ViralityPanel } from "@/components/ViralityPanel";
import {
  episodes as api,
  workflows as wfApi,
  type Episode,
  type Job,
  type Scene,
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
  const logRef = useRef<HTMLDivElement>(null);
  const [editing, setEditing] = useState(false);
  const [editScenes, setEditScenes] = useState<Scene[]>([]);
  const [editTitle, setEditTitle] = useState("");

  useEffect(() => {
    if (!eid) return;
    api.get(eid).then(setEp).catch(() => {});
  }, [eid]);

  useEffect(() => {
    if (!ep || ep.status !== "running") return;
    const es = new EventSource(api.streamUrl(eid));
    es.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data);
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
              : prev
          );
        }
        if (data.type === "status") {
          setEp((prev) => (prev ? { ...prev, status: data.status } : prev));
          if (["done", "error", "cancelled"].includes(data.status)) {
            es.close();
            toast({
              title: `Episode ${data.status}`,
              description: ep?.title,
              tone: data.status === "done" ? "emerald" : "rose",
            });
            // refresh full episode in case output_path was set
            api.get(eid).then(setEp).catch(() => {});
          }
        }
      } catch {}
    };
    return () => es.close();
  }, [ep?.status, eid]);

  useEffect(() => {
    logRef.current?.scrollTo(0, logRef.current.scrollHeight);
  }, [ep?.jobs.length]);

  if (!ep) {
    return (
      <div className="px-6 py-12 max-w-4xl mx-auto flex items-center gap-2 text-zinc-500">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading...
      </div>
    );
  }

  async function handleGenerate() {
    try {
      await api.generate(eid);
      setEp((prev) => (prev ? { ...prev, status: "running" } : prev));
      toast({ title: "Started rendering", tone: "violet" });
    } catch (err) {
      toast({
        title: "Failed to start",
        description: err instanceof Error ? err.message : "",
        tone: "rose",
      });
    }
  }

  async function handleCancel() {
    await api.cancel(eid);
    setEp((prev) => (prev ? { ...prev, status: "cancelled" } : prev));
    toast({ title: "Cancelled", tone: "amber" });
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
      <div>
        <Link
          to="/episodes"
          className="inline-flex items-center gap-1.5 text-[12px] text-zinc-500 hover:text-zinc-200 mb-3 transition"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> All episodes
        </Link>

        <div className="flex items-start justify-between gap-4">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-1">
              <span className="text-[11px] text-zinc-600 tnum">#{ep.id}</span>
              <StatusPill status={ep.status} />
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-zinc-100 text-balance">
              {ep.title}
            </h1>
            <p className="text-[12px] text-zinc-500 mt-1">
              Created {new Date(ep.created_at * 1000).toLocaleString()}
            </p>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {ep.status === "draft" && (
              <Button
                variant="primary"
                size="md"
                icon={<Play className="h-3.5 w-3.5" />}
                onClick={handleGenerate}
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
            {(ep.status === "error" || ep.status === "cancelled") && (
              <Button
                variant="primary"
                size="md"
                icon={<Sparkles className="h-3.5 w-3.5" />}
                onClick={handleGenerate}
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
          {ep.status === "done" && ep.output_path ? (
            <Card className="p-0 overflow-hidden">
              <div className="aspect-[9/16] max-h-[600px] mx-auto bg-black flex items-center justify-center">
                <video
                  src={api.outputUrl(eid)}
                  controls
                  autoPlay
                  loop
                  className="h-full"
                />
              </div>
            </Card>
          ) : ep.status === "running" ? (
            <Card className="p-0 overflow-hidden">
              <div className="aspect-[9/16] max-h-[600px] mx-auto bg-gradient-to-br from-ink-900 to-ink-950 flex items-center justify-center relative">
                <div className="text-center">
                  <div className="relative inline-flex">
                    <div className="absolute inset-0 bg-violet-500/20 blur-2xl rounded-full" />
                    <div className="relative p-4 rounded-full bg-violet-500/10 ring-1 ring-violet-500/30">
                      <Loader2 className="h-6 w-6 text-violet-400 animate-spin" />
                    </div>
                  </div>
                  <div className="mt-4 text-[13px] font-medium text-zinc-200">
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
              <div className="text-[12px] font-semibold text-zinc-300">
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
              <div className="text-[12px] font-semibold text-zinc-300">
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
          <ViralityPanel episodeId={eid} />

          <Card className="p-4">
            <SectionHeader title="Config" />
            <div className="space-y-2">
              {Object.entries(ep.config)
                .slice(0, 8)
                .map(([k, v]) => (
                  <div key={k} className="flex items-center justify-between gap-3 text-[12px]">
                    <span className="text-zinc-500 capitalize truncate">
                      {k.replace(/_/g, " ")}
                    </span>
                    <span className="text-zinc-300 font-medium truncate text-right">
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
              className="mt-3 flex items-center gap-1.5 text-[11px] text-zinc-500 hover:text-zinc-200 transition"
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
                className="text-[11px] text-violet-400 hover:text-violet-300 break-all font-mono"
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

function JobRow({ job }: { job: Job }) {
  const icon =
    job.status === "done" ? (
      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
    ) : job.status === "error" ? (
      <XCircle className="h-3.5 w-3.5 text-rose-400" />
    ) : job.status === "running" ? (
      <Loader2 className="h-3.5 w-3.5 text-violet-400 animate-spin" />
    ) : (
      <Clock className="h-3.5 w-3.5 text-zinc-600" />
    );

  return (
    <div className="flex items-start gap-3 px-4 py-2.5">
      <div className="mt-0.5">{icon}</div>
      <div className="flex-1 min-w-0">
        <div className="text-[12.5px] font-medium text-zinc-200 capitalize">
          {job.stage.replace(/_/g, " ")}
        </div>
        {job.log && (
          <div className="text-[11px] text-zinc-500 mt-0.5 truncate font-mono">
            {job.log}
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
