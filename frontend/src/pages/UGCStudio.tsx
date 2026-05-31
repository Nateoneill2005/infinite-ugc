/** /studio — Infinite UGC: MakeUGC + Arcads-inspired AI UGC creation studio.
 *  Modes: ASK, PLAN, BUILD, SPY — with embedded Agentic Operator panel.
 */
import { useCallback, useEffect, useMemo, useRef, useState, type Dispatch, type SetStateAction } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  MessageSquare,
  Map,
  Zap,
  Send,
  Sparkles,
  Plus,
  Loader2,
  Play,
  RefreshCw,
  ChevronRight,
  Image as ImageIcon,
  Clock,
  Layers,
  Copy,
  Check,
  Trash2,
  ArrowRight,
  Boxes,
  X,
  Mic,
  MicOff,
  Upload,
  Monitor,
  Package,
  Film,
  FileSpreadsheet,
  Smile,
  Square,
  Cpu,
  Eye,
  ExternalLink,
  Calendar,
  DollarSign,
  Target,
} from "lucide-react";
import { useOperatorStudioContext } from "@/hooks/OperatorStudioContext";
import {
  CommandDeck,
  MediaDock,
  ModeSlideOver,
  StudioCanvas,
  StudioModeBar,
  useStudioCanvas,
  MusicGenrePicker,
  serializeMusicSelection,
  AtlasBuildStepper,
  type MusicSelection,
  type MusicVibeHints,
  type StudioFaceReferenceMedia,
  type StudioMediaRef,
  type StudioMode,
} from "@/components/ugc-studio";
import { Button, Card, toast } from "@/components/ui";
import { cn } from "@/lib/cn";
import { useClientContext } from "@/hooks/useClientContext";
import { trackStudioEvent } from "@/lib/studioAnalytics";
import Balancer from "react-wrap-balancer";
import { NumberTicker } from "@/components/magic";
import {
  buildVideoPlanFromClonePrefill,
  consumeStudioConcept,
  consumeStudioSeedanceStyleId,
  consumeSwipeDraft,
  conceptFromSwipeDraft,
  saveStudioConcept,
} from "@/lib/studioHandoff";
import { saveWorkflowHandoff, type WorkflowHandoffPayload } from "@/lib/workflowHandoff";
import {
  apiMediaUrl,
  ugcStudio,
  episodes as episodesApi,
  library,
  settings as settingsApi,
  adSpy,
  type AutonomyMode,
  type IdeaMessage,
  type VideoIdea,
  type VideoPlan,
  type StoryboardSection,
  type SpyAd,
  type AdSpyAnalysis,
  type ConceptViralityScore,
  type EpisodeViralityScore,
  normalizeViralityTotal,
  type OperatorUgcContext,
  type BatchJob,
  type UrlToAdResult,
  type SeedanceStyle,
  urlToAd,
  loadUgcBuildProgress,
  saveUgcBuildProgress,
  clearUgcBuildProgress,
} from "@/lib/api";

type StudioContextPatch = Partial<OperatorUgcContext>;

type StudioDraftFromUrlToAd = {
  id: string;
  source: "url_to_ad";
  created_at: number;
  url?: string;
  analysis: UrlToAdResult;
  face_reference_media?: StudioFaceReferenceMedia;
  product_reference_media?: StudioFaceReferenceMedia;
  studio_prefill: {
    title: string;
    hook: string;
    angle: string;
    concept: string;
    motion_prompt?: string;
    product_image_url?: string;
    avatar_style?: string;
    seedance_style_id?: string;
    duration_s?: number;
    num_sections?: number;
  };
};

type StudioDraftFromCloneReel = {
  id: string;
  source: "clone_reel";
  created_at: number;
  source_url?: string;
  analysis: string;
  viral_analysis?: Record<string, unknown>;
  face_reference_media?: StudioFaceReferenceMedia;
  studio_prefill: {
    title: string;
    hook: string;
    angle: string;
    concept: string;
    motion_prompt: string;
    target_seconds?: number;
    num_sections?: number;
    source_duration_s?: number | null;
    sections?: Array<{
      order?: number;
      label?: string;
      script?: string;
      image_prompt?: string;
      motion_prompt?: string;
      duration_s?: number;
      segment_role?: string;
    }>;
  };
};

type StudioDraft = StudioDraftFromUrlToAd | StudioDraftFromCloneReel;

function isUrlToAdDraft(d: StudioDraft): d is StudioDraftFromUrlToAd {
  return d.source === "url_to_ad";
}

function isCloneReelDraft(d: StudioDraft): d is StudioDraftFromCloneReel {
  return d.source === "clone_reel";
}

function productHolderPrompt(draft: StudioDraftFromUrlToAd) {
  const a = draft.analysis;
  const product = a.product_name || "the product";
  const desc = (a.product_description || "").trim();
  const audience = (a.target_audience || "").trim();
  return [
    "High realism UGC still photo, vertical 9:16.",
    `A man holding ${product} naturally in-frame, walking selfie style, candid influencer vibe.`,
    "Smartphone camera look, natural daylight, shallow depth of field, realistic skin texture, no glam retouching.",
    desc ? `Product context: ${desc}` : "",
    audience ? `Target vibe: appeals to ${audience}` : "",
    "No extra text, no watermark, no logos other than the product itself.",
  ]
    .filter(Boolean)
    .join(" ");
}

function serializeFaceReferenceMedia(ref: StudioMediaRef | null) {
  if (!ref) return {};
  return {
    face_reference_media: {
      type: ref.type,
      url: ref.url,
      label: ref.label,
      server_path: ref.serverPath,
      library_image_id: ref.libraryImageId,
    },
  };
}

function studioMediaRefFromFaceDraft(ref: StudioFaceReferenceMedia): StudioMediaRef {
  return {
    id: `draft-face-${Date.now()}`,
    type: ref.type === "image" ? "image" : "avatar",
    label: ref.label,
    url: ref.url,
    serverPath: ref.server_path,
    libraryImageId: ref.library_image_id,
  };
}

function applyDraftFaceReference(
  ref: StudioFaceReferenceMedia | undefined,
  setMediaRefs: Dispatch<SetStateAction<StudioMediaRef[]>>,
  setFaceCutoutRef: Dispatch<SetStateAction<StudioMediaRef | null>>,
  setAutoFaceCutout: Dispatch<SetStateAction<boolean>>,
) {
  if (!ref?.url) return;
  const base = studioMediaRefFromFaceDraft(ref);
  setMediaRefs((prev) => [
    ...prev.filter((r) => r.role !== "face_cutout" && r.type !== "avatar"),
    base,
  ]);
  setFaceCutoutRef({
    ...base,
    id: `face-${base.id}`,
    role: "face_cutout",
    label: `${base.label} (face)`,
  });
  setAutoFaceCutout(false);
}

function applyUrlToAdProductRef(
  productName: string,
  imported: { library_image_id: number; path: string },
  setMediaRefs: Dispatch<SetStateAction<StudioMediaRef[]>>,
) {
  const ref: StudioMediaRef = {
    id: `url-ad-product-${imported.library_image_id}-${Date.now()}`,
    type: "image",
    label: `${productName || "Product"} — product`,
    url: library.imageUrl(imported.library_image_id),
    libraryImageId: imported.library_image_id,
    serverPath: imported.path,
    role: "product",
  };
  setMediaRefs((prev) => {
    const withoutDup = prev.filter(
      (r) => r.libraryImageId !== imported.library_image_id && r.role !== "product",
    );
    return [...withoutDup, ref];
  });
}

/** Import product image + attach actor/product refs for URL → Ad drafts. */
async function attachUrlToAdDraftMedia(
  draft: StudioDraftFromUrlToAd,
  setMediaRefs: Dispatch<SetStateAction<StudioMediaRef[]>>,
  setFaceCutoutRef: Dispatch<SetStateAction<StudioMediaRef | null>>,
  setAutoFaceCutout: Dispatch<SetStateAction<boolean>>,
): Promise<void> {
  const productName = draft.analysis.product_name || "Product";
  const pre = draft.product_reference_media;
  if (pre?.library_image_id && pre.server_path) {
    applyUrlToAdProductRef(
      productName,
      { library_image_id: pre.library_image_id, path: pre.server_path },
      setMediaRefs,
    );
  } else {
    const productImageUrl =
      draft.studio_prefill.product_image_url ||
      draft.analysis.product_image_url ||
      draft.analysis.product_images?.[0];
    if (productImageUrl) {
      try {
        const imported = await urlToAd.importProductImage(
          productImageUrl,
          draft.url,
        );
        applyUrlToAdProductRef(productName, imported, setMediaRefs);
      } catch (e) {
        toast({
          title: "Product image import failed",
          description: String(e),
          tone: "amber",
        });
      }
    }
  }
  applyDraftFaceReference(
    draft.face_reference_media,
    setMediaRefs,
    setFaceCutoutRef,
    setAutoFaceCutout,
  );
}

// ── Constants ─────────────────────────────────────────────────

const MODE_META: Record<StudioMode, { icon: typeof MessageSquare; label: string; desc: string }> = {
  ask: { icon: MessageSquare, label: "Ask", desc: "Chat with AI about angles, hooks & ideas" },
  plan: { icon: Map, label: "Plan", desc: "Full storyboard with images + scripts per section" },
  build: { icon: Zap, label: "Build", desc: "Describe it, we auto-build the full video" },
  spy: { icon: Eye, label: "Spy", desc: "AI competitor ad research (not live Ad Library)" },
};

const AVATAR_STYLES = [
  { value: "ugc_talking_head", label: "UGC Talking Head" },
  { value: "ai_character_3d", label: "3D AI Character" },
  { value: "fruit_drama", label: "Fruit Drama" },
  { value: "hood_cartoon", label: "Hood Cartoon" },
  { value: "yapper", label: "Yapper (Talking Head)" },
  { value: "product_demo", label: "Product Demo" },
  { value: "cinematic", label: "Cinematic" },
] as const;

const DEFAULT_PIPELINES: Record<string, { video: string; image: string; voice: string; talkingHead: string; label: string }> = {
  ugc_talking_head: { video: "seedance_2.0_fast", image: "gpt_image_2", voice: "native", talkingHead: "none", label: "Seedance 2.0 Fast + GPT-Image-2 — native audio" },
  ai_character_3d:  { video: "kling_3.0", image: "nano_banana_pro", voice: "native", talkingHead: "none", label: "Kling 3.0 + Nano Banana Pro — native dialogue" },
  fruit_drama:      { video: "kling_3.0", image: "nano_banana_pro", voice: "native", talkingHead: "none", label: "Kling 3.0 + Nano Banana Pro — native dialogue" },
  hood_cartoon:     { video: "kling_3.0", image: "flux_kontext",    voice: "native", talkingHead: "none", label: "Kling 3.0 + Flux Kontext — native dialogue" },
  yapper:            { video: "seedance_2.0_fast", image: "nano_banana_pro_2", voice: "native", talkingHead: "none", label: "Seedance 2.0 Fast + refs — native audio" },
  product_demo:     { video: "seedance_2.0_fast", image: "nano_banana_pro_2", voice: "native", talkingHead: "none", label: "Seedance 2.0 Fast — face-ref + native audio" },
  cinematic:        { video: "veo_3",     image: "flux_kontext",    voice: "native", talkingHead: "none", label: "Veo 3 + Flux Kontext — native audio" },
};

function isSeedanceVideoModel(id: string) {
  return id.startsWith("seedance");
}

function isTalkingHeadStyle(avatarStyle: string): boolean {
  return avatarStyle === "ugc_talking_head" || avatarStyle === "yapper";
}

/** Styles that default to a single 15s Seedance clip in Build. */
function usesSingleClipDefaults(avatarStyle: string): boolean {
  return isTalkingHeadStyle(avatarStyle) || avatarStyle === "product_demo";
}

function defaultUgcDuration(avatarStyle: string): number {
  return usesSingleClipDefaults(avatarStyle) ? 15 : 30;
}

function defaultUgcSections(avatarStyle: string, duration: number): number {
  if (usesSingleClipDefaults(avatarStyle) && duration <= 15) return 1;
  return 4;
}

const DEFAULT_SEEDANCE_STYLE_ID = "walking_selfie_default";

const UGC_SEEDANCE_AVATAR_STYLES = new Set([
  "ugc_talking_head",
  "yapper",
  "product_demo",
]);

function showSeedanceShotFormat(avatarStyle: string, videoModel: string): boolean {
  return UGC_SEEDANCE_AVATAR_STYLES.has(avatarStyle) || isSeedanceVideoModel(videoModel);
}

function useSeedanceStyles() {
  const [styles, setStyles] = useState<SeedanceStyle[]>([]);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let cancelled = false;
    ugcStudio
      .listSeedanceStyles()
      .then((list) => {
        if (!cancelled) setStyles(list);
      })
      .catch(() => {
        if (!cancelled) setStyles([]);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);
  return { styles, loading };
}

function SeedanceShotFormatPicker({
  styles,
  loading,
  value,
  onChange,
}: {
  styles: SeedanceStyle[];
  loading: boolean;
  value: string;
  onChange: (id: string) => void;
}) {
  if (loading) {
    return <p className="text-[11px] text-zinc-400">Loading shot formats…</p>;
  }
  if (!styles.length) return null;
  return (
    <div className="grid grid-cols-1 gap-2">
      {styles.map((s) => (
        <button
          key={s.id}
          type="button"
          onClick={() => onChange(s.id)}
          className={cn(
            "text-left px-3 py-2 rounded-lg ring-1 transition",
            value === s.id
              ? "bg-zinc-100 ring-zinc-300 text-zinc-800"
              : "bg-white ring-zinc-200 text-zinc-500 hover:ring-zinc-300",
          )}
        >
          <div className="text-[11px] font-medium leading-snug">
            {s.name}
            <span className="text-zinc-400 font-normal"> · {s.ref}</span>
          </div>
          <p className="text-[10px] text-zinc-400 mt-0.5 leading-snug line-clamp-2">
            {s.description}
          </p>
        </button>
      ))}
    </div>
  );
}

// ── AI Model Registry ────────────────────────────────────────

type ModelCategory = "video" | "talking_head" | "image" | "voice" | "lip_sync" | "music";

interface AIModel {
  id: string;
  name: string;
  category: ModelCategory;
  provider: string;
  bestFor: string;
  speed: "fast" | "medium" | "slow";
  quality: "standard" | "high" | "premium";
  cost: string;
  resolutions: string[];
  native_audio?: boolean;
  max_duration_s?: number;
  aspect_ratios?: string[];
  replicate_id?: string;
  atlas_model_id?: string;
}

const AI_MODELS: AIModel[] = [
  // ── Video Generation ──────────────────────────
  { id: "kling_3.0", name: "Kling 3.0", category: "video", provider: "Kuaishou", bestFor: "Native dialogue lip-sync, character scenes, drama episodes", speed: "medium", quality: "premium", cost: "$0.10/sec", resolutions: ["720p", "1080p"], native_audio: true, max_duration_s: 15, aspect_ratios: ["9:16", "16:9", "1:1"], replicate_id: "kwaivgi/kling-v3-video" },
  { id: "kling_2.6_pro", name: "Kling 2.6 Pro", category: "video", provider: "Kuaishou", bestFor: "High-quality B-roll, product shots, stable motion", speed: "medium", quality: "high", cost: "$0.05/sec", resolutions: ["720p", "1080p"] },
  { id: "kling_2.5_turbo", name: "Kling 2.5 Turbo", category: "video", provider: "Kuaishou", bestFor: "Fast B-roll, quick iterations, budget video", speed: "fast", quality: "standard", cost: "$0.03/sec", resolutions: ["480p", "720p"] },
  { id: "seedance_2.0", name: "Seedance 2.0", category: "video", provider: "ByteDance (Atlas)", bestFor: "Character body motion, dance, face-ref consistency, UGC movement", speed: "medium", quality: "premium", cost: "$0.08/sec", resolutions: ["720p", "1080p"], max_duration_s: 10, aspect_ratios: ["9:16", "16:9", "1:1"], atlas_model_id: "bytedance/seedance-2.0-fast/reference-to-video" },
  { id: "seedance_2.0_fast", name: "Seedance 2.0 Fast", category: "video", provider: "ByteDance (Atlas)", bestFor: "Best default — fast UGC clips, A/B testing, good quality at speed", speed: "fast", quality: "high", cost: "$0.076/sec", resolutions: ["480p", "720p", "1080p"], max_duration_s: 15, aspect_ratios: ["9:16", "16:9", "1:1"], atlas_model_id: "bytedance/seedance-2.0-fast/reference-to-video", replicate_id: "bytedance/seedance-2.0-fast" },
  { id: "veo_3", name: "Veo 3", category: "video", provider: "Google", bestFor: "Cinematic scenes, product films, best physics & lip-sync, brand ads", speed: "slow", quality: "premium", cost: "$0.15/sec", resolutions: ["720p", "1080p", "4K"], native_audio: true, max_duration_s: 8, aspect_ratios: ["9:16", "16:9", "1:1"] },
  { id: "veo_3.1", name: "Veo 3.1", category: "video", provider: "Google", bestFor: "Faster Veo with slightly lower quality, good balance", speed: "medium", quality: "high", cost: "$0.10/sec", resolutions: ["720p", "1080p"] },
  { id: "veo_3.1_pro", name: "Veo 3.1 Pro", category: "video", provider: "Google", bestFor: "Max quality cinematic, commercials, hero content", speed: "slow", quality: "premium", cost: "$0.20/sec", resolutions: ["1080p", "4K"] },
  { id: "sora_2", name: "Sora 2", category: "video", provider: "OpenAI", bestFor: "Abstract/surreal visuals, creative brand films, artistic content", speed: "slow", quality: "premium", cost: "$0.15/sec", resolutions: ["480p", "720p", "1080p"] },
  { id: "wan_2.6", name: "WAN 2.6", category: "video", provider: "Alibaba", bestFor: "Budget B-roll, environment shots, nature scenes", speed: "fast", quality: "standard", cost: "$0.03/sec", resolutions: ["480p", "720p"] },
  { id: "runway_gen4", name: "Runway Gen-4", category: "video", provider: "Runway", bestFor: "Precise camera control (dolly/crane/orbit), motion design", speed: "medium", quality: "high", cost: "$0.10/sec", resolutions: ["720p", "1080p", "4K"] },
  { id: "hailuo_minimax", name: "Hailuo / MiniMax", category: "video", provider: "MiniMax", bestFor: "Fast iterations, short clips, preview before expensive renders", speed: "fast", quality: "standard", cost: "$0.02/sec", resolutions: ["480p", "720p"] },

  // ── Talking Head / Lip Sync ───────────────────
  { id: "omnihuman_2", name: "OmniHuman-2", category: "talking_head", provider: "ByteDance", bestFor: "BEST realistic talking head — image + audio → natural gestures & lip sync", speed: "medium", quality: "premium", cost: "$0.10/video", resolutions: ["512x512", "768x768", "1024x1024"] },
  { id: "omnihuman_normal", name: "OmniHuman (Normal)", category: "talking_head", provider: "ByteDance", bestFor: "Standard talking head, good balance of speed and quality", speed: "fast", quality: "high", cost: "$0.06/video", resolutions: ["512x512", "768x768"] },
  { id: "nova_v2", name: "Nova V2", category: "talking_head", provider: "MakeUGC", bestFor: "Fast talking avatar, longer durations (1+ min), budget option", speed: "fast", quality: "standard", cost: "$0.05/min", resolutions: ["720p", "1080p"] },
  { id: "live_portrait", name: "LivePortrait", category: "lip_sync", provider: "Open Source", bestFor: "FREE local lip sync — preview/prototype before spending on premium", speed: "fast", quality: "standard", cost: "Free (local)", resolutions: ["256x256", "512x512"] },
  { id: "musetalk", name: "MuseTalk", category: "lip_sync", provider: "Open Source", bestFor: "Real-time lip sync, streaming avatars, live previews", speed: "fast", quality: "standard", cost: "Free (local)", resolutions: ["256x256", "512x512"] },
  { id: "sadtalker", name: "SadTalker", category: "lip_sync", provider: "Open Source", bestFor: "Simple face animation from single image, good for stills", speed: "fast", quality: "standard", cost: "Free (local)", resolutions: ["256x256"] },

  // ── Image Generation ──────────────────────────
  { id: "gpt_image_2", name: "GPT-Image-2", category: "image", provider: "OpenAI", bestFor: "Photorealistic faces, product photos, text in images", speed: "fast", quality: "premium", cost: "$0.04/image", resolutions: ["1024x1024", "1024x1792", "1792x1024"] },
  { id: "flux_kontext", name: "Flux Kontext", category: "image", provider: "Black Forest Labs", bestFor: "Character consistency, style transfer, scene keyframes", speed: "fast", quality: "high", cost: "$0.03/image", resolutions: ["512x512", "768x1344", "1024x1024", "1344x768"] },
  { id: "flux_2", name: "Flux 2", category: "image", provider: "Black Forest Labs", bestFor: "General purpose images, fast and cheap", speed: "fast", quality: "high", cost: "$0.02/image", resolutions: ["512x512", "1024x1024", "1024x1792"] },
  { id: "nano_banana_pro", name: "Nano Banana Pro", category: "image", provider: "Higgsfield", bestFor: "3D character art, fruit/object characters, stylized scenes", speed: "medium", quality: "premium", cost: "$0.04/image", resolutions: ["1024x1024", "720x1280", "1280x720"] },
  { id: "nano_banana_pro_2", name: "Nano Banana Pro 2", category: "image", provider: "Higgsfield", bestFor: "BEST for realistic humans + product mockups, reference image consistency", speed: "medium", quality: "premium", cost: "$0.05/image", resolutions: ["1024x1024", "720x1280", "1280x720", "1920x1080"] },
  { id: "seedream_5", name: "Seedream 5.0", category: "image", provider: "ByteDance", bestFor: "Photorealistic scenes, product photography, studio-quality", speed: "medium", quality: "premium", cost: "$0.03/image", resolutions: ["1024x1024", "768x1344", "1344x768"] },
  { id: "instant_id", name: "InstantID", category: "image", provider: "Open Source", bestFor: "Face consistency — keep same person across multiple images", speed: "fast", quality: "high", cost: "$0.02/image", resolutions: ["512x512", "1024x1024"] },
  { id: "ip_adapter", name: "IP-Adapter", category: "image", provider: "Open Source", bestFor: "Style/character reference injection into any generation", speed: "fast", quality: "high", cost: "$0.02/image", resolutions: ["512x512", "1024x1024"] },
  { id: "soul_cinema", name: "Soul Cinema", category: "image", provider: "Higgsfield", bestFor: "Cinematic stills, movie poster quality, dramatic lighting", speed: "medium", quality: "premium", cost: "$0.05/image", resolutions: ["1024x1024", "720x1280", "1280x720", "1920x1080"] },

  // ── Voice / TTS ───────────────────────────────
  { id: "elevenlabs", name: "ElevenLabs", category: "voice", provider: "ElevenLabs", bestFor: "Best voice quality, emotion control, voice cloning, 29 languages", speed: "fast", quality: "premium", cost: "$0.01/sec", resolutions: ["22050Hz", "44100Hz"] },
  { id: "cosyvoice", name: "CosyVoice", category: "voice", provider: "Open Source", bestFor: "FREE voice cloning, multilingual, runs locally", speed: "fast", quality: "high", cost: "Free (local)", resolutions: ["22050Hz"] },
  { id: "xtts_v2", name: "XTTS v2", category: "voice", provider: "Coqui", bestFor: "FREE TTS with voice cloning, 17 languages, local", speed: "fast", quality: "high", cost: "Free (local)", resolutions: ["22050Hz", "24000Hz"] },
  { id: "openai_tts", name: "OpenAI TTS", category: "voice", provider: "OpenAI", bestFor: "Clean narration, 6 voices, simple and reliable", speed: "fast", quality: "high", cost: "$0.015/1K chars", resolutions: ["24000Hz"] },
  { id: "fish_speech", name: "Fish Speech", category: "voice", provider: "Open Source", bestFor: "Zero-shot voice clone from 10s sample, runs local", speed: "fast", quality: "high", cost: "Free (local)", resolutions: ["22050Hz", "44100Hz"] },

  // ── Music / Audio ─────────────────────────────
  { id: "suno", name: "Suno", category: "music", provider: "Suno", bestFor: "Full song generation with vocals, catchy hooks", speed: "medium", quality: "premium", cost: "$0.05/track", resolutions: ["44100Hz stereo"] },
  { id: "udio", name: "Udio", category: "music", provider: "Udio", bestFor: "Instrumental backgrounds, genre control, mood-based", speed: "medium", quality: "high", cost: "$0.04/track", resolutions: ["44100Hz stereo"] },
  { id: "stable_audio", name: "Stable Audio", category: "music", provider: "Stability AI", bestFor: "Background music, SFX, ambient audio, short loops", speed: "fast", quality: "high", cost: "$0.02/track", resolutions: ["44100Hz stereo"] },
] as const;

const DURATION_OPTIONS = [15, 30, 45, 60, 90] as const;

const EMOTIONS = [
  { value: "neutral", label: "Neutral", emoji: "😐" },
  { value: "excited", label: "Excited", emoji: "🤩" },
  { value: "calm", label: "Calm", emoji: "😌" },
  { value: "authoritative", label: "Authoritative", emoji: "💪" },
  { value: "friendly", label: "Friendly", emoji: "😊" },
  { value: "urgent", label: "Urgent", emoji: "⚡" },
  { value: "empathetic", label: "Empathetic", emoji: "🤗" },
  { value: "curious", label: "Curious", emoji: "🤔" },
  { value: "confident", label: "Confident", emoji: "😎" },
  { value: "vulnerable", label: "Vulnerable", emoji: "🥺" },
] as const;

const SCENE_BACKGROUNDS = [
  { value: "none", label: "None / Custom" },
  { value: "home_living_room", label: "🏠 Living Room" },
  { value: "home_kitchen", label: "🍳 Kitchen" },
  { value: "home_bedroom", label: "🛏️ Bedroom" },
  { value: "home_bathroom", label: "🪞 Bathroom" },
  { value: "office_modern", label: "🏢 Modern Office" },
  { value: "office_home", label: "💻 Home Office" },
  { value: "gym", label: "🏋️ Gym" },
  { value: "outdoor_park", label: "🌳 Park" },
  { value: "outdoor_street", label: "🏙️ Street" },
  { value: "outdoor_beach", label: "🏖️ Beach" },
  { value: "cafe", label: "☕ Café" },
  { value: "car", label: "🚗 Car Interior" },
  { value: "studio_podcast", label: "🎙️ Podcast Studio" },
  { value: "studio_plain", label: "📷 Plain Background" },
  { value: "green_screen", label: "🟩 Green Screen" },
] as const;

type VoiceMode = "tts" | "s2s" | "clone";

let _idCounter = 0;
function uid() { return `id_${Date.now()}_${++_idCounter}`; }

// ── ASK Mode ──────────────────────────────────────────────────

function AskMode({
  onPlanIdea,
  onContextPatch,
}: {
  onPlanIdea: (idea: VideoIdea) => void;
  onContextPatch?: (patch: StudioContextPatch) => void;
}) {
  const [messages, setMessages] = useState<IdeaMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [ideas, setIdeas] = useState<VideoIdea[]>([]);
  const [ideaScores, setIdeaScores] = useState<Record<string, ConceptViralityScore>>({});
  const [scoringIdeas, setScoringIdeas] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages]);

  useEffect(() => {
    const lastUser = [...messages].reverse().find((m) => m.role === "user");
    onContextPatch?.({
      studio_mode: "ask",
      concept: lastUser?.content,
      batch_idea_ids: ideas.map((i) => i.id),
    });
  }, [messages, ideas, onContextPatch]);

  async function handleSend() {
    const text = input.trim();
    if (!text || busy) return;
    setInput("");

    const userMsg: IdeaMessage = { role: "user", content: text };
    const next = [...messages, userMsg];
    setMessages(next);
    setBusy(true);

    try {
      const res = await ugcStudio.chat(next);
      setMessages((prev) => [...prev, { role: "assistant", content: res.reply }]);
      if (res.ideas?.length) setIdeas((prev) => [...prev, ...res.ideas!]);
    } catch (err) {
      setMessages((prev) => [...prev, { role: "assistant", content: `Error: ${err}` }]);
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerateIdeas() {
    if (busy) return;
    setBusy(true);
    try {
      const res = await ugcStudio.generateIdeas(
        messages.length > 0
          ? messages[messages.length - 1].content
          : "Generate viral UGC video ideas",
        5,
      );
      setIdeas(res.ideas);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `Here are ${res.ideas.length} video ideas. Click any to start planning!` },
      ]);
    } catch (err) {
      toast({ title: "Failed to generate ideas", description: String(err), tone: "rose" });
    } finally {
      setBusy(false);
    }
  }

  async function handleScoreAllIdeas() {
    if (!ideas.length || scoringIdeas) return;
    setScoringIdeas(true);
    try {
      const res = await ugcStudio.scoreBatch(
        ideas.map((idea) => ({
          hook: idea.hook,
          script: idea.description,
          angle: idea.angle,
          style: "ugc_talking_head",
        })),
      );
      const next: Record<string, ConceptViralityScore> = {};
      for (const row of res.results) {
        const idea = ideas[row.idx];
        if (idea) next[idea.id] = row;
      }
      setIdeaScores(next);
      toast({
        title: `Scored ${res.results.length} ideas`,
        description: `${res.auto_approved} auto-approved · ${res.needs_review} need review`,
        tone: "emerald",
      });
    } catch (err) {
      toast({ title: "Batch scoring failed", description: String(err), tone: "rose" });
    } finally {
      setScoringIdeas(false);
    }
  }

  return (
    <div className="flex h-full">
      {/* Chat area */}
      <div className="flex-1 flex flex-col">
        <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
          {messages.length === 0 && (
            <div className="flex flex-col items-center justify-center h-full gap-4 text-center">
              <div className="p-4 rounded-2xl bg-gradient-to-br from-zinc-50 to-zinc-100 ring-1 ring-zinc-200">
                <MessageSquare className="h-8 w-8 text-[#1e40af]" />
              </div>
              <div>
                <h3 className="text-lg font-semibold text-zinc-900">
                  <Balancer>What do you want to create?</Balancer>
                </h3>
                <p className="text-[13px] text-zinc-500 mt-1 max-w-md">
                  <Balancer>
                    Tell me about your product, niche, or audience. I'll help you find the perfect angles,
                    hooks, and scripts for viral UGC content.
                  </Balancer>
                </p>
              </div>
              <div className="flex flex-wrap gap-2 justify-center max-w-lg">
                {[
                  "I sell a skincare serum, need TikTok ad ideas",
                  "Give me 5 viral hooks for a fitness app",
                  "POV-style UGC for a coffee brand",
                  "Hood cartoon drama about a phone case",
                ].map((q) => (
                  <button
                    key={q}
                    onClick={() => { setInput(q); }}
                    className="text-[11px] px-3 py-1.5 rounded-full bg-zinc-100 ring-1 ring-zinc-200 text-zinc-400 hover:text-zinc-800 hover:bg-zinc-100 transition"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m, i) => (
            <div key={i} className={cn("flex gap-3", m.role === "user" ? "justify-end" : "justify-start")}>
              <div
                className={cn(
                  "max-w-[75%] rounded-xl px-4 py-2.5 text-[13px] leading-relaxed",
                  m.role === "user"
                    ? "bg-zinc-100 text-zinc-900 ring-1 ring-zinc-200"
                    : "bg-white text-zinc-700 ring-1 ring-zinc-200",
                )}
              >
                <div className="whitespace-pre-wrap">{m.content}</div>
              </div>
            </div>
          ))}

          {busy && (
            <div className="flex gap-3 justify-start">
              <div className="bg-zinc-50 rounded-xl px-4 py-3 ring-1 ring-zinc-200">
                <Loader2 className="h-4 w-4 animate-spin text-[#1e40af]" />
              </div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        {/* Input bar */}
        <div className="shrink-0 border-t border-zinc-200 px-4 py-3">
          <div className="flex gap-2 items-end">
            <div className="flex-1 relative">
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleSend(); }
                }}
                rows={1}
                placeholder="Describe your product, niche, or what kind of video you want..."
                className="field-input resize-none pr-12 min-h-[44px]"
              />
              <button
                onClick={handleSend}
                disabled={busy || !input.trim()}
                className="absolute right-2 bottom-2 p-1.5 rounded-lg bg-zinc-100 text-[#1e40af] hover:bg-zinc-200 disabled:opacity-40 transition"
              >
                <Send className="h-4 w-4" />
              </button>
            </div>
            <Button variant="secondary" size="md" onClick={handleGenerateIdeas} disabled={busy}>
              <Sparkles className="h-3.5 w-3.5 mr-1" />
              Ideas
            </Button>
          </div>
        </div>
      </div>

      {/* Ideas sidebar */}
      {ideas.length > 0 && (
        <div className="w-80 shrink-0 border-l border-zinc-200 overflow-y-auto">
          <div className="p-4">
            <div className="flex items-center justify-between mb-3">
              <h4 className="text-[12px] uppercase tracking-wider text-zinc-500 font-semibold">
                Video Ideas ({ideas.length})
              </h4>
              <div className="flex items-center gap-1">
                <Button
                  variant="secondary"
                  size="sm"
                  loading={scoringIdeas}
                  onClick={() => void handleScoreAllIdeas()}
                  className="h-6 px-2 text-[10px]"
                >
                  Score all
                </Button>
                <button
                  onClick={() => { setIdeas([]); setIdeaScores({}); }}
                  className="text-zinc-600 hover:text-zinc-400 transition p-1"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            </div>
            <div className="space-y-2">
              {ideas.map((idea, i) => (
                <IdeaCard
                  key={idea.id || i}
                  idea={idea}
                  score={ideaScores[idea.id]}
                  onPlan={() => onPlanIdea(idea)}
                />
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function IdeaCard({
  idea,
  score,
  onPlan,
}: {
  idea: VideoIdea;
  score?: ConceptViralityScore;
  onPlan: () => void;
}) {
  const [copied, setCopied] = useState(false);

  function handleCopy() {
    navigator.clipboard.writeText(`${idea.hook}\n\n${idea.description}`);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <div className="rounded-lg bg-white ring-1 ring-zinc-200 p-3 space-y-2 group">
      <div className="text-[12px] font-semibold text-zinc-800 leading-snug">{idea.title}</div>
      <div className="text-[11px] text-[#1e40af] font-medium leading-snug">"{idea.hook}"</div>
      <div className="text-[10px] text-zinc-500 leading-relaxed">{idea.description}</div>
      {score && (
        <div className="flex items-center gap-2">
          <span className={cn(
            "text-[10px] font-bold px-1.5 py-0.5 rounded tabular-nums",
            score.verdict === "auto_approve" && "bg-emerald-500/15 text-emerald-600",
            score.verdict === "review" && "bg-amber-500/15 text-amber-600",
            score.verdict === "rework" && "bg-rose-500/15 text-rose-600",
          )}>
            {score.total_score}/100
          </span>
          {score.suggestions?.[0] && (
            <span className="text-[9px] text-zinc-400 truncate">{score.suggestions[0]}</span>
          )}
        </div>
      )}
      <div className="flex items-center gap-1 pt-1">
        <span className="text-[9px] px-1.5 py-0.5 rounded bg-zinc-100 ring-1 ring-zinc-200 text-zinc-500 font-medium">
          {idea.angle}
        </span>
        <div className="flex-1" />
        <button onClick={handleCopy} className="p-1 rounded hover:bg-zinc-100 text-zinc-600 hover:text-zinc-700 transition">
          {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
        </button>
        <Button variant="primary" size="sm" onClick={onPlan} className="h-6 px-2 text-[10px]">
          <Map className="h-3 w-3 mr-0.5" />
          Plan
        </Button>
      </div>
    </div>
  );
}

// ── PLAN Mode ─────────────────────────────────────────────────

function PlanMode({
  initialIdea,
  onBuild,
  onContextPatch,
  injectedAvatarStyle,
  injectedSeedanceStyleId,
  creativeScore,
  onCreativeScoreChange,
}: {
  initialIdea: VideoIdea | null;
  onBuild: (plan: VideoPlan) => void;
  onContextPatch?: (patch: StudioContextPatch) => void;
  injectedAvatarStyle?: string;
  injectedSeedanceStyleId?: string;
  creativeScore?: ConceptViralityScore | null;
  onCreativeScoreChange?: (score: ConceptViralityScore | null) => void;
}) {
  const { styles: seedanceStyles, loading: seedanceStylesLoading } = useSeedanceStyles();
  const [concept, setConcept] = useState(initialIdea?.description || "");
  const [hook, setHook] = useState(initialIdea?.hook || "");
  const [angle, setAngle] = useState(initialIdea?.angle || "");
  const [title, setTitle] = useState(initialIdea?.title || "");
  const [avatarStyle, setAvatarStyle] = useState(
    injectedAvatarStyle || "ugc_talking_head",
  );
  const [seedanceStyleId, setSeedanceStyleId] = useState(
    injectedSeedanceStyleId || DEFAULT_SEEDANCE_STYLE_ID,
  );
  const [duration, setDuration] = useState(() => defaultUgcDuration("ugc_talking_head"));
  const [numSections, setNumSections] = useState(() =>
    defaultUgcSections("ugc_talking_head", defaultUgcDuration("ugc_talking_head")),
  );
  const [plan, setPlan] = useState<VideoPlan | null>(null);
  const [busy, setBusy] = useState(false);
  const [emotion, setEmotion] = useState("neutral");
  const [voiceMode, setVoiceMode] = useState<VoiceMode>("tts");
  const [scene, setScene] = useState("none");
  const [productImage, setProductImage] = useState<File | null>(null);
  const [productPreview, setProductPreview] = useState<string | null>(null);
  const [greenScreen, setGreenScreen] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [recordedAudio, setRecordedAudio] = useState<Blob | null>(null);
  const [viralScore, setViralScore] = useState<ConceptViralityScore | null>(creativeScore ?? null);
  const [scoring, setScoring] = useState(false);
  const [scoreStale, setScoreStale] = useState(false);
  const [viralityThreshold, setViralityThreshold] = useState(75);
  const scoreFingerprintRef = useRef("");

  useEffect(() => {
    settingsApi.get().then((s) => {
      const t = parseInt(s.virality_min_score || "75", 10);
      if (!Number.isNaN(t)) setViralityThreshold(t);
    }).catch(() => {});
  }, []);

  useEffect(() => {
    if (creativeScore) setViralScore(creativeScore);
  }, [creativeScore]);

  function currentScoreFingerprint() {
    const scriptText = plan
      ? plan.sections.map((s) => s.script).join("|")
      : concept;
    return `${hook}|${scriptText}|${angle}|${avatarStyle}`;
  }

  useEffect(() => {
    if (!viralScore || !scoreFingerprintRef.current) return;
    if (currentScoreFingerprint() !== scoreFingerprintRef.current) {
      setScoreStale(true);
    }
  }, [hook, concept, angle, plan, avatarStyle, viralScore]);

  useEffect(() => {
    if (injectedAvatarStyle) setAvatarStyle(injectedAvatarStyle);
  }, [injectedAvatarStyle]);

  useEffect(() => {
    if (injectedSeedanceStyleId) setSeedanceStyleId(injectedSeedanceStyleId);
  }, [injectedSeedanceStyleId]);

  useEffect(() => {
    onContextPatch?.({
      studio_mode: "plan",
      concept,
      hook,
      angle,
      avatar_style: avatarStyle,
      seedance_style_id: seedanceStyleId,
      duration_s: duration,
      num_sections: numSections,
      selected_idea: initialIdea,
      plan,
      plan_id: plan?.id,
    });
  }, [
    concept,
    hook,
    angle,
    avatarStyle,
    seedanceStyleId,
    duration,
    numSections,
    plan,
    initialIdea,
    onContextPatch,
  ]);

  useEffect(() => {
    setDuration(defaultUgcDuration(avatarStyle));
    setNumSections(defaultUgcSections(avatarStyle, defaultUgcDuration(avatarStyle)));
  }, [avatarStyle]);

  useEffect(() => {
    if (usesSingleClipDefaults(avatarStyle) && duration <= 15) {
      setNumSections(1);
    }
  }, [avatarStyle, duration]);

  async function handleScore() {
    const scriptText = plan
      ? plan.sections.map((s) => s.script).join(" ")
      : concept;
    if (!hook && !scriptText) { toast({ title: "Add a hook or script first" }); return; }
    setScoring(true);
    try {
      const result = await ugcStudio.score({
        hook,
        script: scriptText,
        angle,
        style: avatarStyle,
        threshold: viralityThreshold,
      });
      setViralScore(result);
      onCreativeScoreChange?.(result);
      scoreFingerprintRef.current = currentScoreFingerprint();
      setScoreStale(false);
      const emoji = result.verdict === "auto_approve" ? "🟢" : result.verdict === "review" ? "🟡" : "🔴";
      toast({ title: `${emoji} Score: ${result.total_score}/100 — ${result.verdict.replace("_", " ")}` });
    } catch (err) {
      toast({ title: "Scoring failed", description: String(err), tone: "rose" });
    } finally {
      setScoring(false);
    }
  }

  async function handleGenerate() {
    if (!concept.trim()) { toast({ title: "Enter a concept first" }); return; }
    setBusy(true);
    try {
      const idea: VideoIdea = {
        id: uid(),
        title: title || "Untitled",
        hook: hook || concept.slice(0, 80),
        angle: angle || "general",
        description: concept,
      };
      const result = await ugcStudio.createPlan(idea, {
        num_sections: numSections,
        avatar_style: avatarStyle,
        duration_s: duration,
        seedance_style_id: seedanceStyleId,
      });
      setPlan(result);
      toast({ title: "Plan generated!", tone: "emerald" });
    } catch (err) {
      toast({ title: "Plan failed", description: String(err), tone: "rose" });
    } finally {
      setBusy(false);
    }
  }

  async function handleRegenSection(sectionId: string) {
    if (!plan) return;
    try {
      const updated = await ugcStudio.regenerateSection(plan.id, sectionId);
      setPlan({
        ...plan,
        sections: plan.sections.map((s) => (s.id === sectionId ? updated : s)),
      });
    } catch (err) {
      toast({ title: "Regen failed", description: String(err), tone: "rose" });
    }
  }

  return (
    <div className="flex h-full">
      {/* Left config panel */}
      <div className="w-80 shrink-0 border-r border-zinc-200 overflow-y-auto bg-white/50">
        <div className="p-4 space-y-4">
          <h3 className="text-[14px] font-semibold text-zinc-900">Video Plan</h3>

          <Field label="Title">
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="field-input"
              placeholder="My UGC Ad"
            />
          </Field>

          <Field label="Hook / Opening Line">
            <input
              value={hook}
              onChange={(e) => setHook(e.target.value)}
              className="field-input"
              placeholder="POV: you just found the best..."
            />
            <p className="mt-1.5 text-[10px] leading-snug text-zinc-500">
              First 3 seconds — a scroll-stopping line spoken or shown on screen.
            </p>
          </Field>

          <Field label="Angle">
            <input
              value={angle}
              onChange={(e) => setAngle(e.target.value)}
              className="field-input"
              placeholder="e.g. testimonial, before-after, POV"
            />
          </Field>

          <Field label="Concept / Brief">
            <textarea
              value={concept}
              onChange={(e) => setConcept(e.target.value)}
              rows={4}
              className="field-input resize-none"
              placeholder="Describe your product, what the video should show, target audience..."
            />
          </Field>

          <Field label="Style">
            <select
              value={avatarStyle}
              onChange={(e) => setAvatarStyle(e.target.value)}
              className="field-input"
            >
              {AVATAR_STYLES.map((s) => (
                <option key={s.value} value={s.value}>{s.label}</option>
              ))}
            </select>
          </Field>

          {showSeedanceShotFormat(avatarStyle, "seedance_2.0_fast") && (
            <Field label="Shot format">
              <SeedanceShotFormatPicker
                styles={seedanceStyles}
                loading={seedanceStylesLoading}
                value={seedanceStyleId}
                onChange={setSeedanceStyleId}
              />
            </Field>
          )}

          <div className="grid grid-cols-2 gap-3">
            <Field label="Duration">
              <select
                value={duration}
                onChange={(e) => setDuration(Number(e.target.value))}
                className="field-input"
              >
                {DURATION_OPTIONS.map((d) => (
                  <option key={d} value={d}>{d}s</option>
                ))}
              </select>
            </Field>
            <Field label="Sections">
              <select
                value={numSections}
                onChange={(e) => setNumSections(Number(e.target.value))}
                className="field-input"
              >
                {[1, 2, 3, 4, 5, 6, 8].map((n) => (
                  <option key={n} value={n}>{n}</option>
                ))}
              </select>
            </Field>
          </div>

          {/* ── Emotion Control ───────────────────── */}
          <Field label="Emotion / Tone">
            <div className="flex flex-wrap gap-1.5">
              {EMOTIONS.map((e) => (
                <button
                  key={e.value}
                  onClick={() => setEmotion(e.value)}
                  className={cn(
                    "text-[10px] px-2 py-1 rounded-md ring-1 transition",
                    emotion === e.value
                      ? "bg-zinc-100 ring-zinc-300 text-zinc-700"
                      : "bg-white ring-zinc-200 text-zinc-500 hover:ring-zinc-300",
                  )}
                >
                  {e.emoji} {e.label}
                </button>
              ))}
            </div>
          </Field>

          {/* ── Voice Mode ────────────────────────── */}
          <Field label="Voice">
            <div className="space-y-2">
              <div className="grid grid-cols-3 gap-1.5">
                {([
                  { v: "tts" as VoiceMode, icon: Smile, label: "Text-to-Speech" },
                  { v: "s2s" as VoiceMode, icon: Mic, label: "Speech-to-Speech" },
                  { v: "clone" as VoiceMode, icon: Copy, label: "Voice Clone" },
                ] as const).map(({ v, icon: Ic, label }) => (
                  <button
                    key={v}
                    onClick={() => setVoiceMode(v)}
                    className={cn(
                      "flex flex-col items-center gap-1 py-2 rounded-lg ring-1 transition text-[9px]",
                      voiceMode === v
                        ? "bg-zinc-100 ring-zinc-300 text-zinc-700"
                        : "bg-white ring-zinc-200 text-zinc-500 hover:ring-zinc-300",
                    )}
                  >
                    <Ic className="h-3.5 w-3.5" />
                    {label}
                  </button>
                ))}
              </div>

              {voiceMode === "s2s" && (
                <div className="rounded-lg bg-zinc-50 ring-1 ring-zinc-200 p-3 space-y-2">
                  <div className="text-[10px] text-zinc-400">
                    Record your voice — your pacing & emotion will transfer to the AI actor
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => {
                        if (isRecording) {
                          setIsRecording(false);
                          setRecordedAudio(new Blob([], { type: "audio/webm" }));
                          toast({ title: "Recording saved", tone: "emerald" });
                        } else {
                          setIsRecording(true);
                          setRecordedAudio(null);
                        }
                      }}
                      className={cn(
                        "flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[11px] font-medium ring-1 transition",
                        isRecording
                          ? "bg-red-500/15 ring-red-500/30 text-red-400 animate-pulse"
                          : "bg-zinc-100 ring-zinc-200 text-zinc-700 hover:ring-zinc-300",
                      )}
                    >
                      {isRecording ? <Square className="h-3 w-3" /> : <Mic className="h-3 w-3" />}
                      {isRecording ? "Stop" : "Record"}
                    </button>
                    {recordedAudio && (
                      <span className="text-[10px] text-emerald-400 flex items-center gap-1">
                        <Check className="h-3 w-3" /> Voice recorded
                      </span>
                    )}
                  </div>
                </div>
              )}

              {voiceMode === "clone" && (
                <div className="rounded-lg bg-zinc-50 ring-1 ring-zinc-200 p-3">
                  <div className="text-[10px] text-zinc-400 mb-2">
                    Upload a voice sample (3-10s) to clone
                  </div>
                  <label className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-zinc-100 ring-1 ring-zinc-200 text-[11px] text-zinc-700 cursor-pointer hover:ring-zinc-300 transition">
                    <Upload className="h-3 w-3" /> Upload Voice Sample
                    <input type="file" accept="audio/*" className="hidden" onChange={() => {
                      toast({ title: "Voice sample uploaded", tone: "emerald" });
                    }} />
                  </label>
                </div>
              )}
            </div>
          </Field>

          {/* ── Scene / Background ────────────────── */}
          <Field label="Scene / Background">
            <select
              value={scene}
              onChange={(e) => {
                setScene(e.target.value);
                setGreenScreen(e.target.value === "green_screen");
              }}
              className="field-input"
            >
              {SCENE_BACKGROUNDS.map((s) => (
                <option key={s.value} value={s.value}>{s.label}</option>
              ))}
            </select>
          </Field>

          {greenScreen && (
            <div className="rounded-lg bg-emerald-500/5 ring-1 ring-emerald-500/20 p-3">
              <div className="text-[10px] text-emerald-400 font-medium mb-1.5">Green Screen Mode</div>
              <div className="text-[10px] text-zinc-500">
                Avatar renders on green screen — composite over your own B-roll in post
              </div>
            </div>
          )}

          {/* ── Product Holding ───────────────────── */}
          <Field label="Product Image (optional)">
            <div className="space-y-2">
              {productPreview ? (
                <div className="relative w-full h-24 rounded-lg overflow-hidden bg-zinc-100 ring-1 ring-zinc-200">
                  <img src={productPreview} alt="Product" className="w-full h-full object-contain" />
                  <button
                    onClick={() => { setProductImage(null); setProductPreview(null); }}
                    className="absolute top-1 right-1 p-1 rounded bg-black/60 text-zinc-400 hover:text-white transition"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              ) : (
                <label className="flex flex-col items-center justify-center gap-1.5 py-4 rounded-lg border border-dashed border-zinc-300 text-zinc-500 cursor-pointer hover:border-zinc-400 hover:text-zinc-400 transition">
                  <Package className="h-4 w-4" />
                  <span className="text-[10px]">Upload product image</span>
                  <span className="text-[9px] text-zinc-600">Avatar will hold / showcase it</span>
                  <input type="file" accept="image/*" className="hidden" onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) {
                      setProductImage(f);
                      setProductPreview(URL.createObjectURL(f));
                    }
                  }} />
                </label>
              )}
            </div>
          </Field>

          {busy ? (
            <Button variant="primary" size="md" loading className="w-full">
              <Loader2 className="h-3.5 w-3.5 mr-1 animate-spin" />
              Generating...
            </Button>
          ) : (
            <Button variant="primary" size="md" onClick={handleGenerate} className="w-full">
              <Sparkles className="h-3.5 w-3.5 mr-1" />
              Generate Plan
            </Button>
          )}

          {(hook || concept) && (
            <Button
              variant="secondary"
              size="md"
              onClick={handleScore}
              loading={scoring}
              className="w-full"
            >
              <Target className="h-3.5 w-3.5 mr-1" />
              {scoring ? "Scoring..." : "Score Virality"}
            </Button>
          )}

          {viralScore && (
            <div className="relative rounded-xl border border-zinc-200 bg-white p-3 space-y-2 overflow-hidden">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">
                  Pre-render score
                </span>
                {scoreStale && (
                  <span className="text-[9px] text-amber-600 font-medium">Stale — re-score</span>
                )}
                <span className={cn(
                  "text-xs font-bold px-2 py-0.5 rounded-full tabular-nums",
                  viralScore.verdict === "auto_approve" && "bg-emerald-500/20 text-emerald-400",
                  viralScore.verdict === "review" && "bg-amber-500/20 text-amber-400",
                  viralScore.verdict === "rework" && "bg-rose-500/20 text-rose-400",
                )}>
                  <NumberTicker value={viralScore.total_score} />/100
                </span>
              </div>
              <div className="grid grid-cols-2 gap-1.5">
                {[
                  { label: "Hook", value: viralScore.hook_score, weight: "35%" },
                  { label: "Retention", value: viralScore.retention_score, weight: "30%" },
                  { label: "Trend", value: viralScore.trend_score, weight: "20%" },
                  { label: "Authentic", value: viralScore.brand_score, weight: "15%" },
                ].map((s) => (
                  <div key={s.label} className="flex items-center gap-1.5">
                    <div className="flex-1 h-1.5 bg-zinc-100 rounded-full overflow-hidden">
                      <div
                        className={cn(
                          "h-full rounded-full transition-all",
                          s.value >= 75 ? "bg-emerald-500" : s.value >= 50 ? "bg-amber-500" : "bg-rose-500",
                        )}
                        style={{ width: `${s.value}%` }}
                      />
                    </div>
                    <span className="text-[10px] text-zinc-500 w-8 text-right">{s.value}</span>
                  </div>
                ))}
              </div>
              {viralScore.top_strength && (
                <p className="text-[10px] text-emerald-400/80">{viralScore.top_strength}</p>
              )}
              {viralScore.suggestions.length > 0 && (
                <div className="space-y-0.5">
                  {viralScore.suggestions.map((s, i) => (
                    <p key={i} className="text-[10px] text-zinc-500">• {s}</p>
                  ))}
                </div>
              )}
            </div>
          )}

          {plan && (
            <Button
              variant={viralScore?.verdict === "auto_approve" ? "primary" : "secondary"}
              size="md"
              onClick={() => {
                if (
                  viralScore &&
                  viralScore.total_score < viralityThreshold &&
                  viralScore.verdict !== "auto_approve"
                ) {
                  const ok = window.confirm(
                    `Score ${viralScore.total_score}/${viralityThreshold} is below your threshold. Build anyway?`,
                  );
                  if (!ok) return;
                }
                onBuild(plan);
              }}
              className="w-full"
            >
              <Play className="h-3.5 w-3.5 mr-1" />
              Build This Video
            </Button>
          )}
        </div>
      </div>

      {/* Storyboard area */}
      <div className="flex-1 overflow-y-auto p-6">
        {!plan ? (
          <div className="flex flex-col items-center justify-center h-full gap-4 text-center">
            <div className="p-4 rounded-2xl bg-gradient-to-br from-blue-50 to-zinc-50 ring-1 ring-blue-500/20">
              <Map className="h-8 w-8 text-blue-400" />
            </div>
            <h3 className="text-lg font-semibold text-zinc-900">
              <Balancer>Storyboard planner</Balancer>
            </h3>
            <p className="text-[13px] text-zinc-500 max-w-md">
              <Balancer>
                Fill in the brief on the left, then generate a full storyboard.
                Each section gets its own script, image prompt, and motion prompt.
              </Balancer>
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex items-center gap-3 mb-6">
              <h2 className="text-[16px] font-bold text-zinc-900">{plan.title}</h2>
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-100 text-[#1e40af] ring-1 ring-zinc-200 font-medium">
                {plan.sections.length} sections · {plan.target_seconds}s
              </span>
            </div>

            <div className="grid gap-3">
              {plan.sections.map((section, i) => (
                <SectionCard
                  key={section.id}
                  section={section}
                  index={i}
                  onRegen={() => handleRegenSection(section.id)}
                  onUpdate={(updated) => {
                    setPlan({
                      ...plan,
                      sections: plan.sections.map((s) =>
                        s.id === section.id ? { ...s, ...updated } : s,
                      ),
                    });
                  }}
                />
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function SectionCard({
  section,
  index,
  onRegen,
  onUpdate,
}: {
  section: StoryboardSection;
  index: number;
  onRegen: () => void;
  onUpdate: (updates: Partial<StoryboardSection>) => void;
}) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="rounded-lg bg-white ring-1 ring-zinc-200 overflow-hidden">
      {/* Header */}
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center gap-3 px-4 py-3 hover:bg-zinc-50 transition"
      >
        <div className="flex items-center justify-center w-6 h-6 rounded-md bg-gradient-to-br from-zinc-100 to-zinc-50 text-[#1e40af] text-[11px] font-bold shrink-0">
          {index + 1}
        </div>
        <div className="flex-1 text-left">
          <div className="text-[12px] font-semibold text-zinc-800">{section.label}</div>
          <div className="text-[10px] text-zinc-500 truncate max-w-md">
            {section.script.slice(0, 80)}...
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <span className="text-[10px] text-zinc-600 flex items-center gap-1">
            <Clock className="h-3 w-3" /> {section.duration_s}s
          </span>
          {section.image_url && (
            <div className="w-10 h-10 rounded bg-zinc-100 overflow-hidden">
              <img src={section.image_url} alt="" className="w-full h-full object-cover" />
            </div>
          )}
          <ChevronRight className={cn("h-4 w-4 text-zinc-600 transition-transform", expanded && "rotate-90")} />
        </div>
      </button>

      {/* Expanded body */}
      {expanded && (
        <div className="px-4 pb-4 pt-1 space-y-3 border-t border-zinc-200">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Script / Dialogue">
              <textarea
                value={section.script}
                onChange={(e) => onUpdate({ script: e.target.value })}
                rows={3}
                className="field-input resize-none text-[11px]"
              />
            </Field>
            <Field label="Image Prompt">
              <textarea
                value={section.image_prompt}
                onChange={(e) => onUpdate({ image_prompt: e.target.value })}
                rows={3}
                className="field-input resize-none text-[11px]"
              />
            </Field>
          </div>
          <Field label="Motion / Video Prompt">
            <textarea
              value={section.motion_prompt}
              onChange={(e) => onUpdate({ motion_prompt: e.target.value })}
              rows={2}
              className="field-input resize-none text-[11px]"
            />
          </Field>
          <div className="space-y-1">
            <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">Emotion</span>
            <div className="flex flex-wrap gap-1">
              {EMOTIONS.slice(0, 6).map((e) => (
                <button
                  key={e.value}
                  className="text-[9px] px-1.5 py-0.5 rounded ring-1 bg-white ring-zinc-200 text-zinc-500 hover:ring-zinc-300 hover:text-zinc-700 transition"
                >
                  {e.emoji} {e.label}
                </button>
              ))}
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={onRegen}>
              <RefreshCw className="h-3 w-3 mr-1" /> Regen
            </Button>
            {section.image_url && (
              <span className="text-[10px] text-emerald-400 flex items-center gap-1">
                <ImageIcon className="h-3 w-3" /> Image ready
              </span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

// ── Model Picker ─────────────────────────────────────────────

const QUALITY_COLORS = { standard: "text-zinc-500", high: "text-blue-400", premium: "text-amber-400" } as const;
const SPEED_COLORS = { fast: "text-emerald-400", medium: "text-yellow-400", slow: "text-rose-400" } as const;

function ModelPicker({ label, category, value, onChange }: { label: string; category: ModelCategory; value: string; onChange: (v: string) => void }) {
  const models = AI_MODELS.filter((m) => m.category === category || (category === "talking_head" && m.category === "lip_sync"));
  return (
    <div className="space-y-1.5">
      <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">{label}</span>
      <div className="space-y-1">
        {models.map((m) => (
          <button
            key={m.id}
            onClick={() => onChange(m.id)}
            className={cn(
              "w-full flex items-start gap-2 px-2.5 py-2 rounded-lg ring-1 text-left transition",
              value === m.id
                ? "bg-zinc-100 ring-zinc-300"
                : "bg-white ring-zinc-200 hover:ring-zinc-200",
            )}
          >
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-1.5">
                <span className={cn("text-[11px] font-medium", value === m.id ? "text-zinc-700" : "text-zinc-700")}>{m.name}</span>
                {m.native_audio && <span className="text-[7px] px-1 py-0.5 rounded bg-emerald-500/15 text-emerald-400 ring-1 ring-emerald-500/20 font-bold">AUDIO</span>}
                {m.cost.startsWith("Free") && <span className="text-[7px] px-1 py-0.5 rounded bg-emerald-500/15 text-emerald-400 ring-1 ring-emerald-500/20 font-bold">FREE</span>}
              </div>
              <p className="text-[9px] text-zinc-500 leading-tight mt-0.5 line-clamp-1">{m.bestFor}</p>
              <div className="flex flex-wrap gap-0.5 mt-1">
                {m.resolutions.map((r) => (
                  <span key={r} className="text-[7px] px-1 py-0.5 rounded bg-zinc-100 text-zinc-400 ring-1 ring-zinc-200">{r}</span>
                ))}
              </div>
            </div>
            <div className="flex flex-col items-end gap-0.5 shrink-0">
              <span className={cn("text-[8px] font-bold", QUALITY_COLORS[m.quality])}>{m.quality.toUpperCase()}</span>
              <span className={cn("text-[8px]", SPEED_COLORS[m.speed])}>{m.speed}</span>
              <span className="text-[8px] text-zinc-600">{m.cost}</span>
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}

// ── BUILD Mode ────────────────────────────────────────────────

async function consumeUgcBuildStream(
  resp: Response,
  setLogs: React.Dispatch<React.SetStateAction<string[]>>,
  setEpisodeId: React.Dispatch<React.SetStateAction<number | null>>,
  onComplete?: (info: {
    episodeId: number | null;
    status: string;
  }) => void | Promise<void>,
): Promise<number | null> {
  let builtEpisodeId: number | null = null;
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ error: resp.statusText }));
    if (resp.status === 409 && err.error === "build_in_progress") {
      throw new Error("A build is already in progress. Wait for it to finish.");
    }
    throw new Error(err.error || resp.statusText);
  }
  const reader = resp.body?.getReader();
  if (!reader) throw new Error("No stream");
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() || "";
    for (const line of lines) {
      if (!line.startsWith("data: ")) continue;
      try {
        const payload = JSON.parse(line.slice(6));
        if (payload.log) {
          setLogs((prev) => [...prev.slice(-200), payload.log]);
        }
        if (payload.done) {
          setLogs((prev) => [...prev, `[build] Complete! Status: ${payload.status}`]);
          const status = String(payload.status || "failed");
          if (status === "done" && payload.episode_id) {
            const eid = Number(payload.episode_id);
            builtEpisodeId = eid;
            setEpisodeId(eid);
          }
          void Promise.resolve(
            onComplete?.({ episodeId: builtEpisodeId, status }),
          );
        }
        if (payload.error) {
          setLogs((prev) => [...prev, `[error] ${payload.error}`]);
        }
        if (payload.done && payload.error === "build_in_progress") {
          throw new Error("A build is already in progress. Wait for it to finish.");
        }
      } catch (err) {
        if (err instanceof Error && /already in progress/i.test(err.message)) {
          throw err;
        }
        /* skip malformed */
      }
    }
  }
  return builtEpisodeId;
}

function BuildMode({
  onContextPatch,
  injectedConcept,
  injectedAvatarStyle,
  injectedSeedanceStyleId,
  activePlan,
  creativeScore,
  musicSelection,
  onMusicChange,
  autoEdit = true,
  onAutoEditChange,
  mediaRefs = [],
  faceCutoutRef,
  onFaceCutoutChange,
  autoFaceCutout,
  onAutoFaceCutoutChange,
  autonomyMode,
  musicVibeHints,
  videoPath,
  quickBuildTrigger = 0,
  onBuildActiveChange,
  onCanvasRefresh,
  onEpisodeReady,
  onBuildStart,
  onBuildEnd,
  onOpenWorkflowBuilder,
}: {
  onContextPatch?: (patch: StudioContextPatch) => void;
  injectedConcept?: string;
  injectedAvatarStyle?: string;
  injectedSeedanceStyleId?: string;
  activePlan?: VideoPlan | null;
  creativeScore?: ConceptViralityScore | null;
  musicSelection?: MusicSelection | null;
  onMusicChange?: (sel: MusicSelection | null) => void;
  autoEdit?: boolean;
  onAutoEditChange?: (enabled: boolean) => void;
  mediaRefs?: StudioMediaRef[];
  faceCutoutRef?: StudioMediaRef | null;
  onFaceCutoutChange?: (ref: StudioMediaRef | null) => void;
  autoFaceCutout?: boolean;
  onAutoFaceCutoutChange?: (enabled: boolean) => void;
  autonomyMode?: AutonomyMode | null;
  musicVibeHints?: MusicVibeHints;
  videoPath?: string | null;
  /** Increment to start quick build from Command Deck */
  quickBuildTrigger?: number;
  onBuildActiveChange?: (active: boolean) => void;
  onCanvasRefresh?: () => void;
  onEpisodeReady?: (ep: import("@/lib/api").Episode) => void;
  onBuildStart?: (info: { title: string; sectionCount: number }) => void;
  onBuildEnd?: () => void;
  onOpenWorkflowBuilder?: (payload: WorkflowHandoffPayload) => void;
}) {
  const { styles: seedanceStyles, loading: seedanceStylesLoading } = useSeedanceStyles();
  const initialStyle = injectedAvatarStyle || "yapper";
  const [buildStep, setBuildStep] = useState<1 | 2 | 3>(1);
  const [concept, setConcept] = useState("");
  const [avatarStyle, setAvatarStyle] = useState(initialStyle);
  const [seedanceStyleId, setSeedanceStyleId] = useState(
    injectedSeedanceStyleId || DEFAULT_SEEDANCE_STYLE_ID,
  );
  const [duration, setDuration] = useState(() => defaultUgcDuration(initialStyle));
  const [numSections, setNumSections] = useState(() =>
    defaultUgcSections(initialStyle, defaultUgcDuration(initialStyle)),
  );
  const [videoModel, setVideoModel] = useState("seedance_2.0_fast");
  const [imageModel, setImageModel] = useState("gpt_image_2");
  const [voiceModel, setVoiceModel] = useState("native");
  const [optionalVoiceover, setOptionalVoiceover] = useState(false);
  const [talkingHeadModel, setTalkingHeadModel] = useState("omnihuman_2");
  const [showModels, setShowModels] = useState(false);
  const [showAiMusic, setShowAiMusic] = useState(false);
  const [aiMusicModel, setAiMusicModel] = useState("stable_audio");
  const [useExistingRefsOnly, setUseExistingRefsOnly] = useState(false);
  const [building, setBuilding] = useState(false);
  const [logs, setLogs] = useState<string[]>([]);
  const [episodeId, setEpisodeId] = useState<number | null>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const faceFileRef = useRef<HTMLInputElement>(null);
  const autoBuildDone = useRef(false);

  useEffect(() => {
    const saved = loadUgcBuildProgress();
    if (saved?.building) {
      setBuilding(true);
      setLogs(saved.logs || []);
      setEpisodeId(saved.episodeId);
      if (saved.concept) setConcept(saved.concept);
    }
  }, []);

  useEffect(() => {
    if (!building && logs.length === 0) {
      clearUgcBuildProgress();
      return;
    }
    saveUgcBuildProgress({
      building,
      logs: logs.slice(-200),
      episodeId,
      concept,
    });
  }, [building, logs, episodeId, concept]);
  const buildingRef = useRef(false);
  const lastBuildClickRef = useRef(0);
  const sceneMediaRefs = mediaRefs.filter((r) => r.role !== "face_cutout");
  const hasImageRefs = sceneMediaRefs.some((r) => r.type === "image" || r.type === "avatar");
  const pickableFaceSources = sceneMediaRefs.filter((r) => r.type === "image" || r.type === "avatar");

  useEffect(() => { logRef.current?.scrollIntoView({ behavior: "smooth" }); }, [logs]);

  useEffect(() => {
    if (injectedConcept?.trim()) {
      setConcept(injectedConcept);
      setBuildStep((s) => (s < 2 ? 2 : s));
    }
  }, [injectedConcept]);

  useEffect(() => {
    if (injectedAvatarStyle) setAvatarStyle(injectedAvatarStyle);
  }, [injectedAvatarStyle]);

  useEffect(() => {
    if (injectedSeedanceStyleId) setSeedanceStyleId(injectedSeedanceStyleId);
  }, [injectedSeedanceStyleId]);

  useEffect(() => {
    if (!activePlan?.sections?.length) return;
    if (activePlan.target_seconds) setDuration(activePlan.target_seconds);
    setNumSections(activePlan.sections.length);
    if (activePlan.avatar_style) setAvatarStyle(activePlan.avatar_style);
  }, [activePlan]);

  useEffect(() => {
    const pipe = DEFAULT_PIPELINES[avatarStyle];
    if (pipe) {
      setVideoModel(pipe.video);
      setImageModel(pipe.image);
      setVoiceModel(pipe.voice);
      if (!activePlan?.sections?.length) {
        setDuration(defaultUgcDuration(avatarStyle));
        setNumSections(
          defaultUgcSections(avatarStyle, defaultUgcDuration(avatarStyle)),
        );
      }
    }
  }, [avatarStyle, activePlan]);

  useEffect(() => {
    if (usesSingleClipDefaults(avatarStyle) && duration <= 15) {
      setNumSections(1);
    }
  }, [avatarStyle, duration]);

  useEffect(() => {
    if (isSeedanceVideoModel(videoModel) && !optionalVoiceover) {
      setVoiceModel("native");
    }
  }, [videoModel, optionalVoiceover]);

  useEffect(() => {
    if (hasImageRefs) setUseExistingRefsOnly(true);
  }, [hasImageRefs]);

  useEffect(() => {
    onContextPatch?.({
      studio_mode: "build",
      concept,
      avatar_style: avatarStyle,
      seedance_style_id: seedanceStyleId,
      duration_s: duration,
      num_sections: numSections,
      video_model: videoModel,
      use_native_audio: voiceModel === "native" || !optionalVoiceover,
      reference_media: sceneMediaRefs.map((r) => ({
        type: r.type,
        url: r.url,
        label: r.label,
        server_path: r.serverPath,
        library_image_id: r.libraryImageId,
      })),
      ...serializeFaceReferenceMedia(faceCutoutRef ?? null),
      auto_face_cutout: autoFaceCutout !== false,
      auto_edit: autoEdit,
    });
  }, [
    concept,
    avatarStyle,
    seedanceStyleId,
    duration,
    numSections,
    videoModel,
    voiceModel,
    optionalVoiceover,
    mediaRefs,
    faceCutoutRef,
    autoFaceCutout,
    autoEdit,
    onContextPatch,
  ]);

  async function handleBuild(): Promise<number | null> {
    if (!concept.trim() || building || buildingRef.current) return null;
    buildingRef.current = true;
    setBuilding(true);
    onBuildActiveChange?.(true);
    const { setUgcBuildActive } = await import("@/lib/api");
    setUgcBuildActive(true);
    setEpisodeId(null);
    setLogs(["[build] Starting quick build..."]);
    const sectionCount =
      activePlan?.sections?.length ||
      numSections ||
      1;
    const buildTitle =
      concept.trim().slice(0, 48) ||
      activePlan?.title?.slice(0, 48) ||
      "Building…";
    onBuildStart?.({ title: buildTitle, sectionCount });
    const buildStartedAt = Date.now();
    trackStudioEvent("ugc_build_start", {
      metadata: {
        section_count: sectionCount,
        auto_edit: autoEdit,
        avatar_style: avatarStyle,
        has_plan: Boolean(activePlan?.sections?.length),
      },
    });

    try {
      const ms = serializeMusicSelection(musicSelection);
      const useNative = voiceModel === "native" || !optionalVoiceover;
      const buildOpts = {
        video_model: videoModel,
        image_model: imageModel,
        voice_model: optionalVoiceover ? voiceModel : "native",
        use_native_audio: useNative,
        skip_image_gen:
          (useExistingRefsOnly && hasImageRefs) ||
          Boolean(faceCutoutRef) ||
          sceneMediaRefs.some((r) => r.role === "product"),
        reference_media: sceneMediaRefs.map((r) => ({
          type: r.type,
          url: r.url,
          label: r.label,
          server_path: r.serverPath,
          library_image_id: r.libraryImageId,
        })),
        ...serializeFaceReferenceMedia(faceCutoutRef ?? null),
        auto_face_cutout: autoFaceCutout !== false,
        auto_edit: autoEdit,
        ...(autoEdit && ms ? { music_selection: ms } : {}),
      };

      const planWithStyle = activePlan?.sections?.length
        ? { ...activePlan, seedance_style_id: seedanceStyleId }
        : null;

      const resp =
        planWithStyle?.sections?.length
          ? await ugcStudio.buildVideo(planWithStyle, {
              concept: concept.trim() || planWithStyle.title || planWithStyle.hook,
              seedance_style_id: seedanceStyleId,
              creative_score: creativeScore ?? undefined,
              ...buildOpts,
            })
          : await ugcStudio.quickBuild(concept, {
              avatar_style: avatarStyle,
              seedance_style_id: seedanceStyleId,
              duration_s: duration,
              num_sections: numSections,
              creative_score: creativeScore ?? undefined,
              ...buildOpts,
            });

      const builtId = await consumeUgcBuildStream(resp, setLogs, setEpisodeId, async ({ episodeId, status }) => {
        if (status === "done" && episodeId) {
          trackStudioEvent("ugc_build_done", {
            duration_ms: Date.now() - buildStartedAt,
            metadata: { episode_id: episodeId, status, section_count: sectionCount },
          });
          onCanvasRefresh?.();
          try {
            const { episodes: episodesApi, notifyEpisodesChanged } = await import("@/lib/api");
            const { notifyGenerationComplete } = await import("@/lib/generationNotify");
            const ep = await episodesApi.get(episodeId);
            onEpisodeReady?.(ep);
            notifyEpisodesChanged(episodeId);
            notifyGenerationComplete({
              episodeId,
              title: ep.title,
              status: "done",
            });
          } catch {
            const { notifyEpisodesChanged } = await import("@/lib/api");
            const { notifyGenerationComplete } = await import("@/lib/generationNotify");
            notifyEpisodesChanged(episodeId);
            notifyGenerationComplete({
              episodeId,
              status: "done",
            });
            onCanvasRefresh?.();
          }
        } else if (episodeId && (status === "error" || status === "failed")) {
          trackStudioEvent("ugc_build_failed", {
            duration_ms: Date.now() - buildStartedAt,
            metadata: { episode_id: episodeId, status, section_count: sectionCount },
          });
          const { notifyGenerationComplete } = await import("@/lib/generationNotify");
          notifyGenerationComplete({
            episodeId,
            status: "error",
          });
          onCanvasRefresh?.();
        } else {
          onCanvasRefresh?.();
        }
      });
      return builtId;
    } catch (err) {
      trackStudioEvent("ugc_build_failed", {
        duration_ms: Date.now() - buildStartedAt,
        metadata: { error: String(err), section_count: sectionCount },
      });
      setLogs((prev) => [...prev, `[error] ${String(err)}`]);
      toast({ title: "Build failed", description: String(err), tone: "rose" });
      return null;
    } finally {
      buildingRef.current = false;
      setBuilding(false);
      onBuildActiveChange?.(false);
      onBuildEnd?.();
      const { setUgcBuildActive } = await import("@/lib/api");
      window.setTimeout(() => setUgcBuildActive(false), 20_000);
    }
  }

  function handleBuildClick() {
    const now = Date.now();
    if (now - lastBuildClickRef.current < 800) return;
    lastBuildClickRef.current = now;
    void handleBuild();
  }

  async function handleBuildAndRender() {
    const builtId = await handleBuild();
    if (!builtId) return;
    setLogs((prev) => [...prev, "[build] Video ready — quick build includes render (1 reference image for 15s talking head)."]);
    toast({
      title: "Build complete",
      description: `Episode #${builtId} is ready. Open My Videos to download or publish.`,
      tone: "emerald",
    });
  }

  function handleOpenWorkflowBuilder() {
    const cleanConcept = concept.trim();
    const sections = (activePlan?.sections || []).map((s) => ({
      script: (s.script || "").trim(),
      motion_prompt: (s.motion_prompt || "").trim(),
      duration_s: s.duration_s,
    }));
    const mediaRefPaths = sceneMediaRefs
      .map((r) => (r.serverPath || "").trim())
      .filter(Boolean);
    const music = serializeMusicSelection(musicSelection);
    onOpenWorkflowBuilder?.({
      concept: cleanConcept || activePlan?.title || activePlan?.hook || "",
      sections,
      music_selection: music
        ? {
            source: music.source,
            title: music.title,
            artist: music.artist,
            genre: Array.isArray(music.genres) ? music.genres[0] : undefined,
            mood: typeof music.segment?.label === "string" ? music.segment.label : undefined,
            url:
              (typeof music.full_track_path === "string" && music.full_track_path) ||
              (typeof music.local_file === "string" && music.local_file) ||
              (typeof music.preview_url === "string" && music.preview_url) ||
              (typeof music.youtube_url === "string" && music.youtube_url) ||
              undefined,
          }
        : null,
      avatar_style: avatarStyle,
      num_sections: sections.length || Math.max(1, numSections || 1),
      auto_edit: autoEdit,
      media_ref_paths: mediaRefPaths,
    });
  }

  useEffect(() => {
    if (autonomyMode !== "autonomous") return;
    const c = (injectedConcept || concept).trim();
    if (!c || building || buildingRef.current || autoBuildDone.current) return;
    autoBuildDone.current = true;
    void handleBuild();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one-shot autopilot when concept lands
  }, [autonomyMode, injectedConcept, concept, building]);

  useEffect(() => {
    if (quickBuildTrigger < 1 || building || buildingRef.current) return;
    void handleBuild();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- external trigger only
  }, [quickBuildTrigger]);

  const wizardLabels = ["Template", "Concept", "Build"] as const;

  return (
    <div className="flex h-full">
      {/* Config */}
      <div className="w-96 shrink-0 border-r border-zinc-200 overflow-y-auto">
        <div className="p-6 space-y-5">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-gradient-to-br from-emerald-500/15 to-blue-500/15 ring-1 ring-emerald-500/20">
              <Zap className="h-5 w-5 text-emerald-400" />
            </div>
            <div>
              <h3 className="text-[15px] font-bold text-zinc-900">Quick Build</h3>
              <p className="text-[11px] text-zinc-500">Template → concept → launch</p>
            </div>
          </div>

          <div className="flex items-center gap-1">
            {wizardLabels.map((label, i) => {
              const step = (i + 1) as 1 | 2 | 3;
              const active = buildStep === step;
              const done = buildStep > step;
              return (
                <button
                  key={label}
                  type="button"
                  onClick={() => setBuildStep(step)}
                  className={cn(
                    "flex-1 rounded-md px-2 py-1.5 text-[10px] font-semibold uppercase tracking-wide transition",
                    active
                      ? "bg-zinc-900 text-white"
                      : done
                        ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200"
                        : "bg-zinc-100 text-zinc-500",
                  )}
                >
                  {i + 1}. {label}
                </button>
              );
            })}
          </div>

          {buildStep === 1 && (
            <>
              <Field label="Pick a template">
                <div className="grid grid-cols-2 gap-2">
                  {AVATAR_STYLES.map((s) => (
                    <button
                      key={s.value}
                      type="button"
                      onClick={() => setAvatarStyle(s.value)}
                      className={cn(
                        "text-[11px] px-3 py-2 rounded-lg ring-1 transition text-left",
                        avatarStyle === s.value
                          ? "bg-zinc-100 ring-zinc-300 text-zinc-700"
                          : "bg-white ring-zinc-200 text-zinc-400 hover:ring-zinc-300",
                        s.value === "yapper" && avatarStyle !== s.value && "ring-[#1e40af]/20",
                      )}
                    >
                      {s.label}
                      {s.value === "yapper" && (
                        <span className="block text-[9px] text-[#1e40af] font-semibold mt-0.5">
                          Recommended · 15s
                        </span>
                      )}
                    </button>
                  ))}
                </div>
              </Field>
              <Button
                variant="primary"
                className="w-full"
                onClick={() => setBuildStep(2)}
              >
                Next: describe your ad
                <ArrowRight className="h-3.5 w-3.5 ml-1" />
              </Button>
            </>
          )}

          {buildStep === 2 && (
            <>
              <Field label="What do you want to make?">
                <textarea
                  value={concept}
                  onChange={(e) => setConcept(e.target.value)}
                  rows={6}
                  className="field-input resize-none"
                  placeholder="e.g. A skincare testimonial — walking selfie, native audio, ends with shop-now CTA"
                />
                <p className="mt-1.5 text-[10px] leading-snug text-zinc-500">
                  Describe product, format (walking selfie, POV unboxing), and CTA. One clear sentence is enough.
                </p>
              </Field>
              <div className="flex gap-2">
                <Button variant="secondary" className="flex-1" onClick={() => setBuildStep(1)}>
                  Back
                </Button>
                <Button
                  variant="primary"
                  className="flex-1"
                  disabled={!concept.trim()}
                  onClick={() => setBuildStep(3)}
                >
                  Next: build settings
                </Button>
              </div>
            </>
          )}

          {buildStep === 3 && (
            <>
              <p className="text-[11px] text-zinc-600 rounded-lg bg-zinc-50 px-3 py-2 ring-1 ring-zinc-200 line-clamp-3">
                {concept.trim() || "Add a concept in step 2"}
              </p>
              <button
                type="button"
                className="text-[11px] text-zinc-500 hover:text-zinc-800 underline-offset-2 hover:underline"
                onClick={() => setBuildStep(2)}
              >
                Edit concept
              </button>

          <Field label="Style">
            <div className="grid grid-cols-2 gap-2">
              {AVATAR_STYLES.map((s) => (
                <button
                  key={s.value}
                  type="button"
                  onClick={() => setAvatarStyle(s.value)}
                  className={cn(
                    "text-[11px] px-3 py-2 rounded-lg ring-1 transition text-left",
                    avatarStyle === s.value
                      ? "bg-zinc-100 ring-zinc-300 text-zinc-700"
                      : "bg-white ring-zinc-200 text-zinc-400 hover:ring-zinc-300",
                  )}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </Field>

          {showSeedanceShotFormat(avatarStyle, videoModel) && (
            <Field label="Shot format">
              <SeedanceShotFormatPicker
                styles={seedanceStyles}
                loading={seedanceStylesLoading}
                value={seedanceStyleId}
                onChange={setSeedanceStyleId}
              />
            </Field>
          )}

          <div className="grid grid-cols-2 gap-3">
            <Field label="Duration">
              <select value={duration} onChange={(e) => setDuration(Number(e.target.value))} className="field-input">
                {DURATION_OPTIONS.map((d) => <option key={d} value={d}>{d}s</option>)}
              </select>
            </Field>
            <Field label="Sections">
              <select value={numSections} onChange={(e) => setNumSections(Number(e.target.value))} className="field-input">
                {[1, 2, 3, 4, 5, 6, 8].map((n) => <option key={n} value={n}>{n}</option>)}
              </select>
            </Field>
          </div>

          {hasImageRefs && (
            <label className="flex items-start gap-2 rounded-lg px-3 py-2.5 bg-emerald-50/80 ring-1 ring-emerald-200/80 cursor-pointer">
              <input
                type="checkbox"
                checked={useExistingRefsOnly}
                onChange={(e) => setUseExistingRefsOnly(e.target.checked)}
                className="mt-0.5"
              />
              <span className="text-[11px] text-emerald-900 leading-snug">
                Use my reference images only (skip AI image gen)
              </span>
            </label>
          )}

          {isSeedanceVideoModel(videoModel) && onAutoFaceCutoutChange && (
            <div className="rounded-xl ring-1 ring-blue-200/80 p-3 bg-blue-50/50 space-y-2">
              <span className="text-[10px] uppercase tracking-wider text-blue-800 font-semibold">
                Face reference
              </span>
              <p className="text-[10px] text-blue-800/80 leading-snug">
                Upload a clear front-facing photo in Media dock — same person across every clip.
              </p>
              <label className="flex items-start gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={autoFaceCutout !== false}
                  onChange={(e) => {
                    onAutoFaceCutoutChange(e.target.checked);
                    if (e.target.checked && faceCutoutRef) {
                      onFaceCutoutChange?.(null);
                    }
                  }}
                  className="mt-0.5"
                />
                <span className="text-[10px] text-blue-900/90 leading-snug">
                  Auto face cutout from your reference image ([Image2]). No Canva step — uses your normal scene still.
                </span>
              </label>
              <p className="text-[10px] text-blue-800/70 leading-snug">
                Dual-ref face cutout (Replicate fallback). Atlas primary uses reference-to-video. If cutout fails, single-image.
              </p>
              {onFaceCutoutChange && autoFaceCutout === false && (
                <div className="space-y-2 pt-1 border-t border-blue-200/60">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] text-blue-900 font-medium">
                      Manual face override
                    </span>
                    {faceCutoutRef && (
                      <button
                        type="button"
                        className="text-[10px] text-zinc-500 hover:text-rose-600"
                        onClick={() => onFaceCutoutChange(null)}
                      >
                        Clear
                      </button>
                    )}
                  </div>
                  {faceCutoutRef ? (
                    <div className="flex items-center gap-2 rounded-lg bg-white ring-1 ring-zinc-200 px-2 py-1.5">
                      <img
                        src={apiMediaUrl(faceCutoutRef.url)}
                        alt=""
                        className="h-10 w-10 rounded object-cover"
                      />
                      <span className="text-[10px] text-zinc-700 truncate flex-1">
                        {faceCutoutRef.label}
                      </span>
                    </div>
                  ) : (
                    <div className="flex flex-wrap gap-2">
                      <input
                        ref={faceFileRef}
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        className="hidden"
                        onChange={async (e) => {
                          const file = e.target.files?.[0];
                          e.target.value = "";
                          if (!file) return;
                          try {
                            const res = await library.uploadImages([file]);
                            const id = res.ids[0];
                            onFaceCutoutChange({
                              id: `face-${id}`,
                              type: "image",
                              role: "face_cutout",
                              label: file.name,
                              url: library.imageUrl(id),
                              libraryImageId: id,
                            });
                            toast({ title: "Face cutout attached", tone: "emerald" });
                          } catch (err) {
                            toast({
                              title: "Face upload failed",
                              description: String(err),
                              tone: "rose",
                            });
                          }
                        }}
                      />
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        onClick={() => faceFileRef.current?.click()}
                      >
                        <Upload className="h-3 w-3 mr-1" />
                        Upload PNG
                      </Button>
                      {pickableFaceSources.length > 0 && (
                        <select
                          className="field-input text-[10px] max-w-[140px]"
                          defaultValue=""
                          onChange={(e) => {
                            const id = e.target.value;
                            e.target.value = "";
                            const src = pickableFaceSources.find((r) => r.id === id);
                            if (!src) return;
                            onFaceCutoutChange({
                              ...src,
                              id: `face-${src.id}`,
                              role: "face_cutout",
                              label: `${src.label} (face)`,
                            });
                          }}
                        >
                          <option value="">From media…</option>
                          {pickableFaceSources.map((r) => (
                            <option key={r.id} value={r.id}>
                              {r.label}
                            </option>
                          ))}
                        </select>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          <div className="rounded-xl ring-1 ring-zinc-200 px-3 py-2.5 bg-white space-y-2">
            <label className="flex items-start gap-2.5 cursor-pointer">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={autoEdit}
                onChange={(e) => onAutoEditChange?.(e.target.checked)}
              />
              <span>
                <span className="text-[11px] font-semibold text-zinc-800">Auto edit</span>
                <span className="block text-[10px] text-zinc-500 mt-0.5 leading-snug">
                  On — finished ad with burned captions and background music. Off — raw Seedance
                  clip only (no music, no subtitles).
                </span>
              </span>
            </label>
          </div>

          <div
            className={cn(
              "rounded-xl ring-1 ring-zinc-200 p-3 bg-zinc-50 space-y-2 transition-opacity",
              !autoEdit && "opacity-50 pointer-events-none",
            )}
          >
            <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">
              Background music (Spotify)
            </span>
            <MusicGenrePicker
              durationS={duration}
              selection={musicSelection ?? null}
              onSelect={onMusicChange ?? (() => {})}
              vibeHints={musicVibeHints}
              videoPath={videoPath}
            />
          </div>

          <div className="rounded-xl ring-1 ring-zinc-200 px-3 py-2.5 bg-white">
            <p className="text-[10px] text-zinc-600">
              <span className="font-semibold text-emerald-700">Native audio</span>
              {isSeedanceVideoModel(videoModel) ? " (Seedance)" : ""} — dialogue is generated in the video model.
            </p>
            <label className="mt-2 flex items-center gap-2 text-[11px] text-zinc-600 cursor-pointer">
              <input
                type="checkbox"
                checked={optionalVoiceover}
                onChange={(e) => setOptionalVoiceover(e.target.checked)}
              />
              Optional voiceover (ElevenLabs/Fish — replaces native audio)
            </label>
            {optionalVoiceover && (
              <div className="mt-2">
                <ModelPicker label="Voiceover" category="voice" value={voiceModel} onChange={setVoiceModel} />
              </div>
            )}
          </div>

          {/* ── Model Picker (UGC only) / Default Pipeline (others) ── */}
          {avatarStyle === "ugc_talking_head" ? (
            <div className="rounded-xl ring-1 ring-zinc-200 overflow-hidden">
              <button
                onClick={() => setShowModels(!showModels)}
                className="w-full flex items-center justify-between px-4 py-2.5 hover:bg-zinc-50 transition"
              >
                <span className="text-[11px] font-semibold text-zinc-700 flex items-center gap-2">
                  <Cpu className="h-3.5 w-3.5 text-[#1e40af]" /> AI Models
                </span>
                <div className="flex items-center gap-2">
                  <span className="text-[9px] text-zinc-500">
                    {AI_MODELS.find((m) => m.id === videoModel)?.name} · {AI_MODELS.find((m) => m.id === imageModel)?.name}
                  </span>
                  <ChevronRight className={cn("h-3 w-3 text-zinc-600 transition-transform", showModels && "rotate-90")} />
                </div>
              </button>

              {showModels && (
                <div className="border-t border-zinc-200 p-3 space-y-3 bg-zinc-50">
                  <ModelPicker label="Video" category="video" value={videoModel} onChange={setVideoModel} />
                  <ModelPicker label="Talking Head" category="talking_head" value={talkingHeadModel} onChange={setTalkingHeadModel} />
                  <ModelPicker label="Image" category="image" value={imageModel} onChange={setImageModel} />
                  <button
                    type="button"
                    onClick={() => setShowAiMusic(!showAiMusic)}
                    className="text-[10px] text-zinc-500 hover:text-zinc-800 underline"
                  >
                    {showAiMusic ? "Hide" : "Show"} premium AI music (Suno/Udio) — optional
                  </button>
                  {showAiMusic && (
                    <ModelPicker label="AI music (optional)" category="music" value={aiMusicModel} onChange={setAiMusicModel} />
                  )}
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-xl ring-1 ring-zinc-200 px-4 py-3 bg-zinc-50">
              <div className="flex items-center gap-2 mb-1">
                <Cpu className="h-3.5 w-3.5 text-zinc-500" />
                <span className="text-[11px] font-semibold text-zinc-400">Default Pipeline</span>
                <span className="text-[8px] px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-400 ring-1 ring-emerald-500/20 font-bold ml-auto">PROVEN</span>
              </div>
              <p className="text-[10px] text-zinc-500">
                {DEFAULT_PIPELINES[avatarStyle]?.label ?? "Kling 3.0 + Flux Kontext"}
              </p>
              <p className="text-[9px] text-zinc-600 mt-1">
                Model selection is locked for this style to ensure quality.
              </p>
            </div>
          )}

          {building ? (
            <Button variant="primary" size="lg" loading className="w-full">
              <Loader2 className="h-4 w-4 mr-1 animate-spin" />
              Building...
            </Button>
          ) : (
            <div className="flex flex-col gap-2">
              <Button variant="primary" size="lg" onClick={handleBuildClick} className="w-full">
                <Zap className="h-4 w-4 mr-1" />
                Build Video
              </Button>
              <Button
                variant="secondary"
                size="lg"
                onClick={() => void handleBuildAndRender()}
                className="w-full"
                title="Quick build, then run the episode pipeline (uses plan sections + music config)"
              >
                <Play className="h-4 w-4 mr-1" />
                Build &amp; Render
              </Button>
              <Button
                variant="secondary"
                size="lg"
                onClick={handleOpenWorkflowBuilder}
                disabled={!concept.trim() && !activePlan?.sections?.length}
                title="Open this concept and plan in Pipeline Builder"
              >
                <ExternalLink className="h-4 w-4 mr-1" />
                Open in Workflow Builder
              </Button>
            </div>
          )}
            </>
          )}
        </div>
      </div>

      {/* Build log / preview */}
      <div className="flex-1 flex flex-col bg-white/30">
        <div className="flex items-center gap-2 px-4 py-2.5 border-b border-zinc-200">
          <Layers className="h-3.5 w-3.5 text-zinc-500" />
          <span className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold">Build Output</span>
          {building && <Loader2 className="h-3 w-3 animate-spin text-blue-400 ml-auto" />}
        </div>
        <div className="flex-1 overflow-y-auto overflow-x-auto px-4 py-3 font-mono text-[10px] leading-relaxed space-y-3">
          {(building || logs.length > 0) && (
            <AtlasBuildStepper
              totalSections={
                activePlan?.sections?.length || numSections || 1
              }
              logs={logs}
              active={building}
            />
          )}
          {logs.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full gap-4 text-center">
              <div className="p-4 rounded-2xl bg-gradient-to-br from-amber-50 to-zinc-50 ring-1 ring-amber-500/20">
                <Zap className="h-8 w-8 text-amber-400" />
              </div>
              <h3 className="text-lg font-semibold text-zinc-900">
                <Balancer>Auto-build your video</Balancer>
              </h3>
              <p className="text-zinc-500 text-[12px] max-w-sm">
                <Balancer>Describe your concept, pick a style, and we'll generate the full video end-to-end.</Balancer>
              </p>
            </div>
          ) : (
            logs.map((line, i) => (
              <div
                key={i}
                className={cn(
                  "py-px whitespace-pre-wrap break-words max-w-full",
                  line.includes("[error]") ? "text-red-400"
                    : line.includes("[build]") ? "text-emerald-400"
                      : "text-zinc-500",
                )}
              >
                {line}
              </div>
            ))
          )}
          {episodeId != null && (
            <a
              href={`/episodes/${episodeId}`}
              className="inline-flex items-center gap-1 mt-3 text-[11px] font-semibold text-[#1e40af] hover:underline"
            >
              Open episode #{episodeId}
            </a>
          )}
          <div ref={logRef} />
        </div>
      </div>
    </div>
  );
}

// ── SPY Mode (Competitor Ad Intelligence) ────────────────────

const PLATFORM_OPTIONS = [
  { value: "all", label: "All Platforms" },
  { value: "meta", label: "Meta (FB/IG)" },
  { value: "tiktok", label: "TikTok" },
  { value: "google", label: "Google/YouTube" },
] as const;

function SpyMode() {
  const [competitor, setCompetitor] = useState("");
  const [platform, setPlatform] = useState<"meta" | "tiktok" | "google" | "all">("all");
  const [minDays, setMinDays] = useState(30);
  const [mediaFilter, setMediaFilter] = useState<"video" | "image" | "all">("video");
  const [searching, setSearching] = useState(false);
  const [ads, setAds] = useState<SpyAd[]>([]);
  const [selectedAd, setSelectedAd] = useState<SpyAd | null>(null);
  const [analysis, setAnalysis] = useState<AdSpyAnalysis | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [recreating, setRecreating] = useState(false);
  const [brandName, setBrandName] = useState("");
  const [product, setProduct] = useState("");
  const [recreation, setRecreation] = useState<{ concept: string; hook: string; sections: { script: string; visual: string }[] } | null>(null);
  const [researchSource, setResearchSource] = useState<"ai_research" | "live_library" | null>(null);

  async function handleSearch() {
    if (!competitor.trim() || searching) return;
    setSearching(true);
    setAds([]);
    setSelectedAd(null);
    setAnalysis(null);
    setRecreation(null);
    setResearchSource(null);
    try {
      const result = await adSpy.search({
        competitor: competitor.trim(),
        platform,
        min_days_running: minDays,
        media_type: mediaFilter,
        limit: 20,
      });
      setResearchSource(result.source === "live_library" ? "live_library" : "ai_research");
      setAds(result.ads.sort((a, b) => b.days_running - a.days_running));
      if (result.ads.length === 0) {
        toast({
          title: "No ads found",
          description: "Try another brand name or lower min. days. Results are AI-estimated unless live scraper is enabled.",
          tone: "amber",
        });
      }
    } catch (err) {
      const msg = String(err);
      toast({
        title: "Search failed",
        description: msg.includes("API key")
          ? "Add ANTHROPIC_API_KEY or OPENAI_API_KEY for AI competitor research."
          : msg,
        tone: "rose",
      });
    } finally {
      setSearching(false);
    }
  }

  async function handleAnalyze(ad: SpyAd) {
    setSelectedAd(ad);
    setAnalysis(null);
    setRecreation(null);
    setAnalyzing(true);
    try {
      const result = await adSpy.analyze(ad.id);
      setAnalysis(result.analysis);
    } catch (err) {
      toast({ title: "Analysis failed", description: String(err), tone: "rose" });
    } finally {
      setAnalyzing(false);
    }
  }

  async function handleRecreate() {
    if (!selectedAd || !brandName.trim() || !product.trim() || recreating) return;
    setRecreating(true);
    try {
      const result = await adSpy.recreate(selectedAd.id, {
        brand_name: brandName.trim(),
        product: product.trim(),
      });
      setRecreation(result);
      toast({ title: "Recreation ready", description: "Your adapted version is below", tone: "emerald" });
    } catch (err) {
      toast({ title: "Recreation failed", description: String(err), tone: "rose" });
    } finally {
      setRecreating(false);
    }
  }

  return (
    <div className="flex h-full">
      {/* Left: Search & Config */}
      <div className="w-96 shrink-0 border-r border-zinc-200 overflow-y-auto">
        <div className="p-6 space-y-5">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-gradient-to-br from-rose-500/15 to-orange-500/15 ring-1 ring-rose-500/20">
              <Eye className="h-5 w-5 text-rose-400" />
            </div>
            <div>
              <h3 className="text-[15px] font-bold text-zinc-900"><Balancer>Competitor research</Balancer></h3>
              <p className="text-[11px] text-zinc-500">
                <Balancer>AI-estimated winning ads — not live Meta Ad Library data</Balancer>
              </p>
            </div>
          </div>

          <p className="text-[10px] text-amber-800/90 bg-amber-50 ring-1 ring-amber-200/80 rounded-lg px-3 py-2 leading-snug">
            Results are synthesized by AI from public brand knowledge until{" "}
            <code className="text-[9px]">AD_SPY_LIVE_SCRAPER=1</code> and library API keys are configured.
          </p>

          <Field label="Competitor (brand or page name)">
            <input
              value={competitor}
              onChange={(e) => setCompetitor(e.target.value)}
              className="field-input"
              placeholder="e.g. Glossier, Athletic Greens, Huel..."
              onKeyDown={(e) => e.key === "Enter" && handleSearch()}
            />
          </Field>

          <div className="grid grid-cols-2 gap-3">
            <Field label="Platform">
              <select value={platform} onChange={(e) => setPlatform(e.target.value as typeof platform)} className="field-input">
                {PLATFORM_OPTIONS.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}
              </select>
            </Field>
            <Field label="Min. days running">
              <select value={minDays} onChange={(e) => setMinDays(Number(e.target.value))} className="field-input">
                {[7, 14, 30, 60, 90, 180, 365].map((d) => <option key={d} value={d}>{d}+ days</option>)}
              </select>
            </Field>
          </div>

          <Field label="Media type">
            <div className="grid grid-cols-3 gap-2">
              {(["video", "image", "all"] as const).map((t) => (
                <button
                  key={t}
                  onClick={() => setMediaFilter(t)}
                  className={cn(
                    "text-[11px] px-3 py-2 rounded-lg ring-1 transition capitalize",
                    mediaFilter === t
                      ? "bg-rose-50 ring-rose-200 text-rose-700"
                      : "bg-white ring-zinc-200 text-zinc-400 hover:ring-zinc-300",
                  )}
                >
                  {t}
                </button>
              ))}
            </div>
          </Field>

          <Button variant="primary" size="lg" onClick={handleSearch} loading={searching} className="w-full">
            <Eye className="h-4 w-4 mr-1" />
            {searching ? "Searching..." : "Find Winner Ads"}
          </Button>

          {/* Analysis panel */}
          {selectedAd && (
            <div className="mt-4 space-y-4 pt-4 border-t border-zinc-200">
              <div className="flex items-center gap-2">
                <Target className="h-4 w-4 text-amber-400" />
                <span className="text-[12px] font-bold text-zinc-800">Selected Ad</span>
              </div>
              <div className="rounded-lg bg-white p-3 space-y-2">
                <p className="text-[11px] text-zinc-700 font-medium">{selectedAd.headline}</p>
                <p className="text-[9px] text-zinc-500 line-clamp-2">{selectedAd.body_text}</p>
                <div className="flex items-center gap-2 text-[9px] text-zinc-600">
                  <span className="flex items-center gap-0.5"><Calendar className="h-2.5 w-2.5" /> {selectedAd.days_running}d</span>
                  {selectedAd.estimated_spend && <span className="flex items-center gap-0.5"><DollarSign className="h-2.5 w-2.5" /> {selectedAd.estimated_spend}</span>}
                </div>
              </div>

              {analyzing ? (
                <div className="flex items-center gap-2 text-[11px] text-zinc-500">
                  <Loader2 className="h-3 w-3 animate-spin" /> Analyzing creative structure...
                </div>
              ) : analysis ? (
                <div className="space-y-2">
                  <div className="rounded-lg bg-white p-3 space-y-1.5">
                    <p className="text-[9px] text-zinc-500"><span className="text-zinc-700 font-semibold">Hook:</span> {analysis.hook}</p>
                    <p className="text-[9px] text-zinc-500"><span className="text-zinc-700 font-semibold">Structure:</span> {analysis.structure}</p>
                    <p className="text-[9px] text-zinc-500"><span className="text-zinc-700 font-semibold">CTA:</span> {analysis.cta_type}</p>
                    <p className="text-[9px] text-zinc-500"><span className="text-zinc-700 font-semibold">Visual:</span> {analysis.visual_style}</p>
                    <p className="text-[9px] text-zinc-500"><span className="text-zinc-700 font-semibold">Emotional driver:</span> {analysis.emotional_driver}</p>
                  </div>

                  <div className="space-y-2 pt-2">
                    <Field label="Your brand name">
                      <input value={brandName} onChange={(e) => setBrandName(e.target.value)} className="field-input" placeholder="e.g. MySerum" />
                    </Field>
                    <Field label="Your product">
                      <input value={product} onChange={(e) => setProduct(e.target.value)} className="field-input" placeholder="e.g. Vitamin C face serum" />
                    </Field>
                    <Button variant="primary" size="md" onClick={handleRecreate} loading={recreating} className="w-full">
                      <Sparkles className="h-3.5 w-3.5 mr-1" />
                      {recreating ? "Recreating..." : "Recreate for My Brand"}
                    </Button>
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </div>
      </div>

      {/* Right: Results */}
      <div className="flex-1 flex flex-col bg-white/30 overflow-hidden">
        <div className="flex items-center gap-2 px-4 py-2.5 border-b border-zinc-200">
          <Eye className="h-3.5 w-3.5 text-zinc-500" />
          <span className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold">
            {ads.length > 0 ? `${ads.length} research results` : "Results"}
          </span>
          {researchSource === "ai_research" && ads.length > 0 && (
            <span className="text-[9px] px-2 py-0.5 rounded bg-amber-50 text-amber-800 ring-1 ring-amber-200">
              AI research
            </span>
          )}
          {searching && <Loader2 className="h-3 w-3 animate-spin text-rose-400 ml-auto" />}
        </div>

        <div className="flex-1 overflow-y-auto">
          {ads.length === 0 && !searching ? (
            <div className="flex flex-col items-center justify-center h-full gap-3 text-center">
              <Eye className="h-6 w-6 text-zinc-700" />
              <p className="text-zinc-600 text-[12px]">Search a competitor for AI research insights</p>
              <p className="text-zinc-700 text-[10px] max-w-xs">
                Estimates are not pulled from Meta Ad Library. Use results for creative angles and recreation prompts.
              </p>
            </div>
          ) : (
            <div className="p-4 space-y-2">
              {ads.map((ad) => (
                <button
                  key={ad.id}
                  onClick={() => handleAnalyze(ad)}
                  className={cn(
                    "w-full text-left rounded-xl p-4 ring-1 transition",
                    selectedAd?.id === ad.id
                      ? "bg-rose-500/5 ring-rose-500/30"
                      : "bg-white ring-zinc-200 hover:ring-zinc-200",
                  )}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <span className={cn(
                          "text-[8px] px-1.5 py-0.5 rounded font-bold uppercase",
                          ad.platform === "meta" ? "bg-blue-500/15 text-blue-400 ring-1 ring-blue-500/20"
                            : ad.platform === "tiktok" ? "bg-pink-500/15 text-pink-400 ring-1 ring-pink-500/20"
                              : "bg-red-500/15 text-red-400 ring-1 ring-red-500/20",
                        )}>
                          {ad.platform}
                        </span>
                        <span className="text-[8px] px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-400 ring-1 ring-amber-500/20 font-bold">
                          {ad.days_running}d running
                        </span>
                        <span className="text-[8px] px-1.5 py-0.5 rounded bg-zinc-100 text-zinc-400 ring-1 ring-zinc-200 capitalize">
                          {ad.media_type}
                        </span>
                      </div>
                      <p className="text-[12px] text-zinc-800 font-medium leading-snug">{ad.headline}</p>
                      <p className="text-[10px] text-zinc-500 mt-1 line-clamp-2">{ad.body_text}</p>
                      <div className="flex items-center gap-3 mt-2 text-[9px] text-zinc-600">
                        <span>{ad.advertiser}</span>
                        {ad.estimated_spend && <span className="text-emerald-500">{ad.estimated_spend} est. spend</span>}
                        {ad.landing_page && (
                          <span className="flex items-center gap-0.5 text-blue-400">
                            <ExternalLink className="h-2.5 w-2.5" /> LP
                          </span>
                        )}
                      </div>
                    </div>
                    {ad.media_url && (
                      <div className="w-16 h-16 rounded-lg bg-zinc-100 overflow-hidden shrink-0">
                        {ad.media_type === "video" ? (
                          <div className="w-full h-full flex items-center justify-center bg-zinc-100">
                            <Play className="h-5 w-5 text-zinc-600" />
                          </div>
                        ) : (
                          <img src={ad.media_url} alt="" className="w-full h-full object-cover" />
                        )}
                      </div>
                    )}
                  </div>
                </button>
              ))}
            </div>
          )}

          {/* Recreation result */}
          {recreation && (
            <div className="p-4 border-t border-zinc-200">
              <div className="rounded-xl bg-emerald-500/5 ring-1 ring-emerald-500/20 p-4 space-y-3">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-emerald-400" />
                  <span className="text-[12px] font-bold text-emerald-300">Your Recreation</span>
                </div>
                <div className="space-y-2">
                  <p className="text-[11px] text-zinc-700"><span className="text-zinc-500">Hook:</span> {recreation.hook}</p>
                  <p className="text-[11px] text-zinc-700"><span className="text-zinc-500">Concept:</span> {recreation.concept}</p>
                  <div className="space-y-1.5 mt-3">
                    {recreation.sections.map((s, i) => (
                      <div key={i} className="rounded-lg bg-white p-2.5">
                        <span className="text-[8px] text-zinc-600 uppercase font-bold">Section {i + 1}</span>
                        <p className="text-[10px] text-zinc-700 mt-0.5">{s.script}</p>
                        <p className="text-[9px] text-zinc-600 mt-0.5 italic">{s.visual}</p>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ── Batch Panel (overlay) ─────────────────────────────────────

function BatchPanel({
  ideas,
  open,
  onClose,
  onLaunched,
}: {
  ideas: VideoIdea[];
  open: boolean;
  onClose: () => void;
  onLaunched?: () => void;
}) {
  const [selectedIdeas, setSelectedIdeas] = useState<VideoIdea[]>(ideas);
  const [variationsPerIdea, setVariationsPerIdea] = useState(10);
  const [avatarStyle, setAvatarStyle] = useState("ugc_talking_head");
  const [busy, setBusy] = useState(false);
  const [batchJob, setBatchJob] = useState<BatchJob | null>(null);

  useEffect(() => { setSelectedIdeas(ideas); }, [ideas]);

  function toggleIdea(idea: VideoIdea) {
    setSelectedIdeas((prev) =>
      prev.find((i) => i.id === idea.id)
        ? prev.filter((i) => i.id !== idea.id)
        : [...prev, idea],
    );
  }

  async function handleLaunch() {
    if (selectedIdeas.length === 0) return;
    setBusy(true);
    setBatchJob(null);
    try {
      const batch = await ugcStudio.batchCreate({
        ideas: selectedIdeas,
        variations_per_idea: variationsPerIdea,
        avatar_style: avatarStyle,
      });
      setBatchJob(batch);
      onLaunched?.();
      toast({
        title: "Batch queued",
        description: `${selectedIdeas.length} ideas × ${variationsPerIdea} variations — generating in background`,
        tone: "emerald",
      });
      const pollId = window.setInterval(async () => {
        try {
          const st = await ugcStudio.batchStatus(batch.id);
          setBatchJob(st);
          if (st.status === "done" || st.status === "failed") {
            window.clearInterval(pollId);
            setBusy(false);
            const prog = st.progress as { completed?: number; total?: number };
            toast({
              title: st.status === "done" ? "Batch complete" : "Batch finished with errors",
              description: `${prog.completed ?? 0}/${prog.total ?? 0} episodes queued`,
              tone: st.status === "done" ? "emerald" : "amber",
            });
            onLaunched?.();
          }
        } catch {
          window.clearInterval(pollId);
          setBusy(false);
        }
      }, 2500);
    } catch (err) {
      toast({ title: "Batch failed", description: String(err), tone: "rose" });
      setBusy(false);
    }
  }

  if (!open) return null;

  const totalVideos = selectedIdeas.length * variationsPerIdea;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
      <div className="w-[640px] max-h-[80vh] bg-white rounded-2xl ring-1 ring-zinc-200 shadow-2xl flex flex-col overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-zinc-200">
          <div className="flex items-center gap-3">
            <Boxes className="h-5 w-5 text-[#1e40af]" />
            <div>
              <h3 className="text-[14px] font-bold text-zinc-900">Batch Generate</h3>
              <p className="text-[11px] text-zinc-500">{totalVideos} videos will be queued</p>
            </div>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-zinc-100 transition">
            <X className="h-4 w-4 text-zinc-500" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {/* CSV Upload */}
          <div className="rounded-lg bg-zinc-100/40 ring-1 ring-zinc-200 p-3">
            <label className="flex items-center gap-2 cursor-pointer group">
              <FileSpreadsheet className="h-4 w-4 text-zinc-500 group-hover:text-[#1e40af] transition" />
              <div className="flex-1">
                <div className="text-[11px] text-zinc-700 font-medium">Import from CSV</div>
                <div className="text-[9px] text-zinc-600">Columns: title, hook, angle, description</div>
              </div>
              <input type="file" accept=".csv,.tsv" className="hidden" onChange={(e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                const reader = new FileReader();
                reader.onload = (ev) => {
                  const text = ev.target?.result as string;
                  const lines = text.split("\n").filter(Boolean);
                  const header = lines[0].toLowerCase();
                  const hasHeader = header.includes("title") || header.includes("hook");
                  const rows = hasHeader ? lines.slice(1) : lines;
                  const parsed: VideoIdea[] = rows.map((row, i) => {
                    const cols = row.split(/[,\t]/);
                    return {
                      id: uid(),
                      title: cols[0]?.trim() || `Row ${i + 1}`,
                      hook: cols[1]?.trim() || "",
                      angle: cols[2]?.trim() || "general",
                      description: cols[3]?.trim() || cols[0]?.trim() || "",
                    };
                  });
                  setSelectedIdeas((prev) => [...prev, ...parsed]);
                  toast({ title: `Imported ${parsed.length} ideas from CSV`, tone: "emerald" });
                };
                reader.readAsText(f);
              }} />
              <span className="text-[10px] text-[#1e40af] group-hover:text-zinc-700">Browse</span>
            </label>
          </div>

          <Field label="Select Ideas">
            <div className="space-y-1.5 max-h-48 overflow-y-auto">
              {ideas.map((idea) => {
                const sel = selectedIdeas.find((i) => i.id === idea.id);
                return (
                  <button
                    key={idea.id}
                    onClick={() => toggleIdea(idea)}
                    className={cn(
                      "w-full text-left px-3 py-2 rounded-lg ring-1 transition text-[11px]",
                      sel
                        ? "bg-zinc-100 ring-zinc-300 text-zinc-800"
                        : "bg-zinc-100/40 ring-zinc-200 text-zinc-400",
                    )}
                  >
                    <div className="font-medium">{idea.title}</div>
                    <div className="text-[10px] opacity-60 truncate">{idea.hook}</div>
                  </button>
                );
              })}
            </div>
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Variations per idea">
              <select
                value={variationsPerIdea}
                onChange={(e) => setVariationsPerIdea(Number(e.target.value))}
                className="field-input"
              >
                {[5, 10, 20, 30, 50].map((n) => (
                  <option key={n} value={n}>{n}</option>
                ))}
              </select>
            </Field>
            <Field label="Style">
              <select value={avatarStyle} onChange={(e) => setAvatarStyle(e.target.value)} className="field-input">
                {AVATAR_STYLES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
              </select>
            </Field>
          </div>

          <div className="rounded-lg bg-zinc-50 ring-1 ring-zinc-200 p-3">
            <div className="text-[12px] text-zinc-700 font-medium">
              {selectedIdeas.length} ideas × {variationsPerIdea} variations = {totalVideos} videos
            </div>
            <div className="text-[10px] text-[#1e40af]/60 mt-0.5">
              Each variation uses different hooks, pacing, and visual angles
            </div>
          </div>
        </div>

        {batchJob && busy && (
          <div className="px-6 py-3 border-t border-zinc-200 bg-zinc-50/80">
            <div className="text-[11px] text-zinc-600 mb-1">
              Batch #{batchJob.id} — {batchJob.status}
              {(() => {
                const p = batchJob.progress as { completed?: number; total?: number };
                if (p?.total) return ` · ${p.completed ?? 0}/${p.total}`;
                return "";
              })()}
            </div>
            <div className="h-1.5 rounded-full bg-zinc-200 overflow-hidden">
              <div
                className="h-full bg-[#1e40af] transition-all duration-500"
                style={{
                  width: `${Math.min(100, (() => {
                    const p = batchJob.progress as { completed?: number; total?: number };
                    if (!p?.total) return 5;
                    return ((p.completed ?? 0) / p.total) * 100;
                  })())}%`,
                }}
              />
            </div>
          </div>
        )}

        {/* Footer */}
        <div className="flex items-center justify-end gap-2 px-6 py-4 border-t border-zinc-200">
          <Button variant="secondary" size="md" onClick={onClose} disabled={busy && batchJob?.status === "running"}>
            {busy && batchJob ? "Close when done" : "Cancel"}
          </Button>
          <Button variant="primary" size="md" onClick={handleLaunch} loading={busy} disabled={selectedIdeas.length === 0}>
            <Boxes className="h-3.5 w-3.5 mr-1" />
            {busy && batchJob ? "Processing…" : `Launch ${totalVideos} Videos`}
          </Button>
        </div>
      </div>
    </div>
  );
}

// ── Shared Field ──────────────────────────────────────────────

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1">
      <span className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">{label}</span>
      {children}
    </label>
  );
}

// ── Main Page ─────────────────────────────────────────────────

export default function UGCStudioPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { clientId } = useClientContext();
  const { setStudioPatch, clearStudioPatch } = useOperatorStudioContext();
  const [mode, setMode] = useState<StudioMode>("build");
  const [panelOpen, setPanelOpen] = useState(true);
  const [planIdea, setPlanIdea] = useState<VideoIdea | null>(null);
  const [activePlan, setActivePlan] = useState<VideoPlan | null>(null);
  const [planCreativeScore, setPlanCreativeScore] = useState<ConceptViralityScore | null>(null);
  const [batchIdeas, setBatchIdeas] = useState<VideoIdea[]>([]);
  const [batchOpen, setBatchOpen] = useState(false);
  const [modeContext, setModeContext] = useState<StudioContextPatch>({});
  const [agentOn, setAgentOn] = useState(true);
  const [autonomyMode, setAutonomyMode] = useState<AutonomyMode | null>(null);
  const [clientAutonomyOverride, setClientAutonomyOverride] = useState<AutonomyMode | null>(null);
  const [quickBuildTrigger, setQuickBuildTrigger] = useState(0);
  const [mediaOpen, setMediaOpen] = useState(false);
  const [mediaRefs, setMediaRefs] = useState<StudioMediaRef[]>([]);
  const [faceCutoutRef, setFaceCutoutRef] = useState<StudioMediaRef | null>(null);
  const [autoFaceCutout, setAutoFaceCutout] = useState(true);
  const [autoEdit, setAutoEdit] = useState(true);
  const [musicSelection, setMusicSelection] = useState<MusicSelection | null>(null);
  const handleMusicChange = useCallback((sel: MusicSelection | null) => {
    setMusicSelection(sel);
    if (sel) {
      trackStudioEvent("ugc_music_picked", {
        metadata: { source: sel.source, title: sel.title, artist: sel.artist },
      });
    }
  }, []);
  const [loadedDraft, setLoadedDraft] = useState<StudioDraft | null>(null);
  const [draftBusy, setDraftBusy] = useState(false);
  const [buildPollActive, setBuildPollActive] = useState(false);
  const buildPollUntilRef = useRef<number | null>(null);

  const {
    tiles,
    loading: canvasLoading,
    refresh,
    upsertIdeas,
    upsertEpisode,
    addLocalTile,
    clearLocalTiles,
  } = useStudioCanvas({
    extraIdeas: batchIdeas,
    modeFilter: mode === "ask" ? null : mode,
    pollWhileBuilding: buildPollActive,
  });

  const handleBuildStart = useCallback(
    ({ title, sectionCount }: { title: string; sectionCount: number }) => {
      clearLocalTiles();
      addLocalTile({
        title: title || "Building…",
        subtitle: `${sectionCount} Atlas clip${sectionCount === 1 ? "" : "s"}`,
        status: "running",
        studioMode: "build",
      });
    },
    [addLocalTile, clearLocalTiles],
  );

  const handleBuildEnd = useCallback(() => {
    clearLocalTiles();
  }, [clearLocalTiles]);

  const handleOperatorAfterExecute = useCallback(
    (ctx?: { action?: string; result?: Record<string, unknown> }) => {
      refresh();
      const action = ctx?.action || "";
      const result = ctx?.result;
      if (
        (action === "ugc_quick_build" || action === "ugc_start_build") &&
        !result?.build_in_progress &&
        !result?.error
      ) {
        buildPollUntilRef.current = Date.now() + 45 * 60 * 1000;
        setBuildPollActive(true);
        void import("@/lib/api").then(({ setUgcBuildActive }) => setUgcBuildActive(true));
      }
    },
    [refresh],
  );

  useEffect(() => {
    if (!buildPollActive) return;
    const id = window.setInterval(() => {
      if (buildPollUntilRef.current && Date.now() > buildPollUntilRef.current) {
        buildPollUntilRef.current = null;
        setBuildPollActive(false);
        void import("@/lib/api").then(({ setUgcBuildActive }) => setUgcBuildActive(false));
      }
    }, 15_000);
    return () => window.clearInterval(id);
  }, [buildPollActive]);

  const musicVibeHints = useMemo(
    () => ({
      hook_text: activePlan?.hook || planIdea?.hook || "",
      mood: planIdea?.angle || "",
      visual_vibe: activePlan?.sections?.[0]?.motion_prompt?.slice(0, 120) || "",
      pace:
        (activePlan?.target_seconds ?? 30) <= 20
          ? "fast"
          : (activePlan?.target_seconds ?? 30) >= 45
            ? "slow"
            : "medium",
    }),
    [activePlan, planIdea],
  );

  const studioVideoPath = useMemo(() => {
    const v = mediaRefs.find((r) => r.type === "video");
    if (!v) return null;
    if (v.serverPath) return v.serverPath;
    if (!v.url) return null;
    const m = v.url.match(/(data\/(?:output|uploads)\/[^\s?#]+)/);
    if (m) return m[1];
    const q = v.url.match(/[?&]path=([^&]+)/);
    if (q) return decodeURIComponent(q[1]);
    return null;
  }, [mediaRefs]);

  useEffect(() => {
    settingsApi.get(clientId).then((s) => {
      const effective = (s.effective_autonomy_mode || s.autonomy_mode || "hitl") as AutonomyMode;
      if (effective === "manual" || effective === "hitl" || effective === "autonomous") {
        setAutonomyMode(effective);
      }
      const co = (s.client_autonomy_override || "").trim() as AutonomyMode;
      if (co === "manual" || co === "hitl" || co === "autonomous") {
        setClientAutonomyOverride(co);
      } else {
        setClientAutonomyOverride(null);
      }
    }).catch(() => {});
  }, [clientId]);

  // ?mode=build&template=yapper + session concept handoff
  useEffect(() => {
    const q = new URLSearchParams(location.search);
    const urlMode = (q.get("mode") || "").trim() as StudioMode;
    if (urlMode && urlMode in MODE_META) {
      setMode(urlMode);
    }
    const template = q.get("template");
    const stateConcept = (location.state as { concept?: string } | null)?.concept?.trim();
    const pendingConcept = consumeStudioConcept();
    const pendingSeedanceStyle = consumeStudioSeedanceStyleId();
    const swipeDraft = consumeSwipeDraft();
    const swipeConcept = swipeDraft ? conceptFromSwipeDraft(swipeDraft) : "";
    const concept = stateConcept || pendingConcept || swipeConcept || "";
    if (template === "yapper" || concept || pendingSeedanceStyle) {
      setModeContext((prev) => ({
        ...prev,
        studio_mode: "build",
        ...(template === "yapper"
          ? {
              avatar_style: "yapper",
              seedance_style_id: DEFAULT_SEEDANCE_STYLE_ID,
              duration_s: 15,
              num_sections: 1,
            }
          : {}),
        ...(pendingSeedanceStyle ? { seedance_style_id: pendingSeedanceStyle } : {}),
        ...(concept ? { concept } : {}),
        ...(swipeDraft?.hook ? { hook: swipeDraft.hook } : {}),
        ...(swipeDraft?.angle ? { angle: swipeDraft.angle } : {}),
      }));
      if (urlMode !== "ask" && urlMode !== "plan" && urlMode !== "spy") {
        setMode("build");
        setPanelOpen(true);
      }
    }
    if (concept && (q.has("mode") || q.has("template"))) {
      q.delete("mode");
      q.delete("template");
      navigate(
        { pathname: location.pathname, search: q.toString() ? `?${q.toString()}` : "" },
        { replace: true, state: {} },
      );
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- URL handoff once per search change
  }, [location.search]);

  // Draft handoff: /studio?draft=<id> where ds_studio_draft:<id> is in localStorage
  useEffect(() => {
    const q = new URLSearchParams(location.search);
    const draftId = (q.get("draft") || "").trim();
    if (!draftId) return;
    try {
      const raw = localStorage.getItem(`ds_studio_draft:${draftId}`);
      if (!raw) return;
      const parsed = JSON.parse(raw) as StudioDraft;
      if (isUrlToAdDraft(parsed)) {
        if (!parsed.analysis?.product_name) return;
        const generationPrompt = (
          parsed.studio_prefill.motion_prompt ||
          parsed.analysis.seedance_prompt ||
          parsed.studio_prefill.concept ||
          ""
        ).trim();
        if (!generationPrompt) return;

        void (async () => {
          await attachUrlToAdDraftMedia(
            parsed,
            setMediaRefs,
            setFaceCutoutRef,
            setAutoFaceCutout,
          );
          saveStudioConcept(generationPrompt);
          setMode("build");

          const idea: VideoIdea = {
            id: `draft-${parsed.id}`,
            title: parsed.studio_prefill.title || parsed.analysis.product_name || "URL Ad",
            hook: parsed.studio_prefill.hook || parsed.analysis.suggested_cta || "",
            angle: parsed.studio_prefill.angle || "product demo",
            description: generationPrompt,
          };
          const clipDur = parsed.studio_prefill.duration_s ?? 15;
          const plan: VideoPlan = {
            id: `url-ad-plan-${parsed.id}`,
            title: idea.title,
            hook: idea.hook,
            angle: idea.angle,
            target_seconds: clipDur,
            avatar_style: parsed.studio_prefill.avatar_style || "product_demo",
            status: "draft",
            sections: [
              {
                id: "s1",
                order: 0,
                label: "Segment 1",
                script: idea.hook,
                image_prompt: "",
                motion_prompt: generationPrompt,
                duration_s: clipDur,
                status: "pending",
              },
            ],
          };
          setPlanIdea(idea);
          setActivePlan(plan);
          setModeContext((prev) => ({
            ...prev,
            studio_mode: "build",
            concept: generationPrompt,
            hook: idea.hook,
            angle: idea.angle,
            avatar_style: parsed.studio_prefill.avatar_style || "product_demo",
            seedance_style_id:
              parsed.studio_prefill.seedance_style_id || DEFAULT_SEEDANCE_STYLE_ID,
            duration_s: clipDur,
            num_sections: parsed.studio_prefill.num_sections ?? 1,
            selected_idea: idea,
          }));
          try {
            localStorage.removeItem(`ds_studio_draft:${draftId}`);
          } catch {
            /* ignore */
          }
          const parts = [
            parsed.face_reference_media?.label
              ? `avatar: ${parsed.face_reference_media.label}`
              : null,
            parsed.product_reference_media || parsed.studio_prefill.product_image_url
              ? "product image attached"
              : null,
          ].filter(Boolean);
          toast({
            title: parts.length
              ? `URL ad loaded — ${parts.join(", ")}`
              : "URL ad prompt loaded into Build",
            tone: "emerald",
          });
          q.delete("draft");
          q.delete("mode");
          navigate(
            { pathname: location.pathname, search: q.toString() ? `?${q.toString()}` : "" },
            { replace: true },
          );
        })();
        return;
      } else if (isCloneReelDraft(parsed)) {
        const generationPrompt = (
          parsed.studio_prefill.motion_prompt ||
          parsed.studio_prefill.concept ||
          ""
        ).trim();
        if (!generationPrompt && !parsed.studio_prefill.sections?.length) return;

        saveStudioConcept(generationPrompt);
        setMode("build");

        const cr = parsed.studio_prefill;
        const idea: VideoIdea = {
          id: `draft-${parsed.id}`,
          title: cr.title || "Cloned reel",
          hook: cr.hook || "",
          angle: cr.angle || "clone",
          description: generationPrompt,
        };
        const plan = buildVideoPlanFromClonePrefill(parsed.id, cr);
        applyDraftFaceReference(
          parsed.face_reference_media,
          setMediaRefs,
          setFaceCutoutRef,
          setAutoFaceCutout,
        );
        setPlanIdea(idea);
        setActivePlan(plan);
        setModeContext((prev) => ({
          ...prev,
          studio_mode: "build",
          concept: generationPrompt,
          hook: idea.hook,
          angle: idea.angle,
          selected_idea: idea,
        }));
        try {
          localStorage.removeItem(`ds_studio_draft:${draftId}`);
        } catch {
          /* ignore */
        }
        const clipNote =
          (cr.num_sections ?? plan.sections.length) > 1
            ? ` · ${cr.num_sections ?? plan.sections.length} clips`
            : "";
        toast({ title: `Clone reel prompt loaded into Build${clipNote}`, tone: "emerald" });
      } else {
        return;
      }
      if (!isCloneReelDraft(parsed)) {
        setLoadedDraft(parsed);
      }
      q.delete("draft");
      q.delete("mode");
      navigate({ pathname: location.pathname, search: q.toString() ? `?${q.toString()}` : "" }, { replace: true });
    } catch {
      // ignore malformed drafts
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- intentional: react to URL changes only
  }, [location.search]);

  async function applyLoadedDraft() {
    if (!loadedDraft) return;
    const p = loadedDraft.studio_prefill;
    const draftSnapshot = loadedDraft;

    if (isCloneReelDraft(loadedDraft)) {
      const cr = loadedDraft.studio_prefill;
      const generationPrompt = (cr.motion_prompt || "").trim();
      const idea: VideoIdea = {
        id: `draft-${loadedDraft.id}`,
        title: cr.title || "Cloned reel",
        hook: cr.hook || "",
        angle: cr.angle || "clone",
        description: cr.hook || cr.title || "",
      };
      const plan = buildVideoPlanFromClonePrefill(loadedDraft.id, cr);
      applyDraftFaceReference(
        loadedDraft.face_reference_media,
        setMediaRefs,
        setFaceCutoutRef,
        setAutoFaceCutout,
      );
      setPlanIdea(idea);
      setActivePlan(plan);
      setMode("build");
      setModeContext((prev) => ({
        ...prev,
        studio_mode: "build",
        concept: generationPrompt,
        hook: idea.hook,
        angle: idea.angle,
        selected_idea: idea,
      }));
    } else if (isUrlToAdDraft(loadedDraft)) {
      const urlDraft = loadedDraft;
      setDraftBusy(true);
      try {
        await attachUrlToAdDraftMedia(
          urlDraft,
          setMediaRefs,
          setFaceCutoutRef,
          setAutoFaceCutout,
        );
      } finally {
        setDraftBusy(false);
      }

      const generationPrompt = (
        urlDraft.studio_prefill.motion_prompt ||
        urlDraft.analysis.seedance_prompt ||
        ""
      ).trim();
      const idea: VideoIdea = {
        id: `draft-${urlDraft.id}`,
        title: urlDraft.studio_prefill.title || urlDraft.analysis.product_name || "Untitled",
        hook: urlDraft.studio_prefill.hook || urlDraft.analysis.suggested_cta || "",
        angle: urlDraft.studio_prefill.angle || "product demo",
        description: generationPrompt || urlDraft.studio_prefill.concept || "",
      };
      const clipDur = urlDraft.studio_prefill.duration_s ?? 15;
      if (generationPrompt) {
        const plan: VideoPlan = {
          id: `url-ad-plan-${urlDraft.id}`,
          title: idea.title,
          hook: idea.hook,
          angle: idea.angle,
          target_seconds: clipDur,
          avatar_style: urlDraft.studio_prefill.avatar_style || "product_demo",
          status: "draft",
          sections: [
            {
              id: "s1",
              order: 0,
              label: "Segment 1",
              script: idea.hook,
              image_prompt: "",
              motion_prompt: generationPrompt,
              duration_s: clipDur,
              status: "pending",
            },
          ],
        };
        setActivePlan(plan);
      } else {
        setActivePlan(null);
      }
      setPlanIdea(idea);
      setMode("build");
      setModeContext((prev) => ({
        ...prev,
        studio_mode: "build",
        concept: generationPrompt || urlDraft.studio_prefill.concept,
        hook: idea.hook,
        angle: idea.angle,
        avatar_style:
          urlDraft.studio_prefill.avatar_style || "product_demo",
        seedance_style_id:
          urlDraft.studio_prefill.seedance_style_id ||
          DEFAULT_SEEDANCE_STYLE_ID,
        duration_s: clipDur,
        num_sections: urlDraft.studio_prefill.num_sections ?? 1,
        selected_idea: idea,
      }));
    }

    try {
      localStorage.removeItem(`ds_studio_draft:${draftSnapshot.id}`);
    } catch { /* ignore */ }
    setLoadedDraft(null);
    toast({
      title: isUrlToAdDraft(draftSnapshot) && draftSnapshot.analysis.product_image_url
        ? "Draft loaded — product image attached"
        : "Draft loaded into Studio",
      tone: "emerald",
    });
  }

  function discardLoadedDraft() {
    if (!loadedDraft) return;
    try {
      localStorage.removeItem(`ds_studio_draft:${loadedDraft.id}`);
    } catch { /* ignore */ }
    setLoadedDraft(null);
    toast({ title: "Draft discarded", tone: "emerald" });
  }

  async function generateProductHolderImage() {
    if (!loadedDraft || draftBusy || !isUrlToAdDraft(loadedDraft)) return;
    setDraftBusy(true);
    try {
      const prompt = productHolderPrompt(loadedDraft);
      const res = await library.generate([prompt], { quality: "high" });
      const img = res.images?.[0];
      if (!img || img.error || !img.id) {
        throw new Error(img?.error || "Image generation failed");
      }
      const ref: StudioMediaRef = {
        id: `lib-${img.id}-${Date.now()}`,
        type: "image",
        label: `${loadedDraft.analysis.product_name} — product holder`,
        url: library.imageUrl(img.id),
        libraryImageId: img.id,
      };
      setMediaRefs((prev) => [...prev, ref]);
      toast({ title: "Image generated and added", tone: "emerald" });
    } catch (e) {
      toast({ title: "Image generation failed", description: String(e), tone: "rose" });
    } finally {
      setDraftBusy(false);
    }
  }

  const operatorContext = useMemo<OperatorUgcContext>(
    () => ({
      studio: "ugc",
      studio_mode: mode,
      client_id: clientId,
      selected_idea: planIdea,
      plan: activePlan,
      batch_idea_ids: batchIdeas.map((i) => i.id),
      reference_avatars: mediaRefs
        .filter((r) => r.type === "avatar")
        .map((r) => ({
          id: r.id,
          url: r.url,
          label: r.label,
          server_path: r.serverPath,
        })),
      reference_media: mediaRefs
        .filter((r) => r.role !== "face_cutout")
        .map((r) => ({
          type: r.type,
          url: r.url,
          label: r.label,
          server_path: r.serverPath,
          library_image_id: r.libraryImageId,
        })),
      ...serializeFaceReferenceMedia(faceCutoutRef),
      auto_face_cutout: autoFaceCutout,
      auto_edit: autoEdit,
      music_selection: serializeMusicSelection(musicSelection),
      ...modeContext,
    }),
    [mode, clientId, planIdea, activePlan, batchIdeas, modeContext, mediaRefs, faceCutoutRef, autoFaceCutout, autoEdit, musicSelection],
  );

  useEffect(() => {
    setStudioPatch(operatorContext);
    return () => clearStudioPatch();
  }, [operatorContext, setStudioPatch, clearStudioPatch]);

  const patchStudioContext = useMemo(
    () => (patch: StudioContextPatch) => {
      setModeContext((prev) => ({ ...prev, ...patch }));
    },
    [],
  );

  function handlePlanIdea(idea: VideoIdea) {
    setPlanIdea(idea);
    setMode("plan");
  }

  function handleBuildPlan(plan: VideoPlan) {
    setActivePlan(plan);
    setMode("build");
  }

  function handleOpenWorkflowBuilder(payload: WorkflowHandoffPayload) {
    saveWorkflowHandoff(payload);
    trackStudioEvent("studio_to_workflow_handoff", {
      metadata: {
        has_concept: Boolean((payload.concept || "").trim()),
        section_count: payload.sections?.length || payload.num_sections || 0,
        auto_edit: payload.auto_edit !== false,
        has_music: Boolean(payload.music_selection?.title || payload.music_selection?.url),
        avatar_style: payload.avatar_style || "",
      },
    });
    navigate("/pipeline?from=studio");
  }

  function handleOperatorNavigate(hint: {
    mode?: string;
    path?: string;
    message?: string;
    concept?: string;
  }) {
    const m = hint.mode as StudioMode | undefined;
    if (m && m in MODE_META) setMode(m);
    if (hint.concept) patchStudioContext({ concept: hint.concept, studio_mode: "build" });
    if (hint.message) toast({ title: hint.message });
  }

  function handleOperatorIdeas(ideas: VideoIdea[]) {
    setBatchIdeas((prev) => {
      const merged = [...prev];
      for (const idea of ideas) {
        if (!merged.find((i) => i.id === idea.id)) merged.push(idea);
      }
      return merged;
    });
    upsertIdeas(ideas);
    if (ideas[0] && !planIdea) setPlanIdea(ideas[0]);
  }

  function handleOperatorPlan(plan: Record<string, unknown>) {
    setActivePlan(plan as unknown as VideoPlan);
    setMode("plan");
    if (plan.hook && typeof plan.hook === "string") {
      setPlanIdea((prev) =>
        prev ?? {
          id: uid(),
          title: String(plan.title || "Untitled"),
          hook: plan.hook as string,
          angle: String(plan.angle || "general"),
          description: String(plan.title || ""),
        },
      );
    }
  }

  return (
    <div className="flex flex-col h-full bg-[#fafaf9] text-zinc-900">
      <StudioModeBar
        mode={mode}
        onModeChange={(m) => {
          setMode(m);
          setPanelOpen(true);
        }}
        batchCount={batchIdeas.length}
        onBatchOpen={() => setBatchOpen(true)}
        onMediaOpen={() => setMediaOpen(true)}
        agentOn={agentOn}
        onAgentToggle={() => setAgentOn((v) => !v)}
        autonomyMode={autonomyMode}
        onAutonomyChange={setAutonomyMode}
        clientId={clientId}
        clientOverride={clientAutonomyOverride}
      />

      <div className="flex-1 flex flex-col min-h-0 relative">
        {loadedDraft && (
          <div className="px-4 py-2 border-b border-zinc-200 bg-white/80 backdrop-blur-sm">
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="text-[12px] font-semibold text-zinc-900 truncate">
                  {isCloneReelDraft(loadedDraft)
                    ? "Loaded clone reel draft"
                    : `Loaded draft from URL analysis: ${loadedDraft.analysis.product_name}`}
                </div>
                <div className="text-[10px] text-zinc-500 truncate">
                  {isCloneReelDraft(loadedDraft)
                    ? [
                        loadedDraft.face_reference_media?.label
                          ? `Avatar: ${loadedDraft.face_reference_media.label}`
                          : null,
                        loadedDraft.studio_prefill.motion_prompt.slice(0, 60) + "…",
                      ]
                        .filter(Boolean)
                        .join(" · ")
                    : [
                        loadedDraft.face_reference_media?.label
                          ? `Avatar: ${loadedDraft.face_reference_media.label}`
                          : null,
                        loadedDraft.analysis.target_audience,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {loadedDraft.face_reference_media?.url && (
                  <img
                    src={loadedDraft.face_reference_media.url}
                    alt=""
                    className="h-9 w-9 rounded-md object-cover border border-zinc-200"
                  />
                )}
                {isUrlToAdDraft(loadedDraft) &&
                  (loadedDraft.analysis.product_image_url ||
                    loadedDraft.studio_prefill.product_image_url) && (
                    <img
                      src={
                        loadedDraft.analysis.product_image_url ||
                        loadedDraft.studio_prefill.product_image_url
                      }
                      alt=""
                      className="h-9 w-9 rounded-md object-cover border border-zinc-200"
                      referrerPolicy="no-referrer"
                    />
                  )}
                {isUrlToAdDraft(loadedDraft) && (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={generateProductHolderImage}
                    loading={draftBusy}
                  >
                    <ImageIcon className="h-3.5 w-3.5 mr-1" />
                    Generate product-holder image
                  </Button>
                )}
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => void applyLoadedDraft()}
                  loading={draftBusy}
                >
                  {isCloneReelDraft(loadedDraft) ? "Open in Build" : "Apply to Studio"}
                </Button>
                <button
                  type="button"
                  onClick={discardLoadedDraft}
                  className="p-1.5 rounded-md text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100 transition"
                  title="Discard draft"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>
        )}

        <StudioCanvas
          tiles={tiles}
          loading={canvasLoading}
          onRefresh={refresh}
          onEmptyCanvas={() => {
            setBatchIdeas([]);
            refresh();
          }}
          onUpload={() => setMediaOpen(true)}
        />

        {mode === "ask" && (
          <div className="absolute inset-0 top-0 z-20 flex flex-col bg-[#fafaf9]">
            <AskMode
              onPlanIdea={(idea) => {
                setPlanIdea(idea);
                setMode("plan");
                setPanelOpen(true);
              }}
              onContextPatch={patchStudioContext}
            />
          </div>
        )}

        <ModeSlideOver
          mode={mode}
          open={panelOpen && mode !== "ask"}
          onClose={() => setPanelOpen(false)}
        >
          {mode === "plan" && (
            <PlanMode
              initialIdea={planIdea}
              onBuild={handleBuildPlan}
              onContextPatch={patchStudioContext}
              injectedAvatarStyle={modeContext.avatar_style}
              injectedSeedanceStyleId={modeContext.seedance_style_id}
              creativeScore={planCreativeScore}
              onCreativeScoreChange={setPlanCreativeScore}
            />
          )}
          {mode === "build" && (
            <BuildMode
              onContextPatch={patchStudioContext}
              injectedConcept={modeContext.concept}
              injectedAvatarStyle={modeContext.avatar_style}
              injectedSeedanceStyleId={modeContext.seedance_style_id}
              activePlan={activePlan}
              creativeScore={planCreativeScore}
              musicSelection={musicSelection}
              onMusicChange={handleMusicChange}
              autoEdit={autoEdit}
              onAutoEditChange={setAutoEdit}
              mediaRefs={mediaRefs}
              faceCutoutRef={faceCutoutRef}
              onFaceCutoutChange={setFaceCutoutRef}
              autoFaceCutout={autoFaceCutout}
              onAutoFaceCutoutChange={setAutoFaceCutout}
              autonomyMode={autonomyMode}
              musicVibeHints={musicVibeHints}
              videoPath={studioVideoPath}
              quickBuildTrigger={quickBuildTrigger}
              onBuildActiveChange={setBuildPollActive}
              onCanvasRefresh={refresh}
              onEpisodeReady={upsertEpisode}
              onBuildStart={handleBuildStart}
              onBuildEnd={handleBuildEnd}
              onOpenWorkflowBuilder={handleOpenWorkflowBuilder}
            />
          )}
          {mode === "spy" && <SpyMode />}
        </ModeSlideOver>
      </div>

      <CommandDeck
        context={operatorContext}
        agentEnabled={agentOn}
        onNavigate={handleOperatorNavigate}
        onIdeas={handleOperatorIdeas}
        onPlan={handleOperatorPlan}
        onAfterExecute={handleOperatorAfterExecute}
        onQuickBuild={() => {
          const c = (operatorContext.concept || modeContext.concept || "").trim();
          if (!c) {
            toast({ title: "Add a concept in Build or Ask first", tone: "amber" });
            return;
          }
          setMode("build");
          patchStudioContext({ concept: c, studio_mode: "build" });
          setQuickBuildTrigger((k) => k + 1);
        }}
      />

      <MediaDock
        open={mediaOpen}
        onClose={() => setMediaOpen(false)}
        selected={mediaRefs}
        onChange={setMediaRefs}
        musicSelection={musicSelection}
        onMusicChange={handleMusicChange}
        videoDurationS={
          activePlan?.sections?.reduce(
            (sum, s) => sum + (s.duration_s ?? 8),
            0,
          ) || modeContext.duration_s || 30
        }
        vibeHints={musicVibeHints}
        videoPath={studioVideoPath}
      />

      <BatchPanel
        ideas={batchIdeas}
        open={batchOpen}
        onClose={() => setBatchOpen(false)}
        onLaunched={refresh}
      />
    </div>
  );
}
