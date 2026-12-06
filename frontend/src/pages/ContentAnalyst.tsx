import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { BlurFade } from "@/components/ui/blur-fade";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import { contentAnalyst, type ContentAnalystAnalysis } from "@/lib/api";
import { cn } from "@/lib/cn";
import { saveStudioConcept } from "@/lib/studioHandoff";

const PLATFORMS = ["", "instagram", "tiktok", "meta", "facebook", "youtube"] as const;

function safeJson(value: unknown) {
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value ?? "");
  }
}

export default function ContentAnalystPage() {
  const navigate = useNavigate();
  const [url, setUrl] = useState("");
  const [platform, setPlatform] = useState<(typeof PLATFORMS)[number]>("");
  const [preferVideo, setPreferVideo] = useState(true);
  const [saveToDb, setSaveToDb] = useState(true);
  const [loading, setLoading] = useState(false);
  const [analysis, setAnalysis] = useState<ContentAnalystAnalysis | null>(null);
  const [rawOpen, setRawOpen] = useState(false);

  const watchedVideo = analysis?.watched_video === true || analysis?.video_analyzed === true;
  const analysisErrors = Array.isArray(analysis?.analysis_errors)
    ? (analysis?.analysis_errors ?? []).map((e) => String(e)).filter(Boolean)
    : [];
  const captionOnlyFallback = !watchedVideo && analysisErrors.includes("video_download_failed");

  const concept = useMemo(() => {
    if (!analysis) return "";
    const parts = [
      analysis.hook_type ? `Hook type: ${analysis.hook_type}` : null,
      analysis.audience ? `Audience: ${analysis.audience}` : null,
      analysis.why_it_works ? `Why it works: ${analysis.why_it_works}` : null,
      analysis.retention_tactics ? `Retention: ${analysis.retention_tactics}` : null,
      analysis.visual_notes ? `Visual notes: ${analysis.visual_notes}` : null,
      Array.isArray(analysis.adaptation_angles) && analysis.adaptation_angles.length
        ? `Adaptation angles:\n- ${analysis.adaptation_angles.join("\n- ")}`
        : null,
      Array.isArray(analysis.suggested_hooks) && analysis.suggested_hooks.length
        ? `Suggested hooks:\n- ${analysis.suggested_hooks.join("\n- ")}`
        : null,
    ].filter(Boolean) as string[];
    return parts.join("\n\n");
  }, [analysis]);

  async function runAnalyze({ save }: { save: boolean }) {
    if (!url.trim()) {
      toast({ title: "URL required", tone: "amber" });
      return;
    }
    setLoading(true);
    try {
      const res = await contentAnalyst.analyze({
        url: url.trim(),
        platform: platform || undefined,
        prefer_video: preferVideo,
        save_to_db: save,
      });
      setAnalysis(res.analysis ?? null);
      toast({
        title: watchedVideo ? "Analyzed (video)" : "Analyzed (caption-only)",
        description: captionOnlyFallback
          ? "Video download failed; caption-only fallback"
          : watchedVideo
            ? "Watched the video when available"
            : undefined,
        tone: "emerald",
      });
    } catch {
      toast({ title: "Analysis failed", tone: "rose" });
    } finally {
      setLoading(false);
    }
  }

  async function copyAnalysis() {
    if (!analysis) return;
    try {
      await navigator.clipboard.writeText(safeJson(analysis));
      toast({ title: "Copied analysis JSON", tone: "emerald" });
    } catch {
      toast({ title: "Copy failed", tone: "amber" });
    }
  }

  function sendToStudio() {
    if (!analysis) return;
    const text = concept.trim();
    if (!text) {
      toast({
        title: "Nothing to send",
        description: "Run analysis first — Studio needs a brief, not raw JSON.",
        tone: "amber",
      });
      return;
    }
    saveStudioConcept(text);
    toast({ title: "Sent to Studio", tone: "emerald" });
    navigate("/studio");
  }

  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Content Analyst
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Analyze a URL (reel/ad/mp4). Prefers watching the actual video when available.
          </p>
        </div>
      </BlurFade>

      <Card className="p-4 space-y-3">
        <SectionHeader title="Input" description="Paste an IG/TikTok/Meta Ad Library URL or a direct mp4" />
        <input
          className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
          placeholder="https://instagram.com/reel/... or https://.../video.mp4"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
        />
        <div className="flex flex-wrap gap-2 items-center">
          <select
            className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
            value={platform}
            onChange={(e) => setPlatform(e.target.value as (typeof PLATFORMS)[number])}
            title="Platform (optional)"
          >
            <option value="">Auto-detect platform</option>
            {PLATFORMS.filter(Boolean).map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>

          <label className="flex items-center gap-2 text-[12px] text-zinc-700 select-none">
            <input
              type="checkbox"
              checked={preferVideo}
              onChange={(e) => setPreferVideo(e.target.checked)}
            />
            Prefer video
          </label>

          <label className="flex items-center gap-2 text-[12px] text-zinc-700 select-none">
            <input
              type="checkbox"
              checked={saveToDb}
              onChange={(e) => setSaveToDb(e.target.checked)}
            />
            Save to library/DB
          </label>

          <div className="flex-1" />

          <Button loading={loading} onClick={() => runAnalyze({ save: saveToDb })}>
            Analyze
          </Button>
        </div>
      </Card>

      {analysis && (
        <Card className="p-4 space-y-3">
          <SectionHeader
            title="Output"
            description={
              watchedVideo
                ? "Watched video"
                : captionOnlyFallback
                  ? "Caption-only fallback (video download failed)"
                  : "Caption-only"
            }
          />

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="p-3 rounded-lg bg-zinc-50 border border-zinc-200">
              <div className="text-[10px] uppercase tracking-wider text-zinc-500">
                Hook
              </div>
              <div className="text-[13px] text-zinc-900 mt-1">
                {analysis.hook_type ?? "—"}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-zinc-50 border border-zinc-200">
              <div className="text-[10px] uppercase tracking-wider text-zinc-500">
                Target audience
              </div>
              <div className="text-[13px] text-zinc-900 mt-1">
                {analysis.audience ?? "—"}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-zinc-50 border border-zinc-200 md:col-span-2">
              <div className="text-[10px] uppercase tracking-wider text-zinc-500">
                Why it works
              </div>
              <div className="text-[13px] text-zinc-800 mt-1 whitespace-pre-wrap">
                {analysis.why_it_works ?? "—"}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-zinc-50 border border-zinc-200 md:col-span-2">
              <div className="text-[10px] uppercase tracking-wider text-zinc-500">
                Visual notes
              </div>
              <div className="text-[13px] text-zinc-800 mt-1 whitespace-pre-wrap">
                {analysis.visual_notes ?? ""}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={copyAnalysis}>
              Copy analysis
            </Button>
            <Button variant="secondary" size="sm" onClick={sendToStudio}>
              Send to Studio
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => runAnalyze({ save: true })}
              loading={loading}
              className={cn(!saveToDb && "opacity-90")}
            >
              Save
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setRawOpen(!rawOpen)}
            >
              {rawOpen ? "Hide JSON" : "Raw JSON"}
            </Button>
          </div>

          {rawOpen && (
            <pre className="text-[11px] bg-zinc-950 text-zinc-100 rounded-lg p-3 overflow-auto">
              {safeJson(analysis)}
            </pre>
          )}
        </Card>
      )}
    </div>
  );
}

