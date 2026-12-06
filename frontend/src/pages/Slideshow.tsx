/** Photo Slideshow — IG carousel / TikTok slideshow from concept (GPT Image 2 + text overlay). */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Download, LayoutGrid, Loader2, Sparkles } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { ActorFacePicker } from "@/components/ActorFacePicker";
import { AppPage } from "@/components/layout/AppPage";
import {
  apiMediaUrl,
  library as libApi,
  sequences as sequencesApi,
  ugcStudio,
  type SlideshowGenerateResult,
  type SlideshowGenerateRequest,
} from "@/lib/api";
import type { FacePick } from "@/lib/actorFaceRefs";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import { trackProductEvent } from "@/hooks/useAnalytics";

const PLATFORMS = [
  { id: "ig_carousel" as const, label: "IG Carousel", ratio: "4:5" },
  { id: "tiktok" as const, label: "TikTok Slideshow", ratio: "9:16" },
];

function facePickToSlideshowRefs(pick: FacePick | null): Partial<SlideshowGenerateRequest> {
  if (!pick) return {};
  const out: Partial<SlideshowGenerateRequest> = {
    face_reference_media: pick.ref,
  };
  if (pick.kind === "generated") {
    if (pick.id.startsWith("bi_")) {
      out.actor_id = pick.id;
    } else {
      out.avatar_id = pick.id;
    }
  }
  return out;
}

export default function SlideshowPage() {
  const navigate = useNavigate();
  const [concept, setConcept] = useState("");
  const [slideCount, setSlideCount] = useState(5);
  const [platform, setPlatform] = useState<"ig_carousel" | "tiktok">("ig_carousel");
  const [name, setName] = useState("");
  const [facePick, setFacePick] = useState<FacePick | null>(null);
  const [generating, setGenerating] = useState(false);
  const [result, setResult] = useState<SlideshowGenerateResult | null>(null);

  async function handleGenerate() {
    const trimmed = concept.trim();
    if (!trimmed) {
      toast({ title: "Enter a concept or prompt", tone: "amber" });
      return;
    }
    setGenerating(true);
    setResult(null);
    trackProductEvent("slideshow_generate", {
      feature: "ugc_studio",
      metadata: { slide_count: slideCount, platform, has_face: Boolean(facePick) },
    });
    try {
      const data = await ugcStudio.generateSlideshow({
        concept: trimmed,
        slide_count: slideCount,
        platform,
        name: name.trim() || undefined,
        ...facePickToSlideshowRefs(facePick),
      });
      setResult(data);
      if (data.generated === 0) {
        const firstErr = data.beats.find((b) => b.notes?.startsWith("error:"))?.notes;
        toast({
          title: "No slides were generated",
          description:
            firstErr?.replace(/^error:\s*/i, "") ||
            "Image generation failed for every slide. Check API keys (GPT Image) and retry.",
          tone: "rose",
        });
        return;
      }
      toast({
        title: `${data.generated}/${data.slide_count} slides generated`,
        description: data.name,
        tone: "emerald",
      });
    } catch (e) {
      toast({
        title: e instanceof Error ? e.message : "Slideshow generation failed",
        tone: "rose",
      });
    } finally {
      setGenerating(false);
    }
  }

  function openInSequences() {
    if (!result?.sequence_id) return;
    navigate(`/sequences?highlight=${result.sequence_id}`);
  }

  async function downloadSlideZip() {
    if (!result?.sequence_id) return;
    try {
      const blob = await sequencesApi.exportCarousel(
        result.sequence_id,
        result.export_platform,
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${result.name.replace(/\s+/g, "_").slice(0, 40)}.zip`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toast({ title: "Download started", tone: "emerald" });
    } catch (e) {
      toast({
        title: e instanceof Error ? e.message : "Export failed",
        tone: "rose",
      });
    }
  }

  return (
    <AppPage wide className="max-w-[1000px] mx-auto">
      <BlurFade delay={0.05} inView>
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Photo Slideshow
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            Plan carousel slides, generate images with Atlas Cloud GPT Image 2 (identity-locked edit),
            burn on-image text, and save as a sequence for export. Pick an actor for best face consistency.
          </p>
        </div>
      </BlurFade>

      <Card className="p-4 space-y-4">
        <div className="space-y-2">
          <label className="text-[12px] font-medium text-zinc-700">Concept</label>
          <textarea
            className="w-full min-h-[120px] rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] px-3 py-2.5 resize-y"
            placeholder="e.g. 5-slide IG carousel selling a magnesium sleep gummy — hook on slide 1, benefits, social proof, offer, CTA"
            value={concept}
            onChange={(e) => setConcept(e.target.value)}
            disabled={generating}
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <label className="text-[12px] font-medium text-zinc-700">Slide count</label>
            <input
              type="range"
              min={3}
              max={10}
              value={slideCount}
              onChange={(e) => setSlideCount(Number(e.target.value))}
              disabled={generating}
              className="w-full accent-emerald-600"
            />
            <p className="text-[11px] text-zinc-500">{slideCount} slides</p>
          </div>

          <div className="space-y-2">
            <label className="text-[12px] font-medium text-zinc-700">Platform</label>
            <div className="flex flex-wrap gap-2">
              {PLATFORMS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  disabled={generating}
                  onClick={() => setPlatform(p.id)}
                  className={`rounded-lg border px-3 py-2 text-[12px] font-medium transition ${
                    platform === p.id
                      ? "border-emerald-600 bg-emerald-50 text-emerald-800"
                      : "border-zinc-200 bg-white text-zinc-700 hover:border-zinc-300"
                  }`}
                >
                  {p.label}
                  <span className="ml-1 text-zinc-500">({p.ratio})</span>
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="space-y-2">
          <label className="text-[12px] font-medium text-zinc-700">
            Slideshow name <span className="text-zinc-400 font-normal">(optional)</span>
          </label>
          <input
            className="w-full rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] px-3 py-2.5"
            placeholder="Summer sale carousel"
            value={name}
            onChange={(e) => setName(e.target.value)}
            disabled={generating}
          />
        </div>

        <ActorFacePicker facePick={facePick} onFacePick={setFacePick} />

        <Button
          onClick={handleGenerate}
          disabled={generating || !concept.trim()}
          className="w-full sm:w-auto"
        >
          {generating ? (
            <>
              <Loader2 className="h-3.5 w-3.5 mr-1 animate-spin" />
              Generating slides…
            </>
          ) : (
            <>
              <Sparkles className="h-3.5 w-3.5 mr-1" />
              Generate slideshow
            </>
          )}
        </Button>
      </Card>

      {result && (
        <BlurFade delay={0.05} inView>
          <Card className="p-4 space-y-4">
            <SectionHeader
              title={result.name}
              description={`${result.generated}/${result.slide_count} slides · ${result.model}`}
            />

            <div
              className={`grid gap-3 ${
                platform === "tiktok" ? "grid-cols-2 sm:grid-cols-3 md:grid-cols-4" : "grid-cols-2 sm:grid-cols-3 md:grid-cols-5"
              }`}
            >
              {result.beats.map((beat, i) => (
                <div
                  key={i}
                  className={`group relative overflow-hidden rounded-lg border border-zinc-200 bg-zinc-50 ${
                    platform === "tiktok" ? "aspect-[9/16]" : "aspect-[4/5]"
                  }`}
                >
                  {beat.image_id ? (
                    <>
                      <img
                        src={apiMediaUrl(libApi.imageUrl(beat.image_id))}
                        alt={beat.caption || `Slide ${i + 1}`}
                        className="h-full w-full object-cover"
                      />
                      <a
                        href={apiMediaUrl(libApi.imageUrl(beat.image_id))}
                        download={`slide-${i + 1}.png`}
                        className="absolute top-2 right-2 rounded-md bg-black/55 p-1.5 text-white opacity-0 hover:opacity-100 focus:opacity-100 transition group-hover:opacity-100"
                        title="Download slide"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <Download className="h-3.5 w-3.5" />
                      </a>
                    </>
                  ) : (
                    <div className="flex h-full items-center justify-center p-2 text-center text-[11px] text-zinc-500">
                      {beat.notes?.startsWith("error:") ? beat.notes.replace("error: ", "") : "Not generated"}
                    </div>
                  )}
                  <div className="absolute bottom-0 inset-x-0 bg-gradient-to-t from-black/70 to-transparent px-2 py-1.5">
                    <p className="text-[10px] font-medium text-white line-clamp-2">
                      {beat.caption || result.slides[i]?.on_image_text || `Slide ${i + 1}`}
                    </p>
                  </div>
                </div>
              ))}
            </div>

            <div className="flex flex-wrap gap-2 pt-1">
              <Button onClick={openInSequences}>
                <LayoutGrid className="h-3.5 w-3.5 mr-1" />
                Open in Sequences
                <ArrowRight className="h-3.5 w-3.5 ml-1" />
              </Button>
              <Button variant="secondary" onClick={() => void downloadSlideZip()}>
                <Download className="h-3.5 w-3.5 mr-1" />
                Download ZIP
              </Button>
              <p className="text-[11px] text-zinc-500 self-center">
                Per-slide downloads on hover · full carousel ZIP above.
              </p>
            </div>
          </Card>
        </BlurFade>
      )}
    </AppPage>
  );
}
