/** AI models and output format definitions.
 *
 * Used by the Generate page, Composer Generate node, and variant payloads
 * to let users pick which model renders their content and what platform
 * format it targets.
 */
import type { LucideIcon } from "lucide-react";
import {
  Smartphone,
  Youtube,
  Instagram,
  LayoutGrid,
  Monitor,
  Image,
} from "lucide-react";

// ── AI Models ─────────────────────────────────────────────────

export interface AIModel {
  id: string;
  label: string;
  description: string;
  cost: string;
  supports: ("video" | "image" | "audio")[];
}

export const AI_MODELS: AIModel[] = [
  {
    id: "kling_v3",
    label: "Kling 3.0",
    description: "Best lip-sync + native audio",
    cost: "$0.10/s",
    supports: ["video", "audio"],
  },
  {
    id: "kling_v2",
    label: "Kling 2.5",
    description: "Reliable, lower cost",
    cost: "$0.05/s",
    supports: ["video"],
  },
  {
    id: "seedance",
    label: "Seedance 2.0",
    description: "Fast character motion, no dialogue",
    cost: "$0.08/s",
    supports: ["video"],
  },
  {
    id: "montage",
    label: "Montage (Stills)",
    description: "Ken Burns stills + narrator VO",
    cost: "~$0.90/ep",
    supports: ["image", "audio"],
  },
  {
    id: "gpt_image_2",
    label: "GPT Image 2",
    description: "High-quality image generation for carousels & slideshows",
    cost: "~$0.08/img",
    supports: ["image"],
  },
];

export const DEFAULT_MODEL = "kling_v3";

export function findModel(id: string): AIModel | undefined {
  return AI_MODELS.find((m) => m.id === id);
}

// ── Output Formats ────────────────────────────────────────────

export type OutputType = "video" | "images" | "image";

export interface OutputFormat {
  id: string;
  label: string;
  platform: string;
  aspect: string;
  aspectRatio: [number, number];
  duration: string;
  output: OutputType;
  icon: LucideIcon;
  description: string;
}

export const OUTPUT_FORMATS: OutputFormat[] = [
  {
    id: "tiktok",
    label: "TikTok / Reels",
    platform: "TikTok, Instagram",
    aspect: "9:16",
    aspectRatio: [9, 16],
    duration: "15–60s",
    output: "video",
    icon: Smartphone,
    description: "Vertical short-form video",
  },
  {
    id: "yt_shorts",
    label: "YouTube Shorts",
    platform: "YouTube",
    aspect: "9:16",
    aspectRatio: [9, 16],
    duration: "≤ 60s",
    output: "video",
    icon: Youtube,
    description: "Vertical short-form for YouTube",
  },
  {
    id: "ig_story",
    label: "IG Story",
    platform: "Instagram",
    aspect: "9:16",
    aspectRatio: [9, 16],
    duration: "15s segments",
    output: "video",
    icon: Instagram,
    description: "Auto-split into 15s story slides",
  },
  {
    id: "ig_carousel",
    label: "IG Carousel",
    platform: "Instagram",
    aspect: "4:5",
    aspectRatio: [4, 5],
    duration: "N/A",
    output: "images",
    icon: LayoutGrid,
    description: "2–10 swipeable image slides",
  },
  {
    id: "tiktok_slideshow",
    label: "TikTok Slideshow",
    platform: "TikTok",
    aspect: "9:16",
    aspectRatio: [9, 16],
    duration: "N/A",
    output: "images",
    icon: Smartphone,
    description: "Vertical image slideshow for TikTok",
  },
  {
    id: "yt_long",
    label: "YouTube Video",
    platform: "YouTube",
    aspect: "16:9",
    aspectRatio: [16, 9],
    duration: "1–5 min",
    output: "video",
    icon: Monitor,
    description: "Landscape long-form video",
  },
  {
    id: "thumbnail",
    label: "Thumbnail",
    platform: "Any",
    aspect: "16:9",
    aspectRatio: [16, 9],
    duration: "N/A",
    output: "image",
    icon: Image,
    description: "Single hero image / thumbnail",
  },
];

export const DEFAULT_FORMAT = "tiktok";

export function findFormat(id: string): OutputFormat | undefined {
  return OUTPUT_FORMATS.find((f) => f.id === id);
}
