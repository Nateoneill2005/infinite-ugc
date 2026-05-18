/** /studio — MakeUGC + Arcads-inspired AI UGC creation studio.
 *  Three modes: ASK (ideation chat), PLAN (storyboard builder), BUILD (quick auto-build).
 *  Supports batch: 5 ideas × 50 variations.
 */
import { useEffect, useRef, useState } from "react";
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
import { Button, Card, toast } from "@/components/ui";
import { cn } from "@/lib/cn";
import Balancer from "react-wrap-balancer";
import { NumberTicker, BorderBeam, ShimmerButton, AnimatedGradientText } from "@/components/magic";
import {
  ugcStudio,
  adSpy,
  type IdeaMessage,
  type VideoIdea,
  type VideoPlan,
  type StoryboardSection,
  type SpyAd,
  type AdSpyAnalysis,
  type ViralityScore,
} from "@/lib/api";

// ── Constants ─────────────────────────────────────────────────

type StudioMode = "ask" | "plan" | "build" | "spy";

const MODE_META: Record<StudioMode, { icon: typeof MessageSquare; label: string; desc: string }> = {
  ask: { icon: MessageSquare, label: "Ask", desc: "Chat with AI about angles, hooks & ideas" },
  plan: { icon: Map, label: "Plan", desc: "Full storyboard with images + scripts per section" },
  build: { icon: Zap, label: "Build", desc: "Describe it, we auto-build the full video" },
  spy: { icon: Eye, label: "Spy", desc: "Steal competitors' longest-running winning ads" },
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

const DEFAULT_PIPELINES: Record<string, { video: string; image: string; voice: string; talkingHead: string; music: string; label: string }> = {
  ai_character_3d:  { video: "kling_3.0", image: "nano_banana_pro", voice: "elevenlabs", talkingHead: "none", music: "stable_audio", label: "Kling 3.0 + Nano Banana Pro — native dialogue" },
  fruit_drama:      { video: "kling_3.0", image: "nano_banana_pro", voice: "elevenlabs", talkingHead: "none", music: "stable_audio", label: "Kling 3.0 + Nano Banana Pro — native dialogue" },
  hood_cartoon:     { video: "kling_3.0", image: "flux_kontext",    voice: "elevenlabs", talkingHead: "none", music: "stable_audio", label: "Kling 3.0 + Flux Kontext — native dialogue" },
  yapper:            { video: "seedance_2.0", image: "nano_banana_pro_2", voice: "elevenlabs", talkingHead: "none", music: "stable_audio", label: "Seedance 2.0 + Nano Banana Pro 2 — realistic talking head" },
  product_demo:     { video: "seedance_2.0", image: "nano_banana_pro_2", voice: "elevenlabs", talkingHead: "none", music: "stable_audio", label: "Seedance 2.0 + Nano Banana Pro 2 — face-ref + product" },
  cinematic:        { video: "veo_3",     image: "flux_kontext",    voice: "elevenlabs", talkingHead: "none", music: "stable_audio", label: "Veo 3 + Flux Kontext — cinematic pipeline" },
};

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
}

const AI_MODELS: AIModel[] = [
  // ── Video Generation ──────────────────────────
  { id: "kling_3.0", name: "Kling 3.0", category: "video", provider: "Kuaishou", bestFor: "Native dialogue lip-sync, character scenes, drama episodes", speed: "medium", quality: "premium", cost: "$0.10/sec", resolutions: ["720p", "1080p"], native_audio: true, max_duration_s: 15, aspect_ratios: ["9:16", "16:9", "1:1"], replicate_id: "kwaivgi/kling-v3-video" },
  { id: "kling_2.6_pro", name: "Kling 2.6 Pro", category: "video", provider: "Kuaishou", bestFor: "High-quality B-roll, product shots, stable motion", speed: "medium", quality: "high", cost: "$0.05/sec", resolutions: ["720p", "1080p"] },
  { id: "kling_2.5_turbo", name: "Kling 2.5 Turbo", category: "video", provider: "Kuaishou", bestFor: "Fast B-roll, quick iterations, budget video", speed: "fast", quality: "standard", cost: "$0.03/sec", resolutions: ["480p", "720p"] },
  { id: "seedance_2.0", name: "Seedance 2.0", category: "video", provider: "ByteDance", bestFor: "Character body motion, dance, face-ref consistency, UGC movement", speed: "medium", quality: "premium", cost: "$0.08/sec", resolutions: ["720p", "1080p"], max_duration_s: 10, aspect_ratios: ["9:16", "16:9", "1:1"] },
  { id: "seedance_2.0_fast", name: "Seedance 2.0 Fast", category: "video", provider: "ByteDance", bestFor: "Best default — fast UGC clips, A/B testing, good quality at speed", speed: "fast", quality: "high", cost: "$0.04/sec", resolutions: ["480p", "720p", "1080p"], max_duration_s: 5, aspect_ratios: ["9:16", "16:9", "1:1"] },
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

function AskMode({ onPlanIdea }: { onPlanIdea: (idea: VideoIdea) => void }) {
  const [messages, setMessages] = useState<IdeaMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [ideas, setIdeas] = useState<VideoIdea[]>([]);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages]);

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

  return (
    <div className="flex h-full">
      {/* Chat area */}
      <div className="flex-1 flex flex-col">
        <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
          {messages.length === 0 && (
            <div className="flex flex-col items-center justify-center h-full gap-4 text-center">
              <div className="p-4 rounded-2xl bg-gradient-to-br from-violet-500/10 to-purple-500/10 ring-1 ring-violet-500/20">
                <MessageSquare className="h-8 w-8 text-violet-400" />
              </div>
              <div>
                <h3 className="text-lg font-semibold text-zinc-100">
                  <Balancer>What do you want to <AnimatedGradientText>create?</AnimatedGradientText></Balancer>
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
                    className="text-[11px] px-3 py-1.5 rounded-full bg-white/[0.04] ring-1 ring-white/[0.08] text-zinc-400 hover:text-zinc-200 hover:bg-white/[0.06] transition"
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
                    ? "bg-violet-500/15 text-violet-100 ring-1 ring-violet-500/20"
                    : "bg-zinc-800/60 text-zinc-200 ring-1 ring-white/[0.06]",
                )}
              >
                <div className="whitespace-pre-wrap">{m.content}</div>
              </div>
            </div>
          ))}

          {busy && (
            <div className="flex gap-3 justify-start">
              <div className="bg-zinc-800/60 rounded-xl px-4 py-3 ring-1 ring-white/[0.06]">
                <Loader2 className="h-4 w-4 animate-spin text-violet-400" />
              </div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        {/* Input bar */}
        <div className="shrink-0 border-t border-white/[0.06] px-4 py-3">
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
                className="w-full bg-zinc-900/60 text-[13px] text-zinc-200 rounded-xl px-4 py-3 pr-12 ring-1 ring-white/[0.08] focus:outline-none focus:ring-violet-500/40 resize-none placeholder-zinc-600"
              />
              <button
                onClick={handleSend}
                disabled={busy || !input.trim()}
                className="absolute right-2 bottom-2 p-1.5 rounded-lg bg-violet-500/20 text-violet-400 hover:bg-violet-500/30 disabled:opacity-40 transition"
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
        <div className="w-80 shrink-0 border-l border-white/[0.06] overflow-y-auto">
          <div className="p-4">
            <div className="flex items-center justify-between mb-3">
              <h4 className="text-[12px] uppercase tracking-wider text-zinc-500 font-semibold">
                Video Ideas ({ideas.length})
              </h4>
              <button
                onClick={() => setIdeas([])}
                className="text-zinc-600 hover:text-zinc-400 transition"
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
            <div className="space-y-2">
              {ideas.map((idea, i) => (
                <IdeaCard key={idea.id || i} idea={idea} onPlan={() => onPlanIdea(idea)} />
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function IdeaCard({ idea, onPlan }: { idea: VideoIdea; onPlan: () => void }) {
  const [copied, setCopied] = useState(false);

  function handleCopy() {
    navigator.clipboard.writeText(`${idea.hook}\n\n${idea.description}`);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <div className="rounded-lg bg-zinc-900/60 ring-1 ring-white/[0.06] p-3 space-y-2 group">
      <div className="text-[12px] font-semibold text-zinc-200 leading-snug">{idea.title}</div>
      <div className="text-[11px] text-violet-400 font-medium leading-snug">"{idea.hook}"</div>
      <div className="text-[10px] text-zinc-500 leading-relaxed">{idea.description}</div>
      <div className="flex items-center gap-1 pt-1">
        <span className="text-[9px] px-1.5 py-0.5 rounded bg-white/[0.04] ring-1 ring-white/[0.06] text-zinc-500 font-medium">
          {idea.angle}
        </span>
        <div className="flex-1" />
        <button onClick={handleCopy} className="p-1 rounded hover:bg-white/[0.06] text-zinc-600 hover:text-zinc-300 transition">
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
}: {
  initialIdea: VideoIdea | null;
  onBuild: (plan: VideoPlan) => void;
}) {
  const [concept, setConcept] = useState(initialIdea?.description || "");
  const [hook, setHook] = useState(initialIdea?.hook || "");
  const [angle, setAngle] = useState(initialIdea?.angle || "");
  const [title, setTitle] = useState(initialIdea?.title || "");
  const [avatarStyle, setAvatarStyle] = useState("ugc_talking_head");
  const [duration, setDuration] = useState(30);
  const [numSections, setNumSections] = useState(4);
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
  const [viralScore, setViralScore] = useState<ViralityScore | null>(null);
  const [scoring, setScoring] = useState(false);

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
      });
      setViralScore(result);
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
      <div className="w-80 shrink-0 border-r border-white/[0.06] overflow-y-auto bg-zinc-950/50">
        <div className="p-4 space-y-4">
          <h3 className="text-[14px] font-semibold text-zinc-100">Video Plan</h3>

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
                {[2, 3, 4, 5, 6, 8].map((n) => (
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
                      ? "bg-violet-500/15 ring-violet-500/30 text-violet-300"
                      : "bg-zinc-900/60 ring-white/[0.06] text-zinc-500 hover:ring-white/[0.12]",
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
                        ? "bg-violet-500/15 ring-violet-500/30 text-violet-300"
                        : "bg-zinc-900/60 ring-white/[0.06] text-zinc-500 hover:ring-white/[0.12]",
                    )}
                  >
                    <Ic className="h-3.5 w-3.5" />
                    {label}
                  </button>
                ))}
              </div>

              {voiceMode === "s2s" && (
                <div className="rounded-lg bg-zinc-900/80 ring-1 ring-white/[0.06] p-3 space-y-2">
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
                          : "bg-zinc-800 ring-white/[0.08] text-zinc-300 hover:ring-white/[0.15]",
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
                <div className="rounded-lg bg-zinc-900/80 ring-1 ring-white/[0.06] p-3">
                  <div className="text-[10px] text-zinc-400 mb-2">
                    Upload a voice sample (3-10s) to clone
                  </div>
                  <label className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-zinc-800 ring-1 ring-white/[0.08] text-[11px] text-zinc-300 cursor-pointer hover:ring-white/[0.15] transition">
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
                <div className="relative w-full h-24 rounded-lg overflow-hidden bg-zinc-800 ring-1 ring-white/[0.06]">
                  <img src={productPreview} alt="Product" className="w-full h-full object-contain" />
                  <button
                    onClick={() => { setProductImage(null); setProductPreview(null); }}
                    className="absolute top-1 right-1 p-1 rounded bg-black/60 text-zinc-400 hover:text-white transition"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              ) : (
                <label className="flex flex-col items-center justify-center gap-1.5 py-4 rounded-lg border border-dashed border-white/[0.1] text-zinc-500 cursor-pointer hover:border-violet-500/30 hover:text-zinc-400 transition">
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
            <ShimmerButton onClick={handleGenerate} className="w-full">
              <Sparkles className="h-3.5 w-3.5" />
              Generate Plan
            </ShimmerButton>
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
            <div className="relative rounded-xl border border-white/[0.06] bg-zinc-900/60 p-3 space-y-2 overflow-hidden">
              {viralScore.verdict === "auto_approve" && <BorderBeam colorFrom="#10b981" colorTo="#34d399" size={120} duration={6} />}
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">Virality Score</span>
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
                    <div className="flex-1 h-1.5 bg-zinc-800 rounded-full overflow-hidden">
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
              onClick={() => onBuild(plan)}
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
            <div className="p-4 rounded-2xl bg-gradient-to-br from-blue-500/10 to-violet-500/10 ring-1 ring-blue-500/20">
              <Map className="h-8 w-8 text-blue-400" />
            </div>
            <h3 className="text-lg font-semibold text-zinc-100">
              <Balancer>Storyboard <AnimatedGradientText>Planner</AnimatedGradientText></Balancer>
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
              <h2 className="text-[16px] font-bold text-zinc-100">{plan.title}</h2>
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-violet-500/10 text-violet-400 ring-1 ring-violet-500/20 font-medium">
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
    <div className="rounded-lg bg-zinc-900/60 ring-1 ring-white/[0.06] overflow-hidden">
      {/* Header */}
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center gap-3 px-4 py-3 hover:bg-white/[0.02] transition"
      >
        <div className="flex items-center justify-center w-6 h-6 rounded-md bg-gradient-to-br from-violet-500/20 to-purple-500/20 text-violet-400 text-[11px] font-bold shrink-0">
          {index + 1}
        </div>
        <div className="flex-1 text-left">
          <div className="text-[12px] font-semibold text-zinc-200">{section.label}</div>
          <div className="text-[10px] text-zinc-500 truncate max-w-md">
            {section.script.slice(0, 80)}...
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <span className="text-[10px] text-zinc-600 flex items-center gap-1">
            <Clock className="h-3 w-3" /> {section.duration_s}s
          </span>
          {section.image_url && (
            <div className="w-10 h-10 rounded bg-zinc-800 overflow-hidden">
              <img src={section.image_url} alt="" className="w-full h-full object-cover" />
            </div>
          )}
          <ChevronRight className={cn("h-4 w-4 text-zinc-600 transition-transform", expanded && "rotate-90")} />
        </div>
      </button>

      {/* Expanded body */}
      {expanded && (
        <div className="px-4 pb-4 pt-1 space-y-3 border-t border-white/[0.04]">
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
                  className="text-[9px] px-1.5 py-0.5 rounded ring-1 bg-zinc-900/60 ring-white/[0.06] text-zinc-500 hover:ring-violet-500/30 hover:text-violet-300 transition"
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
                ? "bg-violet-500/10 ring-violet-500/30"
                : "bg-zinc-900/40 ring-white/[0.04] hover:ring-white/[0.08]",
            )}
          >
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-1.5">
                <span className={cn("text-[11px] font-medium", value === m.id ? "text-violet-300" : "text-zinc-300")}>{m.name}</span>
                {m.native_audio && <span className="text-[7px] px-1 py-0.5 rounded bg-emerald-500/15 text-emerald-400 ring-1 ring-emerald-500/20 font-bold">AUDIO</span>}
                {m.cost.startsWith("Free") && <span className="text-[7px] px-1 py-0.5 rounded bg-emerald-500/15 text-emerald-400 ring-1 ring-emerald-500/20 font-bold">FREE</span>}
              </div>
              <p className="text-[9px] text-zinc-500 leading-tight mt-0.5 line-clamp-1">{m.bestFor}</p>
              <div className="flex flex-wrap gap-0.5 mt-1">
                {m.resolutions.map((r) => (
                  <span key={r} className="text-[7px] px-1 py-0.5 rounded bg-zinc-800 text-zinc-400 ring-1 ring-white/[0.04]">{r}</span>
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

function BuildMode() {
  const [concept, setConcept] = useState("");
  const [avatarStyle, setAvatarStyle] = useState("ugc_talking_head");
  const [duration, setDuration] = useState(30);
  const [numSections, setNumSections] = useState(4);
  const [videoModel, setVideoModel] = useState("seedance_2.0_fast");
  const [imageModel, setImageModel] = useState("flux_kontext");
  const [voiceModel, setVoiceModel] = useState("elevenlabs");
  const [talkingHeadModel, setTalkingHeadModel] = useState("omnihuman_2");
  const [musicModel, setMusicModel] = useState("stable_audio");
  const [showModels, setShowModels] = useState(false);
  const [building, setBuilding] = useState(false);
  const [logs, setLogs] = useState<string[]>([]);
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => { logRef.current?.scrollIntoView({ behavior: "smooth" }); }, [logs]);

  async function handleBuild() {
    if (!concept.trim() || building) return;
    setBuilding(true);
    setLogs(["[build] Starting quick build..."]);

    try {
      const resp = await ugcStudio.quickBuild(concept, {
        avatar_style: avatarStyle,
        duration_s: duration,
        num_sections: numSections,
      });

      if (!resp.ok) {
        const err = await resp.json().catch(() => ({ error: resp.statusText }));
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
            }
            if (payload.error) {
              setLogs((prev) => [...prev, `[error] ${payload.error}`]);
            }
          } catch { /* skip malformed */ }
        }
      }
    } catch (err) {
      setLogs((prev) => [...prev, `[error] ${String(err)}`]);
      toast({ title: "Build failed", description: String(err), tone: "rose" });
    } finally {
      setBuilding(false);
    }
  }

  return (
    <div className="flex h-full">
      {/* Config */}
      <div className="w-96 shrink-0 border-r border-white/[0.06] overflow-y-auto">
        <div className="p-6 space-y-5">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-gradient-to-br from-emerald-500/15 to-blue-500/15 ring-1 ring-emerald-500/20">
              <Zap className="h-5 w-5 text-emerald-400" />
            </div>
            <div>
              <h3 className="text-[15px] font-bold text-zinc-100">Quick Build</h3>
              <p className="text-[11px] text-zinc-500">Describe → we build the full video</p>
            </div>
          </div>

          <Field label="What do you want to make?">
            <textarea
              value={concept}
              onChange={(e) => setConcept(e.target.value)}
              rows={5}
              className="field-input resize-none"
              placeholder="e.g. A skincare testimonial where a girl shows her morning routine with our serum, POV style, ends with a CTA to shop now"
            />
          </Field>

          <Field label="Style">
            <div className="grid grid-cols-2 gap-2">
              {AVATAR_STYLES.map((s) => (
                <button
                  key={s.value}
                  onClick={() => setAvatarStyle(s.value)}
                  className={cn(
                    "text-[11px] px-3 py-2 rounded-lg ring-1 transition text-left",
                    avatarStyle === s.value
                      ? "bg-violet-500/10 ring-violet-500/30 text-violet-300"
                      : "bg-zinc-900/60 ring-white/[0.06] text-zinc-400 hover:ring-white/[0.12]",
                  )}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </Field>

          <div className="grid grid-cols-2 gap-3">
            <Field label="Duration">
              <select value={duration} onChange={(e) => setDuration(Number(e.target.value))} className="field-input">
                {DURATION_OPTIONS.map((d) => <option key={d} value={d}>{d}s</option>)}
              </select>
            </Field>
            <Field label="Sections">
              <select value={numSections} onChange={(e) => setNumSections(Number(e.target.value))} className="field-input">
                {[2, 3, 4, 5, 6, 8].map((n) => <option key={n} value={n}>{n}</option>)}
              </select>
            </Field>
          </div>

          {/* ── Model Picker (UGC only) / Default Pipeline (others) ── */}
          {avatarStyle === "ugc_talking_head" ? (
            <div className="rounded-xl ring-1 ring-white/[0.06] overflow-hidden">
              <button
                onClick={() => setShowModels(!showModels)}
                className="w-full flex items-center justify-between px-4 py-2.5 hover:bg-white/[0.02] transition"
              >
                <span className="text-[11px] font-semibold text-zinc-300 flex items-center gap-2">
                  <Cpu className="h-3.5 w-3.5 text-violet-400" /> AI Models
                </span>
                <div className="flex items-center gap-2">
                  <span className="text-[9px] text-zinc-500">
                    {AI_MODELS.find((m) => m.id === videoModel)?.name} · {AI_MODELS.find((m) => m.id === imageModel)?.name}
                  </span>
                  <ChevronRight className={cn("h-3 w-3 text-zinc-600 transition-transform", showModels && "rotate-90")} />
                </div>
              </button>

              {showModels && (
                <div className="border-t border-white/[0.04] p-3 space-y-3 bg-zinc-900/30">
                  <ModelPicker label="Video" category="video" value={videoModel} onChange={setVideoModel} />
                  <ModelPicker label="Talking Head" category="talking_head" value={talkingHeadModel} onChange={setTalkingHeadModel} />
                  <ModelPicker label="Image" category="image" value={imageModel} onChange={setImageModel} />
                  <ModelPicker label="Voice" category="voice" value={voiceModel} onChange={setVoiceModel} />
                  <ModelPicker label="Music" category="music" value={musicModel} onChange={setMusicModel} />
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-xl ring-1 ring-white/[0.06] px-4 py-3 bg-zinc-900/30">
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
            <ShimmerButton onClick={handleBuild} className="w-full text-[14px]">
              <Zap className="h-4 w-4" />
              Build Video
            </ShimmerButton>
          )}
        </div>
      </div>

      {/* Build log / preview */}
      <div className="flex-1 flex flex-col bg-zinc-950/30">
        <div className="flex items-center gap-2 px-4 py-2.5 border-b border-white/[0.04]">
          <Layers className="h-3.5 w-3.5 text-zinc-500" />
          <span className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold">Build Output</span>
          {building && <Loader2 className="h-3 w-3 animate-spin text-blue-400 ml-auto" />}
        </div>
        <div className="flex-1 overflow-y-auto px-4 py-3 font-mono text-[10px] leading-relaxed">
          {logs.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full gap-4 text-center">
              <div className="p-4 rounded-2xl bg-gradient-to-br from-amber-500/10 to-violet-500/10 ring-1 ring-amber-500/20">
                <Zap className="h-8 w-8 text-amber-400" />
              </div>
              <h3 className="text-lg font-semibold text-zinc-100">
                <Balancer>Auto-<AnimatedGradientText>Build</AnimatedGradientText> your video</Balancer>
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
                  "py-px",
                  line.includes("[error]") ? "text-red-400"
                    : line.includes("[build]") ? "text-emerald-400"
                      : "text-zinc-500",
                )}
              >
                {line}
              </div>
            ))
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

  async function handleSearch() {
    if (!competitor.trim() || searching) return;
    setSearching(true);
    setAds([]);
    setSelectedAd(null);
    setAnalysis(null);
    setRecreation(null);
    try {
      const result = await adSpy.search({
        competitor: competitor.trim(),
        platform,
        min_days_running: minDays,
        media_type: mediaFilter,
        limit: 20,
      });
      setAds(result.ads.sort((a, b) => b.days_running - a.days_running));
      if (result.ads.length === 0) {
        toast({ title: "No ads found", description: "Try a different competitor or lower the minimum days", tone: "amber" });
      }
    } catch (err) {
      toast({ title: "Search failed", description: String(err), tone: "rose" });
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
      <div className="w-96 shrink-0 border-r border-white/[0.06] overflow-y-auto">
        <div className="p-6 space-y-5">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-gradient-to-br from-rose-500/15 to-orange-500/15 ring-1 ring-rose-500/20">
              <Eye className="h-5 w-5 text-rose-400" />
            </div>
            <div>
              <h3 className="text-[15px] font-bold text-zinc-100"><Balancer>Ad <AnimatedGradientText>Spy</AnimatedGradientText></Balancer></h3>
              <p className="text-[11px] text-zinc-500"><Balancer>Find & steal longest-running winner ads</Balancer></p>
            </div>
          </div>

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
                      ? "bg-rose-500/10 ring-rose-500/30 text-rose-300"
                      : "bg-zinc-900/60 ring-white/[0.06] text-zinc-400 hover:ring-white/[0.12]",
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
            <div className="mt-4 space-y-4 pt-4 border-t border-white/[0.06]">
              <div className="flex items-center gap-2">
                <Target className="h-4 w-4 text-amber-400" />
                <span className="text-[12px] font-bold text-zinc-200">Selected Ad</span>
              </div>
              <div className="rounded-lg bg-zinc-900/60 p-3 space-y-2">
                <p className="text-[11px] text-zinc-300 font-medium">{selectedAd.headline}</p>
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
                  <div className="rounded-lg bg-zinc-900/40 p-3 space-y-1.5">
                    <p className="text-[9px] text-zinc-500"><span className="text-zinc-300 font-semibold">Hook:</span> {analysis.hook}</p>
                    <p className="text-[9px] text-zinc-500"><span className="text-zinc-300 font-semibold">Structure:</span> {analysis.structure}</p>
                    <p className="text-[9px] text-zinc-500"><span className="text-zinc-300 font-semibold">CTA:</span> {analysis.cta_type}</p>
                    <p className="text-[9px] text-zinc-500"><span className="text-zinc-300 font-semibold">Visual:</span> {analysis.visual_style}</p>
                    <p className="text-[9px] text-zinc-500"><span className="text-zinc-300 font-semibold">Emotional driver:</span> {analysis.emotional_driver}</p>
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
      <div className="flex-1 flex flex-col bg-zinc-950/30 overflow-hidden">
        <div className="flex items-center gap-2 px-4 py-2.5 border-b border-white/[0.04]">
          <Eye className="h-3.5 w-3.5 text-zinc-500" />
          <span className="text-[11px] uppercase tracking-wider text-zinc-500 font-semibold">
            {ads.length > 0 ? `${ads.length} Ads Found — Sorted by Longest Running` : "Results"}
          </span>
          {searching && <Loader2 className="h-3 w-3 animate-spin text-rose-400 ml-auto" />}
        </div>

        <div className="flex-1 overflow-y-auto">
          {ads.length === 0 && !searching ? (
            <div className="flex flex-col items-center justify-center h-full gap-3 text-center">
              <Eye className="h-6 w-6 text-zinc-700" />
              <p className="text-zinc-600 text-[12px]">Search a competitor to find their winning ads</p>
              <p className="text-zinc-700 text-[10px] max-w-xs">Longest-running ads = proven profitable. We'll analyze structure and let you recreate them for your brand.</p>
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
                      : "bg-zinc-900/40 ring-white/[0.04] hover:ring-white/[0.08]",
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
                        <span className="text-[8px] px-1.5 py-0.5 rounded bg-zinc-800 text-zinc-400 ring-1 ring-white/[0.04] capitalize">
                          {ad.media_type}
                        </span>
                      </div>
                      <p className="text-[12px] text-zinc-200 font-medium leading-snug">{ad.headline}</p>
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
                      <div className="w-16 h-16 rounded-lg bg-zinc-800 overflow-hidden shrink-0">
                        {ad.media_type === "video" ? (
                          <div className="w-full h-full flex items-center justify-center bg-zinc-900">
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
            <div className="p-4 border-t border-white/[0.06]">
              <div className="rounded-xl bg-emerald-500/5 ring-1 ring-emerald-500/20 p-4 space-y-3">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-emerald-400" />
                  <span className="text-[12px] font-bold text-emerald-300">Your Recreation</span>
                </div>
                <div className="space-y-2">
                  <p className="text-[11px] text-zinc-300"><span className="text-zinc-500">Hook:</span> {recreation.hook}</p>
                  <p className="text-[11px] text-zinc-300"><span className="text-zinc-500">Concept:</span> {recreation.concept}</p>
                  <div className="space-y-1.5 mt-3">
                    {recreation.sections.map((s, i) => (
                      <div key={i} className="rounded-lg bg-zinc-900/60 p-2.5">
                        <span className="text-[8px] text-zinc-600 uppercase font-bold">Section {i + 1}</span>
                        <p className="text-[10px] text-zinc-300 mt-0.5">{s.script}</p>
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
}: {
  ideas: VideoIdea[];
  open: boolean;
  onClose: () => void;
}) {
  const [selectedIdeas, setSelectedIdeas] = useState<VideoIdea[]>(ideas);
  const [variationsPerIdea, setVariationsPerIdea] = useState(10);
  const [avatarStyle, setAvatarStyle] = useState("ugc_talking_head");
  const [busy, setBusy] = useState(false);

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
    try {
      const batch = await ugcStudio.batchCreate({
        ideas: selectedIdeas,
        variations_per_idea: variationsPerIdea,
        avatar_style: avatarStyle,
      });
      toast({
        title: "Batch launched!",
        description: `${selectedIdeas.length} ideas × ${variationsPerIdea} variations = ${selectedIdeas.length * variationsPerIdea} videos`,
        tone: "emerald",
      });
      onClose();
    } catch (err) {
      toast({ title: "Batch failed", description: String(err), tone: "rose" });
    } finally {
      setBusy(false);
    }
  }

  if (!open) return null;

  const totalVideos = selectedIdeas.length * variationsPerIdea;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
      <div className="w-[640px] max-h-[80vh] bg-zinc-900 rounded-2xl ring-1 ring-white/[0.08] shadow-2xl flex flex-col overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-white/[0.06]">
          <div className="flex items-center gap-3">
            <Boxes className="h-5 w-5 text-violet-400" />
            <div>
              <h3 className="text-[14px] font-bold text-zinc-100">Batch Generate</h3>
              <p className="text-[11px] text-zinc-500">{totalVideos} videos will be queued</p>
            </div>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-white/[0.06] transition">
            <X className="h-4 w-4 text-zinc-500" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {/* CSV Upload */}
          <div className="rounded-lg bg-zinc-800/40 ring-1 ring-white/[0.06] p-3">
            <label className="flex items-center gap-2 cursor-pointer group">
              <FileSpreadsheet className="h-4 w-4 text-zinc-500 group-hover:text-violet-400 transition" />
              <div className="flex-1">
                <div className="text-[11px] text-zinc-300 font-medium">Import from CSV</div>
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
              <span className="text-[10px] text-violet-400 group-hover:text-violet-300">Browse</span>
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
                        ? "bg-violet-500/10 ring-violet-500/30 text-violet-200"
                        : "bg-zinc-800/40 ring-white/[0.06] text-zinc-400",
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

          <div className="rounded-lg bg-violet-500/5 ring-1 ring-violet-500/20 p-3">
            <div className="text-[12px] text-violet-300 font-medium">
              {selectedIdeas.length} ideas × {variationsPerIdea} variations = {totalVideos} videos
            </div>
            <div className="text-[10px] text-violet-400/60 mt-0.5">
              Each variation uses different hooks, pacing, and visual angles
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-2 px-6 py-4 border-t border-white/[0.06]">
          <Button variant="secondary" size="md" onClick={onClose}>Cancel</Button>
          <Button variant="primary" size="md" onClick={handleLaunch} loading={busy} disabled={selectedIdeas.length === 0}>
            <Boxes className="h-3.5 w-3.5 mr-1" />
            Launch {totalVideos} Videos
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
  const [mode, setMode] = useState<StudioMode>("ask");
  const [planIdea, setPlanIdea] = useState<VideoIdea | null>(null);
  const [batchIdeas, setBatchIdeas] = useState<VideoIdea[]>([]);
  const [batchOpen, setBatchOpen] = useState(false);

  function handlePlanIdea(idea: VideoIdea) {
    setPlanIdea(idea);
    setMode("plan");
  }

  function handleBuildPlan(plan: VideoPlan) {
    setMode("build");
  }

  return (
    <div className="flex flex-col h-full">
      <div className="shrink-0 flex items-center gap-1 px-4 py-2 border-b border-white/[0.06] bg-zinc-950/60">
        {(Object.keys(MODE_META) as StudioMode[]).map((m) => {
          const meta = MODE_META[m];
          const Icon = meta.icon;
          return (
            <button
              key={m}
              onClick={() => setMode(m)}
              className={cn(
                "flex items-center gap-2 px-4 py-2 rounded-lg text-[12px] font-medium transition",
                mode === m
                  ? "bg-white/[0.06] text-zinc-100 shadow-sm"
                  : "text-zinc-500 hover:text-zinc-300 hover:bg-white/[0.03]",
              )}
            >
              <Icon className="h-3.5 w-3.5" />
              {meta.label}
            </button>
          );
        })}

        <div className="flex-1" />

        <Button
          variant="secondary"
          size="sm"
          onClick={() => setBatchOpen(true)}
          disabled={batchIdeas.length === 0}
        >
          <Boxes className="h-3 w-3 mr-1" />
          Batch ({batchIdeas.length})
        </Button>
      </div>

      {/* ── Mode content ───────────────────────────────── */}
      <div className="flex-1 overflow-hidden">
        {mode === "ask" && (
          <AskMode
            onPlanIdea={(idea) => {
              handlePlanIdea(idea);
              setBatchIdeas((prev) => {
                if (prev.find((i) => i.id === idea.id)) return prev;
                return [...prev, idea];
              });
            }}
          />
        )}
        {mode === "plan" && (
          <PlanMode initialIdea={planIdea} onBuild={handleBuildPlan} />
        )}
        {mode === "build" && <BuildMode />}
        {mode === "spy" && <SpyMode />}
      </div>

      {/* Batch modal */}
      <BatchPanel
        ideas={batchIdeas}
        open={batchOpen}
        onClose={() => setBatchOpen(false)}
      />
    </div>
  );
}
