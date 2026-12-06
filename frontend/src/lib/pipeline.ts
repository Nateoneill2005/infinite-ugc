/**
 * Pipeline Builder — ComfyUI-style typed node graph for AI UGC generation.
 *
 * Each node is a processing step (script, image gen, video gen, etc.).
 * Ports have typed data (TEXT, IMAGE, VIDEO, AUDIO, SCENE_LIST, CONFIG).
 * Edges connect output ports to input ports of matching types.
 */
import type { Node, Edge } from "@xyflow/react";

// ── Port data types ───────────────────────────────────────────

export const PORT_TYPES = [
  "TEXT",
  "IMAGE",
  "VIDEO",
  "AUDIO",
  "SCENE_LIST",
  "CONFIG",
  "FILE",
] as const;

export type PortType = (typeof PORT_TYPES)[number];

export const PORT_COLORS: Record<PortType, string> = {
  TEXT: "#a78bfa",
  IMAGE: "#34d399",
  VIDEO: "#60a5fa",
  AUDIO: "#f472b6",
  SCENE_LIST: "#fbbf24",
  CONFIG: "#94a3b8",
  FILE: "#fb923c",
};

export interface PortDef {
  id: string;
  label: string;
  type: PortType;
  required?: boolean;
}

// ── Node kind definitions ─────────────────────────────────────

export const PIPELINE_NODE_KINDS = [
  "script_gen",
  "character_ref",
  "actor_pick",
  "image_gen",
  "video_gen",
  "tts",
  "caption_gen",
  "music",
  "assembly",
  "export",
  "text_input",
  "image_upload",
  "audio_upload",
  "lut_filter",
  "scene_splitter",
  "lip_sync",
] as const;

export type PipelineNodeKind = (typeof PIPELINE_NODE_KINDS)[number];

export interface PipelineNodeMeta {
  kind: PipelineNodeKind;
  label: string;
  description: string;
  category: "input" | "generation" | "post" | "output";
  accent: string;
  inputs: PortDef[];
  outputs: PortDef[];
}

export const NODE_REGISTRY: Record<PipelineNodeKind, PipelineNodeMeta> = {
  // ── Input nodes ──────────────────────────────────────────
  text_input: {
    kind: "text_input",
    label: "Text Input",
    description: "Manual text — concept, prompt, or any string",
    category: "input",
    accent: "from-zinc-500 to-zinc-600",
    inputs: [],
    outputs: [{ id: "text", label: "Text", type: "TEXT" }],
  },
  image_upload: {
    kind: "image_upload",
    label: "Image Upload",
    description: "Upload or URL — reference image, start frame",
    category: "input",
    accent: "from-emerald-500 to-emerald-600",
    inputs: [],
    outputs: [{ id: "image", label: "Image", type: "IMAGE" }],
  },
  audio_upload: {
    kind: "audio_upload",
    label: "Audio Upload",
    description: "Upload audio file — voice sample, music track",
    category: "input",
    accent: "from-pink-500 to-pink-600",
    inputs: [],
    outputs: [{ id: "audio", label: "Audio", type: "AUDIO" }],
  },
  actor_pick: {
    kind: "actor_pick",
    label: "Actor / Face",
    description: "Cast character, Actor Library, or upload a photo",
    category: "input",
    accent: "from-rose-500 to-pink-600",
    inputs: [],
    outputs: [
      { id: "ref_image", label: "Face Ref", type: "IMAGE" },
      { id: "voice_id", label: "Voice ID", type: "TEXT" },
    ],
  },

  // ── Generation nodes ─────────────────────────────────────
  script_gen: {
    kind: "script_gen",
    label: "Script Generator",
    description: "LLM expands concept → multi-scene storyboard",
    category: "generation",
    accent: "from-violet-500 to-purple-600",
    inputs: [
      { id: "concept", label: "Concept", type: "TEXT", required: true },
      { id: "characters", label: "Characters", type: "TEXT" },
    ],
    outputs: [
      { id: "scenes", label: "Scenes", type: "SCENE_LIST" },
      { id: "script_text", label: "Full Script", type: "TEXT" },
    ],
  },
  character_ref: {
    kind: "character_ref",
    label: "Character Ref",
    description: "Generate or load consistent character reference images",
    category: "generation",
    accent: "from-pink-500 to-rose-500",
    inputs: [
      { id: "description", label: "Description", type: "TEXT", required: true },
      { id: "style_ref", label: "Style Reference", type: "IMAGE" },
    ],
    outputs: [
      { id: "ref_image", label: "Reference", type: "IMAGE" },
    ],
  },
  image_gen: {
    kind: "image_gen",
    label: "Image Generator",
    description: "Flux / Nano Banana Pro — start frame per scene",
    category: "generation",
    accent: "from-emerald-500 to-teal-500",
    inputs: [
      { id: "prompt", label: "Prompt", type: "TEXT", required: true },
      { id: "ref_image", label: "Reference", type: "IMAGE" },
      { id: "scenes", label: "Scenes", type: "SCENE_LIST" },
    ],
    outputs: [
      { id: "image", label: "Image", type: "IMAGE" },
    ],
  },
  video_gen: {
    kind: "video_gen",
    label: "Video Generator",
    description: "Kling 3.0 / Seedance / Veo — image-to-video with audio",
    category: "generation",
    accent: "from-blue-500 to-cyan-500",
    inputs: [
      { id: "start_frame", label: "Start Frame", type: "IMAGE", required: true },
      { id: "motion_prompt", label: "Motion Prompt", type: "TEXT", required: true },
      { id: "scenes", label: "Scenes", type: "SCENE_LIST" },
    ],
    outputs: [
      { id: "video", label: "Video", type: "VIDEO" },
      { id: "audio", label: "Native Audio", type: "AUDIO" },
    ],
  },
  tts: {
    kind: "tts",
    label: "Text-to-Speech",
    description: "ElevenLabs — narrator voice or character VO",
    category: "generation",
    accent: "from-amber-500 to-orange-500",
    inputs: [
      { id: "text", label: "Script", type: "TEXT", required: true },
      { id: "voice_sample", label: "Voice Sample", type: "AUDIO" },
    ],
    outputs: [
      { id: "audio", label: "Speech", type: "AUDIO" },
    ],
  },

  // ── Post-processing nodes ────────────────────────────────
  caption_gen: {
    kind: "caption_gen",
    label: "Caption Generator",
    description: "Whisper → word-level ASS subtitles (TikTok style)",
    category: "post",
    accent: "from-yellow-500 to-amber-500",
    inputs: [
      { id: "audio", label: "Audio", type: "AUDIO", required: true },
    ],
    outputs: [
      { id: "captions", label: "Captions", type: "FILE" },
    ],
  },
  music: {
    kind: "music",
    label: "Music & SFX",
    description: "Background track + scene-cut SFX, ducked under voice",
    category: "post",
    accent: "from-fuchsia-500 to-purple-500",
    inputs: [
      { id: "voice_audio", label: "Voice Track", type: "AUDIO" },
      { id: "track", label: "Music File", type: "AUDIO" },
    ],
    outputs: [
      { id: "mixed_audio", label: "Mixed Audio", type: "AUDIO" },
    ],
  },
  lut_filter: {
    kind: "lut_filter",
    label: "Color Grade / LUT",
    description: "Apply color grading or LUT filter to video",
    category: "post",
    accent: "from-orange-500 to-red-500",
    inputs: [
      { id: "video", label: "Video", type: "VIDEO", required: true },
    ],
    outputs: [
      { id: "video", label: "Graded Video", type: "VIDEO" },
    ],
  },
  scene_splitter: {
    kind: "scene_splitter",
    label: "Scene Splitter",
    description: "Split scene list into per-scene items for batch processing",
    category: "post",
    accent: "from-cyan-500 to-sky-500",
    inputs: [
      { id: "scenes", label: "Scenes", type: "SCENE_LIST", required: true },
    ],
    outputs: [
      { id: "image_prompt", label: "Image Prompt", type: "TEXT" },
      { id: "motion_prompt", label: "Motion Prompt", type: "TEXT" },
      { id: "dialogue", label: "Dialogue", type: "TEXT" },
    ],
  },
  lip_sync: {
    kind: "lip_sync",
    label: "Lip Sync / Synchronizer",
    description: "Kling lip sync — match mouth movement to audio track",
    category: "post",
    accent: "from-teal-500 to-cyan-600",
    inputs: [
      { id: "video", label: "Video", type: "VIDEO", required: true },
      { id: "audio", label: "Audio", type: "AUDIO" },
    ],
    outputs: [
      { id: "video", label: "Synced Video", type: "VIDEO" },
      { id: "audio", label: "Audio", type: "AUDIO" },
    ],
  },

  // ── Output nodes ─────────────────────────────────────────
  assembly: {
    kind: "assembly",
    label: "Assembly",
    description: "ffmpeg stitch — video + audio + captions → final.mp4",
    category: "output",
    accent: "from-indigo-500 to-violet-600",
    inputs: [
      { id: "video", label: "Video", type: "VIDEO", required: true },
      { id: "audio", label: "Audio", type: "AUDIO" },
      { id: "captions", label: "Captions", type: "FILE" },
      { id: "music", label: "Music Mix", type: "AUDIO" },
    ],
    outputs: [
      { id: "final_video", label: "Final Video", type: "VIDEO" },
    ],
  },
  export: {
    kind: "export",
    label: "Export",
    description: "Final output — format, resolution, filename",
    category: "output",
    accent: "from-green-500 to-emerald-600",
    inputs: [
      { id: "video", label: "Video", type: "VIDEO", required: true },
    ],
    outputs: [],
  },
};

// ── Node categories for palette ───────────────────────────────

export const NODE_CATEGORIES = [
  { id: "input" as const, label: "Inputs", description: "Text, images, audio" },
  { id: "generation" as const, label: "Generation", description: "AI models" },
  { id: "post" as const, label: "Post-processing", description: "Captions, music, color" },
  { id: "output" as const, label: "Output", description: "Assembly & export" },
];

export function nodesByCategory(cat: string): PipelineNodeMeta[] {
  return Object.values(NODE_REGISTRY).filter((n) => n.category === cat);
}

// ── Pipeline node data ────────────────────────────────────────

export interface PipelineNodeData extends Record<string, unknown> {
  kind: PipelineNodeKind;
  params: Record<string, unknown>;
}

export type PipelineNode = Node<PipelineNodeData>;
export type PipelineEdge = Edge;

export function defaultParams(kind: PipelineNodeKind): Record<string, unknown> {
  switch (kind) {
    case "text_input":
      return { value: "" };
    case "image_upload":
      return { url: "", server_path: "", preview_url: "" };
    case "audio_upload":
      return { url: "", server_path: "" };
    case "actor_pick":
      return {
        source: "",
        label: "",
        url: "",
        server_path: "",
        preview_url: "",
        voice_id: "",
        character_id: null as number | null,
        avatar_id: "",
      };
    case "script_gen":
      return { studio: "ugc", num_scenes: 4, style: "natural", temperature: 0.8 };
    case "character_ref":
      return { model: "nano_banana_pro", style: "realistic", num_variants: 2 };
    case "image_gen":
      return { model: "flux_kontext", width: 720, height: 1280, batch_per_scene: true };
    case "video_gen":
      return { model: "kling_v3", duration: 5, generate_audio: true, resolution: "720p" };
    case "tts":
      return { provider: "elevenlabs", voice_id: "", stability: 0.5, similarity_boost: 0.75 };
    case "caption_gen":
      return { style: "tiktok", font_size: 72, one_word: true, color: "#ffffff" };
    case "music":
      return { volume_db: -15, duck_under_voice: true, sfx_cuts: true };
    case "lut_filter":
      return { lut: "none", brightness: 0, contrast: 0, saturation: 0 };
    case "scene_splitter":
      return {};
    case "lip_sync":
      return { provider: "kling", passthrough_without_audio: true };
    case "assembly":
      return { format: "mp4", fps: 30, resolution: "1080x1920" };
    case "export":
      return { format: "tiktok_9_16", filename_template: "{title}_{date}", quality: "high" };
  }
}

// ── Connection validation ─────────────────────────────────────

export function canConnect(
  sourceNodeKind: PipelineNodeKind,
  sourcePortId: string,
  targetNodeKind: PipelineNodeKind,
  targetPortId: string,
): boolean {
  const sourceMeta = NODE_REGISTRY[sourceNodeKind];
  const targetMeta = NODE_REGISTRY[targetNodeKind];
  const sourcePort = sourceMeta.outputs.find((p) => p.id === sourcePortId);
  const targetPort = targetMeta.inputs.find((p) => p.id === targetPortId);
  if (!sourcePort || !targetPort) return false;
  return sourcePort.type === targetPort.type;
}

// ── Serialization ─────────────────────────────────────────────

const LS_KEY = "drama_studio_pipeline";

export interface PipelineGraph {
  nodes: PipelineNode[];
  edges: PipelineEdge[];
  name?: string;
}

/** Blank canvas — Workflow Builder opens here until the user picks a template or saved workflow. */
export const EMPTY_PIPELINE: PipelineGraph = {
  name: "Untitled Pipeline",
  nodes: [],
  edges: [],
};

export function savePipeline(graph: PipelineGraph) {
  try {
    localStorage.setItem(LS_KEY, JSON.stringify(graph));
  } catch {
    /* quota */
  }
}

export function loadPipeline(): PipelineGraph | null {
  try {
    const raw = localStorage.getItem(LS_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed.nodes || !parsed.edges) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function clearPipeline() {
  try {
    localStorage.removeItem(LS_KEY);
  } catch {
    /* ignore */
  }
}

// ── Starter template ──────────────────────────────────────────

export const STARTER_PIPELINE: PipelineGraph = {
  name: "AI UGC Pipeline",
  nodes: [
    {
      id: "concept",
      type: "text_input",
      position: { x: 50, y: 250 },
      data: { kind: "text_input", params: { value: "POV: you just found the best side hustle" } },
    },
    {
      id: "actor",
      type: "actor_pick",
      position: { x: 50, y: 80 },
      data: {
        kind: "actor_pick",
        params: {
          source: "",
          label: "",
          url: "",
          server_path: "",
          preview_url: "",
          voice_id: "",
          character_id: null,
          avatar_id: "",
        },
      },
    },
    {
      id: "ref_image",
      type: "image_upload",
      position: { x: 50, y:420 },
      data: { kind: "image_upload", params: { url: "", server_path: "", preview_url: "" } },
    },
    {
      id: "script",
      type: "script_gen",
      position: { x: 350, y: 200 },
      data: { kind: "script_gen", params: { studio: "ugc", num_scenes: 4, style: "natural", temperature: 0.8 } },
    },
    {
      id: "images",
      type: "image_gen",
      position: { x: 700, y: 150 },
      data: { kind: "image_gen", params: { model: "flux_kontext", width: 720, height: 1280, batch_per_scene: true } },
    },
    {
      id: "video",
      type: "video_gen",
      position: { x: 1050, y: 200 },
      data: { kind: "video_gen", params: { model: "kling_v3", duration: 5, generate_audio: true, resolution: "720p" } },
    },
    {
      id: "captions",
      type: "caption_gen",
      position: { x: 1050, y: 420 },
      data: { kind: "caption_gen", params: { style: "tiktok", font_size: 72, one_word: true, color: "#ffffff" } },
    },
    {
      id: "asm",
      type: "assembly",
      position: { x: 1400, y: 250 },
      data: { kind: "assembly", params: { format: "mp4", fps: 30, resolution: "1080x1920" } },
    },
    {
      id: "out",
      type: "export",
      position: { x: 1700, y: 300 },
      data: { kind: "export", params: { format: "tiktok_9_16", filename_template: "{title}_{date}", quality: "high" } },
    },
  ],
  edges: [
    { id: "e0", source: "actor", sourceHandle: "ref_image", target: "images", targetHandle: "ref_image" },
    { id: "e0b", source: "ref_image", sourceHandle: "image", target: "images", targetHandle: "ref_image" },
    { id: "e1", source: "concept", sourceHandle: "text", target: "script", targetHandle: "concept" },
    { id: "e2", source: "script", sourceHandle: "scenes", target: "images", targetHandle: "scenes" },
    { id: "e3", source: "images", sourceHandle: "image", target: "video", targetHandle: "start_frame" },
    { id: "e4", source: "script", sourceHandle: "scenes", target: "video", targetHandle: "scenes" },
    { id: "e5", source: "video", sourceHandle: "audio", target: "captions", targetHandle: "audio" },
    { id: "e6", source: "video", sourceHandle: "video", target: "asm", targetHandle: "video" },
    { id: "e7", source: "video", sourceHandle: "audio", target: "asm", targetHandle: "audio" },
    { id: "e8", source: "captions", sourceHandle: "captions", target: "asm", targetHandle: "captions" },
    { id: "e9", source: "asm", sourceHandle: "final_video", target: "out", targetHandle: "video" },
  ],
};
