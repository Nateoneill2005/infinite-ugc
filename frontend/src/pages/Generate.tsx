import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  Sparkles,
  ArrowLeft,
  Zap,
  ChevronRight,
  Bookmark,
  Plus,
  Wand2,
  ChevronLeft,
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
import {
  Button,
  Card,
  SectionHeader,
  toast,
} from "@/components/ui";
import {
  STUDIOS,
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

type Step = "studio" | "preset" | "concept" | "review";

export default function Generate() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const modeParam = params.get("mode");
  const presetParam = params.get("preset");

  const initialStep: Step = presetParam
    ? "concept"
    : modeParam
      ? "preset"
      : "studio";

  const [step, setStep] = useState<Step>(initialStep);
  const [studioId, setStudioId] = useState<string | null>(modeParam);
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

  // Keep URL in sync
  useEffect(() => {
    const p = new URLSearchParams();
    if (studioId) p.set("mode", studioId);
    if (presetId) p.set("preset", presetId);
    setParams(p, { replace: true });
  }, [studioId, presetId, setParams]);

  // Load user workflows for the selected studio
  useEffect(() => {
    if (studioId && step === "preset") {
      wfApi.list(studioId).then(setStudioWorkflows).catch(() => {});
    }
  }, [studioId, step]);

  const studio = studioId ? findStudio(studioId) : undefined;
  const preset = presetId ? findPreset(presetId) : undefined;

  async function handleGenerate() {
    if (!concept.trim() || !studio) return;
    setBusy(true);
    try {
      const r = await scripts.generate(concept.trim(), undefined, autoBuild, {
        ai_model: modelId,
        output_format: formatId,
      });

      // Save workflow if requested
      if (saveAsWorkflow && workflowName.trim()) {
        try {
          await wfApi.create({
            name: workflowName.trim(),
            studio: studio.id,
            preset_id: preset?.id,
            config: r.config,
            description: preset?.description ?? "",
          });
          toast({ title: "Workflow saved", tone: "violet" });
        } catch {}
      }

      if (autoBuild) {
        toast({ title: "Building episode", description: r.title, tone: "emerald" });
        navigate(`/episodes/${r.episode_id}`);
      } else {
        // Go to storyboard review
        setScriptResult(r);
        const scenes = (r.config.scenes as Scene[]) || [];
        setReviewScenes(scenes);
        setReviewTitle(r.title);
        setStep("review");
        toast({ title: "Script generated", description: "Review and edit before rendering", tone: "emerald" });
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
      // Save updated scenes + title back to the episode
      const updatedConfig = { ...scriptResult.config, scenes: reviewScenes };
      await episodesApi.update(scriptResult.episode_id, {
        title: reviewTitle,
        config: updatedConfig,
      });
      // Trigger render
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
      toast({ title: "Save failed", description: e instanceof Error ? e.message : "", tone: "rose" });
    }
  }

  // ── Step 1: Pick studio ─────────────────────────────────────
  if (step === "studio") {
    return (
      <div className="px-6 py-6 max-w-[900px] mx-auto space-y-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">
            Create new video
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Step 1 of 3 — What are you making?
          </p>
          <StepDots step={1} total={3} />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {STUDIOS.map((s) => (
            <button
              key={s.id}
              onClick={() => {
                setStudioId(s.id);
                setStep("preset");
              }}
              className="group relative overflow-hidden rounded-xl ring-1 ring-white/[0.06] hover:ring-white/[0.12] bg-zinc-900/40 hover:bg-zinc-900/60 transition-all text-left p-5"
            >
              <div
                className={`absolute -top-12 -right-12 w-32 h-32 rounded-full bg-gradient-to-br ${s.gradient} blur-3xl opacity-20 group-hover:opacity-40 transition-opacity`}
              />
              <div className="relative">
                <div
                  className={`inline-flex p-2 rounded-lg bg-gradient-to-br ${s.gradient} ring-1 ring-white/10 shadow-lg mb-3`}
                >
                  <s.icon className="h-4 w-4 text-white" strokeWidth={2.5} />
                </div>
                <div className="text-[14px] font-semibold text-zinc-100 mb-1 flex items-center gap-1.5">
                  {s.label}
                  <ChevronRight className="h-3.5 w-3.5 text-zinc-600 group-hover:text-zinc-300 group-hover:translate-x-0.5 transition-all" />
                </div>
                <div className="text-[12px] text-zinc-500 text-pretty mb-3">
                  {s.blurb}
                </div>
                <div className="flex items-center gap-3 text-[10.5px] text-zinc-600">
                  <span className="flex items-center gap-1">
                    <Zap className="h-2.5 w-2.5" />
                    {s.estCost}
                  </span>
                  <span>·</span>
                  <span>{s.estDuration}</span>
                  <span>·</span>
                  <span>{presetsForStudio(s.id).length} presets</span>
                </div>
              </div>
            </button>
          ))}
        </div>

        {/* Workflows shortcut */}
        <Card className="p-4 bg-violet-500/[0.03] ring-violet-500/[0.08]">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-violet-500/10 ring-1 ring-violet-500/20">
              <Bookmark className="h-3.5 w-3.5 text-violet-400" />
            </div>
            <div className="flex-1">
              <div className="text-[13px] font-semibold text-zinc-100">
                Start from a saved workflow
              </div>
              <div className="text-[11.5px] text-zinc-500 mt-0.5">
                Re-use your past configs with a new concept
              </div>
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => navigate("/workflows")}
            >
              Browse workflows
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  // ── Step 2: Pick preset (or custom) ─────────────────────────
  if (step === "preset" && studio) {
    const presets = presetsForStudio(studio.id);
    return (
      <div className="px-6 py-6 max-w-[900px] mx-auto space-y-6">
        <button
          onClick={() => setStep("studio")}
          className="flex items-center gap-1.5 text-[12px] text-zinc-500 hover:text-zinc-200 transition"
        >
          <ChevronLeft className="h-3.5 w-3.5" /> Back
        </button>

        <div className="flex items-center gap-3">
          <div
            className={`p-2.5 rounded-lg bg-gradient-to-br ${studio.gradient} ring-1 ring-white/10 shadow-lg`}
          >
            <studio.icon className="h-5 w-5 text-white" strokeWidth={2.5} />
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-zinc-100">
              {studio.label}
            </h1>
            <p className="text-[12.5px] text-zinc-500">
              Step 2 of 3 — Pick a starting point
            </p>
          </div>
        </div>
        <StepDots step={2} total={3} />

        {/* Curated presets */}
        <section>
          <SectionHeader
            title="Curated presets"
            description="Tuned starting points — pick one to skip the blank page"
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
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
              onClick={() => {
                setPresetId(null);
                setStep("concept");
              }}
              className="group rounded-xl ring-1 ring-dashed ring-white/[0.1] hover:ring-violet-500/40 hover:bg-violet-500/[0.03] transition-all p-5 text-left flex flex-col items-start gap-2"
            >
              <div className="p-2 rounded-lg bg-white/[0.04] ring-1 ring-white/[0.08] group-hover:bg-violet-500/10 group-hover:ring-violet-500/30 transition">
                <Plus className="h-3.5 w-3.5 text-zinc-400 group-hover:text-violet-300" />
              </div>
              <div className="text-[14px] font-semibold text-zinc-100">
                Build your own
              </div>
              <div className="text-[12px] text-zinc-500">
                Start from a blank concept, fully custom
              </div>
            </button>
          </div>
        </section>

        {/* Your saved workflows for this studio */}
        {studioWorkflows.length > 0 && (
          <section>
            <SectionHeader
              title="Your workflows"
              description={`${studioWorkflows.length} saved for ${studio.label}`}
            />
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {studioWorkflows.map((wf) => (
                <button
                  key={wf.id}
                  onClick={() => navigate(`/workflows/${wf.id}`)}
                  className="rounded-xl ring-1 ring-white/[0.06] hover:ring-violet-500/30 bg-violet-500/[0.02] hover:bg-violet-500/[0.05] transition-all p-4 text-left"
                >
                  <div className="flex items-center gap-2 mb-1">
                    <Bookmark className="h-3 w-3 text-violet-400" />
                    <span className="text-[10.5px] uppercase tracking-wider text-violet-300 font-semibold">
                      Saved
                    </span>
                  </div>
                  <div className="text-[13px] font-semibold text-zinc-100 truncate">
                    {wf.name}
                  </div>
                  {wf.description && (
                    <div className="text-[11.5px] text-zinc-500 mt-0.5 line-clamp-2">
                      {wf.description}
                    </div>
                  )}
                  <div className="text-[10.5px] text-zinc-600 mt-2 tnum">
                    Used {wf.use_count}×
                  </div>
                </button>
              ))}
            </div>
          </section>
        )}
      </div>
    );
  }

  // ── Step 3: Enter concept and generate ──────────────────────
  if (step === "concept" && studio) {
    return (
      <div className="px-6 py-6 max-w-[900px] mx-auto space-y-6">
        <button
          onClick={() => setStep("preset")}
          className="flex items-center gap-1.5 text-[12px] text-zinc-500 hover:text-zinc-200 transition"
        >
          <ChevronLeft className="h-3.5 w-3.5" /> Presets
        </button>

        {/* Header */}
        <div className="flex items-center gap-3">
          <div
            className={`p-2.5 rounded-lg bg-gradient-to-br ${studio.gradient} ring-1 ring-white/10 shadow-lg`}
          >
            <studio.icon className="h-5 w-5 text-white" strokeWidth={2.5} />
          </div>
          <div className="flex-1">
            <div className="text-[11px] text-zinc-500">
              {studio.label}
              {preset && <> · {preset.name}</>}
            </div>
            <h1 className="text-xl font-semibold tracking-tight text-zinc-100">
              {preset ? preset.name : "Custom concept"}
            </h1>
            {preset && (
              <p className="text-[12.5px] text-zinc-500 mt-0.5">
                {preset.description}
              </p>
            )}
          </div>
        </div>

        {/* Concept */}
        <Card className="p-5">
          <SectionHeader
            title="Your concept"
            description={
              preset
                ? "One line — we'll expand it using the preset's structure"
                : "One line — we'll expand it into a full script"
            }
          />
          <ConceptEditor
            value={concept}
            onChange={setConcept}
            placeholder={preset?.example ?? studio.example}
            className="mt-1"
          />

          {/* Hook A/B variants powered by mastertool prompt KB */}
          <div className="mt-3">
            <HookVariants
              concept={concept}
              studio={studio.id}
              onPick={(h) => setConcept(h)}
            />
          </div>
        </Card>

        {/* Output format */}
        <Card className="p-5">
          <SectionHeader
            title="Output format"
            description="Where is this going? Determines aspect ratio, duration, and output type."
          />
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 mt-2">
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

        {/* AI Model */}
        <Card className="p-5">
          <SectionHeader
            title="AI model"
            description="Which model renders the visuals."
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 mt-2">
            {AI_MODELS.map((m) => {
              const active = modelId === m.id;
              return (
                <button
                  key={m.id}
                  onClick={() => setModelId(m.id)}
                  className={`text-left p-3 rounded-xl ring-1 transition-all ${
                    active
                      ? "ring-violet-500/50 bg-violet-500/[0.06]"
                      : "ring-white/[0.06] hover:ring-white/[0.12] bg-white/[0.02]"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[13px] font-semibold text-zinc-100">
                      {m.label}
                    </span>
                    <span className="text-[11px] tnum text-zinc-500">
                      {m.cost}
                    </span>
                  </div>
                  <div className="text-[11.5px] text-zinc-500 mt-0.5">
                    {m.description}
                  </div>
                  <div className="flex gap-1.5 mt-2">
                    {m.supports.map((s) => (
                      <span
                        key={s}
                        className="text-[10px] px-1.5 py-0.5 rounded bg-white/[0.04] ring-1 ring-inset ring-white/[0.04] text-zinc-400 capitalize"
                      >
                        {s}
                      </span>
                    ))}
                  </div>
                </button>
              );
            })}
          </div>
        </Card>

        {/* Options */}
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
              description="Reuse this exact setup with new concepts later"
              value={saveAsWorkflow}
              onChange={setSaveAsWorkflow}
            />
            {saveAsWorkflow && (
              <input
                value={workflowName}
                onChange={(e) => setWorkflowName(e.target.value)}
                placeholder="Workflow name (e.g. 'My Hood Cartoon style')"
                className="input mt-2"
              />
            )}
          </div>

          <div className="flex items-center justify-between mt-5 pt-4 border-t border-white/[0.04]">
            <div className="text-[11px] text-zinc-500 space-x-1.5">
              <span>
                Est. cost{" "}
                <span className="text-zinc-300 font-medium tnum">
                  {studio.estCost}
                </span>
              </span>
              <span>·</span>
              <span>{findModel(modelId)?.label ?? modelId}</span>
              <span>·</span>
              <span>{findFormat(formatId)?.label ?? formatId}</span>
            </div>
            <Button
              variant="primary"
              size="lg"
              onClick={handleGenerate}
              loading={busy}
              disabled={!concept.trim()}
              icon={!busy && <Sparkles className="h-3.5 w-3.5" />}
            >
              {autoBuild ? "Generate & Build" : "Generate Script"}
            </Button>
          </div>
        </Card>

        <Card className="p-4 bg-violet-500/[0.03] ring-violet-500/[0.08]">
          <div className="text-[11px] uppercase tracking-wider text-violet-300 font-semibold mb-2 flex items-center gap-1.5">
            <Wand2 className="h-3 w-3" /> Pro tips
          </div>
          <ul className="space-y-1.5 text-[12.5px] text-zinc-400">
            <li>• Specific scenarios beat abstract concepts</li>
            <li>• Include a hook in the first 3 seconds</li>
            <li>• Conflict + cliffhanger = high retention</li>
            <li>• Recognizable brands/characters drive thumbnail clicks</li>
          </ul>
        </Card>
      </div>
    );
  }

  // ── Step 3b: Review storyboard ────────────────────────────
  if (step === "review" && scriptResult) {
    return (
      <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
        <div>
          <button
            onClick={() => setStep("concept")}
            className="inline-flex items-center gap-1.5 text-[12px] text-zinc-500 hover:text-zinc-200 mb-3 transition"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to concept
          </button>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">
            Review storyboard
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Edit scenes, then hit render
          </p>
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

        {/* Bottom action bar */}
        <Card className="p-4">
          <div className="flex items-center justify-between">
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
              <span>·</span>
              <span>{findFormat(formatId)?.label ?? formatId}</span>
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
      </div>
    );
  }

  return null;
}

// ── Helpers ──────────────────────────────────────────────────

function StepDots({ step, total }: { step: number; total: number }) {
  return (
    <div className="flex items-center gap-1.5 mt-3">
      {Array.from({ length: total }).map((_, i) => (
        <div
          key={i}
          className={`h-1 rounded-full transition-all ${
            i + 1 === step
              ? "w-8 bg-violet-500"
              : i + 1 < step
                ? "w-4 bg-violet-500/40"
                : "w-4 bg-white/[0.06]"
          }`}
        />
      ))}
    </div>
  );
}

function PresetCard({
  preset,
  onSelect,
}: {
  preset: Preset;
  onSelect: () => void;
}) {
  return (
    <button
      onClick={onSelect}
      className="group rounded-xl ring-1 ring-white/[0.06] hover:ring-violet-500/30 bg-ink-900/40 hover:bg-ink-900/60 transition-all p-5 text-left"
    >
      <div className="text-[14px] font-semibold text-zinc-100 mb-1 flex items-center gap-1.5">
        {preset.name}
        <ChevronRight className="h-3.5 w-3.5 text-zinc-600 group-hover:text-violet-300 group-hover:translate-x-0.5 transition-all" />
      </div>
      <div className="text-[12px] text-zinc-500 text-pretty mb-3">
        {preset.description}
      </div>
      <div className="text-[11px] text-zinc-600 italic line-clamp-2">
        e.g. {preset.example}
      </div>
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
      onClick={onSelect}
      className={`text-left p-3 rounded-xl ring-1 transition-all ${
        selected
          ? "ring-violet-500/50 bg-violet-500/[0.06]"
          : "ring-white/[0.06] hover:ring-white/[0.12] bg-white/[0.02]"
      }`}
    >
      <div className="flex items-center gap-2 mb-1">
        <Icon className={`h-3.5 w-3.5 ${selected ? "text-violet-400" : "text-zinc-500"}`} />
        <span className="text-[13px] font-semibold text-zinc-100">
          {format.label}
        </span>
      </div>
      <div className="text-[11px] text-zinc-500">{format.description}</div>
      <div className="flex items-center gap-2 mt-1.5 text-[10px] text-zinc-600 tnum">
        <span>{format.aspect}</span>
        <span>·</span>
        <span>{format.duration}</span>
        <span>·</span>
        <span className="capitalize">{format.output}</span>
      </div>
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
    <div className="flex items-center justify-between p-3 rounded-lg bg-white/[0.02] ring-1 ring-inset ring-white/[0.04]">
      <div>
        <div className="text-[12.5px] font-medium text-zinc-200">{label}</div>
        <div className="text-[11px] text-zinc-500 mt-0.5">{description}</div>
      </div>
      <button
        onClick={() => onChange(!value)}
        className={`relative h-5 w-9 rounded-full transition-colors shrink-0 ${
          value ? "bg-violet-600" : "bg-white/[0.08]"
        }`}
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
