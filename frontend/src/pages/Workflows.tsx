import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Bookmark,
  Plus,
  Trash2,
  Play,
  Copy,
  Pencil,
  Search,
  ArrowLeft,
  Sparkles,
  Clock,
  TrendingUp,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { workflows as wfApi, type Workflow } from "@/lib/api";
import { trackProductEvent } from "@/hooks/useAnalytics";
import {
  Button,
  Card,
  EmptyState,
  SectionHeader,
  Skeleton,
  Tabs,
  toast,
} from "@/components/ui";
import { STUDIOS, studio as findStudio, CATEGORIES } from "@/lib/studios";

export default function WorkflowsPage() {
  const params = useParams<{ id?: string }>();
  if (params.id) return <WorkflowDetail id={Number(params.id)} />;
  return <WorkflowsList />;
}

// ── List view ────────────────────────────────────────────────

function WorkflowsList() {
  const navigate = useNavigate();
  const [wfs, setWfs] = useState<Workflow[] | null>(null);
  const [tab, setTab] = useState("all");
  const [q, setQ] = useState("");

  useEffect(() => {
    load();
  }, []);

  function load() {
    wfApi.list().then(setWfs).catch(() => setWfs([]));
  }

  const counts = useMemo(() => {
    if (!wfs) return { all: 0 };
    const c: Record<string, number> = { all: wfs.length };
    STUDIOS.forEach((s) => {
      c[s.id] = wfs.filter((w) => w.studio === s.id).length;
    });
    return c;
  }, [wfs]);

  const filtered = useMemo(() => {
    if (!wfs) return [];
    return wfs
      .filter((w) => tab === "all" || w.studio === tab)
      .filter((w) =>
        q
          ? w.name.toLowerCase().includes(q.toLowerCase()) ||
            (w.description ?? "").toLowerCase().includes(q.toLowerCase())
          : true
      );
  }, [wfs, tab, q]);

  const tabOptions = useMemo(
    () => [
      { id: "all", label: "All", count: counts.all },
      ...STUDIOS.filter((s) => (counts[s.id] ?? 0) > 0).map((s) => ({
        id: s.id,
        label: s.label,
        count: counts[s.id] ?? 0,
      })),
    ],
    [counts]
  );

  return (
    <div className="px-6 py-6 max-w-[1300px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            My Workflows
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Reusable presets you've saved from past generations
          </p>
        </div>
        <Button
          variant="primary"
          icon={<Sparkles className="h-3.5 w-3.5" />}
          onClick={() => navigate("/pipeline")}
        >
          Open workflow builder
        </Button>
      </div>
      </BlurFade>

      {wfs && wfs.length > 0 && (
        <div className="flex items-center gap-3 flex-wrap">
          <Tabs value={tab} onChange={setTab} options={tabOptions} />
          <div className="flex-1 max-w-sm relative">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-zinc-500" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search workflows..."
              className="input pl-8"
            />
          </div>
        </div>
      )}

      {wfs === null ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-40" />
          ))}
        </div>
      ) : filtered.length === 0 && wfs.length === 0 ? (
        <Card className="p-0">
          <EmptyState
            icon={<Bookmark className="h-6 w-6" />}
            title="No workflows yet"
            description="Generate an episode, then save its config as a workflow to re-run with different concepts. Workflows live across sessions and can be tagged by studio."
            action={
              <Button
                variant="primary"
                icon={<Sparkles className="h-3.5 w-3.5" />}
                onClick={() => navigate("/drama")}
              >
                Create your first
              </Button>
            }
          />
        </Card>
      ) : filtered.length === 0 ? (
        <Card className="p-0">
          <EmptyState
            icon={<Search className="h-6 w-6" />}
            title="No matches"
            description={`Nothing matches "${q}"`}
          />
        </Card>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {filtered.map((wf) => (
            <WorkflowCard key={wf.id} wf={wf} onChange={load} />
          ))}
        </div>
      )}
    </div>
  );
}

function WorkflowCard({ wf, onChange }: { wf: Workflow; onChange: () => void }) {
  const navigate = useNavigate();
  const studio = findStudio(wf.studio);

  async function handleDelete(e: React.MouseEvent) {
    e.stopPropagation();
    if (!confirm(`Delete "${wf.name}"?`)) return;
    await wfApi.delete(wf.id);
    toast({ title: "Workflow deleted", tone: "amber" });
    onChange();
  }

  async function handleDuplicate(e: React.MouseEvent) {
    e.stopPropagation();
    const copy = await wfApi.create({
      name: `${wf.name} (copy)`,
      studio: wf.studio,
      config: wf.config,
      description: wf.description ?? "",
    });
    toast({ title: "Duplicated", tone: "emerald" });
    onChange();
    navigate(`/workflows/${copy.id}`);
  }

  async function handleRun(e: React.MouseEvent) {
    e.stopPropagation();
    trackProductEvent("workflow_run", {
      feature: "pipeline_builder",
      metadata: { workflow_id: wf.id, studio: wf.studio, source: "card" },
    });
    const r = await wfApi.run(wf.id, { auto_generate: false });
    toast({ title: "Workflow run created", description: `Episode #${r.episode_id}`, tone: "emerald" });
    navigate(`/episodes/${r.episode_id}`);
  }

  return (
    <div
      onClick={() => navigate(`/workflows/${wf.id}`)}
      className="group relative overflow-hidden rounded-xl ring-1 ring-zinc-200 hover:ring-zinc-300 bg-ink-900/40 hover:bg-ink-900/60 transition-all p-5 cursor-pointer"
    >
      {studio && (
        <div
          className={`absolute -top-12 -right-12 w-32 h-32 rounded-full bg-gradient-to-br ${studio.gradient} blur-3xl opacity-20 group-hover:opacity-40 transition-opacity`}
        />
      )}

      <div className="relative">
        {/* Studio tag */}
        {studio && (
          <div className="flex items-center gap-1.5 mb-3">
            <div
              className={`p-1 rounded bg-gradient-to-br ${studio.gradient} ring-1 ring-white/10`}
            >
              <studio.icon className="h-2.5 w-2.5 text-white" strokeWidth={3} />
            </div>
            <span className="text-[10.5px] uppercase tracking-wider text-zinc-500 font-semibold">
              {studio.label}
            </span>
          </div>
        )}

        <div className="text-[14px] font-semibold text-zinc-900 mb-1 truncate">
          {wf.name}
        </div>
        {wf.description && (
          <div className="text-[12px] text-zinc-500 mt-1 line-clamp-2">
            {wf.description}
          </div>
        )}

        <div className="flex items-center gap-3 mt-4 text-[10.5px] text-zinc-600">
          <span className="flex items-center gap-1 tnum">
            <TrendingUp className="h-2.5 w-2.5" />
            {wf.use_count} runs
          </span>
          <span>·</span>
          <span className="flex items-center gap-1">
            <Clock className="h-2.5 w-2.5" />
            {timeAgo(wf.updated_at)}
          </span>
        </div>

        {/* Hover actions */}
        <div className="absolute top-0 right-0 flex items-center gap-1 opacity-0 group-hover:opacity-100 transition">
          <button
            onClick={handleRun}
            title="Run"
            className="p-1.5 rounded-md text-zinc-500 hover:text-emerald-300 hover:bg-emerald-500/10 transition"
          >
            <Play className="h-3 w-3" />
          </button>
          <button
            onClick={handleDuplicate}
            title="Duplicate"
            className="p-1.5 rounded-md text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100 transition"
          >
            <Copy className="h-3 w-3" />
          </button>
          <button
            onClick={handleDelete}
            title="Delete"
            className="p-1.5 rounded-md text-zinc-500 hover:text-rose-400 hover:bg-rose-500/10 transition"
          >
            <Trash2 className="h-3 w-3" />
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Detail view ──────────────────────────────────────────────

function WorkflowDetail({ id }: { id: number }) {
  const navigate = useNavigate();
  const [wf, setWf] = useState<Workflow | null>(null);
  const [concept, setConcept] = useState("");
  const [title, setTitle] = useState("");
  const [autoBuild, setAutoBuild] = useState(true);
  const [busy, setBusy] = useState(false);

  // Edit mode
  const [editing, setEditing] = useState(false);
  const [editName, setEditName] = useState("");
  const [editDesc, setEditDesc] = useState("");

  useEffect(() => {
    wfApi.get(id).then((w) => {
      setWf(w);
      setEditName(w.name);
      setEditDesc(w.description ?? "");
    }).catch(() => {});
  }, [id]);

  if (!wf) {
    return (
      <div className="px-6 py-6 max-w-3xl mx-auto">
        <Skeleton className="h-60" />
      </div>
    );
  }

  const studio = findStudio(wf.studio);
  const category = studio
    ? CATEGORIES.find((c) => c.id === studio.category)
    : null;

  async function handleRun() {
    if (!wf) return;
    setBusy(true);
    trackProductEvent("workflow_run", {
      feature: "pipeline_builder",
      metadata: {
        workflow_id: id,
        studio: wf.studio,
        auto_generate: autoBuild,
        source: "detail",
      },
    });
    try {
      const r = await wfApi.run(id, {
        concept: concept.trim() || undefined,
        title: title.trim() || undefined,
        auto_generate: autoBuild,
      });
      toast({
        title: autoBuild ? "Started rendering" : "Episode drafted",
        description: r.title,
        tone: "emerald",
      });
      navigate(`/episodes/${r.episode_id}`);
    } catch (e) {
      toast({
        title: "Run failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleSave() {
    const updated = await wfApi.update(id, {
      name: editName.trim(),
      description: editDesc.trim(),
    });
    trackProductEvent("workflow_save", {
      feature: "pipeline_builder",
      metadata: { workflow_id: id, studio: wf!.studio },
    });
    setWf(updated);
    setEditing(false);
    toast({ title: "Workflow updated", tone: "emerald" });
  }

  async function handleDelete() {
    if (!confirm(`Delete "${wf!.name}"?`)) return;
    await wfApi.delete(id);
    toast({ title: "Deleted", tone: "amber" });
    navigate("/workflows");
  }

  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <button
        onClick={() => navigate("/workflows")}
        className="flex items-center gap-1.5 text-[12px] text-zinc-500 hover:text-zinc-800 transition"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> All workflows
      </button>

      {/* Header */}
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-start gap-3 min-w-0 flex-1">
          {studio && (
            <div
              className={`p-2.5 rounded-lg bg-gradient-to-br ${studio.gradient} ring-1 ring-white/10 shadow-lg shrink-0`}
            >
              <studio.icon className="h-5 w-5 text-white" strokeWidth={2.5} />
            </div>
          )}
          <div className="min-w-0 flex-1">
            <div className="text-[11px] text-zinc-500">
              {category?.label}
              {studio && <> · {studio.label}</>}
            </div>
            {editing ? (
              <input
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                className="input mt-1 text-xl font-semibold"
              />
            ) : (
              <h1 className="text-xl font-semibold tracking-tight text-zinc-900 truncate">
                {wf.name}
              </h1>
            )}
            <div className="text-[11px] text-zinc-500 mt-1 tnum">
              {wf.use_count} runs · updated {timeAgo(wf.updated_at)}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {editing ? (
            <>
              <Button variant="ghost" size="sm" onClick={() => setEditing(false)}>
                Cancel
              </Button>
              <Button variant="primary" size="sm" onClick={handleSave}>
                Save
              </Button>
            </>
          ) : (
            <>
              <Button
                variant="ghost"
                size="sm"
                icon={<Pencil className="h-3 w-3" />}
                onClick={() => setEditing(true)}
              >
                Edit
              </Button>
              <Button
                variant="danger"
                size="sm"
                icon={<Trash2 className="h-3 w-3" />}
                onClick={handleDelete}
              >
                Delete
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Two columns */}
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_360px] gap-6">
        {/* Left: run panel */}
        <Card className="p-5">
          <SectionHeader
            title="Run this workflow"
            description="Optionally override the concept and title for this run"
          />

          <div className="space-y-3">
            <div>
              <label className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold">
                Concept (optional)
              </label>
              <textarea
                value={concept}
                onChange={(e) => setConcept(e.target.value)}
                placeholder={
                  studio?.example ?? "Leave blank to use the workflow's saved concept"
                }
                rows={3}
                className="input mt-1 resize-none"
              />
            </div>
            <div>
              <label className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold">
                Title (optional)
              </label>
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder={`Defaults to "${wf.name}"`}
                className="input mt-1"
              />
            </div>

            <div className="flex items-center justify-between p-3 rounded-lg bg-zinc-50 ring-1 ring-inset ring-white/[0.04]">
              <div>
                <div className="text-[12.5px] font-medium text-zinc-800">
                  Auto-render
                </div>
                <div className="text-[11px] text-zinc-500 mt-0.5">
                  Start rendering immediately after creating the episode
                </div>
              </div>
              <button
                onClick={() => setAutoBuild(!autoBuild)}
                className={`relative h-5 w-9 rounded-full transition-colors ${
                  autoBuild ? "bg-zinc-800" : "bg-zinc-200"
                }`}
              >
                <span
                  className={`absolute top-0.5 left-0.5 h-4 w-4 rounded-full bg-white transition-transform ${
                    autoBuild ? "translate-x-4" : ""
                  }`}
                />
              </button>
            </div>
          </div>

          <div className="flex items-center justify-between mt-5 pt-4 border-t border-white/[0.04]">
            <div className="text-[11px] text-zinc-500">
              Est. cost{" "}
              <span className="text-zinc-700 font-medium tnum">
                {studio?.estCost ?? "—"}
              </span>
            </div>
            <Button
              variant="primary"
              size="lg"
              loading={busy}
              icon={!busy && <Play className="h-3.5 w-3.5" />}
              onClick={handleRun}
            >
              Run workflow
            </Button>
          </div>
        </Card>

        {/* Right: metadata */}
        <div className="space-y-3">
          <Card className="p-4">
            <SectionHeader title="Description" />
            {editing ? (
              <textarea
                value={editDesc}
                onChange={(e) => setEditDesc(e.target.value)}
                rows={4}
                className="input resize-none"
                placeholder="What does this workflow produce?"
              />
            ) : (
              <p className="text-[12.5px] text-zinc-400 text-pretty">
                {wf.description || (
                  <span className="text-zinc-600 italic">No description</span>
                )}
              </p>
            )}
          </Card>

          <Card className="p-4">
            <SectionHeader title="Config snapshot" />
            <div className="space-y-1.5 max-h-80 overflow-y-auto">
              {Object.entries(wf.config)
                .slice(0, 12)
                .map(([k, v]) => (
                  <div
                    key={k}
                    className="flex items-start justify-between gap-3 text-[11.5px]"
                  >
                    <span className="text-zinc-500 capitalize truncate">
                      {k.replace(/_/g, " ")}
                    </span>
                    <span className="text-zinc-700 font-mono truncate text-right">
                      {typeof v === "object"
                        ? Array.isArray(v)
                          ? `[${v.length}]`
                          : "{…}"
                        : String(v).slice(0, 30)}
                    </span>
                  </div>
                ))}
            </div>
            <button
              onClick={() => {
                navigator.clipboard.writeText(
                  JSON.stringify(wf.config, null, 2),
                );
                toast({ title: "Config copied", tone: "emerald" });
              }}
              className="mt-3 flex items-center gap-1.5 text-[11px] text-zinc-500 hover:text-zinc-800 transition"
            >
              <Copy className="h-3 w-3" /> Copy full config
            </button>
          </Card>
        </div>
      </div>
    </div>
  );
}

function timeAgo(ts: number): string {
  const s = Math.floor(Date.now() / 1000 - ts);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}