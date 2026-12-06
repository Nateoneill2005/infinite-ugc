/**
 * Pre-built workflow templates for Infinite UGC Workflow Builder.
 */
import {
  STARTER_PIPELINE,
  type PipelineGraph,
  type PipelineNode,
  type PipelineEdge,
} from "@/lib/pipeline";

export interface PipelineTemplate {
  id: string;
  name: string;
  description: string;
  category: "ugc" | "batch" | "product" | "post";
  estCost: string;
  estMinutes: string;
  graph: PipelineGraph;
}

const emptyActorParams = {
  source: "",
  label: "",
  url: "",
  server_path: "",
  preview_url: "",
  voice_id: "",
  character_id: null as number | null,
  avatar_id: "",
};

function actorNode(id: string, x: number, y: number): PipelineNode {
  return {
    id,
    type: "actor_pick",
    position: { x, y },
    data: { kind: "actor_pick", params: { ...emptyActorParams } },
  };
}

function edge(
  id: string,
  source: string,
  sourceHandle: string,
  target: string,
  targetHandle: string,
): PipelineEdge {
  return { id, source, sourceHandle, target, targetHandle };
}

/** One prompt → three parallel actor lanes → three exports (Creatify batch style). */
export const MULTI_ACTOR_BATCH: PipelineGraph = {
  name: "Multi-Actor Batch",
  nodes: [
    {
      id: "concept",
      type: "text_input",
      position: { x: 40, y: 280 },
      data: {
        kind: "text_input",
        params: { value: "POV: this product changed my morning routine" },
      },
    },
    {
      id: "script",
      type: "script_gen",
      position: { x: 300, y: 280 },
      data: {
        kind: "script_gen",
        params: { studio: "ugc", num_scenes: 1, style: "natural", temperature: 0.8 },
      },
    },
    actorNode("actor_a", 40, 80),
    actorNode("actor_b", 40, 200),
    actorNode("actor_c", 40, 400),
    {
      id: "img_a",
      type: "image_gen",
      position: { x: 580, y: 60 },
      data: {
        kind: "image_gen",
        params: { model: "flux_kontext", width: 720, height: 1280, batch_per_scene: false },
      },
    },
    {
      id: "img_b",
      type: "image_gen",
      position: { x: 580, y: 220 },
      data: {
        kind: "image_gen",
        params: { model: "flux_kontext", width: 720, height: 1280, batch_per_scene: false },
      },
    },
    {
      id: "img_c",
      type: "image_gen",
      position: { x: 580, y: 380 },
      data: {
        kind: "image_gen",
        params: { model: "flux_kontext", width: 720, height: 1280, batch_per_scene: false },
      },
    },
    {
      id: "vid_a",
      type: "video_gen",
      position: { x: 900, y: 60 },
      data: {
        kind: "video_gen",
        params: { model: "seedance_2", duration: 5, generate_audio: true, resolution: "720p" },
      },
    },
    {
      id: "vid_b",
      type: "video_gen",
      position: { x: 900, y: 220 },
      data: {
        kind: "video_gen",
        params: { model: "seedance_2", duration: 5, generate_audio: true, resolution: "720p" },
      },
    },
    {
      id: "vid_c",
      type: "video_gen",
      position: { x: 900, y: 380 },
      data: {
        kind: "video_gen",
        params: { model: "seedance_2", duration: 5, generate_audio: true, resolution: "720p" },
      },
    },
    {
      id: "sync_a",
      type: "lip_sync",
      position: { x: 1180, y: 60 },
      data: { kind: "lip_sync", params: { provider: "kling" } },
    },
    {
      id: "sync_b",
      type: "lip_sync",
      position: { x: 1180, y: 220 },
      data: { kind: "lip_sync", params: { provider: "kling" } },
    },
    {
      id: "sync_c",
      type: "lip_sync",
      position: { x: 1180, y: 380 },
      data: { kind: "lip_sync", params: { provider: "kling" } },
    },
    {
      id: "out_a",
      type: "export",
      position: { x: 1460, y: 80 },
      data: { kind: "export", params: { format: "tiktok_9_16", filename_template: "actor_a_{date}", quality: "high" } },
    },
    {
      id: "out_b",
      type: "export",
      position: { x: 1460, y: 240 },
      data: { kind: "export", params: { format: "tiktok_9_16", filename_template: "actor_b_{date}", quality: "high" } },
    },
    {
      id: "out_c",
      type: "export",
      position: { x: 1460, y: 400 },
      data: { kind: "export", params: { format: "tiktok_9_16", filename_template: "actor_c_{date}", quality: "high" } },
    },
  ],
  edges: [
    edge("e1", "concept", "text", "script", "concept"),
    edge("e2", "script", "scenes", "img_a", "scenes"),
    edge("e3", "script", "scenes", "img_b", "scenes"),
    edge("e4", "script", "scenes", "img_c", "scenes"),
    edge("e5", "script", "script_text", "img_a", "prompt"),
    edge("e6", "script", "script_text", "img_b", "prompt"),
    edge("e7", "script", "script_text", "img_c", "prompt"),
    edge("e8", "actor_a", "ref_image", "img_a", "ref_image"),
    edge("e9", "actor_b", "ref_image", "img_b", "ref_image"),
    edge("e10", "actor_c", "ref_image", "img_c", "ref_image"),
    edge("e11", "img_a", "image", "vid_a", "start_frame"),
    edge("e12", "img_b", "image", "vid_b", "start_frame"),
    edge("e13", "img_c", "image", "vid_c", "start_frame"),
    edge("e14", "script", "script_text", "vid_a", "motion_prompt"),
    edge("e15", "script", "script_text", "vid_b", "motion_prompt"),
    edge("e16", "script", "script_text", "vid_c", "motion_prompt"),
    edge("e17", "vid_a", "video", "sync_a", "video"),
    edge("e18", "vid_b", "video", "sync_b", "video"),
    edge("e19", "vid_c", "video", "sync_c", "video"),
    edge("e20", "vid_a", "audio", "sync_a", "audio"),
    edge("e21", "vid_b", "audio", "sync_b", "audio"),
    edge("e22", "vid_c", "audio", "sync_c", "audio"),
    edge("e23", "sync_a", "video", "out_a", "video"),
    edge("e24", "sync_b", "video", "out_b", "video"),
    edge("e25", "sync_c", "video", "out_c", "video"),
  ],
};

/** Single talking-head with lip sync synchronizer step. */
export const UGC_TALKING_HEAD: PipelineGraph = {
  name: "UGC Talking Head + Lip Sync",
  nodes: [
    {
      id: "concept",
      type: "text_input",
      position: { x: 50, y: 200 },
      data: { kind: "text_input", params: { value: "Honest review — this actually works" } },
    },
    actorNode("actor", 50, 40),
    {
      id: "script",
      type: "script_gen",
      position: { x: 350, y: 180 },
      data: { kind: "script_gen", params: { studio: "ugc", num_scenes: 1, style: "natural", temperature: 0.7 } },
    },
    {
      id: "images",
      type: "image_gen",
      position: { x: 650, y: 120 },
      data: { kind: "image_gen", params: { model: "flux_kontext", width: 720, height: 1280, batch_per_scene: false } },
    },
    {
      id: "video",
      type: "video_gen",
      position: { x: 950, y: 160 },
      data: { kind: "video_gen", params: { model: "seedance_2", duration: 8, generate_audio: true, resolution: "720p" } },
    },
    {
      id: "sync",
      type: "lip_sync",
      position: { x: 1250, y: 160 },
      data: { kind: "lip_sync", params: { provider: "kling" } },
    },
    {
      id: "captions",
      type: "caption_gen",
      position: { x: 950, y: 340 },
      data: { kind: "caption_gen", params: { style: "tiktok", font_size: 72, one_word: true, color: "#ffffff" } },
    },
    {
      id: "asm",
      type: "assembly",
      position: { x: 1520, y: 200 },
      data: { kind: "assembly", params: { format: "mp4", fps: 30, resolution: "1080x1920" } },
    },
    {
      id: "out",
      type: "export",
      position: { x: 1800, y: 220 },
      data: { kind: "export", params: { format: "tiktok_9_16", filename_template: "ugc_{date}", quality: "high" } },
    },
  ],
  edges: [
    edge("e1", "concept", "text", "script", "concept"),
    edge("e2", "actor", "ref_image", "images", "ref_image"),
    edge("e3", "script", "scenes", "images", "scenes"),
    edge("e4", "script", "script_text", "images", "prompt"),
    edge("e5", "images", "image", "video", "start_frame"),
    edge("e6", "script", "script_text", "video", "motion_prompt"),
    edge("e7", "video", "video", "sync", "video"),
    edge("e8", "video", "audio", "sync", "audio"),
    edge("e9", "sync", "video", "asm", "video"),
    edge("e10", "video", "audio", "captions", "audio"),
    edge("e11", "captions", "captions", "asm", "captions"),
    edge("e12", "sync", "audio", "asm", "audio"),
    edge("e13", "asm", "final_video", "out", "video"),
  ],
};

export const PIPELINE_TEMPLATES: PipelineTemplate[] = [
  {
    id: "starter",
    name: "AI UGC Pipeline",
    description: "Classic script → image → video → captions → export",
    category: "ugc",
    estCost: "~$2–4",
    estMinutes: "5–10 min",
    graph: STARTER_PIPELINE,
  },
  {
    id: "multi_actor_batch",
    name: "Multi-Actor Batch",
    description: "One script → 3 actors in parallel → 3 final videos",
    category: "batch",
    estCost: "~$6–12",
    estMinutes: "10–20 min",
    graph: MULTI_ACTOR_BATCH,
  },
  {
    id: "ugc_lip_sync",
    name: "Talking Head + Lip Sync",
    description: "Actor → video → synchronizer → captions → export",
    category: "ugc",
    estCost: "~$2.50–5",
    estMinutes: "6–12 min",
    graph: UGC_TALKING_HEAD,
  },
];

export function getPipelineTemplate(id: string): PipelineTemplate | undefined {
  return PIPELINE_TEMPLATES.find((t) => t.id === id);
}
