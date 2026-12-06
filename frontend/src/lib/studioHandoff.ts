/** Cross-page handoff into UGC Studio Build concept field. */

import type { StoryboardSection, VideoPlan } from "@/lib/api";
import { UGC_VIDEO_ASPECT_RATIO } from "@/lib/api";

export const STUDIO_BUILD_PATH = "/studio?mode=build";
export const STUDIO_YAPPER_BUILD_PATH = "/studio?mode=build&template=yapper";

export const STUDIO_CONCEPT_STORAGE_KEY = "ds_studio_concept";
export const SWIPE_DRAFT_STORAGE_KEY = "ds_swipe_draft";
const STUDIO_SEEDANCE_STYLE_KEY = "ds_studio_seedance_style_id";
const POST_AUTH_STUDIO_KEY = "ds_post_auth_studio";
const POST_AUTH_GET_STARTED_KEY = "ds_post_auth_get_started";

/** Set after login/signup so the shell can land users on Studio Build once. */
export function markPostAuthStudioRedirect(): void {
  try {
    sessionStorage.setItem(POST_AUTH_STUDIO_KEY, "1");
  } catch {
    /* private mode */
  }
}

/** Set after signup only — routes new accounts through /get-started conversion. */
export function markPostAuthConversionFlow(): void {
  try {
    sessionStorage.setItem(POST_AUTH_GET_STARTED_KEY, "1");
  } catch {
    /* private mode */
  }
}

/** Clear a stale studio handoff (e.g. before entering signup wizard). */
export function clearPostAuthStudioRedirect(): void {
  try {
    sessionStorage.removeItem(POST_AUTH_STUDIO_KEY);
  } catch {
    /* private mode */
  }
}

/** One-shot: user should see post-signup conversion flow (/get-started). */
export function consumePostAuthGetStarted(): boolean {
  try {
    const v = sessionStorage.getItem(POST_AUTH_GET_STARTED_KEY);
    if (v) sessionStorage.removeItem(POST_AUTH_GET_STARTED_KEY);
    return v === "1";
  } catch {
    return false;
  }
}

export function signupConversionStorageKey(userId: number): string {
  return `ds_signup_conversion_done_${userId}`;
}

export function isSignupConversionDone(userId: number): boolean {
  try {
    return localStorage.getItem(signupConversionStorageKey(userId)) === "1";
  } catch {
    return false;
  }
}

export function markSignupConversionDone(userId: number): void {
  try {
    localStorage.setItem(signupConversionStorageKey(userId), "1");
  } catch {
    /* private mode */
  }
}

export function consumePostAuthStudioRedirect(): boolean {
  try {
    const v = sessionStorage.getItem(POST_AUTH_STUDIO_KEY);
    if (v) sessionStorage.removeItem(POST_AUTH_STUDIO_KEY);
    return v === "1";
  } catch {
    return false;
  }
}

export function openCommandPalette(): void {
  window.dispatchEvent(new CustomEvent("ds:command-palette:toggle"));
}

export function saveStudioConcept(text: string): void {
  const t = (text || "").trim();
  if (!t) return;
  try {
    sessionStorage.setItem(STUDIO_CONCEPT_STORAGE_KEY, t);
  } catch {
    /* quota / private mode */
  }
}

/** Read and remove pending concept (one-shot). */
export function consumeStudioConcept(): string | null {
  try {
    const raw = sessionStorage.getItem(STUDIO_CONCEPT_STORAGE_KEY);
    if (raw) sessionStorage.removeItem(STUDIO_CONCEPT_STORAGE_KEY);
    return raw?.trim() || null;
  } catch {
    return null;
  }
}

export type SwipeDraftHandoff = {
  hook?: string;
  caption?: string;
  author?: string;
  views?: number | string;
  why_it_works?: string;
  platform?: string;
  angle?: string;
  script?: string;
};

/** Read swipe-file draft saved by Content Scraper (one-shot). */
export function consumeSwipeDraft(): SwipeDraftHandoff | null {
  try {
    const raw = sessionStorage.getItem(SWIPE_DRAFT_STORAGE_KEY);
    if (!raw) return null;
    sessionStorage.removeItem(SWIPE_DRAFT_STORAGE_KEY);
    const parsed = JSON.parse(raw) as SwipeDraftHandoff;
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

/** Build a rich Studio concept from swipe metadata (hook + angle + why it works). */
export function conceptFromSwipeDraft(draft: SwipeDraftHandoff): string {
  const parts = [
    (draft.hook || "").trim(),
    (draft.angle || "").trim(),
    (draft.script || draft.caption || "").trim(),
    draft.why_it_works ? `Why it works: ${draft.why_it_works}` : "",
    draft.platform ? `Platform: ${draft.platform}` : "",
  ].filter(Boolean);
  return parts.join("\n\n").trim();
}

/** One-shot handoff of a user/builtin Seedance style id into Studio Build. */
export function saveStudioSeedanceStyleId(styleId: string): void {
  const id = (styleId || "").trim();
  if (!id) return;
  try {
    sessionStorage.setItem(STUDIO_SEEDANCE_STYLE_KEY, id);
  } catch {
    /* quota / private mode */
  }
}

export function consumeStudioSeedanceStyleId(): string | null {
  try {
    const raw = sessionStorage.getItem(STUDIO_SEEDANCE_STYLE_KEY);
    if (raw) sessionStorage.removeItem(STUDIO_SEEDANCE_STYLE_KEY);
    return raw?.trim() || null;
  } catch {
    return null;
  }
}

export function isFullSeedancePrompt(text: string): boolean {
  const t = (text || "").trim().toLowerCase();
  return t.startsWith("vertical 9:16") || t.includes("realism guardrails:");
}

function motionPromptFromSection(section: {
  motion_prompt?: string;
  script?: string;
}): string {
  const motion = (section.motion_prompt || "").trim();
  const script = (section.script || "").trim();
  if (motion && isFullSeedancePrompt(motion)) return motion;
  if (motion && !motion.toLowerCase().startsWith("[motion prompt")) return motion;
  return script;
}

/** Prefer Seedance motion_prompt blocks over dialogue-only script for build/score. */
export function generationTextFromPlan(
  plan: { sections?: { motion_prompt?: string; script?: string }[] } | null | undefined,
  fallbackConcept: string,
): string {
  if (!plan?.sections?.length) return (fallbackConcept || "").trim();
  const parts = plan.sections.map((s) => motionPromptFromSection(s)).filter(Boolean);
  const joined = parts.join("\n\n").trim();
  if (!joined) return (fallbackConcept || "").trim();
  if (parts.some((p) => isFullSeedancePrompt(p)) || isFullSeedancePrompt(joined)) {
    return joined;
  }
  return joined || (fallbackConcept || "").trim();
}

/** Seedance max clip length for UGC multi-clip builds. */
export const SEEDANCE_CLIP_SECONDS = 15;

export function multiClipTargetSeconds(numSections: number): number {
  const n = Math.max(1, numSections);
  return n * SEEDANCE_CLIP_SECONDS;
}

export type CloneReelPrefill = {
  title: string;
  hook: string;
  angle: string;
  concept: string;
  motion_prompt: string;
  target_seconds?: number;
  num_sections?: number;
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

/** Build a multi-clip VideoPlan from clone-reel studio prefill (or legacy single prompt). */
export function buildVideoPlanFromClonePrefill(
  draftId: string,
  prefill: CloneReelPrefill,
): VideoPlan {
  const generationPrompt = (prefill.motion_prompt || prefill.concept || "").trim();
  const prefillSections = prefill.sections?.length ? prefill.sections : null;
  const sectionCount =
    prefillSections?.length ?? Math.max(1, prefill.num_sections ?? 1);
  const targetSeconds =
    prefill.target_seconds ??
    (sectionCount > 1 ? multiClipTargetSeconds(sectionCount) : SEEDANCE_CLIP_SECONDS);
  const perClipSeconds = SEEDANCE_CLIP_SECONDS;

  const sections: StoryboardSection[] = prefillSections
    ? prefillSections.map((sec, i) => ({
        id: `s${i + 1}`,
        order: sec.order ?? i,
        label: sec.label || `Segment ${i + 1}`,
        script: sec.script || "",
        image_prompt: sec.image_prompt || "",
        motion_prompt: (sec.motion_prompt || generationPrompt).trim(),
        duration_s: sec.duration_s ?? perClipSeconds,
        status: "pending" as const,
      }))
    : [
        {
          id: "s1",
          order: 0,
          label: "Segment 1",
          script: prefill.hook || "",
          image_prompt: "",
          motion_prompt: generationPrompt,
          duration_s: perClipSeconds,
          status: "pending" as const,
        },
      ];

  return {
    id: `clone-plan-${draftId}`,
    title: prefill.title || "Cloned reel",
    hook: prefill.hook || "",
    angle: prefill.angle || "clone",
    target_seconds: targetSeconds,
    avatar_style: "ugc_talking_head",
    status: "draft",
    sections,
  };
}

export type UrlToAdPrefill = {
  title: string;
  hook: string;
  angle: string;
  concept?: string;
  motion_prompt?: string;
  avatar_style?: string;
  duration_s?: number;
  num_sections?: number;
  sections?: Array<{
    id?: string;
    order?: number;
    label?: string;
    script?: string;
    image_prompt?: string;
    motion_prompt?: string;
    duration_s?: number;
    status?: string;
  }>;
};

/** Build a multi-clip VideoPlan from URL → Ad studio prefill. */
export function buildVideoPlanFromUrlToAdPrefill(
  draftId: string,
  prefill: UrlToAdPrefill,
  fallbackPrompt = "",
): VideoPlan {
  const generationPrompt = (prefill.motion_prompt || prefill.concept || fallbackPrompt || "").trim();
  const prefillSections = prefill.sections?.length ? prefill.sections : null;
  const sectionCount =
    prefillSections?.length ?? Math.max(1, prefill.num_sections ?? 2);
  const targetSeconds =
    prefill.duration_s ??
    (sectionCount > 1 ? multiClipTargetSeconds(sectionCount) : SEEDANCE_CLIP_SECONDS);
  const perClipSeconds = Math.min(
    SEEDANCE_CLIP_SECONDS,
    Math.max(8, Math.ceil(targetSeconds / sectionCount)),
  );

  const sections: StoryboardSection[] = prefillSections
    ? prefillSections.map((sec, i) => ({
        id: sec.id || `s${i + 1}`,
        order: sec.order ?? i,
        label: sec.label || `Segment ${i + 1}`,
        script: sec.script || prefill.hook || "",
        image_prompt: sec.image_prompt || "",
        motion_prompt: (sec.motion_prompt || (i === 0 ? generationPrompt : "")).trim(),
        duration_s: sec.duration_s ?? perClipSeconds,
        status: (sec.status as "pending") || "pending",
      }))
    : [
        {
          id: "s1",
          order: 0,
          label: "Segment 1",
          script: prefill.hook || "",
          image_prompt: "",
          motion_prompt: generationPrompt,
          duration_s: perClipSeconds,
          status: "pending" as const,
        },
      ];

  return {
    id: `url-ad-plan-${draftId}`,
    title: prefill.title || "URL Ad",
    hook: prefill.hook || "",
    angle: prefill.angle || "product demo",
    target_seconds: targetSeconds,
    avatar_style: prefill.avatar_style || "ugc_talking_head",
    aspect_ratio: UGC_VIDEO_ASPECT_RATIO,
    status: "draft",
    sections,
  };
}

/** Multi-segment URL → Ad: show every clip prompt, not only segment 1. */
export function formatUrlToAdPromptDisplay(
  seedancePrompt: string | undefined,
  sections?: UrlToAdPrefill["sections"],
  numSections?: number,
): string {
  const count = sections?.length ?? numSections ?? 0;
  if (sections && count > 1) {
    return sections
      .map(
        (s, i) =>
          `=== ${s.label || `Segment ${i + 1}`} (${s.duration_s ?? 15}s) ===\n${(s.motion_prompt || "").trim()}`,
      )
      .filter((block) => block.replace(/^=+.*=+\s*/m, "").trim().length > 10)
      .join("\n\n");
  }
  return (seedancePrompt || sections?.[0]?.motion_prompt || "").trim();
}

export function formatCloneReelPromptDisplay(
  seedancePrompt: string | undefined,
  sections?: CloneReelPrefill["sections"],
): string {
  if (sections && sections.length > 1) {
    return sections
      .map(
        (s, i) =>
          `=== ${s.label || `Segment ${i + 1}`} (${s.duration_s ?? 15}s) ===\n${(s.motion_prompt || "").trim()}`,
      )
      .filter((block) => block.trim().length > 10)
      .join("\n\n");
  }
  return (seedancePrompt || sections?.[0]?.motion_prompt || "").trim();
}

export type StudioNavigateHint = {
  path?: string;
  mode?: string;
  message?: string;
  concept?: string;
};

/** Persist concept and build a Studio route (path wins over mode-only). */
export function studioNavigateTarget(hint: StudioNavigateHint): {
  path: string;
  state?: { concept: string };
} {
  const concept = (hint.concept || "").trim();
  if (concept) saveStudioConcept(concept);
  const path =
    hint.path?.trim() ||
    (hint.mode ? `/studio?mode=${encodeURIComponent(hint.mode)}` : "/studio");
  return concept ? { path, state: { concept } } : { path };
}
