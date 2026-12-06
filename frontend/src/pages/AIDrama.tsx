/** /drama — AI Drama: episodic scripts, series, cast, storyboard review. */
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  Clapperboard,
  Sparkles,
  Zap,
  ChevronRight,
  ChevronLeft,
  Bookmark,
  Plus,
  ArrowLeft,
  Film,
  Users,
} from "lucide-react";
import {
  scripts,
  episodes as episodesApi,
  workflows as wfApi,
  type Workflow,
  type Scene,
  type ScriptResult,
} from "@/lib/api";
import { StoryboardEditor } from "@/components/StoryboardEditor";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import { AppPage } from "@/components/layout/AppPage";
import {
  studio as findStudio,
  presetsForStudio,
  preset as findPreset,
  type Preset,
} from "@/lib/studios";
import { ConceptEditor } from "@/components/ConceptEditor";
import { HookVariants } from "@/components/HookVariants";
import {
  AI_MODELS,
  OUTPUT_FORMATS,
  DEFAULT_MODEL,
  DEFAULT_FORMAT,
  findModel,
  findFormat,
  type OutputFormat,
} from "@/lib/formats";

const STUDIO_ID = "drama";

type Step = "preset" | "concept" | "review";

export default function AIDrama() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const presetParam = params.get("preset");

  const [step, setStep] = useState<Step>(presetParam ? "concept" : "preset");
  const [presetId, setPresetId] = useState<string | null>(presetParam);
  const [concept, setConcept] = useState("");
  const [modelId, setModelId] = useState(DEFAULT_MODEL);
  const [formatId, setFormatId] = useState(DEFAULT_FORMAT);
  const [autoBuild, setAutoBuild] = useState(false);
  const [busy, setBusy] = useState(false);
  const [saveAsWorkflow, setSaveAsWorkflow] = useState(false);
  const [workflowName, setWorkflowName] = useState("");
  const [studioWorkflows, setStudioWorkflows] = useState<Workflow[]>([]);
  const [scriptResult, setScriptResult] = useState<ScriptResult | null>(null);
  const [reviewScenes, setReviewScenes] = useState<Scene[]>([]);
  const [reviewTitle, setReviewTitle] = useState("");

  const studio = findStudio(STUDIO_ID)!;
  const preset = presetId ? findPreset(presetId) : undefined;
  const presets = presetsForStudio(STUDIO_ID);

  useEffect(() => {
    const p = new URLSearchParams();
    if (presetId) p.set("preset", presetId);
    setParams(p, { replace: true });
  }, [presetId, setParams]);

  useEffect(() => {
    if (step === "preset") {
      wfApi.list(STUDIO_ID).then(setStudioWorkflows).catch(() => {});
    }
  }, [step]);

  async function handleGenerate() {
    if (!concept.trim()) return;
    setBusy(true);
    try {
      const r = await scripts.generate(concept.trim(), undefined, autoBuild, {
        ai_model: modelId,
        output_format: formatId,
      });

      if (saveAsWorkflow && workflowName.trim()) {
        try {
          await wfApi.create({
            name: workflowName.trim(),
            studio: STUDIO_ID,
            preset_id: preset?.id,
            config: r.config,
            description: preset?.description ?? "",
          });
          toast({ title: "Workflow saved", tone: "violet" });
        } catch {
          /* non-blocking */
        }
      }

      if (autoBuild) {
        toast({ title: "Building episode", description: r.title, tone: "emerald" });
        navigate(`/episodes/${r.episode_id}`);
      } else {
        setScriptResult(r);
        setReviewScenes((r.config.scenes as Scene[]) || []);
        setReviewTitle(r.title);
        setStep("review");
        toast({
          title: "Script generated",
          description: "Review and edit before rendering",
          tone: "emerald",
        });
      }
    } catch (e) {
      toast({
        title: "Generation failed",
        description: e instanceof Error ? e.message : "Unknown error",
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleStartRender() {
    if (!scriptResult) return;
    setBusy(true);
    try {
      const updatedConfig = { ...scriptResult.config, scenes: reviewScenes };
      await episodesApi.update(scriptResult.episode_id, {
        title: reviewTitle,
        config: updatedConfig,
      });
      await episodesApi.generate(scriptResult.episode_id);
      toast({ title: "Rendering started", description: reviewTitle, tone: "emerald" });
      navigate(`/episodes/${scriptResult.episode_id}`);
    } catch (e) {
      toast({
        title: "Failed to start render",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveDraft() {
    if (!scriptResult) return;
    try {
      const updatedConfig = { ...scriptResult.config, scenes: reviewScenes };
      await episodesApi.update(scriptResult.episode_id, {
        title: reviewTitle,
        config: updatedConfig,
      });
      toast({ title: "Draft saved", tone: "emerald" });
      navigate(`/episodes/${scriptResult.episode_id}`);
    } catch (e) {
      toast({
        title: "Save failed",
        description: e instanceof Error ? e.message : "",
        tone: "rose",
      });
    }
  }

  if (step === "review" && scriptResult) {
    return (
      <AppPage wide className="max-w-[1100px] space-y-6">
        <div>
          <button
            type="button"
            onClick={() => setStep("concept")}
            className="mb-3 inline-flex items-center gap-1.5 text-[12px] text-zinc-500 transition hover:text-zinc-800"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to concept
          </button>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Review storyboard
          </h1>
          <p className="mt-1 text-[13px] text-zinc-600">Edit scenes, then start render</p>
          <StepDots step={3} total={3} />
        </div>

        <Card className="p-5">
          <StoryboardEditor
            scenes={reviewScenes}
            title={reviewTitle}
            onChange={(scenes, title) => {
              setReviewScenes(scenes);
              setReviewTitle(title);
            }}
          />
        </Card>

        <Card className="p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-[11px] text-zinc-500 space-x-1.5">
              <span>
                {reviewScenes.length} scene{reviewScenes.length !== 1 ? "s" : ""}
              </span>
              <span>·</span>
              <span>
                ~{reviewScenes.reduce((s, sc) => s + (sc.duration || 5), 0)}s total
              </span>
              <span>·</span>
              <span>{findModel(modelId)?.label ?? modelId}</span>
            </div>
            <div className="flex items-center gap-2">
              <Button variant="ghost" size="md" onClick={handleSaveDraft}>
                Save as draft
              </Button>
              <Button
                variant="primary"
                size="lg"
                onClick={handleStartRender}
                loading={busy}
                disabled={reviewScenes.length === 0}
                icon={!busy && <Zap className="h-3.5 w-3.5" />}
              >
                Start render
              </Button>
            </div>
          </div>
        </Card>
      </AppPage>
    );
  }

  if (step === "concept") {
    return (
      <AppPage className="max-w-[900px] space-y-6">
        <button
          type="button"
          onClick={() => setStep("preset")}
          className="flex items-center gap-1.5 text-[12px] text-zinc-500 transition hover:text-zinc-800"
        >
          <ChevronLeft className="h-3.5 w-3.5" /> Presets
        </button>

        <DramaHeader studio={studio} preset={preset} step={2} />

        <Card className="p-5">
          <SectionHeader
            title="Your concept"
            description={
              preset
                ? "One line — we'll expand it using the preset structure"
                : "One line — we'll expand it into a full episodic script"
            }
          />
          <ConceptEditor
            value={concept}
            onChange={setConcept}
            placeholder={preset?.example ?? studio.example}
            className="mt-1"
          />
          <div className="mt-3">
            <HookVariants
              concept={concept}
              studio={STUDIO_ID}
              onPick={(h) => setConcept(h)}
            />
          </div>
        </Card>

        <Card className="p-5">
          <SectionHeader
            title="Output format"
            description="Platform and aspect ratio for this episode"
          />
          <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3">
            {OUTPUT_FORMATS.map((f) => (
              <FormatCard
                key={f.id}
                format={f}
                selected={formatId === f.id}
                onSelect={() => setFormatId(f.id)}
              />
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <SectionHeader title="AI model" description="Visual rendering model" />
          <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
            {AI_MODELS.map((m) => {
              const active = modelId === m.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setModelId(m.id)}
                  className={`rounded-xl border p-3 text-left transition-all ${
                    active
                      ? "border-zinc-900 bg-zinc-50"
                      : "border-zinc-200 bg-white hover:border-zinc-300"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[13px] font-semibold text-zinc-900">{m.label}</span>
                    <span className="tnum text-[11px] text-zinc-500">{m.cost}</span>
                  </div>
                  <div className="mt-0.5 text-[11.5px] text-zinc-600">{m.description}</div>
                </button>
              );
            })}
          </div>
        </Card>

        <Card className="p-5">
          <SectionHeader title="Options" />
          <div className="space-y-2">
            <ToggleRow
              label="Auto-build after script"
              description="Skip review — start rendering immediately"
              value={autoBuild}
              onChange={setAutoBuild}
            />
            <ToggleRow
              label="Save as workflow"
              description="Reuse this setup with new concepts later"
              value={saveAsWorkflow}
              onChange={setSaveAsWorkflow}
            />
            {saveAsWorkflow && (
              <input
                value={workflowName}
                onChange={(e) => setWorkflowName(e.target.value)}
                placeholder="Workflow name (e.g. Hood Cartoon style)"
                className="input mt-2"
              />
            )}
          </div>
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-zinc-200 pt-4">
            <div className="text-[11px] text-zinc-500">
              Est. {studio.estCost} · {findModel(modelId)?.label} · {findFormat(formatId)?.label}
            </div>
            <Button
              variant="primary"
              size="lg"
              onClick={handleGenerate}
              loading={busy}
              disabled={!concept.trim()}
              icon={!busy && <Sparkles className="h-3.5 w-3.5" />}
            >
              {autoBuild ? "Generate & build" : "Generate script"}
            </Button>
          </div>
        </Card>
      </AppPage>
    );
  }

  return (
    <AppPage className="max-w-[900px] space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-zinc-200 bg-zinc-50 text-zinc-900">
            <Clapperboard className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-zinc-900">AI Drama</h1>
            <p className="mt-0.5 text-[13px] text-zinc-600">
              Episodic shorts — hood cartoons, love island, brainrot
            </p>
            <StepDots step={1} total={3} />
          </div>
        </div>
        <DramaQuickLinks />
      </div>

      <section>
        <SectionHeader
          title="Pick a preset"
          description="Tuned starting points for your next episode"
        />
        <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {presets.map((p) => (
            <PresetCard
              key={p.id}
              preset={p}
              onSelect={() => {
                setPresetId(p.id);
                setStep("concept");
                setConcept("");
              }}
            />
          ))}
          <button
            type="button"
            onClick={() => {
              setPresetId(null);
              setStep("concept");
            }}
            className="flex flex-col items-start gap-2 rounded-xl border border-dashed border-zinc-300 bg-white p-5 text-left transition hover:border-zinc-400 hover:bg-zinc-50"
          >
            <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-2">
              <Plus className="h-3.5 w-3.5 text-zinc-600" />
            </div>
            <div className="text-[14px] font-semibold text-zinc-900">Custom concept</div>
            <div className="text-[12px] text-zinc-600">Start from a blank idea</div>
          </button>
        </div>
      </section>

      {studioWorkflows.length > 0 && (
        <section>
          <SectionHeader
            title="Your drama workflows"
            description={`${studioWorkflows.length} saved — open or reuse`}
          />
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {studioWorkflows.map((wf) => (
              <button
                key={wf.id}
                type="button"
                onClick={() => navigate(`/workflows/${wf.id}`)}
                className="rounded-xl border border-zinc-200 bg-white p-4 text-left transition hover:border-zinc-300 hover:shadow-sm"
              >
                <div className="mb-1 flex items-center gap-2">
                  <Bookmark className="h-3 w-3 text-[#1e40af]" />
                  <span className="text-[10.5px] font-semibold uppercase tracking-wider text-zinc-500">
                    Saved
                  </span>
                </div>
                <div className="truncate text-[13px] font-semibold text-zinc-900">{wf.name}</div>
                {wf.description && (
                  <div className="mt-0.5 line-clamp-2 text-[11.5px] text-zinc-600">
                    {wf.description}
                  </div>
                )}
                <div className="tnum mt-2 text-[10.5px] text-zinc-500">Used {wf.use_count}×</div>
              </button>
            ))}
          </div>
        </section>
      )}

      <Card className="flex items-center gap-3 border-zinc-200 bg-zinc-50 p-4">
        <Bookmark className="h-4 w-4 shrink-0 text-[#1e40af]" />
        <div className="flex-1 min-w-0">
          <div className="text-[13px] font-semibold text-zinc-900">All saved workflows</div>
          <div className="text-[11.5px] text-zinc-600">Re-use configs across studios</div>
        </div>
        <Button variant="secondary" size="sm" onClick={() => navigate("/workflows")}>
          Browse
        </Button>
      </Card>
    </AppPage>
  );
}

function DramaQuickLinks() {
  const links = [
    { to: "/episodes", icon: Film, label: "My Videos" },
    { to: "/avatars?tab=cast", icon: Users, label: "Cast" },
  ];
  return (
    <div className="flex flex-wrap gap-2">
      {links.map(({ to, icon: Icon, label }) => (
        <Link
          key={to}
          to={to}
          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-[12px] font-medium text-zinc-700 transition hover:border-zinc-300 hover:bg-zinc-50"
        >
          <Icon className="h-3.5 w-3.5 text-zinc-500" />
          {label}
        </Link>
      ))}
    </div>
  );
}

function DramaHeader({
  studio,
  preset,
  step,
}: {
  studio: ReturnType<typeof findStudio>;
  preset?: Preset;
  step: number;
}) {
  if (!studio) return null;
  const Icon = studio.icon;
  return (
    <div className="flex items-center gap-3">
      <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-2.5">
        <Icon className="h-5 w-5 text-zinc-900" strokeWidth={2} />
      </div>
      <div className="flex-1">
        <div className="text-[11px] text-zinc-500">
          AI Drama{preset && <> · {preset.name}</>}
        </div>
        <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
          {preset ? preset.name : "Custom concept"}
        </h1>
        {preset && <p className="mt-0.5 text-[12.5px] text-zinc-600">{preset.description}</p>}
        <StepDots step={step} total={3} />
      </div>
    </div>
  );
}

function StepDots({ step, total }: { step: number; total: number }) {
  return (
    <div className="mt-3 flex items-center gap-1.5">
      {Array.from({ length: total }).map((_, i) => (
        <div
          key={i}
          className={`h-1 rounded-full transition-all ${
            i + 1 === step
              ? "w-8 bg-zinc-900"
              : i + 1 < step
                ? "w-4 bg-zinc-400"
                : "w-4 bg-zinc-200"
          }`}
        />
      ))}
    </div>
  );
}

function PresetCard({ preset, onSelect }: { preset: Preset; onSelect: () => void }) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className="group rounded-xl border border-zinc-200 bg-white p-5 text-left transition hover:border-zinc-300 hover:shadow-sm"
    >
      <div className="mb-1 flex items-center gap-1.5 text-[14px] font-semibold text-zinc-900">
        {preset.name}
        <ChevronRight className="h-3.5 w-3.5 text-zinc-400 transition group-hover:translate-x-0.5 group-hover:text-zinc-700" />
      </div>
      <div className="mb-3 text-[12px] text-pretty text-zinc-600">{preset.description}</div>
      <div className="line-clamp-2 text-[11px] italic text-zinc-500">e.g. {preset.example}</div>
    </button>
  );
}

function FormatCard({
  format,
  selected,
  onSelect,
}: {
  format: OutputFormat;
  selected: boolean;
  onSelect: () => void;
}) {
  const Icon = format.icon;
  return (
    <button
      type="button"
      onClick={onSelect}
      className={`rounded-xl border p-3 text-left transition-all ${
        selected
          ? "border-zinc-900 bg-zinc-50"
          : "border-zinc-200 bg-white hover:border-zinc-300"
      }`}
    >
      <div className="mb-1 flex items-center gap-2">
        <Icon className={`h-3.5 w-3.5 ${selected ? "text-[#1e40af]" : "text-zinc-500"}`} />
        <span className="text-[13px] font-semibold text-zinc-900">{format.label}</span>
      </div>
      <div className="text-[11px] text-zinc-600">{format.description}</div>
    </button>
  );
}

function ToggleRow({
  label,
  description,
  value,
  onChange,
}: {
  label: string;
  description: string;
  value: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <div className="flex items-center justify-between rounded-lg border border-zinc-200 bg-zinc-50 p-3">
      <div>
        <div className="text-[12.5px] font-medium text-zinc-800">{label}</div>
        <div className="mt-0.5 text-[11px] text-zinc-600">{description}</div>
      </div>
      <button
        type="button"
        onClick={() => onChange(!value)}
        className={`relative h-5 w-9 shrink-0 rounded-full transition-colors ${
          value ? "bg-zinc-900" : "bg-zinc-200"
        }`}
        aria-pressed={value}
      >
        <span
          className={`absolute top-0.5 left-0.5 h-4 w-4 rounded-full bg-white transition-transform ${
            value ? "translate-x-4" : ""
          }`}
        />
      </button>
    </div>
  );
}
