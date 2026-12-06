/** Pipeline node components — ComfyUI-style processing step nodes. */
import { memo, useCallback, useRef, useState } from "react";
import { Handle, Position, type NodeProps, type Node } from "@xyflow/react";
import {
  FileText,
  ImageIcon,
  Mic2,
  Wand2,
  User,
  Users,
  Video,
  Volume2,
  Subtitles,
  Music,
  Palette,
  SplitSquareHorizontal,
  Layers,
  Download,
  X,
  GripVertical,
  Loader2,
  CheckCircle2,
  AlertCircle,
  Upload,
  AudioLines,
  RotateCw,
  type LucideIcon,
} from "lucide-react";
import {
  NODE_REGISTRY,
  PORT_COLORS,
  type PipelineNodeData,
  type PipelineNodeKind,
  type PortDef,
  type PortType,
} from "@/lib/pipeline";
import { apiMediaUrl, avatarImageUrl, avatars } from "@/lib/api";
import { PipelineActorPicker, type ActorPickParams } from "@/components/pipeline/PipelineActorPicker";
import { Button, toast } from "@/components/ui";
import { cn } from "@/lib/cn";

// ── Icon map ──────────────────────────────────────────────────

const ICON_MAP: Record<PipelineNodeKind, LucideIcon> = {
  text_input: FileText,
  image_upload: ImageIcon,
  audio_upload: Mic2,
  actor_pick: Users,
  script_gen: Wand2,
  character_ref: User,
  image_gen: ImageIcon,
  video_gen: Video,
  tts: Volume2,
  caption_gen: Subtitles,
  music: Music,
  lut_filter: Palette,
  scene_splitter: SplitSquareHorizontal,
  lip_sync: AudioLines,
  assembly: Layers,
  export: Download,
};

// ── Port handle component ─────────────────────────────────────

function PortHandle({
  port,
  type,
  index,
  total,
}: {
  port: PortDef;
  type: "source" | "target";
  index: number;
  total: number;
}) {
  const spacing = 100 / (total + 1);
  const topPercent = spacing * (index + 1);
  const color = PORT_COLORS[port.type];

  return (
    <div
      className="absolute flex items-center gap-1"
      style={{
        top: `${topPercent}%`,
        ...(type === "target"
          ? { left: -4, transform: "translateY(-50%)" }
          : { right: -4, transform: "translateY(-50%)" }),
      }}
    >
      {type === "target" && (
        <span
          className="text-[8px] font-medium tracking-tight absolute right-5 whitespace-nowrap"
          style={{ color }}
        >
          {port.label}
        </span>
      )}
      <Handle
        type={type}
        position={type === "target" ? Position.Left : Position.Right}
        id={port.id}
        className="!w-2.5 !h-2.5 !rounded-sm !border-[1.5px] !transition-all hover:!scale-125"
        style={{
          backgroundColor: color,
          borderColor: `${color}80`,
          boxShadow: `0 0 6px ${color}40`,
          position: "relative",
          top: "auto",
          transform: "none",
        }}
      />
      {type === "source" && (
        <span
          className="text-[8px] font-medium tracking-tight absolute left-5 whitespace-nowrap"
          style={{ color }}
        >
          {port.label}
        </span>
      )}
    </div>
  );
}

// ── Generic pipeline node shell ───────────────────────────────

export type NodeExecStatus = "idle" | "running" | "done" | "failed" | "skipped";

function PipelineNodeShell({
  nodeId,
  kind,
  selected,
  execStatus = "idle",
  validationError,
  children,
}: {
  nodeId: string;
  kind: PipelineNodeKind;
  selected: boolean;
  execStatus?: NodeExecStatus;
  validationError?: string;
  children?: React.ReactNode;
}) {
  const meta = NODE_REGISTRY[kind];
  const Icon = ICON_MAP[kind];

  const onDelete = useCallback(() => {
    window.dispatchEvent(
      new CustomEvent("pipeline-node-delete", { detail: { id: nodeId } }),
    );
  }, [nodeId]);

  const inputCount = meta.inputs.length;
  const outputCount = meta.outputs.length;
  const minBodyHeight = Math.max(inputCount, outputCount) * 28 + 16;

  return (
    <div
      className={cn(
        "group relative rounded-lg overflow-hidden transition-shadow",
        "bg-zinc-900/95 backdrop-blur-sm border",
        selected
          ? "border-violet-500/60 shadow-[0_0_20px_rgba(139,92,246,0.15)]"
          : validationError
            ? "border-red-500/70 shadow-[0_0_12px_rgba(239,68,68,0.2)]"
            : "border-zinc-700 shadow-lg shadow-black/30",
      )}
      style={{ minWidth: 240 }}
    >
      {/* Execution status ring */}
      {execStatus === "running" && (
        <div className="absolute inset-0 rounded-lg border-2 border-blue-400/60 animate-pulse pointer-events-none z-20" />
      )}
      {execStatus === "done" && (
        <div className="absolute inset-0 rounded-lg border-2 border-emerald-400/50 pointer-events-none z-20" />
      )}
      {execStatus === "failed" && (
        <div className="absolute inset-0 rounded-lg border-2 border-red-500/60 pointer-events-none z-20" />
      )}

      {/* Header */}
      <div
        className={cn(
          "flex items-center gap-1.5 px-2.5 py-1.5 bg-gradient-to-r text-white",
          meta.accent,
        )}
      >
        <GripVertical className="h-3 w-3 opacity-40 cursor-grab" />
        {execStatus === "running" ? (
          <Loader2 className="h-3 w-3 animate-spin" />
        ) : execStatus === "done" ? (
          <CheckCircle2 className="h-3 w-3 text-emerald-200" />
        ) : execStatus === "failed" ? (
          <AlertCircle className="h-3 w-3 text-red-200" />
        ) : (
          <Icon className="h-3 w-3" strokeWidth={2.5} />
        )}
        <span className="text-[10px] uppercase tracking-wider font-bold flex-1">
          {meta.label}
        </span>
        <button
          onClick={(e) => {
            e.stopPropagation();
            window.dispatchEvent(
              new CustomEvent("pipeline-node-rerun", { detail: { id: nodeId } }),
            );
          }}
          className="p-0.5 rounded opacity-0 group-hover:opacity-100 hover:bg-white/20 transition nodrag"
          title="Re-run from here"
        >
          <RotateCw className="h-2.5 w-2.5" />
        </button>
        <button
          onClick={(e) => {
            e.stopPropagation();
            onDelete();
          }}
          className="p-0.5 rounded opacity-0 group-hover:opacity-100 hover:bg-white/20 transition"
          title="Delete node"
        >
          <X className="h-2.5 w-2.5" />
        </button>
      </div>

      {/* Body — ports + content */}
      <div className="relative" style={{ minHeight: minBodyHeight }}>
        {/* Input ports */}
        {meta.inputs.map((port, i) => (
          <PortHandle
            key={port.id}
            port={port}
            type="target"
            index={i}
            total={inputCount}
          />
        ))}

        {/* Output ports */}
        {meta.outputs.map((port, i) => (
          <PortHandle
            key={port.id}
            port={port}
            type="source"
            index={i}
            total={outputCount}
          />
        ))}

        {/* Node-specific content */}
        <div className="px-3 py-2 nodrag">
          {validationError && (
            <p className="text-[9px] text-red-400 mb-1.5 leading-snug">{validationError}</p>
          )}
          {children}
        </div>
      </div>

      {/* Footer — type badge */}
      <div className="px-2.5 py-1 border-t border-white/[0.04] flex items-center gap-1">
        <TypeBadges inputs={meta.inputs} outputs={meta.outputs} />
      </div>
    </div>
  );
}

function TypeBadges({ inputs, outputs }: { inputs: PortDef[]; outputs: PortDef[] }) {
  const allTypes = new Set<PortType>();
  inputs.forEach((p) => allTypes.add(p.type));
  outputs.forEach((p) => allTypes.add(p.type));

  return (
    <div className="flex items-center gap-1 flex-wrap">
      {Array.from(allTypes).map((t) => (
        <span
          key={t}
          className="text-[7px] font-bold uppercase tracking-wider px-1 py-px rounded"
          style={{
            color: PORT_COLORS[t],
            backgroundColor: `${PORT_COLORS[t]}15`,
          }}
        >
          {t}
        </span>
      ))}
    </div>
  );
}

// ── Helper: extract exec status from node data ───────────────

function getExecStatus(data: PipelineNodeData): NodeExecStatus {
  return (data._execStatus as NodeExecStatus) || "idle";
}

// ── Helper: emit param update ─────────────────────────────────

function emitUpdate(id: string, params: Record<string, unknown>) {
  window.dispatchEvent(
    new CustomEvent("pipeline-node-update", {
      detail: { id, params },
    }),
  );
}

// ── Media preview (ComfyUI-style inline thumbnails) ─────────

export type NodeMediaPreviewData = { type: "image" | "video"; url: string };

function resolveMediaSrc(url: string): string {
  if (!url) return url;
  if (url.startsWith("blob:") || url.startsWith("data:")) return url;
  if (url.includes("/api/avatars") || url.includes("avatars/img")) {
    return avatarImageUrl(url);
  }
  return apiMediaUrl(url);
}

function getNodeMediaPreview(data: PipelineNodeData): NodeMediaPreviewData | null {
  const out = data._outputPreview as NodeMediaPreviewData | undefined;
  if (out?.url) return out;
  const p = data.params;
  const previewUrl = (p.preview_url as string) || "";
  if (previewUrl) return { type: "image", url: previewUrl };
  const url = (p.url as string) || "";
  if (url && (data.kind === "image_upload" || data.kind === "actor_pick")) {
    return { type: "image", url };
  }
  return null;
}

function NodeMediaPreview({
  preview,
  className,
}: {
  preview: NodeMediaPreviewData | null;
  className?: string;
}) {
  if (!preview?.url) return null;
  const src = resolveMediaSrc(preview.url);
  return (
    <div
      className={cn(
        "mt-2 rounded-md overflow-hidden bg-black/50 ring-1 ring-white/10",
        className,
      )}
    >
      {preview.type === "video" ? (
        <video
          src={src}
          controls
          muted
          playsInline
          className="w-full max-h-40 object-cover bg-black"
        />
      ) : (
        <img
          src={src}
          alt=""
          className="w-full max-h-40 object-cover"
        />
      )}
    </div>
  );
}

// ── Text Input node ───────────────────────────────────────────

const TextInputNode = memo(function TextInputNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  return (
    <PipelineNodeShell nodeId={id} kind="text_input" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <textarea
        value={(data.params.value as string) || ""}
        onChange={(e) => emitUpdate(id, { ...data.params, value: e.target.value })}
        rows={3}
        className="w-full bg-zinc-100 text-[11px] text-zinc-800 rounded px-2 py-1.5 ring-1 ring-inset ring-zinc-200 focus:outline-none focus:ring-zinc-900/10 resize-none leading-snug placeholder-zinc-600"
        placeholder="Enter text..."
      />
    </PipelineNodeShell>
  );
});

// ── Image Upload node ─────────────────────────────────────────

const ImageUploadNode = memo(function ImageUploadNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const preview = getNodeMediaPreview(data);

  async function handleFileUpload(files: FileList | null) {
    if (!files?.length) return;
    const file = Array.from(files).find((f) => f.type.startsWith("image/"));
    if (!file) {
      toast({ title: "Choose an image (PNG, JPG, or WebP)", tone: "amber" });
      return;
    }
    setUploading(true);
    try {
      const res = await avatars.uploadPhotos([file]);
      const first = res.avatars[0];
      if (first) {
        emitUpdate(id, {
          ...data.params,
          url: first.url,
          server_path: `data/avatars/${first.filename}`,
          preview_url: avatarImageUrl(first.url),
        });
        toast({ title: "Image uploaded", tone: "emerald" });
      }
    } catch (e) {
      toast({
        title: "Upload failed",
        description: e instanceof Error ? e.message : String(e),
        tone: "rose",
      });
    } finally {
      setUploading(false);
    }
  }

  return (
    <PipelineNodeShell nodeId={id} kind="image_upload" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <input
        ref={fileRef}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        className="hidden"
        onChange={(e) => {
          void handleFileUpload(e.target.files);
          e.target.value = "";
        }}
      />
      <div className="space-y-1.5">
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={uploading}
          className="w-full h-7 text-[10px]"
          onClick={() => fileRef.current?.click()}
        >
          {uploading ? (
            <Loader2 className="h-3 w-3 mr-1 animate-spin" />
          ) : (
            <Upload className="h-3 w-3 mr-1" />
          )}
          Upload image
        </Button>
        <input
          type="text"
          value={(data.params.url as string) || ""}
          onChange={(e) =>
            emitUpdate(id, {
              ...data.params,
              url: e.target.value,
              preview_url: e.target.value ? e.target.value : "",
            })
          }
          className="w-full bg-zinc-800/80 text-[11px] text-zinc-200 rounded px-2 py-1.5 ring-1 ring-inset ring-white/10 focus:outline-none focus:ring-violet-500/40 placeholder-zinc-500"
          placeholder="Or paste image URL..."
        />
      </div>
      <NodeMediaPreview preview={preview} />
    </PipelineNodeShell>
  );
});

// ── Actor / Face pick node ────────────────────────────────────

const ActorPickNode = memo(function ActorPickNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  const preview = getNodeMediaPreview(data);
  const params = data.params as ActorPickParams;

  return (
    <PipelineNodeShell nodeId={id} kind="actor_pick" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <PipelineActorPicker
        params={params}
        onChange={(next) => emitUpdate(id, next)}
      />
      <NodeMediaPreview preview={preview} />
    </PipelineNodeShell>
  );
});

// ── Audio Upload node ─────────────────────────────────────────

const AudioUploadNode = memo(function AudioUploadNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  return (
    <PipelineNodeShell nodeId={id} kind="audio_upload" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <input
        type="text"
        value={(data.params.url as string) || ""}
        onChange={(e) => emitUpdate(id, { ...data.params, url: e.target.value })}
        className="w-full bg-zinc-100 text-[11px] text-zinc-800 rounded px-2 py-1.5 ring-1 ring-inset ring-zinc-200 focus:outline-none focus:ring-zinc-900/10 placeholder-zinc-600"
        placeholder="Audio URL or drag & drop..."
      />
    </PipelineNodeShell>
  );
});

// ── Script Generator node ─────────────────────────────────────

const ScriptGenNode = memo(function ScriptGenNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  const p = data.params;
  return (
    <PipelineNodeShell nodeId={id} kind="script_gen" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <div className="space-y-1.5">
        <ParamSelect
          label="Studio"
          value={(p.studio as string) || "ugc"}
          options={[
            { value: "drama", label: "AI Drama" },
            { value: "ugc", label: "AI UGC" },
            { value: "product", label: "Product Demo" },
            { value: "cinematic", label: "Cinematic" },
          ]}
          onChange={(v) => emitUpdate(id, { ...p, studio: v })}
        />
        <ParamSlider
          label="Scenes"
          value={(p.num_scenes as number) || 4}
          min={1}
          max={8}
          onChange={(v) => emitUpdate(id, { ...p, num_scenes: v })}
        />
        <ParamSlider
          label="Temperature"
          value={(p.temperature as number) || 0.8}
          min={0}
          max={1}
          step={0.1}
          onChange={(v) => emitUpdate(id, { ...p, temperature: v })}
        />
      </div>
    </PipelineNodeShell>
  );
});

// ── Character Ref node ────────────────────────────────────────

const CharacterRefNode = memo(function CharacterRefNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  const p = data.params;
  return (
    <PipelineNodeShell nodeId={id} kind="character_ref" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <div className="space-y-1.5">
        <ParamSelect
          label="Model"
          value={(p.model as string) || "nano_banana_pro"}
          options={[
            { value: "nano_banana_pro", label: "Nano Banana Pro" },
            { value: "flux_kontext", label: "Flux Kontext" },
            { value: "flux_2", label: "Flux 2" },
          ]}
          onChange={(v) => emitUpdate(id, { ...p, model: v })}
        />
        <ParamSelect
          label="Style"
          value={(p.style as string) || "realistic"}
          options={[
            { value: "realistic", label: "Realistic" },
            { value: "3d_cartoon", label: "3D Cartoon" },
            { value: "anime", label: "Anime" },
            { value: "pixar", label: "Pixar-style" },
          ]}
          onChange={(v) => emitUpdate(id, { ...p, style: v })}
        />
      </div>
      <NodeMediaPreview preview={getNodeMediaPreview(data)} />
    </PipelineNodeShell>
  );
});

// ── Image Generator node ──────────────────────────────────────

const ImageGenNode = memo(function ImageGenNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  const p = data.params;
  return (
    <PipelineNodeShell nodeId={id} kind="image_gen" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <div className="space-y-1.5">
        <ParamSelect
          label="Model"
          value={(p.model as string) || "gpt_image_2"}
          options={[
            { value: "flux_kontext", label: "Flux Kontext" },
            { value: "nano_banana_pro", label: "Nano Banana Pro" },
            { value: "seedream", label: "Seedream 5.0" },
          ]}
          onChange={(v) => emitUpdate(id, { ...p, model: v })}
        />
        <ParamSelect
          label="Size"
          value={`${p.width}x${p.height}`}
          options={[
            { value: "720x1280", label: "720×1280 (9:16)" },
            { value: "1080x1920", label: "1080×1920 (9:16)" },
            { value: "1280x720", label: "1280×720 (16:9)" },
            { value: "1024x1024", label: "1024×1024 (1:1)" },
          ]}
          onChange={(v) => {
            const [w, h] = v.split("x").map(Number);
            emitUpdate(id, { ...p, width: w, height: h });
          }}
        />
        <ParamToggle
          label="Batch per scene"
          value={(p.batch_per_scene as boolean) ?? true}
          onChange={(v) => emitUpdate(id, { ...p, batch_per_scene: v })}
        />
      </div>
      <NodeMediaPreview preview={getNodeMediaPreview(data)} />
    </PipelineNodeShell>
  );
});

// ── Video Generator node ──────────────────────────────────────

const VideoGenNode = memo(function VideoGenNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  const p = data.params;
  return (
    <PipelineNodeShell nodeId={id} kind="video_gen" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <div className="space-y-1.5">
        <ParamSelect
          label="Model"
          value={(p.model as string) || "kling_v3"}
          options={[
            { value: "kling_v3", label: "Kling 3.0" },
            { value: "seedance_2", label: "Seedance 2.0" },
            { value: "veo_3", label: "Veo 3" },
            { value: "sora_2", label: "Sora 2" },
          ]}
          onChange={(v) => emitUpdate(id, { ...p, model: v })}
        />
        <ParamSlider
          label="Duration (s)"
          value={(p.duration as number) || 5}
          min={3}
          max={15}
          onChange={(v) => emitUpdate(id, { ...p, duration: v })}
        />
        <ParamToggle
          label="Generate audio (lip sync)"
          value={(p.generate_audio as boolean) ?? true}
          onChange={(v) => emitUpdate(id, { ...p, generate_audio: v })}
        />
        <ParamSelect
          label="Resolution"
          value={(p.resolution as string) || "720p"}
          options={[
            { value: "720p", label: "720p (fast)" },
            { value: "1080p", label: "1080p (quality)" },
          ]}
          onChange={(v) => emitUpdate(id, { ...p, resolution: v })}
        />
      </div>
      <NodeMediaPreview preview={getNodeMediaPreview(data)} />
    </PipelineNodeShell>
  );
});

// ── TTS node ──────────────────────────────────────────────────

const TTSNode = memo(function TTSNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  const p = data.params;
  return (
    <PipelineNodeShell nodeId={id} kind="tts" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <div className="space-y-1.5">
        <ParamSelect
          label="Provider"
          value={(p.provider as string) || "elevenlabs"}
          options={[
            { value: "elevenlabs", label: "ElevenLabs" },
            { value: "openai", label: "OpenAI TTS" },
          ]}
          onChange={(v) => emitUpdate(id, { ...p, provider: v })}
        />
        <ParamInput
          label="Voice ID"
          value={(p.voice_id as string) || ""}
          placeholder="ElevenLabs voice ID..."
          onChange={(v) => emitUpdate(id, { ...p, voice_id: v })}
        />
        <ParamSlider
          label="Stability"
          value={(p.stability as number) || 0.5}
          min={0}
          max={1}
          step={0.05}
          onChange={(v) => emitUpdate(id, { ...p, stability: v })}
        />
      </div>
    </PipelineNodeShell>
  );
});

// ── Caption Generator node ────────────────────────────────────

const CaptionGenNode = memo(function CaptionGenNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  const p = data.params;
  return (
    <PipelineNodeShell nodeId={id} kind="caption_gen" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <div className="space-y-1.5">
        <ParamSelect
          label="Style"
          value={(p.style as string) || "tiktok"}
          options={[
            { value: "tiktok", label: "TikTok (1 word)" },
            { value: "karaoke", label: "Karaoke highlight" },
            { value: "classic", label: "Classic subtitle" },
          ]}
          onChange={(v) => emitUpdate(id, { ...p, style: v })}
        />
        <ParamSlider
          label="Font size"
          value={(p.font_size as number) || 72}
          min={36}
          max={120}
          onChange={(v) => emitUpdate(id, { ...p, font_size: v })}
        />
      </div>
    </PipelineNodeShell>
  );
});

// ── Music & SFX node ──────────────────────────────────────────

const MusicNode = memo(function MusicNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  const p = data.params;
  return (
    <PipelineNodeShell nodeId={id} kind="music" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <div className="space-y-1.5">
        <ParamSlider
          label="Volume (dB)"
          value={(p.volume_db as number) ?? -15}
          min={-30}
          max={0}
          onChange={(v) => emitUpdate(id, { ...p, volume_db: v })}
        />
        <ParamToggle
          label="Duck under voice"
          value={(p.duck_under_voice as boolean) ?? true}
          onChange={(v) => emitUpdate(id, { ...p, duck_under_voice: v })}
        />
        <ParamToggle
          label="Scene-cut SFX"
          value={(p.sfx_cuts as boolean) ?? true}
          onChange={(v) => emitUpdate(id, { ...p, sfx_cuts: v })}
        />
      </div>
    </PipelineNodeShell>
  );
});

// ── LUT / Color Grade node ────────────────────────────────────

const LUTFilterNode = memo(function LUTFilterNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  const p = data.params;
  return (
    <PipelineNodeShell nodeId={id} kind="lut_filter" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <div className="space-y-1.5">
        <ParamSelect
          label="LUT"
          value={(p.lut as string) || "none"}
          options={[
            { value: "none", label: "None" },
            { value: "cinematic_teal", label: "Cinematic Teal" },
            { value: "warm_golden", label: "Warm Golden" },
            { value: "high_contrast", label: "High Contrast" },
            { value: "moody_dark", label: "Moody Dark" },
          ]}
          onChange={(v) => emitUpdate(id, { ...p, lut: v })}
        />
      </div>
      <NodeMediaPreview preview={getNodeMediaPreview(data)} />
    </PipelineNodeShell>
  );
});

// ── Lip Sync / Synchronizer node ──────────────────────────────

const LipSyncNode = memo(function LipSyncNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  const p = data.params;
  return (
    <PipelineNodeShell nodeId={id} kind="lip_sync" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <div className="space-y-1.5">
        <ParamSelect
          label="Provider"
          value={(p.provider as string) || "kling"}
          options={[{ value: "kling", label: "Kling Lip Sync" }]}
          onChange={(v) => emitUpdate(id, { ...p, provider: v })}
        />
        <ParamToggle
          label="Pass through if no audio"
          value={(p.passthrough_without_audio as boolean) ?? true}
          onChange={(v) => emitUpdate(id, { ...p, passthrough_without_audio: v })}
        />
        <p className="text-[9px] text-zinc-500 italic">
          Speaker: lip-synchronized and voice-matched
        </p>
      </div>
      <NodeMediaPreview preview={getNodeMediaPreview(data)} />
    </PipelineNodeShell>
  );
});

// ── Scene Splitter node ───────────────────────────────────────

const SceneSplitterNode = memo(function SceneSplitterNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  return (
    <PipelineNodeShell nodeId={id} kind="scene_splitter" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <div className="text-[10px] text-zinc-500 italic">
        Splits scene list into per-scene prompts
      </div>
    </PipelineNodeShell>
  );
});

// ── Assembly node ─────────────────────────────────────────────

const AssemblyNode = memo(function AssemblyNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  const p = data.params;
  return (
    <PipelineNodeShell nodeId={id} kind="assembly" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <div className="space-y-1.5">
        <ParamSelect
          label="Resolution"
          value={(p.resolution as string) || "1080x1920"}
          options={[
            { value: "1080x1920", label: "1080×1920 (9:16)" },
            { value: "1920x1080", label: "1920×1080 (16:9)" },
            { value: "1080x1080", label: "1080×1080 (1:1)" },
          ]}
          onChange={(v) => emitUpdate(id, { ...p, resolution: v })}
        />
        <ParamSelect
          label="FPS"
          value={String((p.fps as number) || 30)}
          options={[
            { value: "24", label: "24 fps" },
            { value: "30", label: "30 fps" },
            { value: "60", label: "60 fps" },
          ]}
          onChange={(v) => emitUpdate(id, { ...p, fps: Number(v) })}
        />
      </div>
      <NodeMediaPreview preview={getNodeMediaPreview(data)} />
    </PipelineNodeShell>
  );
});

// ── Export node ────────────────────────────────────────────────

const ExportNode = memo(function ExportNode({
  id,
  data,
  selected,
}: NodeProps<Node<PipelineNodeData>>) {
  const p = data.params;
  return (
    <PipelineNodeShell nodeId={id} kind="export" selected={selected ?? false} execStatus={getExecStatus(data)} validationError={data._validationError as string | undefined}>
      <div className="space-y-1.5">
        <ParamSelect
          label="Format"
          value={(p.format as string) || "tiktok_9_16"}
          options={[
            { value: "tiktok_9_16", label: "TikTok (9:16)" },
            { value: "reels_9_16", label: "Reels (9:16)" },
            { value: "youtube_16_9", label: "YouTube (16:9)" },
            { value: "square_1_1", label: "Square (1:1)" },
          ]}
          onChange={(v) => emitUpdate(id, { ...p, format: v })}
        />
        <ParamSelect
          label="Quality"
          value={(p.quality as string) || "high"}
          options={[
            { value: "draft", label: "Draft (fast)" },
            { value: "high", label: "High" },
            { value: "max", label: "Maximum" },
          ]}
          onChange={(v) => emitUpdate(id, { ...p, quality: v })}
        />
      </div>
      <NodeMediaPreview preview={getNodeMediaPreview(data)} />
    </PipelineNodeShell>
  );
});

// ── Shared param widgets ──────────────────────────────────────

function ParamSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (v: string) => void;
}) {
  return (
    <div>
      <label className="text-[9px] uppercase tracking-wider text-zinc-500 font-semibold">
        {label}
      </label>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="mt-0.5 w-full bg-zinc-100 text-[10.5px] text-zinc-800 rounded px-1.5 py-1 ring-1 ring-inset ring-zinc-200 focus:outline-none focus:ring-zinc-900/10"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  );
}

function ParamSlider({
  label,
  value,
  min,
  max,
  step = 1,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (v: number) => void;
}) {
  return (
    <div>
      <div className="flex items-center justify-between">
        <label className="text-[9px] uppercase tracking-wider text-zinc-500 font-semibold">
          {label}
        </label>
        <span className="text-[10px] text-zinc-400 tabular-nums">{value}</span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full h-1 mt-1 accent-violet-500 cursor-pointer"
      />
    </div>
  );
}

function ParamToggle({
  label,
  value,
  onChange,
}: {
  label: string;
  value: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <label className="flex items-center justify-between gap-2 py-0.5 cursor-pointer">
      <span className="text-[10px] text-zinc-700">{label}</span>
      <input
        type="checkbox"
        checked={value}
        onChange={(e) => onChange(e.target.checked)}
        className="h-3 w-3 accent-violet-500"
      />
    </label>
  );
}

function ParamInput({
  label,
  value,
  placeholder,
  onChange,
}: {
  label: string;
  value: string;
  placeholder?: string;
  onChange: (v: string) => void;
}) {
  return (
    <div>
      <label className="text-[9px] uppercase tracking-wider text-zinc-500 font-semibold">
        {label}
      </label>
      <input
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="mt-0.5 w-full bg-zinc-100 text-[10.5px] text-zinc-800 rounded px-1.5 py-1 ring-1 ring-inset ring-zinc-200 focus:outline-none focus:ring-zinc-900/10 placeholder-zinc-600"
        placeholder={placeholder}
      />
    </div>
  );
}

// ── Node type map (for ReactFlow) ─────────────────────────────

export const pipelineNodeTypes: Record<string, React.ComponentType<NodeProps<Node<PipelineNodeData>>>> = {
  text_input: TextInputNode,
  image_upload: ImageUploadNode,
  audio_upload: AudioUploadNode,
  actor_pick: ActorPickNode,
  script_gen: ScriptGenNode,
  character_ref: CharacterRefNode,
  image_gen: ImageGenNode,
  video_gen: VideoGenNode,
  tts: TTSNode,
  caption_gen: CaptionGenNode,
  music: MusicNode,
  lut_filter: LUTFilterNode,
  lip_sync: LipSyncNode,
  scene_splitter: SceneSplitterNode,
  assembly: AssemblyNode,
  export: ExportNode,
};
