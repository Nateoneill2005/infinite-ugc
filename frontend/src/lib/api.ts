/** API client for Drama Studio Flask backend. */

const API_ROOT = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
/** Same-origin `/api` in production (Vercel proxy); full URL optional for local override. */
const BASE = API_ROOT ? `${API_ROOT}/api` : "/api";
/** Direct Railway origin — bypasses Vercel's 120s proxy timeout for long jobs (clone-reel). */
const RAILWAY_API_ORIGIN = (
  (import.meta.env.VITE_RAILWAY_API_URL as string | undefined) ||
  "https://127.0.0.1:8080"
).replace(/\/$/, "");

function longRunningApiBase(): string {
  if (API_ROOT) return `${API_ROOT}/api`;
  return `${RAILWAY_API_ORIGIN}/api`;
}

const ACCESS_TOKEN_KEY = "ds_access_token";
const REFRESH_TOKEN_KEY = "ds_refresh_token";

// ── Auth token management ───────────────────────────────────────

let _accessToken: string | null =
  typeof localStorage !== "undefined"
    ? localStorage.getItem(ACCESS_TOKEN_KEY)
    : null;

export function setAccessToken(t: string | null) {
  _accessToken = t;
  if (t) _sessionExpired = false;
  if (typeof localStorage === "undefined") return;
  if (t) localStorage.setItem(ACCESS_TOKEN_KEY, t);
  else localStorage.removeItem(ACCESS_TOKEN_KEY);
}
export function getAccessToken() {
  if (_accessToken) return _accessToken;
  if (typeof localStorage !== "undefined") {
    _accessToken = localStorage.getItem(ACCESS_TOKEN_KEY);
  }
  return _accessToken;
}

/** Append JWT for browser media tags (video/img/a) that cannot send Authorization. */
export function withAccessToken(url: string): string {
  const t = getAccessToken();
  if (!t) return url;
  const sep = url.includes("?") ? "&" : "?";
  return `${url}${sep}access_token=${encodeURIComponent(t)}`;
}

/** Auth-enabled URL for browser media tags (`<img>`, `<video>`, `<a>`). */
export function apiMediaUrl(url: string): string {
  if (!url) return url;
  if (url.startsWith("blob:") || url.startsWith("data:")) return url;
  if (
    url.startsWith("/api/") ||
    url.startsWith("http://") ||
    url.startsWith("https://")
  ) {
    return withAccessToken(url);
  }
  return url;
}

/** Auth-enabled URL for avatar images (`<img>` cannot send Authorization). */
export function avatarImageUrl(url: string): string {
  if (!url) return url;
  if (url.startsWith("blob:") || url.startsWith("data:")) return url;
  const path = url.startsWith("/api/")
    ? url
    : url.startsWith("http://") || url.startsWith("https://")
      ? url
      : `/api/avatars/img/${url.replace(/^\/+/, "")}`;
  return apiMediaUrl(path);
}

let _sessionExpired = false;

/** True after a failed refresh — blocks further API calls until re-login. */
export function isSessionExpired(): boolean {
  return _sessionExpired;
}

function _markSessionExpired(): void {
  if (_sessionExpired) return;
  _sessionExpired = true;
  clearAccessToken();
  window.dispatchEvent(new CustomEvent("ds:auth:expired"));
}

function _jwtPayload(token: string): { exp?: number; sub?: string } | null {
  try {
    const part = token.split(".")[1];
    if (!part) return null;
    const json = atob(part.replace(/-/g, "+").replace(/_/g, "/"));
    return JSON.parse(json) as { exp?: number; sub?: string };
  } catch {
    return null;
  }
}

/** True if access token is missing or expires within `withinSeconds`. */
export function accessTokenExpiresWithin(withinSeconds = 90): boolean {
  const t = getAccessToken();
  if (!t) return true;
  const p = _jwtPayload(t);
  if (!p?.exp) return true;
  return p.exp * 1000 <= Date.now() + withinSeconds * 1000;
}

/** Refresh access token when near expiry (EventSource cannot send Authorization). */
export async function ensureFreshAccessToken(): Promise<string | null> {
  const t = getAccessToken();
  if (!t) return null;
  if (!accessTokenExpiresWithin(90)) return t;
  const refreshed = await _tryRefresh();
  return refreshed ?? getAccessToken();
}

/** Resolve access JWT from memory/localStorage or silent refresh (for EventSource / media). */
export async function ensureAccessToken(): Promise<string | null> {
  const existing = getAccessToken();
  if (existing) return existing;
  return _tryRefresh();
}
export function clearAccessToken() {
  _accessToken = null;
  if (typeof localStorage !== "undefined") {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
  }
}

function setRefreshToken(t: string | null) {
  if (typeof localStorage === "undefined") return;
  if (t) localStorage.setItem(REFRESH_TOKEN_KEY, t);
  else localStorage.removeItem(REFRESH_TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof localStorage === "undefined") return null;
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

/** True when we might have a server session (avoid anonymous refresh 401 noise). */
export function hasSessionHint(): boolean {
  return Boolean(getAccessToken() || getRefreshToken());
}

let _refreshing: Promise<string | null> | null = null;

async function _tryRefresh(): Promise<string | null> {
  if (_refreshing) return _refreshing;
  _refreshing = (async () => {
    try {
      const storedRefresh = getRefreshToken();
      const res = await fetch(`${BASE}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: storedRefresh
          ? JSON.stringify({ refresh_token: storedRefresh })
          : undefined,
      });
      if (!res.ok) return null;
      const body = await res.json();
      if (body.token) {
        setAccessToken(body.token);
        if (body.refresh_token) setRefreshToken(body.refresh_token);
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

function _storeAuthTokens(data: { token: string; refresh_token?: string }) {
  setAccessToken(data.token);
  if (data.refresh_token) setRefreshToken(data.refresh_token);
}

// ── Core request function ───────────────────────────────────────

function _isPublicAuthPath(path: string): boolean {
  return (
    path === "/auth/login" ||
    path === "/auth/register" ||
    path === "/auth/verify-signup-pin" ||
    path === "/auth/dev-session" ||
    path.startsWith("/auth/forgot-password") ||
    path.startsWith("/auth/reset-password") ||
    path === "/avatars/builtin"
  );
}

async function request<T>(path: string, opts?: RequestInit): Promise<T> {
  if (_sessionExpired && !_isPublicAuthPath(path)) {
    throw new Error("Session expired");
  }
  const sid = typeof sessionStorage !== "undefined"
    ? sessionStorage.getItem("ds_session_id") || ""
    : "";
  const { headers: extraHeaders, ...restOpts } = opts ?? {};
  const authHeaders: Record<string, string> = {};
  const initialToken = getAccessToken();
  if (initialToken) authHeaders["Authorization"] = `Bearer ${initialToken}`;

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

  // Auto-refresh on 401 (also when access token missing but refresh cookie/token exists)
  if (res.status === 401) {
    if (!_isPublicAuthPath(path)) {
      const newToken = await _tryRefresh();
      if (newToken) {
        res = await doFetch(newToken);
      } else if (initialToken || getRefreshToken()) {
        _markSessionExpired();
        throw new Error("Session expired");
      }
    }
  }

  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }));
    const message = err.message || err.error || res.statusText;
    if (res.status === 402 && err.upgrade_required) {
      window.dispatchEvent(
        new CustomEvent("ds:billing:upgrade_required", {
          detail: { message },
        }),
      );
    }
    throw new Error(message);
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
  client_id?: number | null;
  created_at: number;
}

export const characters = {
  list: (clientId?: number) =>
    request<Character[]>(
      clientId ? `/characters?client_id=${clientId}` : "/characters",
    ),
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

export type PublishStatus = "pending_review" | "approved" | "posted";

export interface Episode {
  id: number;
  title: string;
  config_json: string;
  config: Record<string, unknown>;
  status: string;
  output_path: string | null;
  /** Direct Supabase/CDN URL when available (no API proxy). */
  playback_url?: string | null;
  series_id: number | null;
  publish_status?: PublishStatus | null;
  created_at: number;
}

export const UGC_BUILD_ACTIVE_KEY = "ds:ugc-build-active";
export const UGC_BUILD_ACTIVE_EVENT = "ds:ugc-build-active";
export const UGC_BUILD_PROGRESS_KEY = "ds:ugc-build-progress";

export type UgcBuildProgress = {
  building: boolean;
  logs: string[];
  episodeId: number | null;
  concept?: string;
};

export function saveUgcBuildProgress(progress: UgcBuildProgress) {
  try {
    sessionStorage.setItem(UGC_BUILD_PROGRESS_KEY, JSON.stringify(progress));
  } catch {
    /* private mode */
  }
}

export function loadUgcBuildProgress(): UgcBuildProgress | null {
  try {
    const raw = sessionStorage.getItem(UGC_BUILD_PROGRESS_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as UgcBuildProgress;
  } catch {
    return null;
  }
}

export function clearUgcBuildProgress() {
  try {
    sessionStorage.removeItem(UGC_BUILD_PROGRESS_KEY);
  } catch {
    /* private mode */
  }
}

/** Mark an in-flight UGC build so Episodes/Studio keep polling across navigation. */
export function setUgcBuildActive(active: boolean) {
  if (typeof window === "undefined") return;
  if (active) {
    sessionStorage.setItem(UGC_BUILD_ACTIVE_KEY, String(Date.now()));
  } else {
    sessionStorage.removeItem(UGC_BUILD_ACTIVE_KEY);
  }
  window.dispatchEvent(
    new CustomEvent(UGC_BUILD_ACTIVE_EVENT, { detail: { active } }),
  );
}

export function isUgcBuildActive(): boolean {
  if (typeof window === "undefined") return false;
  return sessionStorage.getItem(UGC_BUILD_ACTIVE_KEY) != null;
}

/** Tell Episodes/Dashboard lists to refetch after a build finishes. */
export function notifyEpisodesChanged(episodeId?: number) {
  if (typeof window === "undefined") return;
  window.dispatchEvent(
    new CustomEvent("ds:episodes-changed", { detail: { episodeId } }),
  );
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
  generate: (id: number, opts?: { force_generate?: boolean; client_id?: number }) =>
    request<{ ok: boolean }>(`/episodes/${id}/generate`, {
      method: "POST",
      body: JSON.stringify(opts ?? {}),
    }),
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
  approvePublish: (id: number, status?: PublishStatus) =>
    request<{ ok: boolean; episode_id: number; publish_status: string }>(
      `/episodes/${id}/approve-publish`,
      { method: "POST", body: JSON.stringify(status ? { status } : {}) },
    ),
  approveRender: (id: number) =>
    request<{ ok: boolean; episode_id: number }>(`/episodes/${id}/approve-render`, {
      method: "POST",
    }),
  markRedo: (id: number, needsRedo = true) =>
    request<{ ok: boolean; episode_id: number; needs_redo: boolean }>(
      `/episodes/${id}/mark-redo`,
      { method: "POST", body: JSON.stringify({ needs_redo: needsRedo }) },
    ),
  outputUrl: (id: number) =>
    withAccessToken(`${BASE}/episodes/${id}/output`),
  rawOutputUrl: (id: number) =>
    withAccessToken(`${BASE}/episodes/${id}/raw-output`),
  /** Requires access token in query (EventSource cannot send Authorization). */
  streamUrl: (id: number, token?: string | null) => {
    const base = `${BASE}/episodes/${id}/stream`;
    const t = token ?? getAccessToken();
    if (!t) return base;
    return `${base}?access_token=${encodeURIComponent(t)}`;
  },
  streamUrlFresh: async (id: number) => {
    const t = await ensureFreshAccessToken();
    const base = `${BASE}/episodes/${id}/stream`;
    if (!t) return base;
    return `${base}?access_token=${encodeURIComponent(t)}`;
  },
};

export const publishQueue = {
  list: () =>
    request<{ items: Episode[]; count: number }>("/pending-publish"),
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
  steps: WorkflowStep[];
  canvas?: WorkflowCanvasGraph | null;
  thumbnail_path: string | null;
  use_count: number;
  created_at: number;
  updated_at: number;
}

export interface WorkflowCanvasNode {
  id: string;
  type: string;
  position: { x: number; y: number };
  data?: Record<string, unknown>;
}

export interface WorkflowCanvasGraph {
  nodes: WorkflowCanvasNode[];
  edges: Array<{ id: string; source: string; target: string }>;
  viewport?: { x: number; y: number; zoom: number };
}

export interface WorkflowStep {
  type: "set_field" | "prepend_concept" | "append_concept" | "set_title_prefix";
  field?: string;
  value?: string | number | boolean;
}

export interface WorkflowTemplate {
  id: string;
  name: string;
  description: string;
  studio: string;
  config: Record<string, unknown>;
  steps: WorkflowStep[];
}

export interface WorkflowRun {
  id: number;
  workflow_id: number;
  episode_id: number | null;
  status: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  error: string | null;
  created_at: number;
  finished_at: number | null;
}

export const workflows = {
  list: (studio?: string) =>
    request<Workflow[]>(`/workflows${studio ? `?studio=${studio}` : ""}`),
  get: (id: number) => request<Workflow>(`/workflows/${id}`),
  templates: () => request<WorkflowTemplate[]>("/workflows/templates"),
  create: (data: {
    name: string;
    studio: string;
    config: Record<string, unknown>;
    steps?: WorkflowStep[];
    canvas?: WorkflowCanvasGraph | null;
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
      studio: string;
      config: Record<string, unknown>;
      steps: WorkflowStep[];
      canvas: WorkflowCanvasGraph | null;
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
    request<{ episode_id: number; title: string; workflow_run_id: number }>(
      `/workflows/${id}/run`,
      { method: "POST", body: JSON.stringify(opts) },
    ),
  runs: (id: number, limit = 50) =>
    request<WorkflowRun[]>(`/workflows/${id}/runs?limit=${limit}`),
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

export interface EpisodeViralityScore {
  hook_strength: number;
  retention_score?: number;
  visual_quality: number;
  trend_match: number;
  brand_voice: number;
  composite: number;
  total_score?: number;
  verdict?: "auto_approve" | "review" | "rework";
  suggestion?: string;
}

/** @deprecated Use EpisodeViralityScore or ConceptViralityScore */
export type ViralityScore = EpisodeViralityScore;

export interface ConceptViralityScore {
  hook_score: number;
  trend_score: number;
  retention_score: number;
  brand_score: number;
  total_score: number;
  verdict: "auto_approve" | "review" | "rework";
  top_strength: string;
  suggestions: string[];
}

export function normalizeViralityTotal(
  score: EpisodeViralityScore | ConceptViralityScore | Record<string, unknown> | null | undefined,
): number {
  if (!score) return 0;
  const raw = score as Record<string, unknown>;
  const t = score.total_score ?? raw.composite;
  if (typeof t === "number") return t;
  const hook = Number(raw.hook_score ?? raw.hook_strength ?? 0);
  const retention = Number(score.retention_score ?? 0);
  const trend = Number(raw.trend_score ?? raw.trend_match ?? 0);
  const brand = Number(raw.brand_score ?? raw.brand_voice ?? 0);
  const visual = Number((score as EpisodeViralityScore).visual_quality ?? 0);
  if (raw.hook_strength != null) {
    return Math.round(hook * 0.35 + retention * 0.25 + visual * 0.15 + trend * 0.15 + brand * 0.1);
  }
  return Math.round(hook * 0.35 + retention * 0.3 + trend * 0.2 + brand * 0.15);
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
    request<EpisodeViralityScore>(`/episodes/${eid}/virality_score`, {
      method: "POST",
    }),
  get: (eid: number) =>
    request<EpisodeViralityScore | null>(`/episodes/${eid}/virality_score`),
  ensure: (eid: number) =>
    request<EpisodeViralityScore | { status: string }>(
      `/episodes/${eid}/virality_score/ensure`,
      { method: "POST" },
    ),
};

export interface EpisodeFeedback {
  id: number;
  rating: number;
  comment?: string;
  aspect?: string;
  virality_composite?: number | null;
  created_at: number;
}

export const episodeFeedback = {
  submit: (
    eid: number,
    body: { rating: -1 | 1; comment?: string; aspect?: string },
  ) =>
    request<{ ok: boolean; id: number }>(`/episodes/${eid}/feedback`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  list: (eid: number) => request<EpisodeFeedback[]>(`/episodes/${eid}/feedback`),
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

export type AutonomyMode = "manual" | "hitl" | "autonomous";

export type SettingsResponse = Record<string, string> & {
  effective_autonomy_mode?: AutonomyMode;
  global_autonomy_mode?: AutonomyMode;
  client_autonomy_override?: string;
};

export const settings = {
  get: (clientId?: number) =>
    request<SettingsResponse>(
      clientId ? `/settings?client_id=${clientId}` : "/settings",
    ),
  update: (data: Record<string, string>, clientId?: number) =>
    request<{ ok: boolean; settings: SettingsResponse }>("/settings", {
      method: "POST",
      body: JSON.stringify(
        clientId != null ? { ...data, client_id: String(clientId) } : data,
      ),
    }),
};

// ── System ──────────────────────────────────────────────────────

export interface UserCostsSummary {
  total_usd: number;
  episode_count: number;
  avg_per_episode: number;
  by_provider: { provider: string; cost_usd: number }[];
  recent: CostItem[];
  month_usd?: number;
  limit?: number;
  plan?: string;
  used?: number;
  enterprise_upsell_eligible?: boolean;
  threshold_usd?: number;
  lifetime_spend_usd?: number;
}

export const system = {
  env: () => request<Record<string, boolean>>("/system/env"),
  costs: () => request<UserCostsSummary>("/costs/summary"),
  myCosts: () => request<UserCostsSummary>("/costs/summary"),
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
  videoUrl: (relPath: string) =>
    `${BASE}/library/videos/file?path=${encodeURIComponent(relPath)}`,
  uploadVideos: async (files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    const headers: Record<string, string> = {};
    const token = getAccessToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    const res = await fetch(`${BASE}/library/videos/upload`, {
      method: "POST",
      body: fd,
      headers,
      credentials: "include",
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error((err as { error?: string }).error || "Video upload failed");
    }
    return res.json() as Promise<{
      videos: { path: string; url: string; filename: string }[];
    }>;
  },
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
  carouselPresets: () =>
    request<Record<string, { width: number | null; height: number | null; label: string }>>(
      "/sequences/carousel-presets"
    ),
  exportCarousel: async (id: number, platform = "original"): Promise<Blob> => {
    const token = localStorage.getItem("token");
    const res = await fetch(`${BASE}/sequences/${id}/export`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ platform }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ error: "Export failed" }));
      throw new Error(err.error || "Export failed");
    }
    return res.blob();
  },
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
  config?: {
    competitors?: string[] | string;
    [key: string]: unknown;
  };
  ingest_api_key?: string | null;
  created_at: number;
}

export interface ConfiguredCompetitorTarget {
  client_id: number;
  competitor: string;
  name?: string;
  meta_search_query?: string;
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
  getIngestKey: (id: number) =>
    request<{ ingest_api_key: string; ingest_url: string; docs?: string }>(
      `/clients/${id}/ingest-key`,
    ),
  rotateIngestKey: (id: number) =>
    request<{ ingest_api_key: string }>(`/clients/${id}/ingest-key/rotate`, {
      method: "POST",
    }),
};

// ── Brand research assets (scoped by client_id = brand) ─────

export interface BrandNiche {
  id: number;
  client_id: number;
  name: string;
  tone: string | null;
  content_style: string | null;
  vocabulary: string | null;
  example_hooks: string | null;
  notes: string | null;
  created_at: number;
}

export interface BrandRule {
  id: number;
  client_id: number;
  rule_type: string;
  content: string;
  priority: number;
  active: number;
  created_at: number;
}

export interface GeneratedScript {
  id: number;
  client_id: number;
  scraped_content_id: number | null;
  title: string;
  script_text: string | null;
  hook_text: string | null;
  angle: string | null;
  status: string;
  source: string;
  raw: Record<string, unknown>;
  created_at: number;
}

export interface BrollClip {
  id: number;
  client_id: number;
  title: string;
  file_path: string | null;
  tags: string | null;
  duration_s: number | null;
  status: string;
  created_at: number;
}

export const brandAssets = {
  niches: {
    list: (clientId: number) =>
      request<BrandNiche[]>(`/clients/${clientId}/niches`),
    create: (clientId: number, data: Partial<BrandNiche>) =>
      request<BrandNiche>(`/clients/${clientId}/niches`, {
        method: "POST",
        body: JSON.stringify(data),
      }),
    delete: (clientId: number, id: number) =>
      request<{ ok: boolean }>(`/clients/${clientId}/niches/${id}`, {
        method: "DELETE",
      }),
  },
  rules: {
    list: (clientId: number) =>
      request<BrandRule[]>(`/clients/${clientId}/rules`),
    create: (clientId: number, data: Partial<BrandRule>) =>
      request<BrandRule>(`/clients/${clientId}/rules`, {
        method: "POST",
        body: JSON.stringify(data),
      }),
    delete: (clientId: number, id: number) =>
      request<{ ok: boolean }>(`/clients/${clientId}/rules/${id}`, {
        method: "DELETE",
      }),
  },
  scripts: {
    list: (clientId: number) =>
      request<GeneratedScript[]>(`/clients/${clientId}/scripts`),
    create: (clientId: number, data: Partial<GeneratedScript>) =>
      request<GeneratedScript>(`/clients/${clientId}/scripts`, {
        method: "POST",
        body: JSON.stringify(data),
      }),
    delete: (clientId: number, id: number) =>
      request<{ ok: boolean }>(`/clients/${clientId}/scripts/${id}`, {
        method: "DELETE",
      }),
  },
  broll: {
    list: (clientId: number) =>
      request<BrollClip[]>(`/clients/${clientId}/broll`),
    create: (clientId: number, data: Partial<BrollClip>) =>
      request<BrollClip>(`/clients/${clientId}/broll`, {
        method: "POST",
        body: JSON.stringify(data),
      }),
    delete: (clientId: number, id: number) =>
      request<{ ok: boolean }>(`/clients/${clientId}/broll/${id}`, {
        method: "DELETE",
      }),
  },
};

export const bulkAvatars = {
  describeToJson: (descriptions: string[]) =>
    request<{ prompts: { prompt: string }[] }>("/avatars/bulk/describe-to-json", {
      method: "POST",
      body: JSON.stringify({ descriptions }),
    }),
  generate: (prompts: { prompt: string }[] | string[]) =>
    request<{
      tasks: Record<string, { task_id: string; prompt: string }>;
      errors: Record<string, string>;
    }>("/avatars/bulk/generate", {
      method: "POST",
      body: JSON.stringify({ prompts }),
    }),
  status: (taskId: string) =>
    request<{
      status: string;
      image_url?: string;
      error_message?: string;
      error?: string;
    }>(`/avatars/bulk/status/${taskId}`),
  approve: (data: {
    name: string;
    image_url: string;
    client_id?: number;
    description?: string;
  }) =>
    request<Character>("/avatars/bulk/approve", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  approveBatch: (data: {
    client_id?: number;
    avatars: { name: string; image_url: string; description?: string }[];
  }) =>
    request<{ saved: Character[]; errors: { name?: string; error: string }[] }>(
      "/avatars/bulk/approve-batch",
      { method: "POST", body: JSON.stringify(data) },
    ),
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
  product_name?: string;
  product_description?: string;
  target_audience: string;
  key_benefits: string[];
  pain_points: string[];
  hooks: { type: string; hook_text: string; full_script: string }[];
  suggested_cta: string;
  suggested_platforms: string[];
  competitor_angles: string[];
  /** Seedance-ready video generation prompt (primary deliverable). */
  seedance_prompt?: string;
  product_image_url?: string | null;
  product_images?: string[];
  image_scrape_note?: string;
  /** curl_cffi | playwright | playwright_proxy */
  image_scrape_method?: string;
  error?: string;
  message?: string;
}

export interface UrlToAdImportedImage {
  library_image_id: number;
  path: string;
  url: string;
}

export const urlToAd = {
  analyze: (url: string, clientId?: number) =>
    request<UrlToAdResult>("/url-to-ad", {
      method: "POST",
      body: JSON.stringify({ url, client_id: clientId }),
    }),
  importProductImage: (imageUrl: string, sourcePage?: string) =>
    request<UrlToAdImportedImage>("/url-to-ad/import-image", {
      method: "POST",
      body: JSON.stringify({
        image_url: imageUrl,
        source_page: sourcePage,
      }),
    }),
};

// ── Clone Reel ─────────────────────────────────────────────

export interface CloneReelSection {
  order: number;
  label: string;
  script: string;
  image_prompt?: string;
  motion_prompt: string;
  duration_s: number;
  segment_role?: string;
}

export interface CloneReelResult {
  ok: boolean;
  analysis?: string;
  viral_analysis?: Record<string, unknown>;
  ugc_format?: {
    format_id?: string;
    seedance_style_id?: string;
    format_mode?: string;
    confidence?: number | null;
    reasoning?: string;
    camera_notes?: string;
    error?: string;
  };
  seedance_prompt?: string;
  sections?: CloneReelSection[];
  target_seconds?: number;
  num_sections?: number;
  source_duration_s?: number | null;
  studio_prefill?: {
    title: string;
    hook: string;
    angle: string;
    concept: string;
    motion_prompt: string;
    target_seconds?: number;
    num_sections?: number;
    source_duration_s?: number | null;
    sections?: CloneReelSection[];
  };
  gemini_configured?: boolean;
  gemini_model?: string;
  video_analyzed?: boolean;
  source_url?: string | null;
  platform?: string | null;
  error?: string;
}

export interface SeedanceUserFormat {
  id: string;
  source: string;
  name: string;
  description?: string;
  format_mode?: string;
  seedance_style_id?: string | null;
  version?: string;
}

export interface CloneReelTemplatizeResult {
  ok: boolean;
  format?: SeedanceUserFormat;
  message?: string;
  error?: string;
}

export const cloneReel = {
  analyze: async (opts: { file?: File; url?: string }): Promise<CloneReelResult> => {
    let token = getAccessToken();
    if (!token && getRefreshToken()) {
      token = await _tryRefresh();
    }
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = `Bearer ${token}`;

    let body: FormData | string;
    let contentType: string | undefined = "application/json";

    if (opts.file) {
      const fd = new FormData();
      fd.append("video", opts.file);
      if (opts.url?.trim()) fd.append("url", opts.url.trim());
      body = fd;
      contentType = undefined;
    } else {
      body = JSON.stringify({ url: opts.url?.trim() || "" });
    }

    const apiBase = longRunningApiBase();
    const res = await fetch(`${apiBase}/clone-reel/analyze`, {
      method: "POST",
      body,
      credentials: "include",
      headers: contentType
        ? { ...headers, "Content-Type": contentType }
        : headers,
    });

    const data = (await res.json().catch(() => ({}))) as CloneReelResult;
    if (!res.ok && !data.analysis) {
      const errBody = data as unknown as { detail?: string };
      let msg =
        data.error ||
        (typeof errBody.detail === "string" ? errBody.detail : "") ||
        "";
      if (!msg && res.status === 502) {
        msg = "Video analysis failed. Try a shorter clip or upload MP4 directly.";
      }
      if (!msg) msg = res.statusText || "Clone reel analysis failed";
      throw new Error(msg);
    }
    return { ...data, ok: data.ok ?? res.ok, error: data.error };
  },

  templatize: (data: {
    name: string;
    analysis?: string;
    seedance_prompt?: string;
    sections?: CloneReelSection[];
    ugc_format?: CloneReelResult["ugc_format"];
    viral_analysis?: Record<string, unknown>;
    source_url?: string;
    description?: string;
  }) =>
    request<CloneReelTemplatizeResult>("/clone-reel/templatize", {
      method: "POST",
      body: JSON.stringify(data),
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

export interface MetaAdLibraryAd {
  ad_id: string;
  page_id: string | null;
  page_name: string;
  start_date: string | null;
  end_date: string | null;
  days_running?: number | null;
  spend?: Record<string, unknown> | null;
  impressions?: Record<string, unknown> | null;
  text: string;
  hook: string;
  cta: string | null;
  landing_url: string | null;
  ad_snapshot_url: string | null;
  media_url: string | null;
  thumbnail_url: string | null;
  /** Same-origin proxy URL for browser preview (preferred over fbcdn). */
  preview_url?: string | null;
  has_media?: boolean;
  media_type: "video" | "image" | string;
  publisher_platforms: string[] | unknown[];
  source: string;
  raw: Record<string, unknown>;
}

export const competitorAds = {
  list: (clientId?: number) =>
    request<CompetitorAd[]>(
      clientId != null && Number.isFinite(clientId) && clientId > 0
        ? `/competitor-ads?client_id=${clientId}`
        : "/competitor-ads",
    ),
  configured: (clientId?: number) =>
    request<{ targets: ConfiguredCompetitorTarget[] }>(
      clientId != null && Number.isFinite(clientId) && clientId > 0
        ? `/competitor-ads/configured?client_id=${clientId}`
        : "/competitor-ads/configured",
    ),
  create: (data: Partial<CompetitorAd>) =>
    request<CompetitorAd>("/competitor-ads", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  scrapeMeta: (data: {
    query?: string;
    page_id?: string;
    country?: string;
    limit?: number;
    client_id?: number;
    persist?: boolean;
    auto_analyze?: boolean;
    creative_type?: string;
  }) =>
    request<{
      ok: boolean;
      query?: string | null;
      page_id?: string | null;
      country?: string | null;
      count: number;
      items: MetaAdLibraryAd[];
      persisted?: boolean;
      saved_ids?: number[];
      auto_analyze?: boolean;
      analyzed_count?: number;
      analyze_failed_count?: number;
      analyze_errors?: string[];
      analyze_blocked?: boolean;
      message?: string;
      sources?: string[];
      blocked?: boolean;
      errors?: string[];
      creative_type?: string;
      filtered?: Record<string, number>;
    }>("/competitor-ads/scrape-meta", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  resolveCompetitors: (data: {
    brand_name?: string;
    client_id?: number;
    allow_llm?: boolean;
    competitors?: string[];
  }) =>
    request<{
      ok: boolean;
      brand_name?: string | null;
      client_id?: number | null;
      competitors?: string[];
      keywords?: string[];
      targets?: ConfiguredCompetitorTarget[];
      source?: "config" | "llm" | "none" | string;
    }>("/competitor-ads/resolve-competitors", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  scrapeConfigured: (data?: {
    brand_name?: string;
    client_id?: number;
    country?: string;
    limit?: number;
    persist?: boolean;
    auto_analyze?: boolean;
    allow_llm?: boolean;
    creative_type?: string;
    competitors?: string[];
  }) =>
    request<{
      ok: boolean;
      brand_name?: string | null;
      client_id?: number | null;
      source?: "config" | "llm" | "none" | string;
      competitors?: string[];
      keywords?: string[];
      targets?: ConfiguredCompetitorTarget[];
      search_queries?: Record<string, string>;
      creative_type?: string;
      filtered?: Record<string, number>;
      count: number;
      items: MetaAdLibraryAd[];
      persisted?: boolean;
      saved_ids?: number[];
      auto_analyze?: boolean;
      analyzed_count?: number;
      analyze_failed_count?: number;
      analyze_errors?: string[];
      analyze_blocked?: boolean;
      blocked?: boolean;
      errors?: string[];
      message?: string;
      error?: string;
    }>("/competitor-ads/scrape-configured", {
      method: "POST",
      body: JSON.stringify(data ?? {}),
    }),
  analyze: (data: {
    competitor_name: string;
    competitor_ad_id?: number;
    ad_url?: string;
    hook_text?: string;
    script_text?: string;
    client_id?: number;
    media_url?: string;
    media_type?: string;
    raw?: Record<string, unknown>;
  }) =>
    request<CompetitorAd>("/competitor-ads/analyze", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/competitor-ads/${id}`, { method: "DELETE" }),
  remix: (id: number) =>
    request<{
      concept?: string;
      ideas?: VideoIdea[];
      navigate?: { path?: string; mode?: string; message?: string; concept?: string };
    }>(`/competitor-ads/${id}/remix`, { method: "POST" }),
};

// ── Content Scraper (organic viral) ────────────────────────

export interface ScrapedContent {
  id: number;
  client_id: number | null;
  platform: string;
  source_url: string | null;
  video_url?: string | null;
  media_url?: string | null;
  media_mime?: string | null;
  author_username: string | null;
  views: number;
  likes: number;
  comments: number;
  shares: number;
  saves: number;
  engagement_rate: number | null;
  caption: string | null;
  hook: string | null;
  hashtags: string | null;
  transcript: string | null;
  why_it_works: string | null;
  content_type: string;
  topic: string | null;
  status: "new" | "analyzed" | "archived" | string;
  raw: Record<string, unknown>;
  analysis: Record<string, unknown>;
  thumbnail_url: string | null;
  scraped_at: number;
  created_at: number;
}

export const contentScraper = {
  list: (params?: {
    client_id?: number;
    platform?: string;
    min_views?: number;
    status?: string;
  }) => {
    const q = new URLSearchParams();
    if (params?.client_id) q.set("client_id", String(params.client_id));
    if (params?.platform) q.set("platform", params.platform);
    if (params?.min_views != null) q.set("min_views", String(params.min_views));
    if (params?.status) q.set("status", params.status);
    const qs = q.toString();
    return request<ScrapedContent[]>(
      qs ? `/content-scraper?${qs}` : "/content-scraper",
    );
  },
  create: (data: Partial<ScrapedContent> & Record<string, unknown>) =>
    request<ScrapedContent>("/content-scraper", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  ingest: (data: Record<string, unknown> | Record<string, unknown>[]) =>
    request<{ ok: boolean; count: number; items: ScrapedContent[] }>(
      "/content-scraper/ingest",
      { method: "POST", body: JSON.stringify(data) },
    ),
  scrape: (data?: {
    account_url?: string;
    handle?: string;
    keywords?: string | string[];
    keyword?: string;
    brand?: string;
    handles?: string | string[];
    negative_keywords?: string | string[];
    min_relevance_score?: number;
    platform?: string;
    page_id?: string;
    meta_page_id?: string;
    country?: string;
    media_type?: string;
    limit?: number;
    client_id?: number;
    auto_analyze?: boolean;
    prefer_video?: boolean;
  }) =>
    request<{
      ok: boolean;
      count?: number;
      items?: ScrapedContent[];
      analyzed_count?: number;
      analyze_failed_count?: number;
      analyze_blocked?: boolean;
      analyze_results?: { id: number; status: string; error?: string }[];
      auto_analyze?: boolean;
      analyze_errors?: string[];
      message?: string;
      queued?: boolean;
      keyword?: string;
      keywords?: string[];
      sources?: string[];
      seed_urls?: string[];
      page_id?: string;
      blocked?: boolean;
      errors?: string[];
      relevance?: {
        scraped?: number;
        matched?: number;
        filtered_out?: number;
        saved?: number;
        min_score?: number;
        summary?: string;
      };
      source?: string;
    }>("/content-scraper/scrape", {
      method: "POST",
      body: JSON.stringify(data || {}),
    }),
  analyze: (id: number) =>
    request<ScrapedContent>(`/content-scraper/${id}/analyze`, {
      method: "POST",
    }),
  updateStatus: (id: number, status: string) =>
    request<ScrapedContent>(`/content-scraper/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/content-scraper/${id}`, { method: "DELETE" }),
  remix: (id: number) =>
    request<{
      concept?: string;
      ideas?: VideoIdea[];
      navigate?: { path?: string; mode?: string; message?: string; concept?: string };
    }>(`/content-scraper/${id}/remix`, { method: "POST" }),
};

// ── Content Analyst (ad/reel URL analysis) ───────────────────

export interface ContentAnalystAnalysis {
  watched_video?: boolean;
  video_analyzed?: boolean;
  analysis_source?: "video" | "caption_only" | string;
  analysis_errors?: string[];
  spoken_script?: string;
  opening_hook_3s?: string;
  on_screen_text?: string;
  hook_type?: string;
  why_it_works?: string;
  audience?: string;
  retention_tactics?: string;
  visual_notes?: string;
  suggested_hooks?: string[];
  adaptation_angles?: string[];
  structure_breakdown?: string[];
  emotional_triggers?: string[];
  analyst_model?: string;
  [key: string]: unknown;
}

export const contentAnalyst = {
  analyze: (data: {
    url: string;
    platform?: string;
    prefer_video?: boolean;
    save_to_db?: boolean;
  }) =>
    request<{
      ok: boolean;
      analysis: ContentAnalystAnalysis;
      saved_id?: number;
    }>("/content-analyst/analyze", {
      method: "POST",
      body: JSON.stringify(data),
    }),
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
  refresh_token?: string;
  user: AuthUser;
}

export interface PolicyConsentPayload {
  accepted_tos: boolean;
  accepted_privacy: boolean;
  accepted_no_refund: boolean;
  tos_version: string;
  privacy_version: string;
  refund_version: string;
}

export interface LegalConfig {
  terms_url: string;
  privacy_url: string;
  refund_url: string;
  terms_version: string;
  privacy_version: string;
  refund_version: string;
  require_no_refund_ack_signup: boolean;
  require_no_refund_ack_checkout: boolean;
  signup_pin_required?: boolean;
}

export const authApi = {
  verifySignupPin: async (signupPin: string) => {
    return request<{ ok: boolean }>("/auth/verify-signup-pin", {
      method: "POST",
      body: JSON.stringify({ signup_pin: signupPin }),
    });
  },

  register: async (
    email: string,
    password: string,
    name = "",
    consent?: PolicyConsentPayload,
    referralCode?: string,
    signupPin?: string,
  ) => {
    _sessionExpired = false;
    const data = await request<AuthResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify({
        email,
        password,
        name,
        consent,
        referral_code: referralCode || undefined,
        signup_pin: signupPin || undefined,
      }),
    });
    _storeAuthTokens(data);
    return data;
  },

  login: async (email: string, password: string) => {
    _sessionExpired = false;
    const data = await request<AuthResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    _storeAuthTokens(data);
    return data;
  },

  refresh: () => _tryRefresh(),

  me: () => request<AuthUser>("/auth/me"),

  /** Local dev only — issues JWT for seed admin when backend auth bypass is on. */
  devSession: async (): Promise<AuthResponse | null> => {
    try {
      const res = await fetch(`${BASE}/auth/dev-session`, {
        method: "POST",
        credentials: "include",
      });
      if (!res.ok) return null;
      const data = (await res.json()) as AuthResponse;
      _storeAuthTokens(data);
      return data;
    } catch {
      return null;
    }
  },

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

  validate: (graph: Record<string, unknown>) =>
    request<{
      valid: boolean;
      errors: { node_id: string; kind: string; message: string }[];
      warnings: { node_id: string; kind: string; message: string }[];
      estimate: {
        cost_usd_min: number;
        cost_usd_max: number;
        cost_label: string;
        minutes_min: number;
        minutes_max: number;
        time_label: string;
        video_outputs: number;
      };
    }>("/pipelines/validate", {
      method: "POST",
      body: JSON.stringify({ graph }),
    }),

  cancelRun: (runId: number) =>
    request<{ ok: boolean; run_id: number; status: string }>(
      `/pipeline_runs/${runId}/cancel`,
      { method: "POST" },
    ),

  runAdhoc: (
    graph: Record<string, unknown>,
    name?: string,
    opts?: {
      cached_outputs?: Record<string, Record<string, unknown>>;
      run_from_node?: string;
    },
  ) => {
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
      body: JSON.stringify({
        graph,
        name,
        cached_outputs: opts?.cached_outputs,
        run_from_node: opts?.run_from_node,
      }),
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
  seedance_style_id?: string;
  status: "draft" | "generating" | "done" | "failed";
}

export interface SeedanceStyle {
  id: string;
  name: string;
  ref: string;
  description: string;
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
  listSeedanceStyles: () =>
    request<SeedanceStyle[]>("/ugc_studio/seedance_styles"),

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
    seedance_style_id?: string;
  }) =>
    request<VideoPlan>("/ugc_studio/plan", {
      method: "POST",
      body: JSON.stringify({ idea, ...opts }),
    }),

  regenerateSection: (planId: string, sectionId: string) =>
    request<StoryboardSection>(`/ugc_studio/plan/${planId}/section/${sectionId}/regen`, {
      method: "POST",
    }),

  buildVideo: (
    plan: VideoPlan,
    opts?: {
      concept?: string;
      music_selection?: Record<string, unknown>;
      video_model?: string;
      image_model?: string;
      voice_model?: string;
      use_native_audio?: boolean;
      skip_image_gen?: boolean;
      reference_media?: Array<Record<string, unknown>>;
      reference_images?: string[];
      face_reference_media?: Record<string, unknown>;
      face_reference?: string;
      face_cutout?: string;
      auto_face_cutout?: boolean;
      /** When true (default), burn captions + mux BGM after stitch. */
      auto_edit?: boolean;
      seedance_style_id?: string;
      creative_score?: ConceptViralityScore | Record<string, unknown>;
    },
  ) => {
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
      body: JSON.stringify({
        plan,
        concept: opts?.concept,
        music_selection: opts?.music_selection,
        video_model: opts?.video_model,
        image_model: opts?.image_model,
        voice_model: opts?.voice_model,
        use_native_audio: opts?.use_native_audio,
        skip_image_gen: opts?.skip_image_gen,
        reference_media: opts?.reference_media,
        reference_images: opts?.reference_images,
        face_reference_media: opts?.face_reference_media,
        face_reference: opts?.face_reference,
        face_cutout: opts?.face_cutout,
        auto_face_cutout: opts?.auto_face_cutout,
        auto_edit: opts?.auto_edit,
        seedance_style_id: opts?.seedance_style_id,
        creative_score: opts?.creative_score,
      }),
    });
  },

  quickBuild: (concept: string, opts?: {
    avatar_style?: string;
    seedance_style_id?: string;
    duration_s?: number;
    num_sections?: number;
    music_selection?: Record<string, unknown>;
    video_model?: string;
    image_model?: string;
    voice_model?: string;
    use_native_audio?: boolean;
    skip_image_gen?: boolean;
    use_existing_refs_only?: boolean;
    reference_media?: Array<Record<string, unknown>>;
    reference_images?: string[];
    /** Replicate-only: Canva face cutout as [Image2] */
    face_reference_media?: Record<string, unknown>;
    face_reference?: string;
    face_cutout?: string;
    /** Replicate-only: auto-crop face from scene reference (default true) */
    auto_face_cutout?: boolean;
    /** When true (default), burn captions + mux BGM after stitch. */
    auto_edit?: boolean;
    creative_score?: ConceptViralityScore | Record<string, unknown>;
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
    request<ConceptViralityScore>("/ugc_studio/score", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  scoreBatch: (
    items: Array<{
      hook: string;
      script?: string;
      angle?: string;
      style?: string;
      platform?: string;
      target_platform?: string;
    }>,
    threshold?: number,
  ) =>
    request<ViralityBatchResult>("/ugc_studio/score_batch", {
      method: "POST",
      body: JSON.stringify({ items, threshold }),
    }),
};

export type { ConceptViralityScore as UgcViralityScore };

export interface ViralityBatchResult {
  results: Array<ConceptViralityScore & { rank: number; idx: number; suggestion?: string }>;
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

/** Built-in actor from Pexels seed library (source=builtin). */
export interface BuiltinActor {
  id: string;
  url: string;
  filename: string;
  label: string;
  gender: string;
  vibe: string;
  setting?: string;
  age_range?: string;
  ethnicity?: string;
  source: "builtin";
  public_url?: string | null;
  photographer?: string | null;
}

export interface GeneratedAvatar {
  id: string;
  name: string;
  url: string;
  public_url?: string;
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
    request<{
      ads: SpyAd[];
      total: number;
      source?: "ai_research" | "live_library";
      live_scraper_enabled?: boolean;
    }>("/ad_spy/search", {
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
    request<{ id: string; url: string; filename: string; source?: string }[]>(
      "/avatars/generated",
    ),

  /** Built-in starter face refs (Pinterest curated + optional Pexels); separate from user uploads. */
  listBuiltin: () =>
    request<{
      actors: BuiltinActor[];
      count: number;
    }>("/avatars/builtin"),

  /** Upload your own actor photos — saved to data/avatars and listed in Actor Library. */
  uploadPhotos: async (files: File[], name?: string) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    if (name?.trim()) fd.append("name", name.trim());
    const headers: Record<string, string> = {};
    const token = getAccessToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    const res = await fetch(`${BASE}/avatars/upload`, {
      method: "POST",
      body: fd,
      headers,
      credentials: "include",
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error((err as { error?: string }).error || "Avatar upload failed");
    }
    return res.json() as Promise<{
      avatars: { id: string; url: string; filename: string; label?: string }[];
      count: number;
    }>;
  },
};

// ── Audit Logs ───────────────────────────────────────────────────

export interface AuditLog {
  id: number;
  user_id: number;
  action: string;
  resource_type: string;
  resource_id: number | null;
  metadata: Record<string, unknown>;
  ip: string;
  created_at: number;
}

export const auditLogs = {
  list: (limit = 100, offset = 0) =>
    request<AuditLog[]>(`/audit-logs?limit=${limit}&offset=${offset}`),
};

// ── Operator ─────────────────────────────────────────────────────

/** Context from Infinite UGC (/studio) passed into operator execute. */
export interface OperatorUgcContext {
  route?: string;
  studio?: string;
  studio_mode?: "ask" | "plan" | "build" | "spy";
  /** Used for workflow/studio client override only — operator ignores autonomy_mode. */
  client_id?: number;
  episode_id?: number;
  scraped_content_id?: number;
  competitor_ad_id?: number;
  winning_ad_id?: number;
  url?: string;
  concept?: string;
  hook?: string;
  angle?: string;
  avatar_style?: string;
  seedance_style_id?: string;
  duration_s?: number;
  num_sections?: number;
  plan_id?: string;
  selected_idea?: VideoIdea | null;
  plan?: VideoPlan | null;
  batch_idea_ids?: string[];
  reference_avatars?: { id: string; url: string; label?: string; server_path?: string }[];
  avatar_id?: string;
  actor_id?: string;
  reference_image_url?: string;
  slide_count?: number;
  platform?: string;
  slideshow_name?: string;
  reference_media?: {
    type: string;
    url: string;
    label?: string;
    server_path?: string;
    library_image_id?: number;
  }[];
  /** Replicate-only dual-ref: face cutout as [Image2] */
  face_reference_media?: {
    type: string;
    url: string;
    label?: string;
    server_path?: string;
    library_image_id?: number;
  };
  face_reference?: string;
  face_cutout?: string;
  /** Replicate-only: auto-crop face from scene reference */
  auto_face_cutout?: boolean;
  /** When true (default), burn captions + mux BGM after stitch. */
  auto_edit?: boolean;
  video_model?: string;
  use_native_audio?: boolean;
  music_selection?: {
    genres: string[];
    track_id: string;
    spotify_id?: string;
    title: string;
    artist: string;
    preview_url?: string | null;
    segment?: { start_s: number; end_s: number; duration_s: number; label?: string };
    local_file?: string | null;
    source?: string;
    full_track_resolved?: boolean;
    full_track_path?: string | null;
    youtube_url?: string | null;
    preview_limited?: boolean;
    auto_volume?: boolean;
    music_volume?: number;
    recommended_volume?: number;
    volume_reason?: string;
    mux_note?: string;
  };
}

export interface OperatorRun {
  id: number;
  prompt: string;
  action_name: string | null;
  status: string;
  requires_approval: number;
  approved_at: number | null;
  plan: Record<string, unknown>;
  result: Record<string, unknown>;
  error: string | null;
  created_at: number;
  updated_at: number;
}

export interface OperatorActionLog {
  id: number;
  operator_run_id: number;
  action_name: string;
  action_status: string;
  requires_approval: number;
  approved: number;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  error: string | null;
  created_at: number;
}

export interface OperatorExecuteResponse {
  run_id: number;
  status: string;
  requires_approval?: boolean;
  approval_token?: string;
  action?: string;
  preview?: string;
  result?: Record<string, unknown>;
  autonomy_mode?: AutonomyMode;
  error?: string;
}

export interface OperatorAttachmentRef {
  id: string;
  filename: string;
  kind?: string;
  public_url?: string;
  actor_profile_id?: number;
  text?: string;
  text_preview?: string;
  char_count?: number;
}

export interface OperatorAttachmentUpload {
  attachment_id: string;
  filename: string;
  kind?: string;
  public_url?: string;
  actor_profile_id?: number;
  text_preview: string;
  char_count: number;
}

export const operatorApi = {
  execute: (data: {
    prompt?: string;
    action?: string;
    input?: Record<string, unknown>;
    context?: OperatorUgcContext;
    run_id?: number;
    approve?: boolean;
    approval_token?: string;
    attachments?: OperatorAttachmentRef[];
    attachment_ids?: string[];
  }) =>
    request<OperatorExecuteResponse>("/operator/execute", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  uploadAttachment: async (file: File): Promise<OperatorAttachmentUpload> => {
    const fd = new FormData();
    fd.append("file", file);
    const headers: Record<string, string> = {};
    const token = getAccessToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    const sid =
      typeof sessionStorage !== "undefined"
        ? sessionStorage.getItem("ds_session_id") || ""
        : "";
    if (sid) headers["X-Session-Id"] = sid;
    const res = await fetch(`${BASE}/operator/attachments`, {
      method: "POST",
      body: fd,
      headers,
      credentials: "include",
    });
    if (res.status === 401 && token) {
      const newToken = await _tryRefresh();
      if (newToken) {
        headers.Authorization = `Bearer ${newToken}`;
        const retry = await fetch(`${BASE}/operator/attachments`, {
          method: "POST",
          body: fd,
          headers,
          credentials: "include",
        });
        if (!retry.ok) {
          const err = await retry.json().catch(() => ({}));
          throw new Error((err as { error?: string }).error || "Upload failed");
        }
        return retry.json() as Promise<OperatorAttachmentUpload>;
      }
    }
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error((err as { error?: string }).error || "Upload failed");
    }
    return res.json() as Promise<OperatorAttachmentUpload>;
  },
  getAttachment: (id: string) =>
    request<{
      attachment_id: string;
      filename: string;
      text: string;
      text_preview: string;
      char_count: number;
    }>(`/operator/attachments/${encodeURIComponent(id)}`),
  listRuns: (limit = 100) =>
    request<OperatorRun[]>(`/operator/runs?limit=${limit}`),
  runActions: (runId: number) =>
    request<OperatorActionLog[]>(`/operator/runs/${runId}/actions`),
};

// ── Winning ads ────────────────────────────────────────────────

export interface WinningAd {
  id: number;
  client_id: number | null;
  source_type: string;
  source_id: number | null;
  episode_id: number | null;
  creative_id: number | null;
  variant_parent_id: number | null;
  title: string;
  hook_text: string | null;
  script_text: string | null;
  angle: string | null;
  format: string | null;
  mark_reason: string;
  winning_score: number;
  creative_score: Record<string, unknown>;
  performance: Record<string, unknown>;
  config: Record<string, unknown>;
  notes: string | null;
  created_at: number;
  updated_at: number | null;
  variant_count?: number;
  variants?: WinningAdVariant[];
}

export interface WinningAdVariant {
  id: number;
  winning_ad_id: number;
  variant_type: string;
  dimension_value: string | null;
  concept: Record<string, unknown>;
  hook_variant_id: number | null;
  episode_id: number | null;
  creative_id: number | null;
  status: string;
  created_at: number;
}

export interface WinningAdCandidate {
  source_type: string;
  source_id: number;
  title: string;
  reason: string;
  hook_text?: string;
  winning_score?: number;
}

export const winningAds = {
  list: (clientId?: number) =>
    request<WinningAd[]>(
      clientId ? `/winning-ads?client_id=${clientId}` : "/winning-ads",
    ),
  get: (id: number) => request<WinningAd>(`/winning-ads/${id}`),
  mark: (data: {
    source_type?: string;
    source_id?: number;
    episode_id?: number;
    creative_id?: number;
    title?: string;
    hook_text?: string;
    hook?: string;
    script_text?: string;
    script?: string;
    angle?: string;
    format?: string;
    mark_reason?: string;
    winning_score?: number;
    creative_score?: ConceptViralityScore | EpisodeViralityScore | Record<string, unknown>;
    performance?: Record<string, unknown>;
    config?: Record<string, unknown>;
    client_id?: number;
    notes?: string;
    force?: boolean;
  }) =>
    request<WinningAd>("/winning-ads", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/winning-ads/${id}`, { method: "DELETE" }),
  spinVariants: (
    id: number,
    data: {
      count?: number;
      dimensions?: string[];
      auto_generate?: boolean;
    },
  ) =>
    request<{
      winning_ad_id: number;
      variants: WinningAdVariant[];
      variant_count: number;
      auto_generate: boolean;
    }>(`/winning-ads/${id}/spin-variants`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  detectCandidates: (clientId?: number, threshold = 75) =>
    request<{ candidates: WinningAdCandidate[] }>(
      `/winning-ads/detect?threshold=${threshold}${
        clientId ? `&client_id=${clientId}` : ""
      }`,
    ),
};

/** Alias for creative pre-flight scoring (same as ugcStudio.score). */
export const creativeScore = {
  score: (data: Parameters<typeof ugcStudio.score>[0]) => ugcStudio.score(data),
  scoreBatch: (
    items: Parameters<typeof ugcStudio.scoreBatch>[0],
    threshold?: number,
  ) => ugcStudio.scoreBatch(items, threshold),
};

// ── Schedules (user cron) ─────────────────────────────────────────

export type ScheduleKind = "cron" | "daily" | "weekly" | "monthly";
export type ScheduleActionType = "operator" | "workflow" | "job";

export interface ScheduledJob {
  id: number;
  user_id: number;
  client_id: number | null;
  name: string;
  enabled: number;
  timezone: string;
  schedule_kind: ScheduleKind;
  cron_expr: string | null;
  run_at_hour: number | null;
  run_at_minute: number;
  weekday: number | null;
  month_day: number | null;
  action_type: ScheduleActionType;
  action: Record<string, unknown>;
  respect_client_autonomy: number;
  force_autonomous_pipeline: number;
  last_run_at: number | null;
  next_run_at: number | null;
  last_error: string | null;
  created_at: number;
  updated_at: number;
}

export type ScheduleCreatePayload = {
  name: string;
  schedule_kind: ScheduleKind;
  timezone?: string;
  cron_expr?: string;
  run_at_hour?: number;
  run_at_minute?: number;
  weekday?: number;
  month_day?: number;
  action_type: ScheduleActionType;
  action?: Record<string, unknown>;
  operator_action?: string;
  workflow_id?: number;
  episode_id?: number;
  concept?: string;
  client_id?: number;
  enabled?: boolean;
  respect_client_autonomy?: boolean;
  force_autonomous_pipeline?: boolean;
  input?: Record<string, unknown>;
};

export const SCHEDULE_OPERATOR_ACTIONS = [
  "ugc_generate_ideas",
  "ugc_create_plan",
  "ugc_run_pipeline",
  "run_workflow",
  "generate_hooks",
  "generate_script",
  "generate_ideas",
  "spin_variants_from_winning",
  "spy_remix",
  "check_credits",
  "list_episodes",
  "post_prod_pack",
  "one_brief_v2",
] as const;

export const schedules = {
  list: () => request<ScheduledJob[]>("/schedules"),
  create: (data: ScheduleCreatePayload) =>
    request<ScheduledJob>("/schedules", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (id: number, data: Partial<ScheduleCreatePayload> & { enabled?: boolean }) =>
    request<ScheduledJob>(`/schedules/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/schedules/${id}`, { method: "DELETE" }),
  runNow: (id: number) =>
    request<{ queued: boolean; job_id: number }>(`/schedules/${id}/run-now`, {
      method: "POST",
    }),
};

// ── Webhooks ─────────────────────────────────────────────────────

export interface Webhook {
  id: number;
  url: string;
  events: string;
  secret: string;
  active: number;
  last_triggered_at: number | null;
  last_status: number | null;
  created_at: number;
}

// ── Notifications (Telegram / Discord / Slack) ─────────────────

export type NotificationProvider = "telegram" | "discord" | "slack";

export interface NotificationChannelConfig {
  chat_id?: string | number;
  message_thread_id?: number | string;
  parse_mode?: string;
  webhook_url?: string;
}

export interface NotificationChannel {
  id: number;
  provider: NotificationProvider;
  label: string;
  enabled: number;
  config: NotificationChannelConfig;
  events: string[];
  created_at: number;
  last_sent_at: number | null;
  last_error: string | null;
}

export interface NotificationProviderField {
  key: string;
  label: string;
  required?: boolean;
  help?: string;
}

export interface NotificationProviderMeta {
  name: string;
  description: string;
  requires_env?: string[];
  config_fields: NotificationProviderField[];
  configured?: boolean;
}

export interface NotificationProvidersResponse {
  providers: Record<NotificationProvider, NotificationProviderMeta>;
  events: Record<string, string>;
}

export const notifications = {
  providers: () =>
    request<NotificationProvidersResponse>("/notifications/providers"),
  list: () => request<NotificationChannel[]>("/notifications/channels"),
  create: (body: {
    provider: NotificationProvider;
    label?: string;
    config: NotificationChannelConfig;
    events?: string[];
    enabled?: boolean;
  }) =>
    request<NotificationChannel>("/notifications/channels", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  update: (
    id: number,
    data: Partial<{
      label: string;
      enabled: boolean;
      config: NotificationChannelConfig;
      events: string[];
    }>
  ) =>
    request<NotificationChannel>(`/notifications/channels/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/notifications/channels/${id}`, {
      method: "DELETE",
    }),
  test: (id: number) =>
    request<{ ok: boolean }>(`/notifications/channels/${id}/test`, {
      method: "POST",
    }),
};

export const webhooks = {
  list: () => request<Webhook[]>("/webhooks"),
  create: (url: string, events = "*") =>
    request<Webhook>("/webhooks", {
      method: "POST",
      body: JSON.stringify({ url, events }),
    }),
  update: (id: number, data: Partial<Webhook>) =>
    request<Webhook>(`/webhooks/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: number) =>
    request<{ ok: boolean }>(`/webhooks/${id}`, { method: "DELETE" }),
  test: (id: number) =>
    request<{ ok: boolean; status_code: number }>(`/webhooks/${id}/test`, {
      method: "POST",
    }),
};

// ── Admin Panel ──────────────────────────────────────────────────

export interface AdminUser {
  id: number;
  email: string;
  name: string;
  plan: string;
  created_at: number;
  episode_count?: number;
  creative_count?: number;
  client_count?: number;
  total_cost_usd?: number;
  month_cost_usd?: number;
  last_active?: number | null;
}

export interface AdminStats {
  total_users: number;
  active_users_7d: number;
  signups_7d: number;
  signups_30d: number;
  total_episodes: number;
  total_creatives: number;
  total_clients: number;
  episodes_running: number;
  total_cost_usd: number;
  cost_today_usd: number;
  cost_7d_usd: number;
  users_by_plan: Record<string, number>;
  mrr_estimate_usd?: number;
  spend_tier_counts?: {
    over_1k: number;
    over_5k: number;
    over_15k: number;
  };
  top_users: Array<{
    id: number;
    email: string;
    name: string;
    plan: string;
    total_cost: number;
    episodes: number;
  }>;
}

export interface AdminSalesAlert {
  id: number;
  user_id: number;
  email: string;
  name: string;
  plan: string;
  threshold_usd: number;
  alert_type: string;
  lifetime_usd: number;
  month_usd: number;
  message_preview?: string;
  created_at: number;
}

export interface AdminHealth {
  db_size_mb: number;
  uploads_size_mb: number;
  python_version: string;
  platform: string;
  server_time: number;
  env_keys: Record<string, boolean>;
}

export interface AdminModelUsage {
  model: string;
  credits_consumed: number;
  cost_usd: number;
  revenue_usd: number;
  margin_pct: number;
  generations: number;
  avg_duration_sec: number;
}

export interface AdminUsageBreakdown {
  period: string;
  total_credits_consumed: number;
  total_cost_usd: number;
  total_revenue_usd: number;
  overall_margin_pct: number;
  by_model: AdminModelUsage[];
  by_user: Array<{
    user_id: number;
    email: string;
    name: string;
    plan: string;
    credits_used: number;
    credits_remaining: number;
    cost_usd: number;
    revenue_usd: number;
  }>;
}

export interface AdminInvoice {
  id: string;
  user_id: number;
  user_email: string;
  user_name: string;
  billing_email: string;
  amount_usd: number;
  credits: number;
  period_start: string;
  period_end: string;
  status: "draft" | "sent" | "paid" | "overdue";
  created_at: string;
  paid_at?: string;
  notes?: string;
}

export interface AdminUserCredits {
  user_id: number;
  email: string;
  plan: string;
  credits_total: number;
  credits_used: number;
  credits_remaining: number;
  top_up_credits: number;
  billing_email?: string;
  last_generation_at?: string;
  history: Array<{
    date: string;
    model: string;
    credits: number;
    cost_usd: number;
    duration_sec?: number;
    status: "success" | "failed" | "refunded";
  }>;
}

export const admin = {
  check: () => request<{ is_admin: boolean }>("/admin/check"),
  stats: () => request<AdminStats>("/admin/stats"),
  health: () => request<AdminHealth>("/admin/health"),
  salesAlerts: (limit = 50) =>
    request<AdminSalesAlert[]>(`/admin/sales-alerts?limit=${limit}`),
  users: {
    list: (opts?: { minSpend?: number; sort?: "created" | "spend_lifetime" | "spend_month" }) => {
      const params = new URLSearchParams();
      if (opts?.minSpend != null && opts.minSpend > 0) {
        params.set("min_spend", String(opts.minSpend));
      }
      if (opts?.sort) params.set("sort", opts.sort);
      const q = params.toString();
      return request<AdminUser[]>(`/admin/users${q ? `?${q}` : ""}`);
    },
    get: (id: number) => request<AdminUser>(`/admin/users/${id}`),
    update: (id: number, data: Partial<AdminUser>) =>
      request<AdminUser>(`/admin/users/${id}`, {
        method: "PUT",
        body: JSON.stringify(data),
      }),
    disable: (id: number) =>
      request<{ ok: boolean }>(`/admin/users/${id}/disable`, { method: "POST" }),
    enable: (id: number) =>
      request<{ ok: boolean }>(`/admin/users/${id}/enable`, { method: "POST" }),
    grantVip: (id: number) =>
      request<AdminUser>(`/admin/users/${id}/grant-vip`, { method: "POST" }),
    credits: (id: number) =>
      request<AdminUserCredits>(`/admin/users/${id}/credits`),
    setBillingEmail: (id: number, billingEmail: string) =>
      request<{ ok: boolean }>(`/admin/users/${id}/billing-email`, {
        method: "POST",
        body: JSON.stringify({ billing_email: billingEmail }),
      }),
    addCredits: (id: number, credits: number, notes?: string) =>
      request<{ ok: boolean }>(`/admin/users/${id}/add-credits`, {
        method: "POST",
        body: JSON.stringify({ credits, notes }),
      }),
  },
  flags: {
    list: () => request<Record<string, boolean>>("/admin/flags"),
    set: (flag: string, enabled: boolean) =>
      request<Record<string, boolean>>("/admin/flags", {
        method: "POST",
        body: JSON.stringify({ flag, enabled }),
      }),
  },
  usage: {
    breakdown: (period?: "7d" | "30d" | "all") =>
      request<AdminUsageBreakdown>(`/admin/usage${period ? `?period=${period}` : ""}`),
  },
  invoices: {
    list: () => request<AdminInvoice[]>("/admin/invoices"),
    create: (data: { user_id: number; amount_usd: number; credits: number; billing_email: string; period_start: string; period_end: string; notes?: string }) =>
      request<AdminInvoice>("/admin/invoices", {
        method: "POST",
        body: JSON.stringify(data),
      }),
    update: (id: string, data: Partial<AdminInvoice>) =>
      request<AdminInvoice>(`/admin/invoices/${id}`, {
        method: "PUT",
        body: JSON.stringify(data),
      }),
    markPaid: (id: string) =>
      request<AdminInvoice>(`/admin/invoices/${id}/paid`, { method: "POST" }),
    send: (id: string) =>
      request<{ ok: boolean }>(`/admin/invoices/${id}/send`, { method: "POST" }),
  },
  roles: {
    list: () => request<AdminRole[]>("/admin/roles"),
    set: (userId: number, role: string) =>
      request<{ ok: boolean }>("/admin/roles", {
        method: "POST",
        body: JSON.stringify({ user_id: userId, role }),
      }),
    remove: (userId: number) =>
      request<{ ok: boolean }>(`/admin/roles/${userId}`, { method: "DELETE" }),
  },
  maintenance: {
    get: () => request<MaintenanceMode>("/admin/maintenance"),
    set: (enabled: boolean, message?: string) =>
      request<MaintenanceMode>("/admin/maintenance", {
        method: "POST",
        body: JSON.stringify({ enabled, message }),
      }),
  },
  announcements: {
    list: () => request<PlatformAnnouncement[]>("/admin/announcements"),
    create: (data: { title: string; message: string; level?: string; expires_at?: number }) =>
      request<{ id: number }>("/admin/announcements", {
        method: "POST",
        body: JSON.stringify(data),
      }),
    setActive: (id: number, active: boolean) =>
      request<{ ok: boolean }>(`/admin/announcements/${id}/active`, {
        method: "POST",
        body: JSON.stringify({ active }),
      }),
  },
  jobs: {
    list: (status?: string) =>
      request<{ stats: Record<string, number>; jobs: AdminJob[] }>(
        `/admin/jobs${status ? `?status=${status}` : ""}`,
      ),
    retry: (id: number) =>
      request<{ ok: boolean }>(`/admin/jobs/${id}/retry`, { method: "POST" }),
    cancel: (id: number) =>
      request<{ ok: boolean }>(`/admin/jobs/${id}/cancel`, { method: "POST" }),
  },
  running: () =>
    request<{ episodes: AdminRunningEpisode[]; operator_runs: Record<string, unknown>[] }>(
      "/admin/running",
    ),
  cancelEpisode: (id: number) =>
    request<{ ok: boolean }>(`/admin/episodes/${id}/cancel`, { method: "POST" }),
  auditLogs: (opts?: { limit?: number; userId?: number; action?: string }) => {
    const p = new URLSearchParams();
    if (opts?.limit) p.set("limit", String(opts.limit));
    if (opts?.userId) p.set("user_id", String(opts.userId));
    if (opts?.action) p.set("action", opts.action);
    const q = p.toString();
    return request<PlatformAuditLog[]>(`/admin/audit-logs${q ? `?${q}` : ""}`);
  },
  webhookDeliveries: (limit = 100) =>
    request<WebhookDelivery[]>(`/admin/webhook-deliveries?limit=${limit}`),
  scrapedContent: (opts?: { limit?: number; userId?: number }) => {
    const p = new URLSearchParams();
    if (opts?.limit) p.set("limit", String(opts.limit));
    if (opts?.userId) p.set("user_id", String(opts.userId));
    const q = p.toString();
    return request<Record<string, unknown>[]>(`/admin/scraped-content${q ? `?${q}` : ""}`);
  },
  competitorAds: (limit = 50) =>
    request<Record<string, unknown>[]>(`/admin/competitor-ads?limit=${limit}`),
  workspaces: () => request<AdminWorkspace[]>("/admin/workspaces"),
  teamMembers: () => request<AdminTeamMember[]>("/admin/team-members"),
  partners: {
    list: (limit = 100) =>
      request<AdminPartner[]>(`/admin/partners?limit=${limit}`),
    create: (data: AdminPartnerCreate) =>
      request<AdminPartner>("/admin/partners", {
        method: "POST",
        body: JSON.stringify(data),
      }),
    update: (clientId: number, data: Partial<AdminPartnerUpdate>) =>
      request<AdminPartner>(`/admin/partners/${clientId}`, {
        method: "PUT",
        body: JSON.stringify(data),
      }),
  },
  cohorts: () => request<AdminCohortStats>("/admin/cohorts"),
  dataCollection: (period: "7d" | "30d" = "7d") =>
    request<AdminDataCollection>(`/admin/data-collection?period=${period}`),
  abuseSignals: () => request<AdminAbuseSignal[]>("/admin/abuse-signals"),
  integrations: () => request<AdminIntegrationsHealth>("/admin/integrations"),
  userFlags: {
    list: (userId: number) =>
      request<Record<string, boolean>>(`/admin/users/${userId}/feature-flags`),
    set: (userId: number, flag: string, enabled: boolean) =>
      request<Record<string, boolean>>(`/admin/users/${userId}/feature-flags`, {
        method: "POST",
        body: JSON.stringify({ flag, enabled }),
      }),
  },
  userLimits: {
    get: (userId: number) =>
      request<{ overrides: Record<string, number>; effective: Record<string, number> }>(
        `/admin/users/${userId}/limits`,
      ),
    set: (userId: number, limits: Record<string, number>, notes?: string) =>
      request<{ ok: boolean; effective: Record<string, number> }>(
        `/admin/users/${userId}/limits`,
        { method: "POST", body: JSON.stringify({ limits, notes }) },
      ),
  },
  impersonate: (userId: number) =>
    request<{ access_token: string; user_id: number; email: string; warning: string }>(
      `/admin/users/${userId}/impersonate`,
      { method: "POST" },
    ),
  stripe: {
    info: (userId: number) => request<Record<string, unknown>>(`/admin/users/${userId}/stripe`),
    cancel: (userId: number) =>
      request<{ ok?: boolean; error?: string }>(`/admin/users/${userId}/stripe/cancel`, {
        method: "POST",
      }),
  },
};

export interface AdminRole {
  user_id: number;
  role: string;
  email: string;
  name: string;
  granted_by?: number;
  created_at: number;
}

export interface MaintenanceMode {
  enabled: boolean;
  message: string;
}

export interface PlatformAnnouncement {
  id: number;
  title: string;
  message: string;
  level: string;
  active: number;
  created_at: number;
  expires_at?: number;
}

export interface AdminJob {
  id: number;
  job_type: string;
  status: string;
  user_id: number;
  attempts: number;
  error?: string;
  created_at: number;
  payload?: Record<string, unknown>;
}

export interface AdminRunningEpisode {
  id: number;
  title: string;
  status: string;
  user_id: number;
  email?: string;
  created_at: number;
}

export interface PlatformAuditLog {
  id: number;
  user_id: number;
  email?: string;
  name?: string;
  action: string;
  resource_type: string;
  resource_id?: number;
  metadata: Record<string, unknown>;
  ip?: string;
  created_at: number;
}

export interface WebhookDelivery {
  id: number;
  webhook_id: number;
  user_id: number;
  event: string;
  status_code?: number;
  success: number;
  error?: string;
  url?: string;
  email?: string;
  created_at: number;
}

export interface AdminWorkspace {
  id: number;
  name: string;
  user_id: number;
  email?: string;
  owner_name?: string;
  created_at: number;
}

export interface AdminPartner {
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
  workspace_name: string;
  slug: string;
  user_id: number;
  owner_email: string | null;
  owner_name: string | null;
}

export interface AdminPartnerCreate {
  user_id: number;
  name: string;
  slug: string;
  brand_name?: string;
  logo_url?: string;
  primary_color?: string;
  secondary_color?: string;
  custom_domain?: string;
  billing_plan?: string;
  billing_amount?: number;
  active?: boolean;
}

export interface AdminPartnerUpdate {
  name?: string;
  slug?: string;
  brand_name?: string;
  logo_url?: string;
  primary_color?: string;
  secondary_color?: string;
  custom_domain?: string;
  billing_plan?: string;
  billing_amount?: number;
  billing_currency?: string;
  billing_interval?: string;
  active?: boolean;
}

export interface AdminTeamMember {
  id: number;
  user_id: number;
  email?: string;
  name?: string;
  role: string;
}

export interface AdminCohortStats {
  signups_7d: number;
  signups_30d: number;
  active_7d: number;
  active_30d: number;
  paid_users: number;
  retention_7d_pct: number;
}

export interface AdminDataCollectionFeature {
  key: string;
  label: string;
  page_views: number;
  action_count: number;
  unique_users: number;
  credits_consumed: number;
  cost_usd: number;
  revenue_usd: number;
  margin_pct: number;
  trend: "up" | "down" | "flat";
  recommendation: "cut" | "watch" | "double_down";
}

export interface AdminDataCollectionFlag {
  key: string;
  label: string;
  desc: string;
  enabled: boolean;
  users_with_override: number;
  page_views: number;
  action_count: number;
}

export interface AdminDataCollectionRecommendation {
  key: string;
  label: string;
  verdict: "cut" | "watch" | "double_down";
  usage_score: number;
  margin_pct: number;
  cost_usd: number;
  reason: string;
}

export interface AdminDataCollection {
  period: "7d" | "30d";
  overview: {
    signups: number;
    active_users: number;
    total_events: number;
    unique_sessions: number;
    page_views: number;
    actions: number;
    total_users: number;
    total_episodes: number;
    total_creatives: number;
    total_cost_usd: number;
    total_revenue_usd: number;
    overall_margin_pct: number;
    paid_users: number;
    retention_7d_pct: number;
    route_counts: Record<string, number>;
    job_queue: Record<string, number>;
    failed_jobs_period: number;
  };
  features: AdminDataCollectionFeature[];
  pages: Array<{
    page: string;
    views: number;
    avg_duration_ms: number;
    unique_sessions: number;
  }>;
  events: Array<{
    event_name: string;
    event_type: string;
    count: number;
    unique_sessions: number;
  }>;
  flags: AdminDataCollectionFlag[];
  recommendations: AdminDataCollectionRecommendation[];
  coverage: {
    tracked_routes: number;
    total_routes: number;
    tracked_events_count: number;
    instrumentation_gaps: string[];
  };
  cohorts: AdminCohortStats;
  usage_by_model: AdminModelUsage[];
}

export interface AdminAbuseSignal {
  id: number;
  email: string;
  name: string;
  plan: string;
  cost_24h: number;
  failed_jobs: number;
}

export interface AdminIntegrationsHealth {
  python_version: string;
  db_size_mb: number;
  job_queue: Record<string, number>;
  failed_jobs_24h: number;
  env_keys: Record<string, boolean>;
}

export const platform = {
  status: () =>
    request<{
      maintenance: MaintenanceMode;
      announcements: PlatformAnnouncement[];
    }>("/platform/status"),
};

// ── Billing ──────────────────────────────────────────────────────

export interface PlanLimits {
  episodes_per_month: number;
  creatives_per_month: number;
  ai_cost_per_month_usd: number;
  team_members: number;
  clients: number;
  storage_mb: number;
}

export interface PlanDef {
  label: string;
  price_monthly: number;
  limits: PlanLimits;
}

export interface UsageCheck {
  allowed: boolean;
  used: number;
  limit: number;
  plan: string;
  reason?: string;
}

export interface BillingCredits {
  total: number;
  used: number;
  remaining: number;
  top_up?: number;
}

export interface BillingUsage {
  plan: string;
  limits: PlanLimits;
  usage: Record<string, UsageCheck>;
  credits?: BillingCredits;
  has_free_access?: boolean;
  requires_paid_subscription?: boolean;
}

// ── Growth programs ──────────────────────────────────────────────

export interface ReferralInfo {
  code: string;
  link: string;
  bonus_credits: number;
  signup_bonus_credits?: number;
  friends_joined: number;
  rewards_earned: number;
  pending: number;
  pending_paid?: number;
  qualified: number;
  credits_earned?: number;
}

export interface SocialRefundSubmission {
  id: number;
  user_id: number;
  platform: "instagram" | "tiktok";
  post_url: string;
  screenshot_url?: string;
  claimed_views: number;
  verified_views?: number;
  status: "pending" | "approved" | "rejected" | "paid";
  admin_notes?: string;
  billing_period: string;
  refund_percent: number;
  refund_credits_granted: number;
  promotes_infinite_ugc?: number;
  promotion_notes?: string;
  created_at: number;
  reviewed_at?: number;
  email?: string;
  name?: string;
}

const GROWTH_ADMIN_TOKEN_KEY = "ds_growth_admin_token";

export function getGrowthAdminToken(): string | null {
  if (typeof sessionStorage === "undefined") return null;
  return sessionStorage.getItem(GROWTH_ADMIN_TOKEN_KEY);
}

export function setGrowthAdminToken(token: string | null) {
  if (typeof sessionStorage === "undefined") return;
  if (token) sessionStorage.setItem(GROWTH_ADMIN_TOKEN_KEY, token);
  else sessionStorage.removeItem(GROWTH_ADMIN_TOKEN_KEY);
}

/** Resolve stored API path (e.g. /api/growth/...) to full or same-origin URL. */
export function resolveApiPath(path: string): string {
  if (!path || path.startsWith("http")) return path;
  return API_ROOT ? `${API_ROOT.replace(/\/$/, "")}${path}` : path;
}

async function growthAdminFetch(path: string, opts?: RequestInit): Promise<Response> {
  const token = getGrowthAdminToken();
  const headers: Record<string, string> = {
    ...(opts?.headers as Record<string, string>),
  };
  if (token) headers["X-Growth-Admin-Token"] = token;
  if (opts?.body && !(opts.body instanceof FormData)) {
    headers["Content-Type"] = headers["Content-Type"] || "application/json";
  }
  const res = await fetch(`${BASE}${path}`, {
    ...opts,
    credentials: "include",
    headers,
  });
  return res;
}

async function growthAdminRequest<T>(path: string, opts?: RequestInit): Promise<T> {
  const res = await growthAdminFetch(path, opts);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }));
    throw new Error(err.error ?? res.statusText);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const growth = {
  referral: () => request<ReferralInfo>("/growth/referral"),
  uploadScreenshot: async (file: File): Promise<{ screenshot_url: string }> => {
    const fd = new FormData();
    fd.append("screenshot", file);
    const headers: Record<string, string> = {};
    const token = getAccessToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    const res = await fetch(`${BASE}/growth/social-refund/screenshot`, {
      method: "POST",
      body: fd,
      headers,
      credentials: "include",
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error((err as { error?: string }).error || "Upload failed");
    }
    return res.json() as Promise<{ screenshot_url: string }>;
  },
  submitSocialRefund: async (data: {
    platform: "instagram" | "tiktok";
    post_url: string;
    claimed_views: number;
    promotes_infinite_ugc: boolean;
    promotion_notes?: string;
    screenshot_url?: string;
    screenshot_file?: File;
    billing_period?: string;
  }) => {
    if (data.screenshot_file) {
      const fd = new FormData();
      fd.append("platform", data.platform);
      fd.append("post_url", data.post_url);
      fd.append("claimed_views", String(data.claimed_views));
      fd.append("promotes_infinite_ugc", data.promotes_infinite_ugc ? "1" : "0");
      if (data.promotion_notes) fd.append("promotion_notes", data.promotion_notes);
      if (data.billing_period) fd.append("billing_period", data.billing_period);
      if (data.screenshot_url) fd.append("screenshot_url", data.screenshot_url);
      fd.append("screenshot", data.screenshot_file);
      const headers: Record<string, string> = {};
      const token = getAccessToken();
      if (token) headers.Authorization = `Bearer ${token}`;
      const res = await fetch(`${BASE}/growth/social-refund/submit`, {
        method: "POST",
        body: fd,
        headers,
        credentials: "include",
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error((err as { error?: string }).error || "Submit failed");
      }
      return res.json() as Promise<SocialRefundSubmission>;
    }
    return request<SocialRefundSubmission>("/growth/social-refund/submit", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },
  mySocialRefunds: () =>
    request<SocialRefundSubmission[]>("/growth/social-refund/mine"),
  fetchScreenshotBlobUrl: async (screenshotPath: string): Promise<string> => {
    const url = resolveApiPath(screenshotPath);
    const headers: Record<string, string> = {};
    const token = getAccessToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    const res = await fetch(url, { headers, credentials: "include" });
    if (!res.ok) throw new Error("Could not load screenshot");
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },
};

export const growthAdmin = {
  login: async (password: string) => {
    const res = await fetch(`${BASE}/admin/growth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error((err as { error?: string }).error || "Login failed");
    }
    const data = (await res.json()) as { token: string; expires_in: number };
    setGrowthAdminToken(data.token);
    return data;
  },
  logout: () => setGrowthAdminToken(null),
  listSocialRefunds: () =>
    growthAdminRequest<SocialRefundSubmission[]>("/admin/growth/social-refund"),
  approveSocialRefund: (
    id: number,
    data: { admin_notes?: string; verified_views?: number },
  ) =>
    growthAdminRequest<SocialRefundSubmission>(
      `/admin/growth/social-refund/${id}/approve`,
      { method: "POST", body: JSON.stringify(data) },
    ),
  rejectSocialRefund: (id: number, admin_notes?: string) =>
    growthAdminRequest<SocialRefundSubmission>(
      `/admin/growth/social-refund/${id}/reject`,
      { method: "POST", body: JSON.stringify({ admin_notes }) },
    ),
  fetchScreenshotBlobUrl: async (screenshotPath: string): Promise<string> => {
    const url = resolveApiPath(screenshotPath);
    const token = getGrowthAdminToken();
    const res = await fetch(url, {
      headers: token ? { "X-Growth-Admin-Token": token } : {},
      credentials: "include",
    });
    if (!res.ok) throw new Error("Could not load screenshot");
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },
};

export const billing = {
  plans: () => request<Record<string, PlanDef>>("/billing/plans"),
  usage: () => request<BillingUsage>("/billing/usage"),
  checkout: (plan: string, consent: PolicyConsentPayload) =>
    request<{ url: string }>("/billing/checkout", {
      method: "POST",
      body: JSON.stringify({ plan, consent }),
    }),
  portal: () =>
    request<{ url: string }>("/billing/portal", { method: "POST" }),
};

// ── Music (genre → trending track + segment) ─────────────────────

export interface MusicGenre {
  id: string;
  label: string;
}

export interface MusicSuggestTrack {
  id: string;
  title: string;
  artist: string;
  popularity?: number;
  duration_s?: number;
  preview_url?: string | null;
  external_url?: string;
  local_file?: string | null;
  spotify_id?: string;
  energy?: number;
  valence?: number;
  danceability?: number;
}

export interface MusicSuggestSegment {
  start_s: number;
  end_s: number;
  duration_s: number;
  label: string;
  reason?: string;
}

export interface MusicVibeContext {
  mood?: string;
  energy?: number;
  pace?: string;
  hook_text?: string;
  visual_vibe?: string;
}

export interface MusicVolumeAnalysis {
  ok: boolean;
  recommended_volume: number;
  reason: string;
  has_speech?: boolean;
  has_audio?: boolean;
  measured_lufs?: number | null;
  loudness_range_lu?: number | null;
  mean_volume_db?: number | null;
  max_volume_db?: number | null;
  duration_s?: number;
  error?: string;
}

export interface MusicSuggestResponse {
  ok: boolean;
  source: "curated" | "spotify" | "itunes";
  source_label?: string;
  spotify_configured: boolean;
  requires_spotify?: boolean;
  demo_fallback_available?: boolean;
  genres: string[];
  track: MusicSuggestTrack;
  segment: MusicSuggestSegment;
  segment_reason?: string;
  vibe_match_score?: number | null;
  vibe_match_reason?: string;
  vibe_targets?: Record<string, number>;
  video_vibe_analysis?: {
    ok?: boolean;
    content_type?: string;
    mood?: string;
    energy?: number;
    pace?: string;
    visual_vibe?: string;
    has_speech?: boolean;
    dance_energy?: number;
    summary?: string;
    analysis_method?: string;
    search_terms?: string[];
  } | null;
  genre_hint_warning?: string | null;
  search_queries?: string[];
  message?: string;
  mux_note?: string;
  preview_limited?: boolean;
  full_track_resolved?: boolean;
  full_track_path?: string | null;
  full_track_download?: {
    ok?: boolean;
    youtube_url?: string | null;
    error?: string;
    cached?: boolean;
  } | null;
  youtube_full_enabled?: boolean;
  error?: string;
  auto_volume?: boolean;
  recommended_volume?: number;
  volume_reason?: string;
  volume_analysis?: MusicVolumeAnalysis;
  has_speech?: boolean;
  measured_lufs?: number | null;
}

export const musicApi = {
  genres: () =>
    request<{
      genres: MusicGenre[];
      spotify_configured: boolean;
      spotify_ready?: boolean;
      spotify_status?: {
        configured?: boolean;
        ready?: boolean;
        token_ok?: boolean;
        auth_mode?: string;
        refresh_token_configured?: boolean;
        premium_required?: boolean;
        endpoint_blocked?: boolean;
        quota_docs_url?: string;
        hint?: string;
        help?: string;
        error?: string;
      };
      demo_fallback_available?: boolean;
      youtube_full_enabled?: boolean;
      youtube_proxies_configured?: boolean;
      tiktok_configured?: boolean;
    }>("/music/genres"),

  suggest: (
    genres: string[],
    opts?: {
      duration_s?: number;
      mood?: string;
      energy?: number;
      pace?: string;
      hook_text?: string;
      visual_vibe?: string;
      video_path?: string;
      auto_volume?: boolean;
      youtube_url?: string;
    },
  ) =>
    request<MusicSuggestResponse>("/music/suggest", {
      method: "POST",
      body: JSON.stringify({
        genres,
        duration_s: opts?.duration_s ?? 30,
        mood: opts?.mood,
        energy: opts?.energy,
        pace: opts?.pace,
        hook_text: opts?.hook_text,
        visual_vibe: opts?.visual_vibe,
        video_path: opts?.video_path,
        auto_volume: opts?.auto_volume,
        youtube_url: opts?.youtube_url,
      }),
    }),

  resolveFull: (payload: {
    artist?: string;
    title?: string;
    spotify_id?: string;
    youtube_url?: string;
  }) =>
    request<{
      ok: boolean;
      full_track_path?: string | null;
      path?: string;
      error?: string;
      duration_s?: number;
      cached?: boolean;
    }>("/music/resolve-full", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  analyzeVolume: (video_path: string) =>
    request<MusicVolumeAnalysis>("/music/analyze-volume", {
      method: "POST",
      body: JSON.stringify({ video_path }),
    }),

  tiktokTrending: (limit = 8) =>
    request<TikTokTrendingResponse>(`/music/tiktok/trending?limit=${limit}`),

  tiktokLibrary: (limit = 20) =>
    request<{ ok: boolean; items: TikTokSoundItem[] }>(
      `/music/tiktok/library?limit=${limit}`,
    ),

  tiktokFromUrl: (
    url: string,
    opts?: { duration_s?: number; feed_hint?: Record<string, unknown> },
  ) =>
    request<TikTokDownloadResponse>("/music/tiktok/from-url", {
      method: "POST",
      body: JSON.stringify({
        url,
        duration_s: opts?.duration_s ?? 30,
        feed_hint: opts?.feed_hint,
      }),
    }),
};

export interface TikTokSoundItem {
  url: string;
  video_id?: string;
  author?: string;
  music_id?: string;
  music_title?: string;
  music_author?: string;
  title: string;
  artist: string;
  duration_s?: number;
  local_file?: string;
}

export interface TikTokTrendingResponse {
  ok: boolean;
  source?: string;
  items: TikTokSoundItem[];
  library?: TikTokSoundItem[];
  error?: string;
}

export interface TikTokDownloadResponse {
  ok: boolean;
  title?: string;
  artist?: string;
  metadata?: Record<string, unknown>;
  music_selection?: Record<string, unknown>;
  path?: string;
  size_bytes?: number;
  error?: string;
}

export const legalApi = {
  config: () => request<LegalConfig>("/legal/config"),
};

// ── Password Reset ───────────────────────────────────────────────

export const passwordReset = {
  forgot: (email: string) =>
    request<{ ok: boolean }>("/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  reset: (token: string, password: string) =>
    request<{ ok: boolean }>("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ token, password }),
    }),
};
