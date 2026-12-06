/** B-roll editor API — proxied via Infinite UGC Flask/Vite to the Node broll server. */
import { DEFAULT_BROLL_WORKSPACE_NAME } from './brollFormats'
import {
  getAccessToken,
  getRefreshToken,
  isSessionExpired,
  withAccessToken,
} from './api'

const API_BASE: string = import.meta.env.VITE_BROLL_API_URL || '/broll-api'

/** Exported for clip/generated-video url helpers below. */
export const STORAGE_BASE: string = API_BASE.replace(/\/api$/, '/storage').replace(/\/broll-api$/, '/broll-storage')

/** Lazy import avoids circular dependency with api.ts request(). */
async function tryRefreshAccessToken(): Promise<string | null> {
  const { ensureFreshAccessToken } = await import('./api')
  return ensureFreshAccessToken()
}

async function parseBrollError(res: Response): Promise<string> {
  const ct = res.headers.get('content-type') || ''
  if (ct.includes('text/html')) {
    return 'B-roll API returned HTML instead of JSON — check /broll-api proxy and BROLL_SERVER_URL.'
  }
  const body = await res.json().catch(() => ({} as { error?: string; detail?: string; message?: string }))
  return body.error || body.message || body.detail || `B-roll API error (${res.status})`
}

/** Authenticated fetch for B-roll API (JWT required in production). */
async function fetchBroll(path: string, init?: RequestInit): Promise<Response> {
  if (isSessionExpired()) {
    throw new Error('Session expired — sign in again to use the B-Roll editor.')
  }

  const buildHeaders = (token: string | null): Record<string, string> => {
    const headers: Record<string, string> = {
      ...((init?.headers as Record<string, string>) || {}),
    }
    if (token) headers.Authorization = `Bearer ${token}`
    if (init?.body && !(init.body instanceof FormData) && !headers['Content-Type']) {
      headers['Content-Type'] = 'application/json'
    }
    return headers
  }

  const initialToken = getAccessToken()
  let res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: buildHeaders(initialToken),
    credentials: 'include',
  })

  if (res.status === 401 && (initialToken || getRefreshToken())) {
    const refreshed = await tryRefreshAccessToken()
    if (refreshed) {
      res = await fetch(`${API_BASE}${path}`, {
        ...init,
        headers: buildHeaders(refreshed),
        credentials: 'include',
      })
    }
  }

  if (!res.ok) {
    throw new Error(await parseBrollError(res))
  }
  return res
}

/** Auth-enabled URL for <video src> on protected /broll-storage paths. */
export function brollMediaUrl(path: string): string {
  if (!path) return ''
  if (path.startsWith('http')) return withAccessToken(path)
  const rel = path.replace(/^\/+/, '')
  const url = path.startsWith('/broll-storage') ? path : `${STORAGE_BASE}/${rel}`
  return withAccessToken(url)
}

/* ── Phone composite (v4 greenscreen VFX) ──────────────────────────────── */

export interface PhoneCompositeKnobs {
  reflection: number
  darken: number
  ambient: number
  motionBlur: number
  grain: number
  vignette: number
  savgolWindow: number
  savgolPoly: number
  medianWindow: number
  crf: number
}

export const DEFAULT_PHONE_COMPOSITE_KNOBS: PhoneCompositeKnobs = {
  reflection: 0.9,
  darken: 0.15,
  ambient: 0.18,
  motionBlur: 0.8,
  grain: 0.7,
  vignette: 0.18,
  savgolWindow: 11,
  savgolPoly: 3,
  medianWindow: 5,
  crf: 16,
}

export interface PhoneCompositeStatus {
  id: string
  status: 'queued' | 'running' | 'done' | 'error'
  progress: { phase: string; detail?: string }
  createdAt: number
  startedAt?: number
  finishedAt?: number
  error?: string
  logTail: string[]
  downloadUrl: string | null
}

export async function startPhoneComposite(
  phone: File,
  inner: File,
  knobs: PhoneCompositeKnobs,
): Promise<{ jobId: string; status: string }> {
  const form = new FormData()
  form.append('phone', phone)
  form.append('inner', inner)
  Object.entries(knobs).forEach(([k, v]) => form.append(k, String(v)))
  const res = await fetchBroll(`/phone-composite/run`, {
    method: 'POST',
    body: form,
  })
  if (!res.ok) throw new Error(`phone composite start failed: ${res.status}`)
  return res.json()
}

export async function getPhoneCompositeStatus(
  jobId: string,
): Promise<PhoneCompositeStatus> {
  const res = await fetchBroll(`/phone-composite/${jobId}/status`)
  if (!res.ok) throw new Error(`status fetch failed: ${res.status}`)
  return res.json()
}

/**
 * Absolute URL to the output MP4. Static-served via /storage so <video src>
 * works without extra auth. Callers compose this with STORAGE_BASE-aware logic.
 */
export function phoneCompositeOutputUrl(jobId: string): string {
  return brollMediaUrl(`${STORAGE_BASE}/phone-composite/${jobId}/out.mp4`)
}

/* ── Text overlay (Flask in-app processor) ─────────────────────────────── */

export type TextOverlayPosition = 'top' | 'center' | 'bottom'

export interface TextOverlayStatus {
  id: string
  status: 'queued' | 'running' | 'done' | 'error'
  progress: { phase: string; detail?: string }
  createdAt: number
  startedAt?: number
  finishedAt?: number
  error?: string
}

export type TextOverlayStyle = 'bold' | 'snapchat'

export async function startTextOverlay(
  video: File,
  text: string,
  position: TextOverlayPosition = 'bottom',
  style: TextOverlayStyle = 'snapchat',
): Promise<{ jobId: string; status: string }> {
  const form = new FormData()
  form.append('video', video)
  form.append('text', text)
  form.append('position', position)
  form.append('style', style)
  const res = await fetch('/api/broll/text-overlay/run', {
    method: 'POST',
    body: form,
    credentials: 'include',
  })
  if (!res.ok) throw new Error(`text overlay start failed: ${res.status}`)
  return res.json()
}

export async function getTextOverlayStatus(jobId: string): Promise<TextOverlayStatus> {
  const res = await fetch(`/api/broll/text-overlay/${jobId}/status`, {
    credentials: 'include',
  })
  if (!res.ok) throw new Error(`status fetch failed: ${res.status}`)
  return res.json()
}

export function textOverlayOutputUrl(jobId: string): string {
  return `/api/broll/text-overlay/${jobId}/download`
}

/* ── Default workspace (replaces client-folder landing) ────────────────── */

const WORKSPACE_STORAGE_KEY = 'broll_default_client_id'

export async function ensureDefaultWorkspace(): Promise<{ clientId: string; avatars: Avatar[] }> {
  const clients = await getClients()
  let clientId = localStorage.getItem(WORKSPACE_STORAGE_KEY) ?? ''
  let client = clients.find((c) => c.id === clientId)
  if (!client) {
    client = clients.find((c) => c.name === DEFAULT_BROLL_WORKSPACE_NAME)
  }
  if (!client) {
    client = await createClient(DEFAULT_BROLL_WORKSPACE_NAME)
  }
  localStorage.setItem(WORKSPACE_STORAGE_KEY, client.id)
  return { clientId: client.id, avatars: client.avatars ?? [] }
}

export interface Client {
  id: string
  name: string
  webhookUrl: string | null
  createdAt: string
  updatedAt: string
  avatars: Avatar[]
}

export interface Avatar {
  id: string
  clientId: string
  name: string
  description: string | null
  videoCount: number
  /** How many distinct b-roll clips are stitched between the hook and the CTA
   *  in each generated video (1–3). Controls the combinatorial explosion of
   *  batch runs. Undefined means the server default (1). */
  brollsPerVideo?: number
  introPath: string | null
  outroPath: string | null
  introEnabled: boolean
  outroEnabled: boolean
  createdAt: string
  updatedAt: string
  usernames: Username[]
  clips: Clip[]
  generatedVideos: GeneratedVideo[]
  incomingVideos?: IncomingVideo[]
}

/* ── AI Auto-Edit types ────────────────────────────────────────────────── */

export type CaptionPosition = 'top' | 'center' | 'bottom'
export type MusicMood =
  | 'energetic'
  | 'chill'
  | 'dramatic'
  | 'uplifting'
  | 'emotional'
  | 'suspenseful'
  | 'playful'

export interface EditPlanClip {
  clipId: string
  startSec: number
  endSec: number
  trackIndex: number
}

/** Visual style applied to a caption when rendered by ffmpeg. */
export type CaptionStyle = 'bold' | 'snapchat'

export interface EditPlanCaption {
  text: string
  startSec: number
  durationSec: number
  position: CaptionPosition
  emphasize: boolean
  /** Optional — server defaults to 'bold' for legacy plans, 'snapchat' for
   *  batch-generated hook captions. */
  style?: CaptionStyle
}

export interface EditPlan {
  hookCaption: string
  totalDurationSec: number
  clips: EditPlanClip[]
  captions: EditPlanCaption[]
  musicMood: MusicMood
  reasoning: string
  /** Alternate Snapchat hook captions from video analysis. */
  captionAlternatives?: string[]
}

export interface AutoEditPlanResponse {
  ok: boolean
  generatedVideoId: string
  model: string
  traceId: string
  plan: EditPlan
}

export interface StoredPlanRow {
  id: string
  captionText: string
  status: string
  planStatus: string | null
  planModel: string | null
  planReasoning: string | null
  planCreatedAt: string | null
  outputPath: string | null
  createdAt: string
  plan: EditPlan | null
}

export interface IncomingVideo {
  id: string
  avatarId: string
  sourceUrl: string | null
  sourcePath: string | null
  outputPath: string | null
  status: string
  metadata: string | null
  createdAt: string
  updatedAt: string
}

export interface Username {
  id: string
  avatarId: string
  handle: string
  platform: string
  createdAt: string
}

export interface GeneratedVideo {
  id: string
  avatarId: string
  usernameId: string | null
  username?: Username
  captionText: string
  captionStyle: string
  outputPath: string | null
  status: string
  createdAt: string
}

/** Semantic role of a clip in the batch-cycle engine. */
export type ClipType = 'hook' | 'broll' | 'cta' | 'intro' | 'outro' | 'demo'

export interface Clip {
  id: string
  avatarId: string
  filename: string
  filepath: string
  duration: number | null
  width: number | null
  height: number | null
  type: ClipType
  order: number
  trimStart: number
  trimEnd: number | null
  /** Character/voice group. null = wildcard (pairs with any group). */
  clipGroupId: string | null
  createdAt: string
}

/**
 * Character/voice group. Broll and CTA clips sharing a ClipGroup are
 * combo-compatible; cross-group pairs are filtered out by the server's
 * combo generator. Null `clipGroupId` on a clip = wildcard.
 */
export interface ClipGroup {
  id: string
  avatarId: string
  name: string
  slug: string
  description: string | null
  clipCount: number
  /** Count of clips in this group per segment type, e.g. { broll: 3, cta: 2 }. */
  byType: Partial<Record<ClipType, number>>
  createdAt: string
  updatedAt: string
}

export interface TrendingAudio {
  id: string
  title: string
  artist: string | null
  platform: string
  sourceUrl: string | null
  filePath: string | null
  duration: number | null
  genre: string | null
  tags: string | null
  usageCount: number
  status: string
  scrapedAt: string
  createdAt: string
  updatedAt: string
  _count?: { generatedVideos: number }
}

/** Flask ping of the Node B-roll server (via /api/broll/health). */
export async function checkBrollHealth(): Promise<{
  ok: boolean
  url?: string
  detail?: string
}> {
  try {
    const token = getAccessToken()
    const res = await fetch('/api/broll/health', {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!res.ok) {
      return { ok: false, detail: `HTTP ${res.status}` }
    }
    const r = await res.json() as { ok?: boolean; url?: string; detail?: string; status?: string }
    return { ok: !!r.ok, url: r.url, detail: r.detail || (r.ok ? undefined : r.status) }
  } catch (e) {
    return { ok: false, detail: e instanceof Error ? e.message : 'offline' }
  }
}

// Clients
export async function getClients(): Promise<Client[]> {
  const res = await fetchBroll(`/clients`)
  return res.json()
}

export async function createClient(name: string, webhookUrl?: string): Promise<Client> {
  const res = await fetchBroll(`/clients`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, webhookUrl })
  })
  if (!res.ok) throw new Error('Failed to create client')
  return res.json()
}

export async function deleteClient(id: string): Promise<void> {
  const res = await fetchBroll(`/clients/${id}`, { method: 'DELETE' })
  if (!res.ok) throw new Error('Failed to delete client')
}

// Avatars
export async function createAvatar(
  clientId: string,
  name: string,
  videoCount?: number,
  description?: string,
): Promise<Avatar> {
  const res = await fetchBroll(`/clients/${clientId}/avatars`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, videoCount, description }),
  })
  if (!res.ok) throw new Error('Failed to create avatar')
  return res.json()
}

export async function getAvatar(id: string): Promise<Avatar> {
  const res = await fetchBroll(`/clients/avatars/${id}`)
  if (!res.ok) throw new Error('Failed to fetch avatar')
  return res.json()
}

export async function updateAvatar(
  id: string,
  data: {
    name?: string
    videoCount?: number
    brollsPerVideo?: number
    introEnabled?: boolean
    outroEnabled?: boolean
  },
): Promise<Avatar> {
  const res = await fetchBroll(`/clients/avatars/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  if (!res.ok) throw new Error('Failed to update avatar')
  return res.json()
}

/* ── AI Auto-Edit API ──────────────────────────────────────────────────── */

export async function createAutoEditPlan(
  avatarId: string,
  opts?: { brief?: string; targetDurationSec?: number },
): Promise<AutoEditPlanResponse> {
  const res = await fetchBroll(`/auto-edit/${avatarId}/plan`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(opts ?? {}),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || 'Plan generation failed')
  }
  return res.json()
}

export async function renderAutoEditPlan(
  generatedVideoId: string,
): Promise<{ ok: boolean; outputPath: string; cached: boolean }> {
  const res = await fetchBroll(`/auto-edit/${generatedVideoId}/render`, {
    method: 'POST',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText })) as {
      error?: string
      detail?: string
      hint?: string
    }
    const parts = [err.error || 'Render failed', err.detail, err.hint].filter(Boolean)
    throw new Error(parts.join(' — '))
  }
  return res.json()
}

export async function rejectAutoEditPlan(generatedVideoId: string): Promise<void> {
  const res = await fetchBroll(`/auto-edit/${generatedVideoId}/reject`, {
    method: 'POST',
  })
  if (!res.ok) throw new Error('Failed to reject plan')
}

export async function listAutoEditPlans(avatarId: string): Promise<StoredPlanRow[]> {
  const res = await fetchBroll(`/auto-edit/${avatarId}/plans`)
  if (!res.ok) throw new Error('Failed to list plans')
  return res.json()
}

export async function deleteAvatar(id: string): Promise<void> {
  const res = await fetchBroll(`/clients/avatars/${id}`, { method: 'DELETE' })
  if (!res.ok) throw new Error('Failed to delete avatar')
}

// Usernames
export async function addUsername(avatarId: string, handle: string, platform?: string): Promise<Username> {
  const res = await fetchBroll(`/clients/avatars/${avatarId}/usernames`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ handle, platform })
  })
  if (!res.ok) throw new Error('Failed to add username')
  return res.json()
}

export async function deleteUsername(id: string): Promise<void> {
  const res = await fetchBroll(`/clients/usernames/${id}`, { method: 'DELETE' })
  if (!res.ok) throw new Error('Failed to delete username')
}

// Clips
export async function uploadClip(
  avatarId: string,
  file: File,
  type: string = 'broll',
  clipGroupId: string | null = null,
): Promise<Clip> {
  const formData = new FormData()
  formData.append('video', file)
  formData.append('type', type)
  if (clipGroupId) formData.append('clipGroupId', clipGroupId)

  const res = await fetchBroll(`/clips/upload/${avatarId}`, {
    method: 'POST',
    body: formData,
  })
  if (!res.ok) throw new Error('Failed to upload clip')
  return res.json()
}

/** Update a clip — any subset of fields. Pass clipGroupId=null to un-assign. */
export async function updateClip(
  id: string,
  patch: Partial<Pick<Clip, 'type' | 'order' | 'trimStart' | 'trimEnd' | 'clipGroupId'>>,
): Promise<Clip> {
  const res = await fetchBroll(`/clips/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  })
  if (!res.ok) throw new Error('Failed to update clip')
  return res.json()
}

/** Bulk-assign multiple clips to a group (or null to un-assign). */
export async function bulkAssignGroup(
  clipIds: string[],
  clipGroupId: string | null,
): Promise<{ updated: number; clipGroupId: string | null }> {
  const res = await fetchBroll(`/clips/bulk-group`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ clipIds, clipGroupId }),
  })
  if (!res.ok) throw new Error('Failed to bulk-assign clips')
  return res.json()
}

export async function deleteClip(id: string): Promise<void> {
  const res = await fetchBroll(`/clips/${id}`, { method: 'DELETE' })
  if (!res.ok) throw new Error('Failed to delete clip')
}

// Clip Groups (character/voice buckets)
export async function getClipGroups(avatarId: string): Promise<ClipGroup[]> {
  const res = await fetchBroll(`/clip-groups/avatar/${avatarId}`)
  if (!res.ok) throw new Error('Failed to fetch clip groups')
  return res.json()
}

export async function createClipGroup(
  avatarId: string,
  name: string,
  description?: string,
): Promise<ClipGroup> {
  const res = await fetchBroll(`/clip-groups/avatar/${avatarId}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, description }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.error || 'Failed to create clip group')
  }
  return res.json()
}

export async function updateClipGroup(
  id: string,
  patch: { name?: string; description?: string | null },
): Promise<ClipGroup> {
  const res = await fetchBroll(`/clip-groups/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  })
  if (!res.ok) throw new Error('Failed to update clip group')
  return res.json()
}

export async function deleteClipGroup(id: string): Promise<void> {
  const res = await fetchBroll(`/clip-groups/${id}`, { method: 'DELETE' })
  if (!res.ok) throw new Error('Failed to delete clip group')
}

export async function uploadIntroOutro(avatarId: string, file: File, clipType: 'intro' | 'outro'): Promise<{ path: string; avatar: Avatar }> {
  const formData = new FormData()
  formData.append('video', file)
  formData.append('clipType', clipType)
  
  const res = await fetchBroll(`/clips/intro-outro/${avatarId}`, {
    method: 'POST',
    body: formData
  })
  if (!res.ok) throw new Error(`Failed to upload ${clipType}`)
  return res.json()
}

// Incoming Videos (from webhook)
export async function getIncomingVideos(avatarId: string): Promise<IncomingVideo[]> {
  const res = await fetchBroll(`/webhook/incoming/${avatarId}`)
  if (!res.ok) throw new Error('Failed to fetch incoming videos')
  return res.json()
}

// Generate Videos
export async function generateVideos(avatarId: string, captions?: string[], audioId?: string): Promise<{ message: string; videoCount: number }> {
  const res = await fetchBroll(`/generate/avatar/${avatarId}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ captions, audioId })
  })
  if (!res.ok) throw new Error('Failed to start video generation')
  return res.json()
}

// Trending Audio
export async function scrapeTrendingAudio(platform?: string, count?: number, niche?: string): Promise<{ message: string; count: number; audio: TrendingAudio[] }> {
  const res = await fetchBroll(`/audio/scrape`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ platform, count, niche })
  })
  if (!res.ok) throw new Error('Failed to scrape trending audio')
  return res.json()
}

export async function getTrendingAudio(platform?: string, status?: string): Promise<TrendingAudio[]> {
  const params = new URLSearchParams()
  if (platform) params.set('platform', platform)
  if (status) params.set('status', status)
  const qs = params.toString() ? `?${params.toString()}` : ''
  const res = await fetchBroll(`/audio${qs}`)
  if (!res.ok) throw new Error('Failed to fetch trending audio')
  return res.json()
}

export async function uploadAudioFile(file: File, title: string, artist?: string, platform?: string): Promise<TrendingAudio> {
  const formData = new FormData()
  formData.append('audio', file)
  formData.append('title', title)
  if (artist) formData.append('artist', artist)
  if (platform) formData.append('platform', platform)
  const res = await fetchBroll(`/audio/upload`, {
    method: 'POST',
    body: formData
  })
  if (!res.ok) throw new Error('Failed to upload audio')
  return res.json()
}

export async function attachAudioFile(audioId: string, file: File): Promise<TrendingAudio> {
  const formData = new FormData()
  formData.append('audio', file)
  const res = await fetchBroll(`/audio/${audioId}/attach`, {
    method: 'POST',
    body: formData
  })
  if (!res.ok) throw new Error('Failed to attach audio file')
  return res.json()
}

export async function deleteTrendingAudio(id: string): Promise<void> {
  const res = await fetchBroll(`/audio/${id}`, { method: 'DELETE' })
  if (!res.ok) throw new Error('Failed to delete audio')
}

export async function getGenerationStatus(avatarId: string): Promise<{ stats: { total: number; pending: number; planned: number; rendering: number; completed: number; failed: number }; videos: GeneratedVideo[] }> {
  const res = await fetchBroll(`/generate/avatar/${avatarId}/status`)
  if (!res.ok) throw new Error('Failed to fetch generation status')
  return res.json()
}

// Get video URL for preview
export function getVideoUrl(path: string): string {
  if (!path) return ''
  if (path.startsWith('http')) return withAccessToken(path)
  return brollMediaUrl(path)
}

// Get clip video URL
export function clipStorageFilename(clip: Clip): string {
  const fromPath = clip.filepath?.replace(/\\/g, '/').split('/').pop()
  return fromPath || clip.filename
}

export function getClipUrl(clip: Clip): string {
  return brollMediaUrl(`clips/${clip.avatarId}/${clipStorageFilename(clip)}`)
}

// Get generated video URL
export function getGeneratedVideoUrl(video: GeneratedVideo): string {
  if (!video.outputPath) return ''
  return brollMediaUrl(video.outputPath)
}

// Get incoming video URL
export function getIncomingVideoUrl(video: IncomingVideo): string {
  if (video.outputPath) return brollMediaUrl(video.outputPath)
  if (video.sourcePath) return brollMediaUrl(video.sourcePath)
  return ''
}

/* ── Hook Bank ─────────────────────────────────────────────────────────── */

/** One hook entry in the bank. `isSeed=true` means it was pasted by a human;
 *  false means it was generated by Claude from one of the seeds (parentId). */
export interface HookBankEntry {
  id: string
  clientId: string
  text: string
  isSeed: boolean
  parentId: string | null
  timesUsed: number
  createdAt: string
  updatedAt: string
}

/** Response shape of GET /api/hooks/:clientId — partitioned by isSeed. */
export interface HookBankListResponse {
  clientId: string
  seeds: HookBankEntry[]
  variants: HookBankEntry[]
  total: number
}

export async function listHookBank(clientId: string): Promise<HookBankListResponse> {
  const res = await fetchBroll(`/hooks/${clientId}`)
  if (!res.ok) throw new Error('Failed to load hook bank')
  return res.json()
}

/** Bulk-add seed hooks. Server rejects entries that violate the sanitizer. */
export async function createHookBankEntries(
  clientId: string,
  texts: string[],
): Promise<{ created: number; rejected: { raw: string; reason: string }[] }> {
  const res = await fetchBroll(`/hooks/${clientId}/bulk`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ texts }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || 'Failed to create hooks')
  }
  return res.json()
}

export async function deleteHookBankEntry(clientId: string, entryId: string): Promise<void> {
  const res = await fetchBroll(`/hooks/${clientId}/${entryId}`, { method: 'DELETE' })
  if (!res.ok) throw new Error('Failed to delete hook')
}

/** Ask Claude to generate `count` variants from the client's seed bank. */
export async function generateHookVariants(
  clientId: string,
  count: number = 10,
  opts?: { clientContext?: string; styleNotes?: string; seedIds?: string[] },
): Promise<{ requested: number; generated: number; model: string; variants: HookBankEntry[] }> {
  const res = await fetchBroll(`/hooks/${clientId}/variants`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ count, ...opts }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || 'Failed to generate hook variants')
  }
  return res.json()
}

/* ── Batch cycle-generation ────────────────────────────────────────────── */

export interface BatchGenerateResponse {
  ok: boolean
  generated: number
  /** How many unique hook × broll[] × cta combos were available. */
  availableCombos: number
  videos: Array<{
    id: string
    captionText: string
    status: string
    plan: EditPlan
  }>
}

export async function createBatchPlans(
  avatarId: string,
  opts: { count?: number; all?: boolean; captionVariantsPerVideo?: number; analyzeVideos?: boolean; brief?: string },
): Promise<BatchGenerateResponse> {
  const res = await fetchBroll(`/auto-edit/${avatarId}/batch`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(opts),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || 'Batch generation failed')
  }
  return res.json()
}

/* ── Snapchat caption analysis ─────────────────────────────────────────── */

export interface CaptionAnalyzeResponse {
  ok: boolean
  captions: string[]
  rejected?: { raw: string; reason: string }[]
  model: string
  sceneDescription?: string
  transcript?: string | null
}

export async function analyzeClipCaptions(opts: {
  clipId?: string
  avatarId?: string
  count?: number
  brief?: string
}): Promise<CaptionAnalyzeResponse> {
  const res = await fetchBroll(`/captions/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(opts),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || 'Caption analysis failed')
  }
  return res.json()
}

export async function suggestPlanCaptions(
  generatedVideoId: string,
  opts?: { count?: number; brief?: string },
): Promise<{ ok: boolean; captions: string[]; model: string; sceneDescription?: string }> {
  const res = await fetchBroll(`/auto-edit/${generatedVideoId}/caption-suggest`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(opts ?? {}),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || 'Caption suggest failed')
  }
  return res.json()
}

export async function updateGeneratedVideoCaption(
  generatedVideoId: string,
  captionText: string,
): Promise<{ ok: boolean; plan: EditPlan }> {
  const res = await fetchBroll(`/auto-edit/${generatedVideoId}/caption`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ captionText }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || 'Caption update failed')
  }
  return res.json()
}
