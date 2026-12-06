/** URL-to-Ad — paste a product URL, AI generates ad creative suggestions. */
import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Globe, Sparkles, Copy, Zap, Target, AlertCircle, ArrowRight } from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import { ActorFacePicker } from "@/components/ActorFacePicker";
import {
  library,
  urlToAd,
  urlToAdProductImageUrl,
  ApiRequestError,
  type UrlToAdResult,
  UGC_VIDEO_ASPECT_RATIO,
} from "@/lib/api";
import type { FacePick } from "@/lib/actorFaceRefs";
import { Button, Card, SectionHeader, toast } from "@/components/ui";
import {
  buildVideoPlanFromUrlToAdPrefill,
  formatUrlToAdPromptDisplay,
  saveStudioConcept,
} from "@/lib/studioHandoff";
import { WorkflowMusicSection } from "@/components/ugc-studio";
import { serializeMusicSelection } from "@/components/ugc-studio/operatorUtils";
import type { MusicSelection } from "@/components/ugc-studio/types";

function defaultSeedanceStyleForProduct(result: UrlToAdResult): string {
  const text = [
    result.product_name,
    result.product_description,
    ...(result.key_benefits || []),
  ]
    .join(" ")
    .toLowerCase();
  if (/skincare|serum|moistur|sunscreen|cleanser|retinol|face cream|grwm|vanity/i.test(text)) {
    return "grwm_vanity";
  }
  if (/saas|b2b|software|dashboard|enterprise|api\s+platform/i.test(text)) {
    return "b2b_desk_demo";
  }
  if (
    /headphone|earbud|earphones|over-ear|on-ear|speaker|bluetooth|skincare|serum|makeup|unbox/i.test(
      text,
    )
  ) {
    return "tripod_seated";
  }
  return "walking_selfie_default";
}

function urlToAdImportErrorMessage(err: unknown): string {
  if (err instanceof ApiRequestError) {
    if (err.status === 429 || err.upstreamStatus === 429) {
      return "Image host is rate-limiting — paste a direct CDN image URL (Copy image address from the product page).";
    }
    if (err.status === 422) {
      return err.message;
    }
    return err.message;
  }
  return err instanceof Error ? err.message : "Could not import image URL";
}

function isAlreadyImportedLibraryUrl(imageUrl: string): boolean {
  return imageUrl.startsWith("/api/library/images/") || imageUrl.includes("/api/library/images/");
}

/** Add https:// when users paste amazon.co.uk/... without a scheme. */
function normalizeProductUrl(input: string): string {
  let u = input.trim();
  if (!u) return u;
  if (u.startsWith("//")) return `https:${u}`;
  if (!/^https?:\/\//i.test(u)) {
    u = `https://${u.replace(/^\/+/, "")}`;
  }
  return u;
}

export default function UrlToAdPage() {
  const navigate = useNavigate();
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<UrlToAdResult | null>(null);
  const [selectedImage, setSelectedImage] = useState<string | null>(null);
  const [manualImageUrl, setManualImageUrl] = useState("");
  const [importingManualImage, setImportingManualImage] = useState(false);
  const [manualImportedUrl, setManualImportedUrl] = useState<string | null>(null);
  const [facePick, setFacePick] = useState<FacePick | null>(null);
  const [musicSelection, setMusicSelection] = useState<MusicSelection | null>(null);

  const musicDurationS = result?.duration_s ?? 30;
  const musicVibeHints = result
    ? {
        hook_text: result.hooks?.[0]?.hook_text || result.suggested_cta || "",
        mood: result.competitor_angles?.[0] || result.target_audience || "",
        visual_vibe: (result.product_description || result.product_name || "").slice(0, 120),
        pace: "medium" as const,
      }
    : undefined;

  const isBotProtection =
    result?.image_scrape_note?.toLowerCase().includes("bot protection") ||
    result?.image_scrape_note === "bot_protection";

  useEffect(() => {
    if (!result) {
      setSelectedImage(null);
      return;
    }
    const imgs = result.product_images?.length
      ? result.product_images
      : result.product_image_url
        ? [result.product_image_url]
        : [];
    setSelectedImage(result.product_image_url || imgs[0] || null);
  }, [result]);

  async function handleAnalyze() {
    const normalized = normalizeProductUrl(url);
    if (!normalized) return;
    if (normalized !== url.trim()) {
      setUrl(normalized);
    }
    setLoading(true);
    setResult(null);
    setManualImageUrl("");
    setManualImportedUrl(null);
    try {
      const data = await urlToAd.analyze(normalized);
      if (data.error) {
        toast({
          title: data.message || data.error || "Analysis failed",
          tone: "amber",
        });
        setResult(null);
        return;
      }
      setResult(data);
      toast({
        title: data.seedance_prompt ? "Generation prompt ready" : "Analysis complete",
        tone: "emerald",
      });
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Analysis failed";
      toast({ title: msg, tone: "amber" });
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  function copyText(text: string) {
    navigator.clipboard.writeText(text);
    toast({ title: "Copied", tone: "emerald" });
  }

  async function handleImportManualImage() {
    const imageUrl = manualImageUrl.trim();
    if (!imageUrl) return;
    setImportingManualImage(true);
    try {
      const imported = await urlToAd.importProductImage(imageUrl, url.trim());
      setManualImportedUrl(imported.url);
      setSelectedImage(imported.url);
      toast({ title: "Product image imported", tone: "emerald" });
    } catch (err) {
      toast({
        title: urlToAdImportErrorMessage(err),
        tone: "amber",
      });
    } finally {
      setImportingManualImage(false);
    }
  }

  async function handleTakeToStudio() {
    if (!result) return;
    if (!facePick) {
      toast({
        title: "Pick your avatar for @image_1",
        description: "Select a Cast character or Actor Library face before opening Studio.",
        tone: "amber",
      });
      return;
    }

    const productImageUrl =
      selectedImage || manualImportedUrl || result.product_image_url || undefined;
    let importedImageUrl = productImageUrl;
    let productReferenceMedia:
      | {
          type: "image";
          label: string;
          url: string;
          server_path: string;
          library_image_id: number;
        }
      | undefined;
    if (productImageUrl) {
      if (isAlreadyImportedLibraryUrl(productImageUrl)) {
        const match = productImageUrl.match(/\/api\/library\/images\/(\d+)\/file/);
        if (match) {
          importedImageUrl = library.imageUrl(Number(match[1]));
          productReferenceMedia = {
            type: "image",
            label: `${result.product_name || "Product"} — product`,
            url: importedImageUrl,
            server_path: "",
            library_image_id: Number(match[1]),
          };
        }
      } else {
        try {
          const imported = await urlToAd.importProductImage(productImageUrl, url.trim());
          importedImageUrl = library.imageUrl(imported.library_image_id);
          productReferenceMedia = {
            type: "image",
            label: `${result.product_name || "Product"} — product`,
            url: importedImageUrl,
            server_path: imported.path,
            library_image_id: imported.library_image_id,
          };
        } catch (err) {
          toast({
            title: urlToAdImportErrorMessage(err),
            description:
              err instanceof ApiRequestError && err.status === 429
                ? "Try a direct CDN link instead of a store API URL."
                : undefined,
            tone: "amber",
          });
        }
      }
    }

    const id =
      typeof crypto !== "undefined" && "randomUUID" in crypto
        ? crypto.randomUUID()
        : String(Date.now());

    const generationPrompt = (result.seedance_prompt || "").trim();
    const immediateStudioConcept = generationPrompt || `${result.product_name} UGC ad`;
    const hook =
      result.hooks?.[0]?.hook_text ||
      result.hooks?.[0]?.full_script ||
      result.suggested_cta ||
      "";

    const studioPrefill = {
      title: `${result.product_name} — UGC Ad`,
      hook,
      angle: (result.competitor_angles?.[0] || "product demo").slice(0, 80),
      avatar_style: "ugc_talking_head",
      seedance_style_id: result.seedance_style_id || defaultSeedanceStyleForProduct(result),
      aspect_ratio: UGC_VIDEO_ASPECT_RATIO,
      product_image_url: importedImageUrl || productImageUrl,
      motion_prompt: generationPrompt,
      concept: immediateStudioConcept,
      duration_s: result.duration_s ?? 30,
      num_sections: result.num_sections ?? 2,
      sections: result.sections?.length
        ? result.sections.map((sec, i) => ({
            id: `s${i + 1}`,
            order: sec.order ?? i,
            label: sec.label || `Segment ${i + 1}`,
            script: sec.script || hook,
            image_prompt: sec.image_prompt || "",
            motion_prompt: sec.motion_prompt || (i === 0 ? generationPrompt : ""),
            duration_s: sec.duration_s ?? 15,
            status: "pending" as const,
          }))
        : undefined,
    };

    const draft = {
      id,
      source: "url_to_ad" as const,
      created_at: Date.now(),
      url: url.trim(),
      analysis: result,
      face_reference_media: facePick.ref,
      product_reference_media: productReferenceMedia,
      studio_prefill: studioPrefill,
      music_selection: serializeMusicSelection(musicSelection),
    };

    try {
      localStorage.setItem(`ds_studio_draft:${id}`, JSON.stringify(draft));
      // Prime Build textarea immediately; draft apply can still enrich media refs.
      saveStudioConcept(immediateStudioConcept);
    } catch {
      toast({ title: "Could not save draft", tone: "amber" });
      return;
    }

    toast({
      title: `Opening Studio with ${facePick.ref.label} + product prompt`,
      tone: "emerald",
    });
    navigate(`/studio?mode=build&draft=${encodeURIComponent(id)}`);
  }

  return (
    <div className="px-6 py-6 max-w-[1000px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
          URL &rarr; Ad
        </h1>
        <p className="text-[13px] text-zinc-500 mt-1">
          Paste a direct product page URL — get a SKILL v3 Seedance prompt and a {30}s / 2-clip storyboard
        </p>
      </div>
      </BlurFade>

      <Card className="p-4 space-y-3">
        <div className="flex gap-2">
          <div className="flex-1 relative">
            <Globe className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-zinc-500" />
            <input
              className="w-full pl-10 pr-3 py-2.5 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
              placeholder="https://www.myprotein.com/p/sports-nutrition/..."
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleAnalyze()}
            />
          </div>
          <Button onClick={handleAnalyze} disabled={loading || !url.trim()}>
            <Sparkles className="h-3.5 w-3.5 mr-1" />
            {loading ? "Generating..." : "Generate prompt"}
          </Button>
        </div>
      </Card>

      <Card className="p-4">
        <ActorFacePicker facePick={facePick} onFacePick={setFacePick} />
      </Card>

      <WorkflowMusicSection
        durationS={musicDurationS}
        selection={musicSelection}
        onSelect={setMusicSelection}
        vibeHints={musicVibeHints}
        description="Optional — pick background music before Studio; auto-edit will mix it under the UGC dialogue."
      />

      {result && (
        <div className="space-y-4">
          <Card className="p-4 space-y-3 ring-1 ring-emerald-500/15">
            <div className="flex items-center justify-between gap-2">
              <SectionHeader
                title="Video generation prompt"
                description="Seedance-ready UGC prompt — copy or open in Studio"
              />
              {result.seedance_prompt && (
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => copyText(result.seedance_prompt!)}
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-zinc-600 hover:text-zinc-900"
                  >
                    <Copy className="h-3.5 w-3.5" />
                    Copy
                  </button>
                  <Button onClick={handleTakeToStudio}>
                    <ArrowRight className="h-3.5 w-3.5 mr-1" />
                    Studio
                  </Button>
                </div>
              )}
            </div>
            <pre className="text-[11px] text-zinc-800 whitespace-pre-wrap font-sans overflow-auto max-h-[50vh] rounded-lg bg-emerald-500/5 border border-emerald-500/10 p-3">
              {formatUrlToAdPromptDisplay(
                result.seedance_prompt,
                result.sections,
                result.num_sections,
              ) ||
                "Generation prompt unavailable — try again or use Studio with the research breakdown below."}
            </pre>
          </Card>

          <Card className="p-4 flex items-center justify-between gap-3 bg-gradient-to-r from-emerald-500/10 to-blue-500/10 ring-1 ring-emerald-500/15">
            <div>
              <div className="text-[13px] font-semibold text-zinc-900">
                Ready to generate a video?
              </div>
              <div className="text-[11px] text-zinc-600 mt-0.5">
                Open UGC Studio with your avatar, prompt, and product image prefilled.
              </div>
            </div>
            <Button onClick={handleTakeToStudio} disabled={!result.seedance_prompt?.trim()}>
              Take me to Studio
            </Button>
          </Card>

          <details className="group">
            <summary className="text-[12px] font-semibold text-zinc-700 cursor-pointer list-none flex items-center gap-2">
              <span className="text-zinc-400 group-open:rotate-90 transition">▸</span>
              Product research breakdown
            </summary>
            <div className="mt-4 space-y-4">
          {/* Product overview */}
          <Card className="p-5 space-y-3">
            {result.image_scrape_note && (
              <div
                className={`text-[11px] rounded-lg px-3 py-2 border ${
                  isBotProtection
                    ? "text-amber-800 bg-amber-500/10 border-amber-500/25"
                    : "text-amber-700 bg-amber-500/10 border-amber-500/20"
                }`}
              >
                <p>{result.image_scrape_note}</p>
                {isBotProtection && (
                  <p className="mt-1.5 text-amber-700/90">
                    Tip: open the product page in your browser, right-click the can or bottle,
                    choose &ldquo;Copy image address&rdquo;, and paste it below.
                  </p>
                )}
              </div>
            )}
            {isBotProtection && (
              <div className="space-y-2 rounded-lg border border-dashed border-amber-500/30 bg-amber-500/5 p-3">
                <p className="text-[11px] font-medium text-zinc-700">
                  Paste direct product image URL
                </p>
                <div className="flex gap-2">
                  <input
                    className="flex-1 px-3 py-2 rounded-lg bg-white border border-zinc-200 text-zinc-900 text-[12px]"
                    placeholder="https://cdn.example.com/product-can.png"
                    value={manualImageUrl}
                    onChange={(e) => setManualImageUrl(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleImportManualImage()}
                  />
                  <Button
                    onClick={handleImportManualImage}
                    disabled={importingManualImage || !manualImageUrl.trim()}
                  >
                    {importingManualImage ? "Importing..." : "Import"}
                  </Button>
                </div>
                {manualImportedUrl && (
                  <div className="flex items-center gap-2">
                    <img
                      src={urlToAdProductImageUrl(manualImportedUrl)}
                      alt={result.product_name || "Product"}
                      className="h-16 w-16 rounded-md object-cover bg-zinc-50 border border-emerald-500/30"
                      referrerPolicy="no-referrer"
                    />
                    <span className="text-[11px] text-emerald-700">Ready for Studio</span>
                  </div>
                )}
              </div>
            )}
            {(result.product_images?.length || result.product_image_url) && (
              <div className="space-y-2">
                <p className="text-[11px] text-zinc-500">
                  Product images from page — pick the hero shot for Studio.
                </p>
                <div className="flex flex-wrap gap-2">
                  {(result.product_images?.length
                    ? result.product_images
                    : [result.product_image_url!]
                  ).map((imgUrl) => (
                    <ProductImageThumb
                      key={imgUrl}
                      rawUrl={imgUrl}
                      alt={result.product_name || "Product"}
                      selected={selectedImage === imgUrl}
                      sourcePage={url.trim()}
                      onSelect={() => setSelectedImage(imgUrl)}
                    />
                  ))}
                </div>
              </div>
            )}
            <SectionHeader
              title={result.product_name}
              description={result.product_description}
            />
            <div className="grid grid-cols-2 gap-4">
              <div>
                <Label>Target Audience</Label>
                <p className="text-[12px] text-zinc-700">{result.target_audience}</p>
              </div>
              <div>
                <Label>Suggested CTA</Label>
                <p className="text-[13px] text-emerald-400 font-semibold">
                  {result.suggested_cta}
                </p>
              </div>
            </div>
          </Card>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Benefits */}
            <Card className="p-4 space-y-2">
              <div className="flex items-center gap-2">
                <Zap className="h-4 w-4 text-emerald-400" />
                <h3 className="text-[13px] font-semibold text-zinc-900">Key Benefits</h3>
              </div>
              <ul className="space-y-1">
                {result.key_benefits?.map((b, i) => (
                  <li key={i} className="text-[12px] text-zinc-700 flex items-start gap-2">
                    <span className="text-emerald-400 mt-0.5">+</span> {b}
                  </li>
                ))}
              </ul>
            </Card>

            {/* Pain points */}
            <Card className="p-4 space-y-2">
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 text-red-400" />
                <h3 className="text-[13px] font-semibold text-zinc-900">Pain Points</h3>
              </div>
              <ul className="space-y-1">
                {result.pain_points?.map((p, i) => (
                  <li key={i} className="text-[12px] text-zinc-700 flex items-start gap-2">
                    <span className="text-red-400 mt-0.5">!</span> {p}
                  </li>
                ))}
              </ul>
            </Card>
          </div>

          {/* Hooks */}
          <Card className="p-4 space-y-3">
            <SectionHeader
              title="Generated Hooks"
              description="Different ad opening lines ready for testing"
            />
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {result.hooks?.map((hook, i) => (
                <div
                  key={i}
                  className="p-3 rounded-lg bg-zinc-50 border border-white/[0.04] space-y-2"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-zinc-100 text-zinc-700 font-semibold uppercase">
                      {hook.type}
                    </span>
                    <button
                      onClick={() => copyText(hook.full_script)}
                      className="p-1 text-zinc-600 hover:text-zinc-700 transition"
                    >
                      <Copy className="h-3 w-3" />
                    </button>
                  </div>
                  <p className="text-[12px] text-zinc-800 font-medium">
                    &ldquo;{hook.hook_text}&rdquo;
                  </p>
                  <p className="text-[11px] text-zinc-500 line-clamp-3">{hook.full_script}</p>
                </div>
              ))}
            </div>
          </Card>

          {/* Platforms + Competitive angles */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Card className="p-4 space-y-2">
              <div className="flex items-center gap-2">
                <Target className="h-4 w-4 text-blue-400" />
                <h3 className="text-[13px] font-semibold text-zinc-900">
                  Suggested Platforms
                </h3>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {result.suggested_platforms?.map((p, i) => (
                  <span
                    key={i}
                    className="text-[11px] px-2 py-1 rounded-lg bg-blue-500/10 text-blue-300 font-medium"
                  >
                    {p}
                  </span>
                ))}
              </div>
            </Card>

            <Card className="p-4 space-y-2">
              <h3 className="text-[13px] font-semibold text-zinc-900">
                Competitive Angles
              </h3>
              <ul className="space-y-1">
                {result.competitor_angles?.map((a, i) => (
                  <li key={i} className="text-[12px] text-zinc-700 flex items-start gap-2">
                    <span className="text-purple-400 mt-0.5">&bull;</span> {a}
                  </li>
                ))}
              </ul>
            </Card>
          </div>
            </div>
          </details>
        </div>
      )}
    </div>
  );
}

function Label({ children }: { children: React.ReactNode }) {
  return (
    <span className="text-[10px] text-zinc-500 font-semibold uppercase tracking-wider block mb-1">
      {children}
    </span>
  );
}

function ProductImageThumb({
  rawUrl,
  alt,
  selected,
  sourcePage,
  onSelect,
}: {
  rawUrl: string;
  alt: string;
  selected: boolean;
  sourcePage?: string;
  onSelect: () => void;
}) {
  const proxied = urlToAdProductImageUrl(rawUrl, sourcePage);
  const [src, setSrc] = useState(proxied);
  const [triedDirect, setTriedDirect] = useState(false);

  useEffect(() => {
    setSrc(urlToAdProductImageUrl(rawUrl, sourcePage));
    setTriedDirect(false);
  }, [rawUrl, sourcePage]);

  return (
    <button
      type="button"
      onClick={onSelect}
      className={`rounded-lg border p-0.5 transition ${
        selected
          ? "border-emerald-500 ring-2 ring-emerald-500/30"
          : "border-zinc-200 hover:border-zinc-300"
      }`}
    >
      <img
        src={src}
        alt={alt}
        className="h-20 w-20 rounded-md object-cover bg-zinc-50"
        referrerPolicy="no-referrer"
        onError={() => {
          if (!triedDirect && rawUrl !== src) {
            setTriedDirect(true);
            setSrc(rawUrl);
            return;
          }
          setSrc(
            "data:image/svg+xml," +
              encodeURIComponent(
                '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80"><rect fill="#f4f4f5" width="80" height="80"/><text x="50%" y="50%" dominant-baseline="middle" text-anchor="middle" fill="#a1a1aa" font-size="10" font-family="sans-serif">No preview</text></svg>',
              ),
          );
        }}
      />
    </button>
  );
}