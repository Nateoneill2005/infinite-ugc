/** Clone Reel — upload or paste a reel URL; get UGC deconstruction + Seedance prompt. */
import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Copy, Film, Link2, Sparkles, Upload, ArrowRight, Layers, X } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { ActorFacePicker } from "@/components/ActorFacePicker";
import { AppPage } from "@/components/layout/AppPage";
import { cloneReel, type CloneReelResult } from "@/lib/api";
import type { FacePick } from "@/lib/actorFaceRefs";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import { trackProductEvent } from "@/hooks/useAnalytics";
import { WorkflowMusicSection } from "@/components/ugc-studio";
import { serializeMusicSelection } from "@/components/ugc-studio/operatorUtils";
import type { MusicSelection } from "@/components/ugc-studio/types";
import {
  saveStudioConcept,
  saveStudioSeedanceStyleId,
  formatCloneReelPromptDisplay,
  STUDIO_BUILD_PATH,
} from "@/lib/studioHandoff";

const MAX_VIDEO_MB = 24;

type Phase = "idle" | "uploading" | "deconstructing" | "analyzing" | "prompting" | "done";

const PHASE_LABEL: Record<Exclude<Phase, "idle" | "done">, string> = {
  uploading: "Uploading video…",
  deconstructing: "Deconstructing UGC elements…",
  analyzing: "Running viral content analyst…",
  prompting: "Generating Seedance prompt…",
};

export default function CloneReelPage() {
  const navigate = useNavigate();
  const fileRef = useRef<HTMLInputElement>(null);
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [phase, setPhase] = useState<Phase>("idle");
  const [result, setResult] = useState<CloneReelResult | null>(null);
  const [facePick, setFacePick] = useState<FacePick | null>(null);
  const [templatizeOpen, setTemplatizeOpen] = useState(false);
  const [formatName, setFormatName] = useState("");
  const [templatizing, setTemplatizing] = useState(false);
  const [savedFormatId, setSavedFormatId] = useState<string | null>(null);
  const [musicSelection, setMusicSelection] = useState<MusicSelection | null>(null);

  const musicDurationS =
    result?.target_seconds ??
    result?.studio_prefill?.target_seconds ??
    (result?.num_sections ?? 1) * 15;

  const musicVibeHints = {
    hook_text:
      result?.studio_prefill?.hook ||
      (typeof result?.viral_analysis?.hook_type === "string"
        ? result.viral_analysis.hook_type
        : "") ||
      "",
    mood: result?.studio_prefill?.angle || "ugc",
    visual_vibe: result?.studio_prefill?.motion_prompt?.slice(0, 120) || "",
    pace: musicDurationS <= 20 ? "fast" : musicDurationS >= 45 ? "slow" : "medium",
  };

  const busy = phase !== "idle" && phase !== "done";

  const hasPromptForTemplatize =
    Boolean(result?.seedance_prompt?.trim()) || Boolean(result?.sections?.length);

  function handleFileSelect(next: File | null) {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setFile(next);
    setPreviewUrl(next ? URL.createObjectURL(next) : null);
  }

  async function handleAnalyze() {
    if (!file && !url.trim()) {
      toast({ title: "Add a video file or reel URL", tone: "amber" });
      return;
    }
    if (file && file.size > MAX_VIDEO_MB * 1024 * 1024) {
      toast({
        title: `Video must be under ${MAX_VIDEO_MB}MB for Gemini analysis`,
        tone: "amber",
      });
      return;
    }
    setResult(null);
    setPhase("uploading");
    trackProductEvent("clone_reel_analyze", {
      feature: "ugc_studio",
      metadata: { has_file: Boolean(file), has_url: Boolean(url.trim()) },
    });
    try {
      setPhase("deconstructing");
      const data = await cloneReel.analyze({ file: file ?? undefined, url: url.trim() || undefined });
      setPhase("done");
      setResult(data);
      if (data.ok) {
        toast({ title: "Reel cloned — prompt ready", tone: "emerald" });
      } else if (data.analysis) {
        toast({
          title: data.error || "Prompt step failed — deconstruction saved",
          tone: "amber",
        });
      } else {
        toast({ title: data.error || "Analysis failed", tone: "amber" });
      }
    } catch (e) {
      setPhase("idle");
      toast({
        title: e instanceof Error ? e.message : "Analysis failed",
        tone: "amber",
      });
    }
  }

  function handleSendToStudio() {
    const prefill = result?.studio_prefill;
    const hasPrompt =
      Boolean(result?.seedance_prompt?.trim()) ||
      Boolean(prefill?.motion_prompt?.trim()) ||
      Boolean(result?.sections?.length);
    if (!hasPrompt) {
      toast({ title: "Generate a Seedance prompt first", tone: "amber" });
      return;
    }
    if (!facePick) {
      toast({
        title: "Pick your avatar for @image_1",
        description: "Select a Cast character or Actor Library face before opening Studio.",
        tone: "amber",
      });
      return;
    }
    const id =
      typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : String(Date.now());
    const hook =
      prefill?.hook ||
      (typeof result?.viral_analysis?.hook_type === "string"
        ? result.viral_analysis.hook_type
        : "") ||
      result?.analysis?.split("\n").find((l) => l.trim())?.slice(0, 120) ||
      "Cloned reel";
    const seedancePrompt = (
      prefill?.motion_prompt ||
      result?.seedance_prompt ||
      result?.sections?.[0]?.motion_prompt ||
      ""
    ).trim();
    const draft = {
      id,
      source: "clone_reel" as const,
      created_at: Date.now(),
      source_url: result?.source_url || url.trim() || undefined,
      analysis: result?.analysis || "",
      viral_analysis: result?.viral_analysis,
      face_reference_media: facePick.ref,
      studio_prefill: {
        title: prefill?.title || "Cloned reel — UGC",
        hook,
        angle: prefill?.angle || "clone",
        concept: prefill?.concept || hook,
        motion_prompt: seedancePrompt,
        target_seconds: result?.target_seconds ?? prefill?.target_seconds ?? 15,
        num_sections: result?.num_sections ?? prefill?.num_sections ?? 1,
        source_duration_s: result?.source_duration_s ?? prefill?.source_duration_s,
        sections: result?.sections ?? prefill?.sections,
      },
      music_selection: serializeMusicSelection(musicSelection),
    };
    try {
      localStorage.setItem(`ds_studio_draft:${id}`, JSON.stringify(draft));
    } catch {
      toast({ title: "Could not save draft", tone: "amber" });
      return;
    }
    saveStudioConcept(seedancePrompt);
    const clipNote =
      (result?.num_sections ?? 1) > 1
        ? ` (${result?.num_sections} clips × 15s)`
        : "";
    toast({ title: `Opening Studio with your avatar + prompt${clipNote}`, tone: "emerald" });
    navigate(`/studio?mode=build&draft=${encodeURIComponent(id)}`);
  }

  function copyText(text: string, label: string) {
    navigator.clipboard.writeText(text);
    toast({ title: `${label} copied`, tone: "emerald" });
  }

  function defaultFormatName(): string {
    const hook =
      result?.studio_prefill?.hook ||
      (typeof result?.viral_analysis?.hook_type === "string"
        ? result.viral_analysis.hook_type
        : "") ||
      result?.ugc_format?.format_id?.replace(/_/g, " ") ||
      "Cloned reel";
    const base = hook.slice(0, 48).trim() || "Cloned reel";
    return `${base} format`;
  }

  function openTemplatizeDialog() {
    if (!hasPromptForTemplatize) {
      toast({ title: "Generate a Seedance prompt first", tone: "amber" });
      return;
    }
    setSavedFormatId(null);
    setFormatName(defaultFormatName());
    setTemplatizeOpen(true);
  }

  async function handleTemplatize() {
    const name = formatName.trim();
    if (!name) {
      toast({ title: "Enter a format name", tone: "amber" });
      return;
    }
    if (!result) return;
    setTemplatizing(true);
    trackProductEvent("clone_reel_templatize", {
      feature: "ugc_studio",
      metadata: {
        format_name: name,
        format_id: result.ugc_format?.format_id,
        ugc_format_id: result.ugc_format?.format_id,
        seedance_style_id: result.ugc_format?.seedance_style_id,
      },
    });
    try {
      const res = await cloneReel.templatize({
        name,
        analysis: result.analysis,
        seedance_prompt: result.seedance_prompt,
        sections: result.sections,
        ugc_format: result.ugc_format,
        viral_analysis: result.viral_analysis,
        source_url: result.source_url || url.trim() || undefined,
      });
      if (!res.ok || !res.format?.id) {
        throw new Error(res.error || "Could not save format");
      }
      setSavedFormatId(res.format.id);
      toast({
        title: res.message || `Format “${res.format.name}” saved`,
        description: "Select it in Studio under Seedance style.",
        tone: "emerald",
      });
    } catch (e) {
      toast({
        title: "Templatize failed",
        description: e instanceof Error ? e.message : String(e),
        tone: "rose",
      });
    } finally {
      setTemplatizing(false);
    }
  }

  function openStudioWithSavedFormat() {
    if (savedFormatId) saveStudioSeedanceStyleId(savedFormatId);
    const seedancePrompt = (
      result?.studio_prefill?.motion_prompt ||
      result?.seedance_prompt ||
      result?.sections?.[0]?.motion_prompt ||
      ""
    ).trim();
    if (seedancePrompt) saveStudioConcept(seedancePrompt);
    setTemplatizeOpen(false);
    navigate(STUDIO_BUILD_PATH);
  }

  const progressLabel =
    phase === "deconstructing" || phase === "analyzing" || phase === "prompting"
      ? PHASE_LABEL[phase]
      : phase === "uploading"
        ? PHASE_LABEL.uploading
        : null;

  const formatLabel = result?.ugc_format?.format_id
    ? result.ugc_format.format_id.replace(/_/g, " ")
    : null;
  const formatConfidence =
    typeof result?.ugc_format?.confidence === "number"
      ? Math.round(result.ugc_format.confidence * 100)
      : null;
  const igDownloadSource = result?.instagram_download_method
    ? result.instagram_download_method === "instagram120"
      ? "Reel fetched via API"
      : "Reel fetched via cookies"
    : null;

  return (
    <AppPage wide className="max-w-[1200px] mx-auto">
      <BlurFade delay={0.05} inView>
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Clone this Reel
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Upload a reel or paste an Instagram, TikTok, or YouTube Shorts URL — AI deconstructs
            the UGC and outputs a Seedance-ready generation prompt. Pick your avatar for @image_1
            before sending to Studio.
          </p>
          <p className="mt-2 rounded-lg border border-[#1e40af]/20 bg-[#eff6ff]/60 px-3 py-2 text-[12px] leading-relaxed text-zinc-700">
            <span className="font-medium text-[#1e40af]">Tip:</span>{" "}
            <strong>Upload video</strong> is the most reliable path. TikTok and YouTube use the same
            residential proxies as Instagram (<code className="text-[11px]">INSTAGRAM_PROXIES</code>
            ). URL paste can take <strong>2–3 minutes</strong> — keep this tab open.
          </p>
        </div>
      </BlurFade>

      <Card className="p-4 space-y-4">
        <div className="flex flex-col sm:flex-row gap-2">
          <div className="flex-1 relative">
            <Link2 className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-zinc-500" />
            <input
              className="w-full pl-10 pr-3 py-2.5 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="https://instagram.com/reel/…, tiktok.com/…, or youtube.com/shorts/…"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && !busy && handleAnalyze()}
              disabled={busy}
            />
          </div>
          <input
            ref={fileRef}
            type="file"
            accept="video/mp4,video/quicktime,video/webm,video/*"
            className="hidden"
            onChange={(e) => handleFileSelect(e.target.files?.[0] ?? null)}
          />
          <Button
            type="button"
            variant="secondary"
            onClick={() => fileRef.current?.click()}
            disabled={busy}
          >
            <Upload className="h-3.5 w-3.5 mr-1" />
            {file ? file.name.slice(0, 24) : "Upload video"}
          </Button>
          <Button onClick={handleAnalyze} disabled={busy || (!file && !url.trim())}>
            <Sparkles className="h-3.5 w-3.5 mr-1" />
            {busy ? "Working…" : "Clone reel"}
          </Button>
        </div>
        {file && (
          <p className="text-[11px] text-zinc-500">
            File upload takes priority over URL when both are set. Max {MAX_VIDEO_MB}MB.
          </p>
        )}
        {previewUrl && (
          <video
            src={previewUrl}
            controls
            className="w-full max-h-48 rounded-lg bg-zinc-900"
            playsInline
          />
        )}
        {progressLabel && (
          <p className="text-[12px] text-emerald-600 font-medium flex items-center gap-2">
            <Film className="h-3.5 w-3.5 animate-pulse" />
            {progressLabel}
          </p>
        )}
      </Card>

      <Card className="p-4">
        <ActorFacePicker facePick={facePick} onFacePick={setFacePick} />
      </Card>

      <WorkflowMusicSection
        durationS={musicDurationS}
        selection={musicSelection}
        onSelect={setMusicSelection}
        vibeHints={musicVibeHints}
        description="Optional — pick a track here so Studio auto-edit muxes it under your cloned reel."
      />

      {result && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card className="p-4 space-y-3 flex flex-col min-h-[320px]">
            <div className="flex items-center justify-between gap-2">
              <SectionHeader
                title="Deconstruction"
                description="Transcript, UGC aesthetic, audio & performance"
              />
              {result.analysis && (
                <button
                  type="button"
                  onClick={() => copyText(result.analysis!, "Deconstruction")}
                  className="p-1.5 text-zinc-500 hover:text-zinc-800 rounded-md hover:bg-zinc-100"
                  title="Copy deconstruction"
                >
                  <Copy className="h-4 w-4" />
                </button>
              )}
            </div>
            <pre className="flex-1 text-[11px] text-zinc-700 whitespace-pre-wrap font-sans overflow-auto max-h-[70vh] rounded-lg bg-zinc-50 border border-zinc-100 p-3">
              {result.analysis || result.error || "No analysis returned."}
            </pre>
            {result.viral_analysis && "error" in result.viral_analysis && result.viral_analysis.error ? (
              <p className="text-[11px] text-amber-700">
                Viral analyst: {String(result.viral_analysis.error)}
              </p>
            ) : null}
            {result.viral_analysis && !result.viral_analysis.error && (
              <details className="text-[11px] text-zinc-600">
                <summary className="cursor-pointer font-medium text-zinc-800">
                  Viral content analyst
                  {result.viral_analysis.watched_video === true ? " · watched video" : ""}
                </summary>
                <pre className="mt-2 whitespace-pre-wrap rounded-lg bg-zinc-50 border border-zinc-100 p-2 max-h-48 overflow-auto">
                  {JSON.stringify(result.viral_analysis, null, 2)}
                </pre>
              </details>
            )}
          </Card>

          <Card className="p-4 space-y-3 flex flex-col min-h-[320px] ring-1 ring-emerald-500/15">
            <div className="flex items-center justify-between gap-2">
              <SectionHeader
                title="Seedance prompt"
                description={
                  formatLabel
                    ? `Format: ${formatLabel}${formatConfidence != null ? ` (${formatConfidence}% match)` : ""}${
                        igDownloadSource ? ` · ${igDownloadSource}` : ""
                      }${
                        result.num_sections && result.num_sections > 1
                          ? ` · ${result.num_sections} clips × 15s`
                          : ""
                      }`
                    : result.num_sections && result.num_sections > 1
                      ? `${result.num_sections} clips × 15s (${result.target_seconds ?? result.num_sections * 15}s total)${
                          result.source_duration_s
                            ? ` · source ${Math.round(result.source_duration_s)}s`
                            : ""
                        }`
                      : result.gemini_model
                        ? `Model: ${result.gemini_model}`
                        : "Final generation prompt"
                }
              />
              <div className="flex items-center gap-2">
                {(result.seedance_prompt || result.sections?.length) && (
                  <>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => copyText(result.seedance_prompt!, "Seedance prompt")}
                    >
                      <Copy className="h-3.5 w-3.5 mr-1" />
                      Copy
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={openTemplatizeDialog}
                      disabled={!hasPromptForTemplatize}
                      title="Save capture style and prompt structure as a reusable Seedance format"
                    >
                      <Layers className="h-3.5 w-3.5 mr-1" />
                      Templatize
                    </Button>
                    <Button size="sm" onClick={handleSendToStudio}>
                      <ArrowRight className="h-3.5 w-3.5 mr-1" />
                      Studio
                    </Button>
                  </>
                )}
              </div>
            </div>
            <pre className="flex-1 text-[11px] text-zinc-800 whitespace-pre-wrap font-sans overflow-auto max-h-[70vh] rounded-lg bg-emerald-500/5 border border-emerald-500/10 p-3">
              {formatCloneReelPromptDisplay(result.seedance_prompt, result.sections) ||
                (result.ok ? "" : result.error) ||
                "Prompt not generated."}
            </pre>
          </Card>
        </div>
      )}

      {!result?.gemini_configured && result && (
        <p className="text-[12px] text-amber-700">
          Set GEMINI_API_KEY on the server to enable video analysis.
        </p>
      )}

      {templatizeOpen && (
        <div className="fixed inset-0 z-[70] flex items-center justify-center p-4">
          <button
            type="button"
            className="absolute inset-0 bg-zinc-900/40 backdrop-blur-[2px]"
            aria-label="Close"
            onClick={() => !templatizing && setTemplatizeOpen(false)}
          />
          <div
            className="relative w-full max-w-md rounded-2xl border border-zinc-200 bg-white shadow-xl p-5 space-y-4"
            role="dialog"
            aria-modal="true"
            aria-labelledby="templatize-title"
          >
            <button
              type="button"
              onClick={() => !templatizing && setTemplatizeOpen(false)}
              className="absolute top-3 right-3 rounded-lg p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
              aria-label="Close"
            >
              <X className="h-4 w-4" />
            </button>
            <div>
              <h3 id="templatize-title" className="text-base font-semibold text-zinc-900">
                {savedFormatId ? "Format saved" : "Save as format"}
              </h3>
              <p className="text-[13px] text-zinc-500 mt-1">
                {savedFormatId
                  ? "Your cloned reel is stored as a reusable Seedance UGC format. Use it in Studio or future builds."
                  : "AI extracts capture style, camera rules, and canonical blocks from this clone into a format you can reuse."}
              </p>
            </div>
            {!savedFormatId ? (
              <>
                <label className="block space-y-1.5">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
                    Format name
                  </span>
                  <input
                    className="w-full px-3 py-2.5 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                    value={formatName}
                    onChange={(e) => setFormatName(e.target.value)}
                    placeholder="e.g. Coffee shop walking selfie"
                    disabled={templatizing}
                    onKeyDown={(e) => e.key === "Enter" && !templatizing && handleTemplatize()}
                  />
                </label>
                {formatLabel && (
                  <p className="text-[11px] text-zinc-500">
                    Detected style: <span className="text-zinc-700">{formatLabel}</span>
                    {formatConfidence != null ? ` (${formatConfidence}% match)` : ""}
                  </p>
                )}
                <div className="flex gap-2 justify-end">
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => setTemplatizeOpen(false)}
                    disabled={templatizing}
                  >
                    Cancel
                  </Button>
                  <Button size="sm" onClick={handleTemplatize} loading={templatizing}>
                    <Layers className="h-3.5 w-3.5 mr-1" />
                    {templatizing ? "Creating…" : "Create format"}
                  </Button>
                </div>
              </>
            ) : (
              <div className="flex gap-2 justify-end">
                <Button variant="secondary" size="sm" onClick={() => setTemplatizeOpen(false)}>
                  Done
                </Button>
                <Button size="sm" onClick={openStudioWithSavedFormat}>
                  <ArrowRight className="h-3.5 w-3.5 mr-1" />
                  Open in Studio
                </Button>
              </div>
            )}
          </div>
        </div>
      )}
    </AppPage>
  );
}
