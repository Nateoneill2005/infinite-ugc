/** API client for Drama Studio Flask backend. */

const BASE = (import.meta.env.VITE_API_URL || "") + "/api";

// ── Auth token management ───────────────────────────────────────

let _accessToken: string | null = null;

export function setAccessToken(t: string | null) {
  _accessToken = t;
}
export function getAccessToken() {
  return _accessToken;
}
export function clearAccessToken() {
  _accessToken = null;
}

let _refreshing: Promise<string | null> | null = null;

async function _tryRefresh(): Promise<string | null> {
  if (_refreshing) return _refreshing;
  _refreshing = (async () => {
    try {
      const res = await fetch(`${BASE}/auth/refresh`, {
        method: "POST",
        credentials: "include",
      });
      if (!res.ok) return null;
      const body = await res.json();
      if (body.token) {
        setAccessToken(body.token);
        return body.token as string;
      }
      return null;
    } catch {
      return null;
    } finally {
      _refreshing = null;
    }
  })();
  return _refreshing;
}

// ── Core request function ───────────────────────────────────────

async function request<T>(path: string, opts?: RequestInit): Promise<T> {
  const sid = typeof sessionStorage !== "undefined"
    ? sessionStorage.getItem("ds_session_id") || ""
    : "";
  const { headers: extraHeaders, ...restOpts } = opts ?? {};
  const authHeaders: Record<string, string> = {};
  if (_accessToken) authHeaders["Authorization"] = `Bearer ${_accessToken}`;

  const doFetch = (token?: string | null) =>
    fetch(`${BASE}${path}`, {
      ...restOpts,
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(sid ? { "X-Session-Id": sid } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : authHeaders),
        ...(extraHeaders as Record<string, string>),
      },
    });

  let res = await doFetch();

  // Auto-refresh on 401
  if (res.status === 401 && _accessToken) {
    const newToken = await _tryRefresh();
    if (newToken) {
      res = await doFetch(newToken);
    } else {
      clearAccessToken();
      window.dispatchEvent(new CustomEvent("ds:auth:expired"));
      throw new Error("Session expired");
    }
  }

  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }));
    throw new Error(err.error ?? res.statusText);
  }
  return res.json();
}

// ── Characters ──────────────────────────────────────────────────

export interface Character {
  id: number;
  name: string;
  description: string | null;
  reference_image_path: string | null;
  voice_id: string | null;
  cantina_url: string | null;
  created_at: number;
}

export const characters = {
  list: () => request<Character[]>("/characters"),
  create: (data: FormData) =>
    fetch(`${BASE}/characters`, { method: "POST", body: data }).then((r) =>
      r.json()
    ),
  fromCantina: (url: string) =>
    request<Character>("/characters/from_cantina", {
      method: "POST",
      body: JSON.stringify({ url }),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/characters/${id}`, { method: "DELETE" }),
};

// ── Clones (person clones: face refs + voice) ──────────────────

export interface CloneAsset {
  id: number;
  clone_id: number;
  asset_type: "face" | "voice";
  file_path: string;
  created_at: number;
}

export interface Clone {
  id: number;
  name: string;
  style_notes: string | null;
  voice_id: string | null;
  assets: CloneAsset[];
  created_at: number;
}

export const clones = {
  list: () => request<Clone[]>("/clones"),
  get: (id: number) => request<Clone>(`/clones/${id}`),
  create: (data: FormData) =>
    fetch(`${BASE}/clones`, { method: "POST", body: data }).then((r) =>
      r.json() as Promise<Clone>,
    ),
  addAssets: (id: number, data: FormData) =>
    fetch(`${BASE}/clones/${id}/assets`, { method: "POST", body: data }).then(
      (r) => r.json() as Promise<Clone>,
    ),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/clones/${id}`, { method: "DELETE" }),
  deleteAsset: (assetId: number) =>
    request<{ ok: boolean }>(`/clones/assets/${assetId}`, {
      method: "DELETE",
    }),
  assetUrl: (cloneId: number, assetId: number) =>
    `${BASE}/clones/${cloneId}/assets/${assetId}/file`,
};

// ── Episodes ────────────────────────────────────────────────────

export interface Episode {
  id: number;
  title: string;
  config_json: string;
  config: Record<string, unknown>;
  status: string;
  output_path: string | null;
  series_id: number | null;
  created_at: number;
}

export interface Job {
  id: number;
  episode_id: number;
  stage: string;
  status: string;
  log: string;
  updated_at: number;
}

export interface Scene {
  image_prompt: string;
  motion_prompt: string;
  duration: number;
  reference_image?: string;
}

export interface CostItem {
  id: number;
  episode_id: number;
  provider: string;
  item: string;
  units: number;
  unit_label: string;
  cost_usd: number;
  created_at: number;
}

export const episodes = {
  list: () => request<Episode[]>("/episodes"),
  get: (id: number) => request<Episode & { jobs: Job[] }>(`/episodes/${id}`),
  create: (title: string, config: Record<string, unknown>) =>
    request<{ id: number }>("/episodes", {
      method: "POST",
      body: JSON.stringify({ title, config }),
    }),
  generate: (id: number) =>
    request<{ ok: boolean }>(`/episodes/${id}/generate`, { method: "POST" }),
  cancel: (id: number) =>
    request<{ ok: boolean }>(`/episodes/${id}/cancel`, { method: "POST" }),
  retryFromStage: (id: number, stage: string) =>
    request<{ ok: boolean; stage: string }>(
      `/episodes/${id}/retry_from_stage`,
      { method: "POST", body: JSON.stringify({ stage }) },
    ),
  costs: (id: number) =>
    request<{ items: CostItem[]; total: number; by_provider: Record<string, number> }>(
      `/episodes/${id}/costs`
    ),
  update: (id: number, data: { title?: string; config?: Record<string, unknown> }) =>
    request<{ ok: boolean }>(`/episodes/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  duplicate: (id: number, title?: string) =>
    request<{ id: number; title: string }>(`/episodes/${id}/duplicate`, {
      method: "POST",
      body: JSON.stringify(title ? { title } : {}),
    }),
  outputUrl: (id: number) => `${BASE}/episodes/${id}/output`,
  streamUrl: (id: number) => `${BASE}/episodes/${id}/stream`,
};

// ── Script Generation ───────────────────────────────────────────

export interface ScriptResult {
  episode_id: number;
  title: string;
  config: Record<string, unknown>;
  generating: boolean;
}

export const scripts = {
  generate: (
    concept: string,
    characters?: string[],
    autoGenerate = false,
    extra?: Record<string, unknown>,
  ) =>
    request<ScriptResult>("/generate_script", {
      method: "POST",
      body: JSON.stringify({
        concept,
        characters,
        auto_generate: autoGenerate,
        ...extra,
      }),
    }),
};

// ── Templates ───────────────────────────────────────────────────

export interface Template {
  id: string;
  name: string;
  description: string;
  slots: Record<string, string>;
  target_seconds: number[];
}

export const templates = {
  list: () => request<Template[]>("/templates"),
  apply: (
    templateId: string,
    charIds: Record<number, number>,
    title: string,
    targetSeconds: number
  ) =>
    request<{ id: number; config: Record<string, unknown> }>(
      `/templates/${templateId}/apply`,
      {
        method: "POST",
        body: JSON.stringify({
          char_ids: charIds,
          title,
          target_seconds: targetSeconds,
        }),
      }
    ),
};

// ── Series ──────────────────────────────────────────────────────

export interface Series {
  id: number;
  name: string;
  description: string;
  slot1_char_id: number | null;
  slot2_char_id: number | null;
  slot3_char_id: number | null;
  slot4_char_id: number | null;
  episode_count: number;
  created_at: number;
}

export const series = {
  list: () => request<Series[]>("/series"),
  create: (name: string, description: string, slots: Record<number, number>) =>
    request<{ id: number }>("/series", {
      method: "POST",
      body: JSON.stringify({ name, description, slots }),
    }),
  episodes: (id: number) => request<Episode[]>(`/series/${id}/episodes`),
  autoEpisode: (id: number, targetSeconds = 20) =>
    request<{ episode_id: number; title: string }>(
      `/series/${id}/auto_episode`,
      {
        method: "POST",
        body: JSON.stringify({ target_seconds: targetSeconds }),
      }
    ),
};

// ── Workflows (user-saved presets) ──────────────────────────────

export interface Workflow {
  id: number;
  name: string;
  description: string | null;
  studio: string;
  preset_id: string | null;
  config_json: string;
  config: Record<string, unknown>;
  thumbnail_path: string | null;
  use_count: number;
  created_at: number;
  updated_at: number;
}

export const workflows = {
  list: (studio?: string) =>
    request<Workflow[]>(`/workflows${studio ? `?studio=${studio}` : ""}`),
  get: (id: number) => request<Workflow>(`/workflows/${id}`),
  create: (data: {
    name: string;
    studio: string;
    config: Record<string, unknown>;
    description?: string;
    preset_id?: string;
  }) =>
    request<Workflow>("/workflows", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (
    id: number,
    data: Partial<{
      name: string;
      description: string;
      config: Record<string, unknown>;
      preset_id: string;
    }>,
  ) =>
    request<Workflow>(`/workflows/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/workflows/${id}`, { method: "DELETE" }),
  fromEpisode: (eid: number, name?: string, studio?: string) =>
    request<Workflow>(`/workflows/from_episode/${eid}`, {
      method: "POST",
      body: JSON.stringify({ name, studio }),
    }),
  run: (
    id: number,
    opts: { concept?: string; title?: string; auto_generate?: boolean } = {},
  ) =>
    request<{ episode_id: number; title: string }>(
      `/workflows/${id}/run`,
      { method: "POST", body: JSON.stringify(opts) },
    ),
};

// ── Brand Kits ──────────────────────────────────────────────────

export interface BrandKit {
  id: number;
  name: string;
  description?: string | null;
  colors: string[];
  fonts: string[];
  voice_traits?: string | null;
  tone_of_voice?: string | null;
  target_audience?: string | null;
  do_say?: string | null;
  dont_say?: string | null;
  logo_path?: string | null;
  is_active: number;
  created_at: number;
  updated_at: number;
}

export const brandKits = {
  list: () => request<BrandKit[]>("/brand_kits"),
  active: () => request<BrandKit | Record<string, never>>("/brand_kits/active"),
  get: (id: number) => request<BrandKit>(`/brand_kits/${id}`),
  create: (data: Partial<BrandKit> & { name: string }) =>
    request<BrandKit>("/brand_kits", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (id: number, data: Partial<BrandKit>) =>
    request<BrandKit>(`/brand_kits/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/brand_kits/${id}`, { method: "DELETE" }),
  activate: (id: number) =>
    request<{ ok: boolean; active_id: number }>(`/brand_kits/${id}/activate`, {
      method: "POST",
    }),
};

// ── Prompt Knowledge Base + Hook Variants + Virality ───────────

export interface KbDoc {
  filename: string;
  title: string;
  size_kb: number;
  kind: "training" | "prompt_library";
}

export interface FormatBanks {
  hooks: string[];
  settings: string[];
  activities: string[];
  ctas: string[];
}

/** Format IDs that have parsed slot-fillable banks. */
export type SlotFormat =
  | "phone_reveal"
  | "storytime_drama"
  | "absurd_loop"
  | "meme_reaction";

/** Format IDs that have a 500-prompt library. */
export type LibraryFormat = SlotFormat | "would_you_rather";

export interface HookVariant {
  hook: string;
  score_estimate: number;
}

export interface ViralityScore {
  hook_strength: number;
  visual_quality: number;
  trend_match: number;
  brand_voice: number;
  composite: number;
  suggestion?: string;
}

export const prompts = {
  kb: () => request<KbDoc[]>("/prompts/kb"),
  doc: (filename: string) =>
    request<{ filename: string; content: string }>(
      `/prompts/kb/${encodeURIComponent(filename)}`,
    ),
  formatBanks: (format: SlotFormat) =>
    request<FormatBanks>(`/prompts/format_banks/${format}`),
  library: (format: LibraryFormat, limit = 30) =>
    request<string[]>(`/prompts/library/${format}?limit=${limit}`),
};

export const hooks = {
  variants: (concept: string, opts: { n?: number; studio?: string } = {}) =>
    request<{ variants: HookVariant[] }>("/scripts/hook_variants", {
      method: "POST",
      body: JSON.stringify({ concept, ...opts }),
    }),
};

export const virality = {
  score: (eid: number) =>
    request<ViralityScore>(`/episodes/${eid}/virality_score`, {
      method: "POST",
    }),
  get: (eid: number) =>
    request<ViralityScore>(`/episodes/${eid}/virality_score`),
};

// ── Variants (Composer batch) ──────────────────────────────────

export interface VariantPayload {
  title: string;
  character_id?: number | null;
  clone_id?: number | null;
  character_name?: string | null;
  hook?: string | null;
  body?: string | null;
  cta?: string | null;
  product?: string | null;
  setting?: string | null;
  studio: string;
  model?: string;
  format?: string;
  auto_render?: boolean;
}

export const variants = {
  batch: (items: VariantPayload[]) =>
    request<{
      created: number;
      episode_ids: number[];
      auto_rendering: boolean;
    }>("/variants/batch", {
      method: "POST",
      body: JSON.stringify({ variants: items }),
    }),
};

// ── Settings ────────────────────────────────────────────────────

export const settings = {
  get: () => request<Record<string, string>>("/settings"),
  update: (data: Record<string, string>) =>
    request<{ ok: boolean; settings: Record<string, string> }>("/settings", {
      method: "POST",
      body: JSON.stringify(data),
    }),
};

// ── System ──────────────────────────────────────────────────────

export const system = {
  env: () =>
    request<Record<string, boolean>>("/system/env"),
  costs: () =>
    request<{
      total_usd: number;
      episode_count: number;
      avg_per_episode: number;
      by_provider: { provider: string; cost_usd: number }[];
      recent: CostItem[];
    }>("/costs/summary"),
};

// ── Image Library ──────────────────────────────────────────────

export interface LibraryFolder {
  id: number;
  name: string;
  description: string;
  cover_image_id: number | null;
  image_count: number;
  created_at: number;
}

export interface LibraryImage {
  id: number;
  folder_id: number | null;
  filename: string;
  file_path: string;
  prompt: string;
  width: number;
  height: number;
  source: string;
  episode_id: number | null;
  created_at: number;
}

export const library = {
  listFolders: () => request<LibraryFolder[]>("/library/folders"),
  createFolder: (name: string, description = "") =>
    request<{ id: number }>("/library/folders", {
      method: "POST",
      body: JSON.stringify({ name, description }),
    }),
  deleteFolder: (id: number) =>
    request<{ ok: boolean }>(`/library/folders/${id}`, { method: "DELETE" }),
  listImages: (folderId?: number) =>
    request<LibraryImage[]>(
      `/library/images${folderId != null ? `?folder_id=${folderId}` : ""}`,
    ),
  uploadImages: async (files: File[], folderId?: number) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    if (folderId != null) fd.append("folder_id", String(folderId));
    const res = await fetch(`${BASE}/library/images/upload`, {
      method: "POST",
      body: fd,
    });
    if (!res.ok) throw new Error("Upload failed");
    return res.json() as Promise<{ ids: number[] }>;
  },
  moveImage: (imgId: number, folderId: number | null) =>
    request<{ ok: boolean }>(`/library/images/${imgId}/move`, {
      method: "PUT",
      body: JSON.stringify({ folder_id: folderId }),
    }),
  deleteImage: (imgId: number) =>
    request<{ ok: boolean }>(`/library/images/${imgId}`, { method: "DELETE" }),
  imageUrl: (imgId: number) => `${BASE}/library/images/${imgId}/file`,
  generate: (
    prompts: string[],
    opts?: { folder_id?: number; size?: string; quality?: string },
  ) =>
    request<{
      images: { id?: number; prompt: string; error?: string }[];
    }>("/library/generate", {
      method: "POST",
      body: JSON.stringify({ prompts, ...opts }),
    }),
};

// ── Story Sequences ───────────────────────────────────────────

export interface SequenceBeat {
  id?: number;
  image_id: number | null;
  prompt: string;
  caption: string;
  notes: string;
}

export interface StorySequence {
  id: number;
  name: string;
  description: string;
  folder_id: number | null;
  status: string;
  beat_count: number;
  beats?: SequenceBeat[];
  created_at: number;
}

export const sequences = {
  list: () => request<StorySequence[]>("/sequences"),
  get: (id: number) => request<StorySequence>("/sequences/" + id),
  create: (name: string, description?: string, folder_id?: number) =>
    request<{ id: number }>("/sequences", {
      method: "POST",
      body: JSON.stringify({ name, description, folder_id }),
    }),
  update: (id: number, data: Partial<Pick<StorySequence, "name" | "description" | "status">>) =>
    request<{ ok: boolean }>(`/sequences/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  updateBeats: (id: number, beats: SequenceBeat[]) =>
    request<{ ok: boolean }>(`/sequences/${id}/beats`, {
      method: "PUT",
      body: JSON.stringify({ beats }),
    }),
  generateImages: (id: number) =>
    request<{ generated: number }>(`/sequences/${id}/generate_images`, {
      method: "POST",
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/sequences/${id}`, { method: "DELETE" }),
};

// ── Marketing Angles ──────────────────────────────────────────

export interface AngleSegment {
  name: string;
  description: string;
  pain_points: string[];
  desires: string[];
}

export interface MarketingAngle {
  name: string;
  type: string;
  description: string;
  hooks: string[];
  content_formats: string[];
  example_script: string;
}

export interface AngleAnalysis {
  summary: string;
  target_segments: AngleSegment[];
  angles: MarketingAngle[];
  competitive_positioning: string;
  recommended_content_mix: {
    video_pct: number;
    carousel_pct: number;
    static_pct: number;
  };
}

export interface AngleRecord {
  id: number;
  product_name: string;
  product_description: string;
  target_audience: string;
  analysis: AngleAnalysis;
  created_at: number;
}

export const angles = {
  list: () => request<AngleRecord[]>("/angles"),
  get: (id: number) => request<AngleRecord>(`/angles/${id}`),
  analyze: (product_name: string, product_description?: string, target_audience?: string) =>
    request<{ id: number; analysis: AngleAnalysis }>("/angles/analyze", {
      method: "POST",
      body: JSON.stringify({ product_name, product_description, target_audience }),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/angles/${id}`, { method: "DELETE" }),
};

// ── Client Workspaces ──────────────────────────────────────

export interface ClientWorkspace {
  id: number;
  name: string;
  slug: string;
  logo_url: string | null;
  brand_colors: string | null;
  brand_fonts: string | null;
  brand_voice: string | null;
  website_url: string | null;
  notes: string | null;
  created_at: number;
}

export const clients = {
  list: () => request<ClientWorkspace[]>("/clients"),
  get: (id: number) => request<ClientWorkspace>(`/clients/${id}`),
  create: (data: Partial<ClientWorkspace>) =>
    request<ClientWorkspace>("/clients", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (id: number, data: Partial<ClientWorkspace>) =>
    request<ClientWorkspace>(`/clients/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/clients/${id}`, { method: "DELETE" }),
};

// ── Hook Variants ──────────────────────────────────────────

export interface AdHookVariant {
  type: string;
  hook_text: string;
  full_script: string;
  estimated_ctr: string;
  best_for: string;
}

export interface AdHookRecord {
  id: number;
  client_id: number | null;
  product_name: string;
  original_script: string;
  hooks: AdHookVariant[];
  avatar_configs: unknown[];
  status: string;
  created_at: number;
}

export const adHooks = {
  list: (clientId?: number) =>
    request<AdHookRecord[]>(
      clientId ? `/hooks?client_id=${clientId}` : "/hooks",
    ),
  get: (id: number) => request<AdHookRecord>(`/hooks/${id}`),
  generate: (data: {
    product_name: string;
    script: string;
    num_hooks?: number;
    client_id?: number;
  }) =>
    request<AdHookRecord>("/hooks/generate", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/hooks/${id}`, { method: "DELETE" }),
};

// ── Ad Creatives ───────────────────────────────────────────

export interface AdCreative {
  id: number;
  client_id: number | null;
  hook_variant_id: number | null;
  name: string;
  platform: string;
  format: string;
  caption_style: string;
  video_path: string | null;
  thumbnail_path: string | null;
  script: string | null;
  hook_text: string | null;
  cta_text: string | null;
  status: string;
  meta_ad_id: string | null;
  created_at: number;
}

export interface CreativePerformance {
  id: number;
  creative_id: number;
  platform: string;
  impressions: number;
  clicks: number;
  ctr: number;
  cpa: number;
  roas: number;
  spend: number;
  conversions: number;
  recorded_at: number;
}

export const creatives = {
  list: (clientId?: number) =>
    request<AdCreative[]>(
      clientId ? `/creatives?client_id=${clientId}` : "/creatives",
    ),
  get: (id: number) => request<AdCreative>(`/creatives/${id}`),
  create: (data: Partial<AdCreative>) =>
    request<AdCreative>("/creatives", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (id: number, data: Partial<AdCreative>) =>
    request<AdCreative>(`/creatives/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/creatives/${id}`, { method: "DELETE" }),
  getPerformance: (id: number) =>
    request<CreativePerformance[]>(`/creatives/${id}/performance`),
  upsertPerformance: (id: number, data: Partial<CreativePerformance>) =>
    request<{ id: number; ok: boolean }>(`/creatives/${id}/performance`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
};

// ── URL-to-Ad Pipeline ─────────────────────────────────────

export interface UrlToAdResult {
  product_name: string;
  product_description: string;
  target_audience: string;
  key_benefits: string[];
  pain_points: string[];
  hooks: { type: string; hook_text: string; full_script: string }[];
  suggested_cta: string;
  suggested_platforms: string[];
  competitor_angles: string[];
}

export const urlToAd = {
  analyze: (url: string, clientId?: number) =>
    request<UrlToAdResult>("/url-to-ad", {
      method: "POST",
      body: JSON.stringify({ url, client_id: clientId }),
    }),
};

// ── Video Editor ───────────────────────────────────────────

export interface TimelineClip {
  id: string;
  type: "video" | "image" | "audio" | "text" | "broll";
  src: string;
  start_s: number;
  end_s: number;
  track: number;
  label?: string;
  effects?: Record<string, unknown>;
}

export interface EditorProject {
  id: number;
  client_id: number | null;
  name: string;
  timeline: TimelineClip[];
  resolution_w: number;
  resolution_h: number;
  fps: number;
  duration_s: number;
  output_path: string | null;
  status: string;
  created_at: number;
  updated_at: number;
}

export const editor = {
  list: (clientId?: number) =>
    request<EditorProject[]>(
      clientId ? `/editor/projects?client_id=${clientId}` : "/editor/projects",
    ),
  get: (id: number) => request<EditorProject>(`/editor/projects/${id}`),
  create: (data: Partial<EditorProject>) =>
    request<EditorProject>("/editor/projects", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (id: number, data: Partial<EditorProject>) =>
    request<EditorProject>(`/editor/projects/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/editor/projects/${id}`, { method: "DELETE" }),
};

// ── Export Jobs ─────────────────────────────────────────────

export interface PlatformSpec {
  max_duration_s: number;
  max_file_mb: number;
  formats: string[];
}

export interface ExportJob {
  id: number;
  creative_id: number | null;
  client_id: number | null;
  platform: string;
  format: string;
  aspect_ratio: string;
  max_duration_s: number | null;
  max_file_mb: number | null;
  output_path: string | null;
  status: string;
  error: string | null;
  created_at: number;
}

export const exports = {
  specs: () => request<Record<string, PlatformSpec>>("/export/specs"),
  list: (creativeId?: number) =>
    request<ExportJob[]>(
      creativeId ? `/export/jobs?creative_id=${creativeId}` : "/export/jobs",
    ),
  create: (data: Partial<ExportJob>) =>
    request<ExportJob>("/export/jobs", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  bulk: (creativeIds: number[], platforms: string[]) =>
    request<ExportJob[]>("/export/bulk", {
      method: "POST",
      body: JSON.stringify({ creative_ids: creativeIds, platforms }),
    }),
};

// ── Team & Approvals ───────────────────────────────────────

export interface TeamMember {
  id: number;
  name: string;
  email: string;
  role: string;
  avatar_url: string | null;
  active: number;
  created_at: number;
}

export interface ApprovalRequest {
  id: number;
  creative_id: number;
  requester_id: number | null;
  reviewer_id: number | null;
  status: string;
  note: string | null;
  decision_note: string | null;
  created_at: number;
  decided_at: number | null;
}

export const team = {
  list: () => request<TeamMember[]>("/team"),
  create: (data: { name: string; email: string; role?: string }) =>
    request<TeamMember>("/team", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (id: number, data: Partial<TeamMember>) =>
    request<TeamMember>(`/team/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/team/${id}`, { method: "DELETE" }),
};

export const approvals = {
  list: (status?: string) =>
    request<ApprovalRequest[]>(
      status ? `/approvals?status=${status}` : "/approvals",
    ),
  create: (data: {
    creative_id: number;
    requester_id?: number;
    reviewer_id?: number;
    note?: string;
  }) =>
    request<ApprovalRequest>("/approvals", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  decide: (id: number, status: string, decision_note?: string) =>
    request<ApprovalRequest>(`/approvals/${id}`, {
      method: "PUT",
      body: JSON.stringify({ status, decision_note }),
    }),
};

// ── Product Interactions ───────────────────────────────────

export interface ProductInteraction {
  id: number;
  client_id: number | null;
  product_name: string;
  product_ref_image: string | null;
  avatar_ref_image: string | null;
  interaction_type: string;
  prompt_override: string | null;
  output_video: string | null;
  output_thumbnail: string | null;
  status: string;
  created_at: number;
}

export const productInteractions = {
  list: (clientId?: number) =>
    request<ProductInteraction[]>(
      clientId
        ? `/product-interactions?client_id=${clientId}`
        : "/product-interactions",
    ),
  create: (data: Partial<ProductInteraction>) =>
    request<ProductInteraction>("/product-interactions", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (id: number, data: Partial<ProductInteraction>) =>
    request<ProductInteraction>(`/product-interactions/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  generate: (id: number) =>
    request<{
      image_prompt: string;
      video_prompt: string;
      duration_s: number;
    }>(`/product-interactions/${id}/generate`, { method: "POST" }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/product-interactions/${id}`, {
      method: "DELETE",
    }),
};

// ── Competitor Ads ─────────────────────────────────────────

export interface CompetitorAd {
  id: number;
  client_id: number | null;
  competitor_name: string;
  platform: string;
  ad_url: string | null;
  hook_text: string | null;
  script_text: string | null;
  media_type: string;
  cta_text: string | null;
  duration_s: number | null;
  estimated_spend: string | null;
  analysis: Record<string, unknown>;
  thumbnail_path: string | null;
  scraped_at: number;
}

export const competitorAds = {
  list: (clientId?: number) =>
    request<CompetitorAd[]>(
      clientId
        ? `/competitor-ads?client_id=${clientId}`
        : "/competitor-ads",
    ),
  create: (data: Partial<CompetitorAd>) =>
    request<CompetitorAd>("/competitor-ads", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  analyze: (data: {
    competitor_name: string;
    ad_url?: string;
    hook_text?: string;
    script_text?: string;
    client_id?: number;
  }) =>
    request<CompetitorAd>("/competitor-ads/analyze", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/competitor-ads/${id}`, { method: "DELETE" }),
};

// ── White Label ────────────────────────────────────────────

export interface WhiteLabelConfig {
  id: number;
  client_id: number;
  brand_name: string;
  logo_url: string | null;
  primary_color: string;
  secondary_color: string;
  custom_domain: string | null;
  billing_plan: string;
  billing_amount: number;
  billing_currency: string;
  billing_interval: string;
  features: Record<string, boolean>;
  active: number;
  created_at: number;
}

export const whiteLabel = {
  get: (clientId: number) =>
    request<WhiteLabelConfig>(`/clients/${clientId}/white-label`),
  upsert: (clientId: number, data: Partial<WhiteLabelConfig>) =>
    request<WhiteLabelConfig>(`/clients/${clientId}/white-label`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
};

// ── Dubbing ────────────────────────────────────────────────

export interface DubbingJob {
  id: number;
  creative_id: number | null;
  source_lang: string;
  target_lang: string;
  voice_id: string | null;
  input_video: string | null;
  output_video: string | null;
  transcript: string | null;
  translated_text: string | null;
  status: string;
  error: string | null;
  created_at: number;
}

export const dubbing = {
  languages: () => request<Record<string, string>>("/dubbing/languages"),
  list: (creativeId?: number) =>
    request<DubbingJob[]>(
      creativeId
        ? `/dubbing/jobs?creative_id=${creativeId}`
        : "/dubbing/jobs",
    ),
  create: (data: {
    creative_id?: number;
    target_lang: string;
    source_lang?: string;
    voice_id?: string;
    input_video?: string;
  }) =>
    request<DubbingJob>("/dubbing/jobs", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  translate: (id: number) =>
    request<DubbingJob>(`/dubbing/jobs/${id}/translate`, { method: "POST" }),
  update: (id: number, data: Partial<DubbingJob>) =>
    request<DubbingJob>(`/dubbing/jobs/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/dubbing/jobs/${id}`, { method: "DELETE" }),
};

// ── Analytics ──────────────────────────────────────────────

export interface AnalyticsOverview {
  total_events: number;
  unique_sessions: number;
  page_views: number;
  actions: number;
  api_calls: number;
  avg_page_duration_ms: number;
  period_days: number;
}

export interface AnalyticsDayRow {
  day: string;
  events: number;
  sessions: number;
  views: number;
  actions: number;
}

export interface AnalyticsPageRow {
  page: string;
  views: number;
  unique_sessions: number;
  avg_duration_ms: number;
}

export interface AnalyticsFeatureRow {
  feature: string;
  event_name: string;
  count: number;
  unique_sessions: number;
}

export interface AnalyticsActionRow {
  event_name: string;
  event_type: string;
  count: number;
  unique_sessions: number;
}

export interface AnalyticsSession {
  session_id: string;
  started_at: number;
  last_event_at: number;
  event_count: number;
  pages_visited: number;
  actions: number;
}

export interface AnalyticsEvent {
  id: number;
  session_id: string;
  event_type: string;
  event_name: string;
  page: string;
  feature: string;
  metadata: Record<string, unknown>;
  duration_ms: number;
  created_at: number;
}

export interface AnalyticsHeatmapRow {
  dow: number;
  hour: number;
  count: number;
}

export const analytics = {
  track: (events: Array<{
    session_id: string;
    event_type: string;
    event_name: string;
    page?: string;
    feature?: string;
    metadata?: Record<string, unknown>;
    duration_ms?: number;
  }>) =>
    request<{ ok: boolean; count: number }>("/analytics/events", {
      method: "POST",
      body: JSON.stringify({ events }),
    }),

  overview: (days = 30) =>
    request<AnalyticsOverview>(`/analytics/overview?days=${days}`),

  byDay: (days = 30) =>
    request<AnalyticsDayRow[]>(`/analytics/by-day?days=${days}`),

  topPages: (days = 30) =>
    request<AnalyticsPageRow[]>(`/analytics/top-pages?days=${days}`),

  topFeatures: (days = 30) =>
    request<AnalyticsFeatureRow[]>(`/analytics/top-features?days=${days}`),

  topActions: (days = 30) =>
    request<AnalyticsActionRow[]>(`/analytics/top-actions?days=${days}`),

  sessions: (days = 7, limit = 50) =>
    request<AnalyticsSession[]>(`/analytics/sessions?days=${days}&limit=${limit}`),

  sessionTimeline: (sessionId: string) =>
    request<AnalyticsEvent[]>(`/analytics/sessions/${sessionId}`),

  heatmap: (days = 30) =>
    request<AnalyticsHeatmapRow[]>(`/analytics/heatmap?days=${days}`),

  recent: (limit = 100) =>
    request<AnalyticsEvent[]>(`/analytics/recent?limit=${limit}`),
};


// ── Auth ────────────────────────────────────────────────────────

export interface AuthUser {
  id: number;
  email: string;
  name: string;
  plan: string;
  created_at: number;
}

export interface AuthResponse {
  token: string;
  user: AuthUser;
}

export const authApi = {
  register: (email: string, password: string, name = "") =>
    request<AuthResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, name }),
    }),

  login: (email: string, password: string) =>
    request<AuthResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  refresh: () => _tryRefresh(),

  me: () => request<AuthUser>("/auth/me"),

  logout: () =>
    request<{ ok: boolean }>("/auth/logout", { method: "POST" }),
};

// ── Pipelines (visual pipeline builder) ─────────────────────────

export interface SavedPipeline {
  id: number;
  name: string;
  description: string;
  graph: { nodes: unknown[]; edges: unknown[] };
  is_template: number;
  created_at: number;
  updated_at: number;
}

export interface PipelineRun {
  id: number;
  pipeline_id: number;
  status: string;
  progress: Record<string, unknown>;
  result: Record<string, unknown>;
  error: string | null;
  started_at: number | null;
  finished_at: number | null;
  created_at: number;
}

export const pipelinesApi = {
  list: (templates?: boolean) =>
    request<SavedPipeline[]>(
      `/pipelines${templates ? "?templates=1" : ""}`,
    ),

  get: (id: number) => request<SavedPipeline>(`/pipelines/${id}`),

  create: (data: {
    name: string;
    graph: Record<string, unknown>;
    description?: string;
  }) =>
    request<SavedPipeline>("/pipelines", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  update: (
    id: number,
    data: {
      name?: string;
      graph?: Record<string, unknown>;
      description?: string;
    },
  ) =>
    request<SavedPipeline>(`/pipelines/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),

  delete: (id: number) =>
    request<{ ok: boolean }>(`/pipelines/${id}`, { method: "DELETE" }),

  runAdhoc: (graph: Record<string, unknown>, name?: string) => {
    const token =
      typeof _accessToken === "string" ? _accessToken : "";
    const sid =
      typeof sessionStorage !== "undefined"
        ? sessionStorage.getItem("ds_session_id") || ""
        : "";
    return fetch(`${BASE}/pipelines/run_adhoc`, {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(sid ? { "X-Session-Id": sid } : {}),
      },
      body: JSON.stringify({ graph, name }),
    });
  },

  runSaved: (id: number) => {
    const token =
      typeof _accessToken === "string" ? _accessToken : "";
    const sid =
      typeof sessionStorage !== "undefined"
        ? sessionStorage.getItem("ds_session_id") || ""
        : "";
    return fetch(`${BASE}/pipelines/${id}/run`, {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(sid ? { "X-Session-Id": sid } : {}),
      },
    });
  },

  getRun: (runId: number) =>
    request<PipelineRun>(`/pipeline_runs/${runId}`),

  listRuns: (pipelineId: number) =>
    request<PipelineRun[]>(`/pipelines/${pipelineId}/runs`),
};

// ── UGC Studio (ASK / PLAN / BUILD) ─────────────────────────────

export interface IdeaMessage {
  role: "user" | "assistant";
  content: string;
}

export interface StoryboardSection {
  id: string;
  order: number;
  label: string;
  script: string;
  image_prompt: string;
  motion_prompt: string;
  duration_s: number;
  image_url?: string | null;
  status: "pending" | "generating" | "done" | "failed";
}

export interface VideoPlan {
  id: string;
  title: string;
  hook: string;
  angle: string;
  target_seconds: number;
  sections: StoryboardSection[];
  avatar_style: string;
  status: "draft" | "generating" | "done" | "failed";
}

export interface VideoIdea {
  id: string;
  title: string;
  hook: string;
  angle: string;
  description: string;
}

export interface BatchJob {
  id: number;
  name: string;
  ideas: VideoIdea[];
  variations_per_idea: number;
  status: string;
  progress: Record<string, unknown>;
  created_at: number;
}

export const ugcStudio = {
  chat: (messages: IdeaMessage[], context?: Record<string, unknown>) =>
    request<{ reply: string; ideas?: VideoIdea[] }>("/ugc_studio/chat", {
      method: "POST",
      body: JSON.stringify({ messages, context }),
    }),

  generateIdeas: (
    prompt: string,
    count?: number,
    niche?: string,
  ) =>
    request<{ ideas: VideoIdea[] }>("/ugc_studio/ideas", {
      method: "POST",
      body: JSON.stringify({ prompt, count: count ?? 5, niche }),
    }),

  createPlan: (idea: VideoIdea, opts?: {
    num_sections?: number;
    avatar_style?: string;
    duration_s?: number;
  }) =>
    request<VideoPlan>("/ugc_studio/plan", {
      method: "POST",
      body: JSON.stringify({ idea, ...opts }),
    }),

  regenerateSection: (planId: string, sectionId: string) =>
    request<StoryboardSection>(`/ugc_studio/plan/${planId}/section/${sectionId}/regen`, {
      method: "POST",
    }),

  buildVideo: (plan: VideoPlan) => {
    const token = typeof _accessToken === "string" ? _accessToken : "";
    const sid = typeof sessionStorage !== "undefined"
      ? sessionStorage.getItem("ds_session_id") || "" : "";
    return fetch(`${BASE}/ugc_studio/build`, {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(sid ? { "X-Session-Id": sid } : {}),
      },
      body: JSON.stringify({ plan }),
    });
  },

  quickBuild: (concept: string, opts?: {
    avatar_style?: string;
    duration_s?: number;
    num_sections?: number;
  }) => {
    const token = typeof _accessToken === "string" ? _accessToken : "";
    const sid = typeof sessionStorage !== "undefined"
      ? sessionStorage.getItem("ds_session_id") || "" : "";
    return fetch(`${BASE}/ugc_studio/quick_build`, {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(sid ? { "X-Session-Id": sid } : {}),
      },
      body: JSON.stringify({ concept, ...opts }),
    });
  },

  batchCreate: (data: {
    ideas: VideoIdea[];
    variations_per_idea: number;
    avatar_style?: string;
  }) =>
    request<BatchJob>("/ugc_studio/batch", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  batchStatus: (batchId: number) =>
    request<BatchJob>(`/ugc_studio/batch/${batchId}`),

  listBatches: () =>
    request<BatchJob[]>("/ugc_studio/batches"),

  score: (data: {
    hook: string;
    script?: string;
    angle?: string;
    style?: string;
    niche?: string;
    target_platform?: string;
    threshold?: number;
  }) =>
    request<ViralityScore>("/ugc_studio/score", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  scoreBatch: (
    items: Array<{ hook: string; script?: string; angle?: string; style?: string }>,
    threshold?: number,
  ) =>
    request<ViralityBatchResult>("/ugc_studio/score_batch", {
      method: "POST",
      body: JSON.stringify({ items, threshold }),
    }),
};

export interface ViralityScore {
  hook_score: number;
  trend_score: number;
  retention_score: number;
  brand_score: number;
  total_score: number;
  verdict: "auto_approve" | "review" | "rework";
  top_strength: string;
  suggestions: string[];
}

export interface ViralityBatchResult {
  results: Array<ViralityScore & { rank: number; idx: number; suggestion: string }>;
  auto_approved: number;
  needs_review: number;
}

// ── Avatar Generation (GPT-Image-2) ─────────────────────────────

export interface AvatarSpec {
  name?: string;
  gender: string;
  age_range: string;
  ethnicity: string;
  setting: string;
  vibe: string;
}

export interface GeneratedAvatar {
  id: string;
  name: string;
  url: string;
  prompt_used?: string;
  gender: string;
  age_range: string;
  ethnicity: string;
  setting: string;
  vibe: string;
  status?: string;
  error?: string;
}

// ── Ad Spy (Competitor Ad Intelligence) ──────────────────────────

export interface SpyAd {
  id: string;
  advertiser: string;
  platform: "meta" | "tiktok" | "google" | "youtube";
  headline: string;
  body_text: string;
  media_url?: string;
  media_type: "video" | "image" | "carousel";
  cta: string;
  days_running: number;
  start_date: string;
  estimated_spend?: string;
  landing_page?: string;
  hook_analysis?: string;
  structure_analysis?: string;
  recreation_prompt?: string;
}

export interface AdSpySearchParams {
  competitor: string;
  platform?: "meta" | "tiktok" | "google" | "all";
  min_days_running?: number;
  media_type?: "video" | "image" | "all";
  limit?: number;
}

export interface AdSpyAnalysis {
  hook: string;
  structure: string;
  cta_type: string;
  visual_style: string;
  emotional_driver: string;
  recreation_prompt: string;
}

export const adSpy = {
  search: (params: AdSpySearchParams) =>
    request<{ ads: SpyAd[]; total: number }>("/ad_spy/search", {
      method: "POST",
      body: JSON.stringify(params),
    }),

  analyze: (adId: string) =>
    request<{ ad: SpyAd; analysis: AdSpyAnalysis }>("/ad_spy/analyze", {
      method: "POST",
      body: JSON.stringify({ ad_id: adId }),
    }),

  recreate: (adId: string, opts: { brand_name: string; product: string; style?: string }) =>
    request<{ concept: string; hook: string; sections: { script: string; visual: string }[] }>("/ad_spy/recreate", {
      method: "POST",
      body: JSON.stringify({ ad_id: adId, ...opts }),
    }),
};

export const avatars = {
  generate: (spec: AvatarSpec) =>
    request<GeneratedAvatar>("/avatars/generate", {
      method: "POST",
      body: JSON.stringify(spec),
    }),

  generateBatch: (specs: AvatarSpec[]) =>
    request<{ avatars: GeneratedAvatar[]; total: number; success: number }>(
      "/avatars/generate_batch",
      { method: "POST", body: JSON.stringify({ avatars: specs }) },
    ),

  listGenerated: () =>
    request<{ id: string; url: string; filename: string }[]>("/avatars/generated"),
};
