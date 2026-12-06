import { useState, useEffect, useCallback, useRef } from 'react'
import { useParams, useNavigate, Navigate } from 'react-router-dom'
import {
  Upload, Film, Video, User, Plus, Trash2, Zap, RefreshCw, X, Play,
  Download, Music, Search, Check, Sparkles, Wand2, Layers, Bookmark, MessageSquare,
  ListPlus, Users,
} from 'lucide-react'
import {
  getAvatar,
  uploadClip,
  updateClip,
  deleteClip,
  addUsername,
  deleteUsername,
  updateAvatar,
  generateVideos,
  getGenerationStatus,
  uploadIntroOutro,
  getIncomingVideos,
  getClipUrl,
  getGeneratedVideoUrl,
  getIncomingVideoUrl,
  scrapeTrendingAudio,
  getTrendingAudio,
  uploadAudioFile,
  attachAudioFile,
  deleteTrendingAudio,
  createAutoEditPlan,
  renderAutoEditPlan,
  rejectAutoEditPlan,
  listHookBank,
  createHookBankEntries,
  deleteHookBankEntry,
  generateHookVariants,
  createBatchPlans,
  suggestPlanCaptions,
  updateGeneratedVideoCaption,
  analyzeClipCaptions,
  getClipGroups,
  createClipGroup,
  updateClipGroup,
  deleteClipGroup,
  type Avatar,
  type Clip,
  type ClipType,
  type ClipGroup,
  type IncomingVideo,
  type GeneratedVideo,
  type TrendingAudio,
  type AutoEditPlanResponse,
  type HookBankEntry,
  type BatchGenerateResponse,
} from '@/lib/brollApi'
import { getBrollFormat, brollStudioRoute, type BrollFormatId } from '@/lib/brollFormats'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  SectionHeader,
  Skeleton,
  Tabs,
} from '@/components/ui'
import { WorkflowMusicSection } from '@/components/ugc-studio'
import type { MusicSelection } from '@/components/ugc-studio/types'
import { BrollBackLink } from './BrollPageShell'

function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

/** Tabs shown in the left-panel clip bank. Matches server-side Clip.type. */
type ClipTab = 'hook' | 'broll' | 'cta' | 'demo'

const CLIP_TAB_META: Record<ClipTab, { label: string; hint: string }> = {
  hook:  { label: 'Hook',  hint: 'Opening clips (full length). Hook caption from the bank is overlaid at render.' },
  broll: { label: 'B-Roll', hint: 'Middle clips (full length). Cycled into every video.' },
  cta:   { label: 'CTA',   hint: 'Closing clips (full length). Optional caption overlay.' },
  demo:  { label: 'Demo',  hint: 'Product / raw demo clips (used by legacy AI plan only).' },
}

export default function BrollAvatarEditor() {
  const { avatarId, formatId: formatIdParam } = useParams<{ avatarId: string; formatId?: string }>()
  const navigate = useNavigate()
  const formatId = (formatIdParam ?? 'shorts_studio') as BrollFormatId
  const format = getBrollFormat(formatId)
  const studioBack = format ? brollStudioRoute(formatId) : '/broll'
  
  const [avatar, setAvatar] = useState<Avatar | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [uploadingClip, setUploadingClip] = useState(false)
  const [uploadingIntro, setUploadingIntro] = useState(false)
  const [uploadingOutro, setUploadingOutro] = useState(false)
  const [newUsername, setNewUsername] = useState('')
  const [generating, setGenerating] = useState(false)
  const [stats, setStats] = useState<{ total: number; pending: number; rendering: number; completed: number; failed: number } | null>(null)
  const [incomingVideos, setIncomingVideos] = useState<IncomingVideo[]>([])
  const [generatedVideos, setGeneratedVideos] = useState<GeneratedVideo[]>([])
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [previewTitle, setPreviewTitle] = useState<string>('')
  const [audioList, setAudioList] = useState<TrendingAudio[]>([])
  const [selectedAudioId, setSelectedAudioId] = useState<string | null>(null)
  const [musicSelection, setMusicSelection] = useState<MusicSelection | null>(null)
  const [importingMusic, setImportingMusic] = useState(false)
  const [scrapingAudio, setScrapingAudio] = useState(false)
  const [scrapeNiche, setScrapeNiche] = useState('')
  const [uploadingAudio, setUploadingAudio] = useState(false)
  const [generatingPlan, setGeneratingPlan] = useState(false)
  const [currentPlan, setCurrentPlan] = useState<AutoEditPlanResponse | null>(null)
  const [renderingPlan, setRenderingPlan] = useState(false)
  const [planBrief, setPlanBrief] = useState('')
  const [savingToggle, setSavingToggle] = useState(false)

  // ── Clip tabs (hook / broll / cta / demo) ────────────────────────────────
  const [clipTab, setClipTab] = useState<ClipTab>('hook')

  // ── Hook bank ────────────────────────────────────────────────────────────
  const [hookBank, setHookBank] = useState<HookBankEntry[]>([])
  const [hookBankLoading, setHookBankLoading] = useState(false)
  const [hookBankInput, setHookBankInput] = useState('')
  const [hookVariantSeed, setHookVariantSeed] = useState('')
  const [hookVariantCount, setHookVariantCount] = useState(10)
  const [generatingHooks, setGeneratingHooks] = useState(false)
  const [hookRejections, setHookRejections] = useState<{ raw: string; reason: string }[]>([])

  // ── Batch generation ─────────────────────────────────────────────────────
  const [batchCount, setBatchCount] = useState(5)
  const [captionVariantsPerVideo, setCaptionVariantsPerVideo] = useState(3)
  const [analyzeVideosForCaptions, setAnalyzeVideosForCaptions] = useState(true)
  const [batching, setBatching] = useState(false)
  const [batchResult, setBatchResult] = useState<BatchGenerateResponse | null>(null)
  const [renderingBatchIds, setRenderingBatchIds] = useState<Set<string>>(new Set())
  const [captionSuggestingId, setCaptionSuggestingId] = useState<string | null>(null)

  // ── Character / voice groups ─────────────────────────────────────────────
  // Broll + CTA clips sharing a clipGroupId are combo-compatible; mixed
  // pairs are filtered out by the server's combo generator. Null group =
  // wildcard (pairs with any group). Hooks are intentionally unconstrained.
  const [clipGroups, setClipGroups] = useState<ClipGroup[]>([])
  const [groupFilter, setGroupFilter] = useState<string | null>(null) // null = show all
  const [newGroupName, setNewGroupName] = useState('')
  const [creatingGroup, setCreatingGroup] = useState(false)

  const clipUploadRef = useRef<HTMLInputElement>(null)
  const audioUploadRef = useRef<HTMLInputElement>(null)
  const introUploadRef = useRef<HTMLInputElement>(null)
  const outroUploadRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (avatarId) loadAvatar()
  }, [avatarId])

  async function loadAvatar() {
    if (!avatarId) return
    setLoadError(null)
    try {
      const data = await getAvatar(avatarId)
      setAvatar(data)
      // Also get generation status
      const status = await getGenerationStatus(avatarId)
      setStats(status.stats)
      setGeneratedVideos(status.videos || [])
      // Load incoming videos
      const incoming = await getIncomingVideos(avatarId)
      setIncomingVideos(incoming)
      // Load trending audio library
      const audio = await getTrendingAudio()
      setAudioList(audio)
      // Load the per-client hook bank. Server returns { seeds, variants }; we
      // flatten to a single ordered list (seeds first) for the UI.
      if (data.clientId) {
        try {
          setHookBankLoading(true)
          const bank = await listHookBank(data.clientId)
          setHookBank([...bank.seeds, ...bank.variants])
        } finally {
          setHookBankLoading(false)
        }
      }
      // Load character / voice groups for this avatar.
      try {
        const groups = await getClipGroups(avatarId)
        setClipGroups(groups)
      } catch (err) {
        console.error('Failed to load clip groups:', err)
      }
    } catch (err) {
      console.error('Failed to load avatar:', err)
      setLoadError(err instanceof Error ? err.message : 'Failed to load avatar — is the B-roll server running?')
    } finally {
      setLoading(false)
    }
  }

  /** Create a new character/voice group and refresh the list. */
  async function handleCreateGroup() {
    if (!avatarId) return
    const name = newGroupName.trim()
    if (!name) return
    setCreatingGroup(true)
    try {
      await createClipGroup(avatarId, name)
      const groups = await getClipGroups(avatarId)
      setClipGroups(groups)
      setNewGroupName('')
    } catch (err) {
      console.error('Create group failed:', err)
      alert(err instanceof Error ? err.message : 'Create group failed')
    } finally {
      setCreatingGroup(false)
    }
  }

  /** Delete a group. Clips in it become wildcard (clipGroupId=null). */
  async function handleDeleteGroup(groupId: string) {
    if (!avatarId) return
    if (!confirm('Delete this group? Clips assigned to it will become wildcards (usable with any group).')) return
    try {
      await deleteClipGroup(groupId)
      if (groupFilter === groupId) setGroupFilter(null)
      await loadAvatar() // refresh clips + groups (clip.clipGroupId may now be null)
    } catch (err) {
      console.error('Delete group failed:', err)
    }
  }

  /** Rename a group inline. */
  async function handleRenameGroup(groupId: string, nextName: string) {
    const trimmed = nextName.trim()
    if (!trimmed || !avatarId) return
    try {
      await updateClipGroup(groupId, { name: trimmed })
      const groups = await getClipGroups(avatarId)
      setClipGroups(groups)
    } catch (err) {
      console.error('Rename group failed:', err)
    }
  }

  /** Assign (or clear) a clip's group. Null = wildcard. */
  async function handleAssignClipGroup(clipId: string, clipGroupId: string | null) {
    if (!avatarId) return
    try {
      await updateClip(clipId, { clipGroupId })
      // Refresh avatar (to pick up the new clipGroupId on clips) AND groups (for counts).
      const [data, groups] = await Promise.all([getAvatar(avatarId), getClipGroups(avatarId)])
      setAvatar(data)
      setClipGroups(groups)
    } catch (err) {
      console.error('Assign group failed:', err)
    }
  }

  const handleIntroUpload = useCallback(async (files: FileList | null) => {
    if (!files || !files[0] || !avatarId) return
    setUploadingIntro(true)
    try {
      await uploadIntroOutro(avatarId, files[0], 'intro')
      await loadAvatar()
    } catch (err) {
      console.error('Intro upload failed:', err)
    } finally {
      setUploadingIntro(false)
    }
  }, [avatarId])

  const handleOutroUpload = useCallback(async (files: FileList | null) => {
    if (!files || !files[0] || !avatarId) return
    setUploadingOutro(true)
    try {
      await uploadIntroOutro(avatarId, files[0], 'outro')
      await loadAvatar()
    } catch (err) {
      console.error('Outro upload failed:', err)
    } finally {
      setUploadingOutro(false)
    }
  }, [avatarId])

  /** Upload one or more clips tagged with the given semantic type (hook/broll/cta/demo).
   *  Serial upload keeps the server's disk and ffprobe happy; parallel would flood it. */
  const handleClipUpload = useCallback(async (files: FileList | null, type: ClipType) => {
    if (!files || !avatarId) return
    setUploadingClip(true)
    try {
      for (const file of Array.from(files)) {
        await uploadClip(avatarId, file, type)
      }
      await loadAvatar()
    } catch (err) {
      console.error(`${type} upload failed:`, err)
      alert(`${type} upload failed: ${(err as Error).message}`)
    } finally {
      setUploadingClip(false)
    }
  }, [avatarId])

  async function handleDeleteClip(clipId: string) {
    try {
      await deleteClip(clipId)
      await loadAvatar()
    } catch (err) {
      console.error('Failed to delete clip:', err)
    }
  }

  async function handleAddUsername() {
    if (!newUsername.trim() || !avatarId) return
    try {
      await addUsername(avatarId, newUsername.trim())
      setNewUsername('')
      await loadAvatar()
    } catch (err) {
      console.error('Failed to add username:', err)
    }
  }

  async function handleDeleteUsername(id: string) {
    try {
      await deleteUsername(id)
      await loadAvatar()
    } catch (err) {
      console.error('Failed to delete username:', err)
    }
  }

  async function handleUpdateVideoCount(count: number) {
    if (!avatarId) return
    try {
      await updateAvatar(avatarId, { videoCount: count })
      await loadAvatar()
    } catch (err) {
      console.error('Failed to update video count:', err)
    }
  }

  /** Clamped 1..3 to match the server's batchPlanner constraint. */
  async function handleUpdateBrollsPerVideo(n: number) {
    if (!avatarId) return
    const clamped = Math.max(1, Math.min(3, Math.round(n)))
    try {
      await updateAvatar(avatarId, { brollsPerVideo: clamped })
      await loadAvatar()
    } catch (err) {
      console.error('Failed to update brollsPerVideo:', err)
    }
  }

  /* ── Hook bank ───────────────────────────────────────────────────────── */

  /** Parse multi-line input and create seed entries. One hook per line.
   *  After the bulk endpoint succeeds we re-list to pull the canonical entries
   *  (the bulk endpoint only returns a count + rejections). */
  async function handleAddHooksFromInput() {
    if (!avatar?.clientId) return
    const lines = hookBankInput
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l.length > 0)
    if (lines.length === 0) return
    setGeneratingHooks(true)
    try {
      const result = await createHookBankEntries(avatar.clientId, lines)
      setHookRejections(result.rejected ?? [])
      const bank = await listHookBank(avatar.clientId)
      setHookBank([...bank.seeds, ...bank.variants])
      setHookBankInput('')
    } catch (err) {
      alert(`Hook create failed: ${(err as Error).message}`)
    } finally {
      setGeneratingHooks(false)
    }
  }

  async function handleGenerateHookVariants() {
    if (!avatar?.clientId) return
    const context = hookVariantSeed.trim() || undefined
    setGeneratingHooks(true)
    try {
      const result = await generateHookVariants(avatar.clientId, hookVariantCount, {
        clientContext: context,
      })
      setHookBank((prev) => [...result.variants, ...prev])
      setHookRejections([])
    } catch (err) {
      alert(`Variant generation failed: ${(err as Error).message}`)
    } finally {
      setGeneratingHooks(false)
    }
  }

  async function handleDeleteHook(id: string) {
    if (!avatar?.clientId) return
    try {
      await deleteHookBankEntry(avatar.clientId, id)
      setHookBank((prev) => prev.filter((h) => h.id !== id))
    } catch (err) {
      console.error('Failed to delete hook:', err)
    }
  }

  /* ── Batch cycle-generation ─────────────────────────────────────────── */

  async function handleBatchGenerate() {
    if (!avatarId) return
    setBatching(true)
    setBatchResult(null)
    try {
      const res = await createBatchPlans(avatarId, {
        count: batchCount,
        captionVariantsPerVideo,
        analyzeVideos: analyzeVideosForCaptions,
      })
      setBatchResult(res)
      await refreshStatus()
    } catch (err) {
      alert(`Batch generation failed: ${(err as Error).message}`)
    } finally {
      setBatching(false)
    }
  }

  async function handlePickBatchCaption(videoId: string, captionText: string) {
    try {
      await updateGeneratedVideoCaption(videoId, captionText)
      setBatchResult((prev) => {
        if (!prev) return prev
        return {
          ...prev,
          videos: prev.videos.map((v) =>
            v.id === videoId
              ? {
                  ...v,
                  captionText,
                  plan: { ...v.plan, hookCaption: captionText, captions: v.plan.captions?.length
                    ? [{ ...v.plan.captions[0], text: captionText }, ...v.plan.captions.slice(1)]
                    : v.plan.captions },
                }
              : v,
          ),
        }
      })
    } catch (err) {
      alert(`Caption update failed: ${(err as Error).message}`)
    }
  }

  async function handleRegenerateBatchCaptions(videoId: string) {
    setCaptionSuggestingId(videoId)
    try {
      const result = await suggestPlanCaptions(videoId, { count: 5 })
      setBatchResult((prev) => {
        if (!prev) return prev
        return {
          ...prev,
          videos: prev.videos.map((v) =>
            v.id === videoId
              ? { ...v, plan: { ...v.plan, captionAlternatives: result.captions } }
              : v,
          ),
        }
      })
    } catch (err) {
      alert(`Suggest failed: ${(err as Error).message}`)
    } finally {
      setCaptionSuggestingId(null)
    }
  }

  async function handleAnalyzeHookClip() {
    if (!avatarId) return
    setCaptionSuggestingId('hook-preview')
    try {
      const result = await analyzeClipCaptions({ avatarId, count: 5 })
      if (result.captions.length) {
        alert(`Snapchat caption ideas:\n\n${result.captions.map((c) => `• ${c}`).join('\n')}`)
      }
    } catch (err) {
      alert(`Analysis failed: ${(err as Error).message}`)
    } finally {
      setCaptionSuggestingId(null)
    }
  }

  /** Render a single batch-generated plan. Rendering happens server-side and
   *  updates the generatedVideos list; we just trigger + track per-id state. */
  async function handleRenderBatchVideo(generatedVideoId: string) {
    setRenderingBatchIds((prev) => new Set(prev).add(generatedVideoId))
    try {
      await renderAutoEditPlan(generatedVideoId)
      await refreshStatus()
    } catch (err) {
      alert(`Render failed: ${(err as Error).message}`)
    } finally {
      setRenderingBatchIds((prev) => {
        const next = new Set(prev)
        next.delete(generatedVideoId)
        return next
      })
    }
  }

  async function handleScrapeAudio() {
    setScrapingAudio(true)
    try {
      const result = await scrapeTrendingAudio('instagram', 10, scrapeNiche || undefined)
      setAudioList(prev => {
        const ids = new Set(prev.map(a => a.id))
        const merged = [...prev]
        for (const a of result.audio) {
          if (!ids.has(a.id)) merged.push(a)
          else {
            const idx = merged.findIndex(m => m.id === a.id)
            if (idx >= 0) merged[idx] = a
          }
        }
        return merged
      })
    } catch (err) {
      console.error('Failed to scrape trending audio:', err)
    } finally {
      setScrapingAudio(false)
    }
  }

  async function handleUploadAudio(files: FileList | null) {
    if (!files || !files[0]) return
    setUploadingAudio(true)
    try {
      const title = files[0].name.replace(/\.[^/.]+$/, '')
      const audio = await uploadAudioFile(files[0], title)
      setAudioList(prev => [audio, ...prev])
    } catch (err) {
      console.error('Failed to upload audio:', err)
    } finally {
      setUploadingAudio(false)
    }
  }

  async function handleAttachAudioFile(audioId: string, files: FileList | null) {
    if (!files || !files[0]) return
    try {
      const updated = await attachAudioFile(audioId, files[0])
      setAudioList(prev => prev.map(a => a.id === audioId ? updated : a))
    } catch (err) {
      console.error('Failed to attach audio file:', err)
    }
  }

  async function handleDeleteAudio(id: string) {
    try {
      await deleteTrendingAudio(id)
      setAudioList(prev => prev.filter(a => a.id !== id))
      if (selectedAudioId === id) setSelectedAudioId(null)
    } catch (err) {
      console.error('Failed to delete audio:', err)
    }
  }

  async function importMusicSelectionToBroll(sel: MusicSelection) {
    setImportingMusic(true)
    try {
      const { musicApi } = await import('@/lib/api')
      let blob: Blob | null = null
      let trackPath = sel.full_track_path?.trim() || ''
      let filename = `${(sel.title || 'Track').slice(0, 80).replace(/[^\w.-]+/g, '_')}.m4a`

      if (!sel.full_track_resolved && sel.title) {
        try {
          const full = await musicApi.resolveFull({
            artist: sel.artist,
            title: sel.title,
            spotify_id: sel.spotify_id,
            youtube_url: sel.youtube_url || undefined,
            expected_duration_s: sel.segment_duration_s,
          })
          if (full.ok && full.full_track_path) {
            trackPath = full.full_track_path
            setMusicSelection((prev) =>
              prev
                ? {
                    ...prev,
                    full_track_resolved: true,
                    full_track_path: full.full_track_path ?? prev.full_track_path,
                    youtube_url: full.youtube_url ?? prev.youtube_url,
                    preview_limited: false,
                  }
                : prev,
            )
          }
        } catch {
          /* fall back to preview URL */
        }
      }

      if (trackPath) {
        try {
          blob = await musicApi.fetchLibraryBlob(trackPath)
          if (!filename.endsWith('.m4a') && trackPath.toLowerCase().endsWith('.m4a')) {
            filename = filename.replace(/\.[^.]+$/, '') + '.m4a'
          }
        } catch (err) {
          console.warn('Full track library fetch failed, trying preview:', err)
        }
      }

      if (!blob) {
        const previewUrl = sel.preview_url?.trim()
        if (previewUrl) {
          filename = filename.replace(/\.m4a$/, '.mp3')
          const res = await fetch(previewUrl)
          if (!res.ok) throw new Error('Could not download audio preview')
          blob = await res.blob()
        }
      }

      if (!blob) {
        alert('No audio available yet — use “Retry full download” in the music picker first.')
        return
      }

      const file = new File([blob], filename, {
        type: blob.type || (filename.endsWith('.m4a') ? 'audio/mp4' : 'audio/mpeg'),
      })
      const audio = await uploadAudioFile(file, sel.title || 'Track', sel.artist, sel.source || 'spotify')
      setAudioList(prev => [audio, ...prev.filter(a => a.id !== audio.id)])
      setSelectedAudioId(audio.id)
    } catch (err) {
      alert(`Could not import track: ${(err as Error).message}`)
    } finally {
      setImportingMusic(false)
    }
  }

  async function handleWorkflowMusicSelect(sel: MusicSelection | null) {
    setMusicSelection(sel)
    if (sel) await importMusicSelectionToBroll(sel)
  }

  async function handleGenerate() {
    if (!avatarId) return
    setGenerating(true)
    try {
      const result = await generateVideos(avatarId, undefined, selectedAudioId || undefined)
      alert(result.message)
      await loadAvatar()
    } catch (err) {
      console.error('Failed to generate videos:', err)
      alert('Failed to start generation')
    } finally {
      setGenerating(false)
    }
  }

  async function handleToggleOutroEnabled(enabled: boolean) {
    if (!avatarId) return
    setSavingToggle(true)
    try {
      await updateAvatar(avatarId, { outroEnabled: enabled })
      await loadAvatar()
    } catch (err) {
      console.error('Failed to update outro toggle:', err)
    } finally {
      setSavingToggle(false)
    }
  }

  async function handleToggleIntroEnabled(enabled: boolean) {
    if (!avatarId) return
    setSavingToggle(true)
    try {
      await updateAvatar(avatarId, { introEnabled: enabled })
      await loadAvatar()
    } catch (err) {
      console.error('Failed to update intro toggle:', err)
    } finally {
      setSavingToggle(false)
    }
  }

  async function handleGeneratePlan() {
    if (!avatarId) return
    setGeneratingPlan(true)
    try {
      const result = await createAutoEditPlan(avatarId, {
        brief: planBrief.trim() || undefined,
      })
      setCurrentPlan(result)
    } catch (err) {
      alert(`Plan generation failed: ${(err as Error).message}`)
    } finally {
      setGeneratingPlan(false)
    }
  }

  async function handleRenderPlan() {
    if (!currentPlan) return
    setRenderingPlan(true)
    try {
      await renderAutoEditPlan(currentPlan.generatedVideoId)
      setCurrentPlan(null)
      await refreshStatus()
      alert('Render complete. Check the generated videos list.')
    } catch (err) {
      alert(`Render failed: ${(err as Error).message}`)
    } finally {
      setRenderingPlan(false)
    }
  }

  async function handleRejectPlan() {
    if (!currentPlan) return
    try {
      await rejectAutoEditPlan(currentPlan.generatedVideoId)
      setCurrentPlan(null)
    } catch (err) {
      console.error('Failed to reject plan:', err)
    }
  }

  async function refreshStatus() {
    if (!avatarId) return
    const status = await getGenerationStatus(avatarId)
    setStats(status.stats)
    setGeneratedVideos(status.videos || [])
  }

  function openPreview(url: string, title: string) {
    setPreviewUrl(url)
    setPreviewTitle(title)
  }

  function closePreview() {
    setPreviewUrl(null)
    setPreviewTitle('')
  }

  if (loading) {
    return (
      <div className="flex min-h-full flex-col gap-4 bg-[#fafaf9] p-6">
        <Skeleton className="h-14 w-full" />
        <div className="flex flex-1 gap-4">
          <Skeleton className="h-96 w-80 shrink-0" />
          <Skeleton className="h-96 flex-1" />
        </div>
      </div>
    )
  }

  if (!avatar) {
    return (
      <div className="flex min-h-full items-center justify-center bg-[#fafaf9] p-6">
        <EmptyState
          icon={<User className="h-5 w-5" />}
          title={loadError ? 'B-roll server unavailable' : 'Actor not found'}
          description={
            loadError ||
            'This library may have been deleted or the link is invalid.'
          }
          action={
            <div className="flex gap-2">
              {loadError && (
                <Button variant="secondary" size="md" onClick={() => loadAvatar()}>
                  Retry
                </Button>
              )}
              <Button variant="secondary" size="md" onClick={() => navigate(studioBack)}>
                Back to actors
              </Button>
            </div>
          }
        />
      </div>
    )
  }

  if (!format) {
    return <Navigate to="/broll" replace />
  }

  const brollClips = avatar.clips?.filter(c => c.type === 'broll') || []
  const hookClips  = avatar.clips?.filter(c => c.type === 'hook')  || []
  const ctaClips   = avatar.clips?.filter(c => c.type === 'cta')   || []
  const demoClips  = avatar.clips?.filter(c => c.type === 'demo')  || []
  const clipsByTab: Record<ClipTab, Clip[]> = {
    hook: hookClips, broll: brollClips, cta: ctaClips, demo: demoClips,
  }
  const brollsPerVideo = avatar.brollsPerVideo ?? 1
  /** Match server batch rules: b-roll required; hook/CTA optional (reuse b-roll when empty). */
  const nHooks = hookClips.length || (brollClips.length ? 1 : 0)
  const nCta = ctaClips.length || (brollClips.length ? 1 : 0)
  const canBatch = brollClips.length >= brollsPerVideo && nHooks > 0 && nCta > 0
  const maxCombos =
    nHooks * Math.max(1, Math.pow(brollClips.length, brollsPerVideo)) * nCta

  async function handleGenerateAllVariants() {
    if (!avatarId || maxCombos <= 0) return
    setBatching(true)
    setBatchResult(null)
    try {
      const res = await createBatchPlans(avatarId, { count: maxCombos })
      setBatchResult(res)
      await refreshStatus()
    } catch (err) {
      alert(`Batch generation failed: ${(err as Error).message}`)
    } finally {
      setBatching(false)
    }
  }

  return (
    <div className="flex min-h-full flex-col bg-[#fafaf9]">
      <header className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-zinc-200 bg-white px-4 py-3 sm:px-6">
        <div className="min-w-0">
          <BrollBackLink to={studioBack} label="Actors" />
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight text-zinc-900">{avatar.name}</h1>
            <Badge tone="default">{format.title}</Badge>
          </div>
          <p className="mt-0.5 text-[13px] text-zinc-600">
            Hook · B-Roll · CTA libraries — generate hook × broll × CTA variants
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="primary"
            size="md"
            icon={batching ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <Layers className="h-3.5 w-3.5" />}
            onClick={handleGenerateAllVariants}
            disabled={batching || !canBatch}
            title={
              !canBatch
                ? 'Upload at least one b-roll clip (hook/CTA optional — we reuse b-roll when empty)'
                : `Generate all ${maxCombos} unique hook × broll × CTA combos`
            }
          >
            {batching ? 'Building…' : `Generate all (${maxCombos})`}
          </Button>
          <Button
            variant="secondary"
            size="md"
            onClick={handleBatchGenerate}
            disabled={batching || !canBatch}
            title={`Generate ${batchCount} videos from available combos`}
          >
            Batch {batchCount}
          </Button>
          <Button
            variant="secondary"
            size="md"
            icon={<Zap className="h-3.5 w-3.5" />}
            onClick={handleGenerate}
            disabled={generating || brollClips.length === 0 || avatar.usernames?.length === 0}
            loading={generating}
          >
            {generating ? 'Generating…' : `Legacy ${avatar.videoCount}`}
          </Button>
        </div>
      </header>
      {selectedAudioId && (
        <div className="flex shrink-0 items-center gap-2 border-b border-blue-200 bg-blue-50 px-4 py-1.5 text-[12px] text-blue-800 sm:px-6">
          <Music size={12} />
          Audio: {audioList.find(a => a.id === selectedAudioId)?.title || 'Selected'}
        </div>
      )}

      <div className="flex min-h-0 flex-1">
        <aside className="flex w-80 shrink-0 flex-col overflow-y-auto border-r border-zinc-200 bg-white p-4">
          {/* Unified Clip Bank with Hook / B-Roll / CTA / Demo tabs.
              Upload routes to whichever tab is currently selected. */}
          <div className="mb-6">
            <SectionHeader
              title="Clip Bank"
              action={
                <>
                  <Button
                    variant="secondary"
                    size="sm"
                    icon={<Upload size={14} />}
                    onClick={() => clipUploadRef.current?.click()}
                    disabled={uploadingClip}
                  >
                    {uploadingClip ? '…' : `Add ${CLIP_TAB_META[clipTab].label}`}
                  </Button>
                  <input
                    ref={clipUploadRef}
                    type="file"
                    accept="video/*"
                    multiple
                    onChange={e => handleClipUpload(e.target.files, clipTab)}
                    className="hidden"
                    disabled={uploadingClip}
                  />
                </>
              }
            />
            <Tabs
              value={clipTab}
              onChange={(v) => setClipTab(v as ClipTab)}
              options={(['hook', 'broll', 'cta', 'demo'] as ClipTab[]).map((t) => ({
                id: t,
                label: CLIP_TAB_META[t].label,
                count: clipsByTab[t].length,
              }))}
            />
            <p className="mb-2 mt-2 text-[11px] leading-snug text-zinc-500">
              {CLIP_TAB_META[clipTab].hint}
            </p>
            {/* Group-filter chip strip. Only meaningful for broll/cta (which
                participate in group-aware combo matching). Hook/demo are
                always treated as wildcards. */}
            {(clipTab === 'broll' || clipTab === 'cta') && clipGroups.length > 0 && (
              <div className="flex flex-wrap gap-1 mb-2">
                <button
                  type="button"
                  onClick={() => setGroupFilter(null)}
                  className={`rounded-full px-2 py-0.5 text-[11px] ring-1 ring-inset transition ${
                    groupFilter === null
                      ? 'bg-zinc-900 text-white ring-zinc-900'
                      : 'bg-zinc-50 text-zinc-600 ring-zinc-200 hover:bg-zinc-100'
                  }`}
                >
                  All ({clipsByTab[clipTab].length})
                </button>
                {clipGroups.map((g) => {
                  const n = clipsByTab[clipTab].filter((c) => c.clipGroupId === g.id).length
                  return (
                    <button
                      key={g.id}
                      type="button"
                      onClick={() => setGroupFilter(g.id)}
                      className={`rounded-full px-2 py-0.5 text-[11px] ring-1 ring-inset transition ${
                        groupFilter === g.id
                          ? 'bg-zinc-900 text-white ring-zinc-900'
                          : 'bg-zinc-50 text-zinc-600 ring-zinc-200 hover:bg-zinc-100'
                      }`}
                    >
                      {g.name} ({n})
                    </button>
                  )
                })}
              </div>
            )}
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {(() => {
                const filtered =
                  (clipTab === 'broll' || clipTab === 'cta') && groupFilter !== null
                    ? clipsByTab[clipTab].filter((c) => c.clipGroupId === groupFilter)
                    : clipsByTab[clipTab]
                if (filtered.length === 0) {
                  return (
                    <div className="rounded-lg border border-dashed border-zinc-200 py-6 text-center text-[12px] text-zinc-500">
                      <Film size={24} className="mx-auto mb-1 opacity-40 text-zinc-400" />
                      No {CLIP_TAB_META[clipTab].label} clips {groupFilter ? 'in this group' : 'yet'}
                    </div>
                  )
                }
                return filtered.map((clip) => (
                  <ClipItem
                    key={clip.id}
                    clip={clip}
                    groups={clipGroups}
                    onDelete={handleDeleteClip}
                    onPreview={openPreview}
                    onAssignGroup={handleAssignClipGroup}
                  />
                ))
              })()}
            </div>
          </div>

          {/* Character Groups — voice / character buckets that constrain
              broll↔cta pairings in the combo generator. Null group on a clip
              = wildcard (pairs with anything). Creating groups is how you
              produce coherent videos when one avatar hosts multiple voices
              (e.g. Hamster King + Alpha Dogg). */}
          <div className="mb-6">
            <SectionHeader
              title="Character Groups"
              description="B-roll pairs only with CTA from the same group (or wildcard)."
            />
            <div className="mb-2 flex gap-1">
              <input
                type="text"
                value={newGroupName}
                onChange={(e) => setNewGroupName(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault()
                    handleCreateGroup()
                  }
                }}
                placeholder="e.g. Hamster King"
                className="input flex-1 text-sm"
                disabled={creatingGroup}
              />
              <Button
                variant="secondary"
                size="sm"
                icon={<Plus size={14} />}
                onClick={handleCreateGroup}
                disabled={creatingGroup || !newGroupName.trim()}
                title="Create group"
              />
            </div>
            <div className="max-h-40 space-y-1 overflow-y-auto">
              {clipGroups.length === 0 ? (
                <div className="rounded-lg border border-dashed border-zinc-200 py-3 text-center text-[12px] text-zinc-500">
                  No groups yet — everything is wildcard
                </div>
              ) : (
                clipGroups.map((g) => (
                  <GroupRow
                    key={g.id}
                    group={g}
                    onRename={handleRenameGroup}
                    onDelete={handleDeleteGroup}
                  />
                ))
              )}
            </div>
          </div>

          {/* Intro/Outro Section */}
          <div className="mb-6">
            <SectionHeader title="Intro & outro" description="Stitch on AI-generated and webhook videos." />
            <div className="space-y-3">
              <div className="space-y-2 rounded-lg bg-zinc-50 p-3 ring-1 ring-inset ring-zinc-200">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Badge tone="emerald">INTRO</Badge>
                    <span className="text-sm truncate max-w-[120px]">
                      {avatar.introPath ? avatar.introPath.split(/[/\\]/).pop() : 'Not set'}
                    </span>
                  </div>
                  <Button
                    variant="secondary"
                    size="sm"
                    icon={<Upload size={12} />}
                    onClick={() => introUploadRef.current?.click()}
                    disabled={uploadingIntro}
                  >
                    {uploadingIntro ? '…' : 'Upload'}
                  </Button>
                  <input
                    ref={introUploadRef}
                    type="file"
                    accept="video/*"
                    onChange={e => handleIntroUpload(e.target.files)}
                    className="hidden"
                    disabled={uploadingIntro}
                  />
                </div>
                <label className="flex items-center gap-2 text-xs cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={avatar.introEnabled}
                    disabled={!avatar.introPath || savingToggle}
                    onChange={e => handleToggleIntroEnabled(e.target.checked)}
                    className="rounded border-zinc-300"
                  />
                  <span className={avatar.introPath ? 'text-zinc-800' : 'text-zinc-500'}>
                    Stitch on AI-generated videos
                  </span>
                </label>
              </div>
              <div className="space-y-2 rounded-lg bg-zinc-50 p-3 ring-1 ring-inset ring-zinc-200">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Badge tone="amber">OUTRO</Badge>
                    <span className="text-sm truncate max-w-[120px]">
                      {avatar.outroPath ? avatar.outroPath.split(/[/\\]/).pop() : 'Not set'}
                    </span>
                  </div>
                  <Button
                    variant="secondary"
                    size="sm"
                    icon={<Upload size={12} />}
                    onClick={() => outroUploadRef.current?.click()}
                    disabled={uploadingOutro}
                  >
                    {uploadingOutro ? '…' : 'Upload'}
                  </Button>
                  <input
                    ref={outroUploadRef}
                    type="file"
                    accept="video/*"
                    onChange={e => handleOutroUpload(e.target.files)}
                    className="hidden"
                    disabled={uploadingOutro}
                  />
                </div>
                <label className="flex items-center gap-2 text-xs cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={avatar.outroEnabled}
                    disabled={!avatar.outroPath || savingToggle}
                    onChange={e => handleToggleOutroEnabled(e.target.checked)}
                    className="rounded border-zinc-300"
                  />
                  <span className={avatar.outroPath ? 'text-zinc-800' : 'text-zinc-500'}>
                    Stitch on AI-generated videos
                  </span>
                </label>
              </div>
            </div>
          </div>
        </aside>

        <main className="min-w-0 flex-1 overflow-y-auto p-4 sm:p-6">
          <Card className="mb-6 p-4">
            <SectionHeader title="Generation settings" />
            <div className="grid grid-cols-1 gap-3">
              {/* Legacy videoCount */}
              <div className="flex items-center gap-4">
                <label className="w-40 text-sm text-zinc-600">Legacy videos per batch:</label>
                <input
                  type="number"
                  min={1}
                  max={50}
                  value={avatar.videoCount}
                  onChange={e => handleUpdateVideoCount(Number(e.target.value))}
                  className="input w-20"
                />
                <span className="text-xs text-zinc-500">
                  Across {avatar.usernames?.length || 0} accounts
                </span>
              </div>
              {/* Brolls per video (1..3) */}
              <div className="flex items-center gap-4">
                <label className="w-40 text-sm text-zinc-600">B-rolls per video:</label>
                <input
                  type="range"
                  min={1}
                  max={3}
                  step={1}
                  value={brollsPerVideo}
                  onChange={e => handleUpdateBrollsPerVideo(Number(e.target.value))}
                  className="flex-1 accent-zinc-900"
                />
                <span className="min-w-[2.25rem] rounded-md bg-zinc-100 px-2 py-0.5 text-center font-mono text-sm text-zinc-800">
                  {brollsPerVideo}
                </span>
              </div>
              <div className="flex items-center gap-4">
                <label className="w-40 text-sm text-zinc-600">Batch-generate count:</label>
                <input
                  type="number"
                  min={1}
                  max={200}
                  value={batchCount}
                  onChange={e => setBatchCount(Math.max(1, Math.min(200, Number(e.target.value) || 1)))}
                  className="input w-20"
                />
                <span className="text-xs text-zinc-500">
                  Up to {maxCombos} unique combos available
                </span>
              </div>
              <div className="flex items-center gap-4">
                <label className="w-40 text-sm text-zinc-600">Caption variants:</label>
                <input
                  type="number"
                  min={1}
                  max={5}
                  value={captionVariantsPerVideo}
                  onChange={e => setCaptionVariantsPerVideo(Math.max(1, Math.min(5, Number(e.target.value) || 1)))}
                  className="input w-20"
                  title="Alternate Snapchat hooks stored per video"
                />
                <label className="flex items-center gap-2 text-sm text-zinc-600">
                  <input
                    type="checkbox"
                    checked={analyzeVideosForCaptions}
                    onChange={e => setAnalyzeVideosForCaptions(e.target.checked)}
                    className="rounded border-zinc-300"
                  />
                  Analyze hook clips (vision + audio)
                </label>
              </div>
            </div>
          </Card>

          <Card className="mb-6 p-4">
            <SectionHeader
              title="AI Auto-Edit"
              description="Claude builds an edit plan from your clips. Review before render."
              action={
                (avatar.introEnabled || avatar.outroEnabled) ? (
                  <Badge tone="amber">
                    {[avatar.introEnabled && 'intro', avatar.outroEnabled && 'outro'].filter(Boolean).join(' + ')} stitched
                  </Badge>
                ) : undefined
              }
            />
            <Badge tone="blue" className="mb-3">Claude</Badge>
            <textarea
              value={planBrief}
              onChange={e => setPlanBrief(e.target.value)}
              placeholder="Optional brief: e.g. '30s Reel about fitness transformation, punchy tone'"
              rows={2}
              className="input mb-3 w-full resize-none text-sm"
            />
            <Button
              variant="primary"
              size="md"
              className="w-full"
              icon={
                generatingPlan ? (
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Wand2 className="h-3.5 w-3.5" />
                )
              }
              onClick={handleGeneratePlan}
              disabled={generatingPlan || !avatar.clips || avatar.clips.length === 0}
              loading={generatingPlan}
            >
              {generatingPlan ? 'Claude is thinking…' : 'Generate edit plan'}
            </Button>
            {(!avatar.clips || avatar.clips.length === 0) && (
              <p className="mt-2 text-center text-xs text-zinc-500">
                Upload at least one b-roll clip first
              </p>
            )}
          </Card>

          <Card className="mb-6 p-4">
            <SectionHeader
              title="Hook Bank"
              action={
                hookBankLoading ? (
                  <RefreshCw size={14} className="animate-spin text-zinc-400" />
                ) : (
                  <Badge tone="default">
                    {hookBank.length} total ({hookBank.filter(h => h.isSeed).length} seeds)
                  </Badge>
                )
              }
            />
            <p className="mb-3 text-xs text-zinc-600">
              Hook captions overlay on every batch video in Snapchat yellow-bar style. Em-dashes, smart quotes and ellipses are
              stripped server-side so TikTok/IG captions look clean.
            </p>
            <Button
              variant="secondary"
              size="sm"
              className="mb-3"
              icon={
                captionSuggestingId === 'hook-preview' ? (
                  <RefreshCw size={14} className="animate-spin" />
                ) : (
                  <Sparkles size={14} />
                )
              }
              onClick={handleAnalyzeHookClip}
              disabled={!hookClips.length || captionSuggestingId === 'hook-preview'}
            >
              Analyze hook clip for Snapchat captions
            </Button>

            {/* Add seed hooks by pasting (one per line) */}
            <div className="mb-3">
              <div className="mb-1 text-[11px] font-medium uppercase text-zinc-500">Seed hooks</div>
              <textarea
                value={hookBankInput}
                onChange={(e) => setHookBankInput(e.target.value)}
                rows={3}
                placeholder={'Paste one hook per line...\nyou need to try this\nI can\'t believe this works'}
                className="input w-full resize-none text-sm"
              />
              <Button
                variant="secondary"
                size="sm"
                className="mt-2"
                icon={<ListPlus size={14} />}
                onClick={handleAddHooksFromInput}
                disabled={generatingHooks || !hookBankInput.trim()}
                loading={generatingHooks}
              >
                Add {hookBankInput.split(/\r?\n/).filter((l) => l.trim()).length || 'lines'}
              </Button>
            </div>

            <div className="mb-3 border-t border-zinc-200 pt-3">
              <div className="mb-1 flex items-center gap-1 text-[11px] font-medium uppercase text-zinc-500">
                <Wand2 size={11} /> Generate variants with Claude
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={hookVariantSeed}
                  onChange={(e) => setHookVariantSeed(e.target.value)}
                  placeholder="Seed hook idea… e.g. the glow up is unreal"
                  className="input flex-1 text-sm"
                />
                <input
                  type="number"
                  min={1}
                  max={30}
                  value={hookVariantCount}
                  onChange={(e) => setHookVariantCount(Math.max(1, Math.min(30, Number(e.target.value) || 10)))}
                  className="input w-16 text-sm"
                  title="Number of variants"
                />
                <Button
                  variant="primary"
                  size="md"
                  icon={
                    generatingHooks ? (
                      <RefreshCw size={14} className="animate-spin" />
                    ) : (
                      <Sparkles size={14} />
                    )
                  }
                  onClick={handleGenerateHookVariants}
                  disabled={generatingHooks || !hookVariantSeed.trim()}
                >
                  {generatingHooks ? 'Thinking…' : 'Generate'}
                </Button>
              </div>
            </div>

            {/* Rejected preview — always surface them to the user for debugging. */}
            {hookRejections.length > 0 && (
              <div className="mb-3 rounded-lg border border-rose-200 bg-rose-50 p-2">
                <div className="mb-1 text-[11px] font-medium uppercase text-rose-700">
                  Rejected ({hookRejections.length})
                </div>
                <ul className="max-h-24 space-y-0.5 overflow-y-auto text-xs text-zinc-600">
                  {hookRejections.slice(0, 8).map((r, i) => (
                    <li key={i} className="truncate">“{r.raw}” — {r.reason}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Active hook list */}
            <div className="max-h-64 space-y-1 overflow-y-auto">
              {hookBank.length === 0 ? (
                <div className="py-4 text-center text-sm text-zinc-500">
                  No hooks yet. Paste seeds above or generate variants.
                </div>
              ) : (
                hookBank.map((h) => (
                  <div
                    key={h.id}
                    className="group flex items-center gap-2 rounded-lg bg-zinc-50 p-2 text-sm ring-1 ring-inset ring-zinc-200"
                  >
                    <Badge tone={h.isSeed ? 'rose' : 'blue'}>{h.isSeed ? 'seed' : 'claude'}</Badge>
                    <span className="flex-1 truncate text-zinc-800">{h.text}</span>
                    <button
                      type="button"
                      onClick={() => handleDeleteHook(h.id)}
                      className="p-1 text-zinc-400 opacity-0 transition hover:text-rose-600 group-hover:opacity-100"
                      title="Delete hook"
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                ))
              )}
            </div>
          </Card>

          {batchResult && (
            <Card className="mb-6 p-4">
              <SectionHeader
                title="Batch result"
                action={
                  <>
                    <Badge tone="default">
                      {batchResult.generated} of {batchResult.availableCombos} combos
                    </Badge>
                    <button
                      type="button"
                      onClick={() => setBatchResult(null)}
                      className="ml-2 rounded-lg p-1 text-zinc-400 transition hover:bg-zinc-100 hover:text-zinc-700"
                      title="Dismiss"
                    >
                      <X size={16} />
                    </button>
                  </>
                }
              />
              <div className="max-h-80 space-y-2 overflow-y-auto">
                {batchResult.videos.map((v) => {
                  const rendering = renderingBatchIds.has(v.id)
                  const done = v.status === 'completed'
                  const alternatives = v.plan.captionAlternatives ?? []
                  const suggesting = captionSuggestingId === v.id
                  return (
                    <div key={v.id} className="rounded-lg bg-zinc-50 p-2 ring-1 ring-inset ring-zinc-200">
                      <div className="flex items-center gap-2">
                        <MessageSquare size={14} className="shrink-0 text-zinc-500" />
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-sm font-medium text-zinc-900">{v.captionText}</div>
                          <div className="text-[11px] text-zinc-500">
                            {v.plan.clips.length} clips · {v.plan.totalDurationSec.toFixed(1)}s · snapchat overlay
                          </div>
                        </div>
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={suggesting}
                          onClick={() => handleRegenerateBatchCaptions(v.id)}
                          icon={
                            suggesting ? (
                              <RefreshCw size={12} className="animate-spin" />
                            ) : (
                              <Wand2 size={12} />
                            )
                          }
                          title="Regenerate caption suggestions"
                        />
                        <Button
                          variant="primary"
                          size="sm"
                          disabled={rendering || done}
                          onClick={() => handleRenderBatchVideo(v.id)}
                          icon={
                            rendering ? (
                              <RefreshCw size={12} className="animate-spin" />
                            ) : done ? (
                              <Check size={12} />
                            ) : (
                              <Play size={12} />
                            )
                          }
                        >
                          {rendering ? 'Rendering' : done ? 'Done' : 'Render'}
                        </Button>
                      </div>
                      {alternatives.length > 1 && (
                        <div className="mt-2 flex flex-wrap gap-1">
                          {alternatives.map((alt) => (
                            <button
                              key={alt}
                              type="button"
                              onClick={() => handlePickBatchCaption(v.id, alt)}
                              className={`rounded-full px-2 py-0.5 text-[11px] transition ${
                                alt === v.captionText
                                  ? 'bg-zinc-900 font-semibold text-white ring-1 ring-zinc-700'
                                  : 'bg-white text-zinc-700 ring-1 ring-zinc-200 hover:bg-zinc-100'
                              }`}
                            >
                              {alt}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </Card>
          )}

          <Card className="mb-6 p-4">
            <SectionHeader
              title="Accounts (usernames)"
              action={
                <span className="text-[13px] text-zinc-500">{avatar.usernames?.length || 0} accounts</span>
              }
            />
            <div className="mb-4 flex gap-2">
              <input
                type="text"
                placeholder="@username"
                value={newUsername}
                onChange={e => setNewUsername(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && handleAddUsername()}
                className="input flex-1"
              />
              <Button
                variant="primary"
                size="md"
                icon={<Plus size={18} />}
                onClick={handleAddUsername}
                disabled={!newUsername.trim()}
              />
            </div>
            <div className="space-y-2">
              {avatar.usernames?.map(username => (
                <div key={username.id} className="flex items-center justify-between rounded-lg bg-zinc-50 p-2 ring-1 ring-inset ring-zinc-200">
                  <div className="flex items-center gap-2">
                    <User size={14} className="text-zinc-500" />
                    <span className="text-zinc-900">{username.handle}</span>
                    <Badge tone="default">{username.platform}</Badge>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDeleteUsername(username.id)}
                    className="rounded p-1 text-zinc-400 transition hover:text-rose-600"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
              {(!avatar.usernames || avatar.usernames.length === 0) && (
                <div className="py-4 text-center text-sm text-zinc-500">
                  Add accounts to distribute generated videos
                </div>
              )}
            </div>
          </Card>

          <div className="mb-6">
            <WorkflowMusicSection
              compact
              durationS={15}
              selection={musicSelection}
              onSelect={(sel) => void handleWorkflowMusicSelect(sel)}
              description={
                importingMusic
                  ? 'Importing track into B-roll audio library…'
                  : 'Pick a Spotify/TikTok track — it is imported below and used when you generate videos.'
              }
            />
          </div>

          <Card className="mb-6 p-4">
            <SectionHeader
              title="Trending audio"
              action={
                <>
                  <Button
                    variant="secondary"
                    size="sm"
                    icon={<Upload size={12} />}
                    onClick={() => audioUploadRef.current?.click()}
                    disabled={uploadingAudio}
                  >
                    {uploadingAudio ? '…' : 'Upload'}
                  </Button>
                  <input
                    ref={audioUploadRef}
                    type="file"
                    accept="audio/*"
                    onChange={e => handleUploadAudio(e.target.files)}
                    className="hidden"
                    disabled={uploadingAudio}
                  />
                </>
              }
            />
            <div className="mb-4 flex gap-2">
              <input
                type="text"
                placeholder="Niche (e.g. fitness, beauty…)"
                value={scrapeNiche}
                onChange={e => setScrapeNiche(e.target.value)}
                className="input flex-1 text-sm"
              />
              <Button
                variant="primary"
                size="md"
                icon={<Search size={14} />}
                onClick={handleScrapeAudio}
                disabled={scrapingAudio}
                loading={scrapingAudio}
              >
                {scrapingAudio ? 'Scraping…' : 'Find trending'}
              </Button>
            </div>
            {selectedAudioId && (
              <div className="mb-3 flex items-center gap-2 rounded-lg bg-blue-50 p-2 ring-1 ring-inset ring-blue-200">
                <Music size={14} className="text-blue-700" />
                <span className="flex-1 truncate text-sm text-blue-900">
                  {audioList.find(a => a.id === selectedAudioId)?.title || 'Selected'}
                </span>
                <button
                  type="button"
                  onClick={() => setSelectedAudioId(null)}
                  className="text-zinc-500 transition hover:text-rose-600"
                >
                  <X size={14} />
                </button>
              </div>
            )}
            <div className="max-h-64 space-y-2 overflow-y-auto">
              {audioList.length === 0 ? (
                <div className="py-4 text-center text-sm text-zinc-500">
                  No audio yet. Find trending sounds or upload your own.
                </div>
              ) : (
                audioList.map(audio => (
                  <div
                    key={audio.id}
                    role="button"
                    tabIndex={0}
                    className={`group flex cursor-pointer items-center gap-2 rounded-lg p-2 transition ${
                      selectedAudioId === audio.id
                        ? 'bg-blue-50 ring-1 ring-inset ring-blue-300'
                        : 'bg-zinc-50 ring-1 ring-inset ring-zinc-200 hover:bg-zinc-100'
                    }`}
                    onClick={() => setSelectedAudioId(selectedAudioId === audio.id ? null : audio.id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        setSelectedAudioId(selectedAudioId === audio.id ? null : audio.id)
                      }
                    }}
                  >
                    <div className={`flex h-8 w-8 items-center justify-center rounded-md ${
                      selectedAudioId === audio.id ? 'bg-zinc-900 text-white' : 'bg-zinc-200 text-zinc-600'
                    }`}>
                      {selectedAudioId === audio.id
                        ? <Check size={14} />
                        : <Music size={14} />
                      }
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm text-zinc-900">{audio.title}</div>
                      <div className="truncate text-xs text-zinc-500">
                        {audio.artist || 'Unknown'} · {audio.platform}
                        {audio.genre ? ` · ${audio.genre}` : ''}
                      </div>
                    </div>
                    <div className="flex items-center gap-1">
                      <Badge
                        tone={
                          audio.status === 'ready' ? 'emerald' :
                          audio.status === 'discovered' ? 'amber' :
                          'default'
                        }
                      >
                        {audio.status}
                      </Badge>
                      {audio.status === 'discovered' && (
                        <label
                          className="cursor-pointer rounded p-1 text-zinc-400 transition hover:text-zinc-700"
                          title="Attach audio file"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <Upload size={12} />
                          <input
                            type="file"
                            accept="audio/*"
                            onChange={e => { e.stopPropagation(); handleAttachAudioFile(audio.id, e.target.files) }}
                            className="hidden"
                          />
                        </label>
                      )}
                      <button
                        type="button"
                        onClick={e => { e.stopPropagation(); handleDeleteAudio(audio.id) }}
                        className="rounded p-1 text-zinc-400 opacity-0 transition hover:text-rose-600 group-hover:opacity-100"
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
            <p className="mt-2 text-xs text-zinc-500">
              Select audio to overlay on generated videos. Discovered tracks need an MP3/WAV attached.
            </p>
          </Card>

          <Card className="mb-6 p-4">
            <SectionHeader
              title="Generated videos"
              action={
                <button
                  type="button"
                  onClick={refreshStatus}
                  className="rounded-lg p-1 text-zinc-400 transition hover:bg-zinc-100 hover:text-zinc-700"
                >
                  <RefreshCw size={16} />
                </button>
              }
            />
            {stats && stats.total > 0 ? (
              <>
                <div className="mb-4 grid grid-cols-4 gap-3 text-center">
                  {[
                    { label: 'Completed', value: stats.completed, className: '' },
                    { label: 'Rendering', value: stats.rendering, className: 'text-amber-700' },
                    { label: 'Pending', value: stats.pending, className: '' },
                    { label: 'Failed', value: stats.failed, className: 'text-rose-600' },
                  ].map((s) => (
                    <div key={s.label} className="rounded-lg bg-zinc-50 p-3 ring-1 ring-inset ring-zinc-200">
                      <div className={`text-2xl font-semibold text-zinc-900 ${s.className}`}>{s.value}</div>
                      <div className="text-xs text-zinc-500">{s.label}</div>
                    </div>
                  ))}
                </div>
                <div className="max-h-64 space-y-2 overflow-y-auto">
                  {generatedVideos.filter(v => v.status === 'completed' && v.outputPath).map(video => {
                    const videoUrl = getGeneratedVideoUrl(video)
                    return (
                      <div key={video.id} className="group flex items-center gap-2 rounded-lg bg-zinc-50 p-2 ring-1 ring-inset ring-zinc-200">
                        <button
                          type="button"
                          onClick={() => openPreview(videoUrl, `Generated - ${video.username?.handle || 'Video'}`)}
                          className="flex h-8 w-12 items-center justify-center rounded bg-zinc-200 transition hover:bg-emerald-100"
                        >
                          <Play size={14} className="text-emerald-700" />
                        </button>
                        <div
                          className="min-w-0 flex-1 cursor-pointer"
                          onClick={() => openPreview(videoUrl, `Generated - ${video.username?.handle || 'Video'}`)}
                        >
                          <div className="truncate text-sm text-zinc-900">{video.username?.handle || 'Unknown'}</div>
                          <div className="truncate text-xs text-zinc-500">{video.captionText?.slice(0, 50)}…</div>
                        </div>
                        <a
                          href={videoUrl}
                          download
                          className="rounded p-1 text-zinc-400 opacity-0 transition hover:text-zinc-900 group-hover:opacity-100"
                        >
                          <Download size={14} />
                        </a>
                      </div>
                    )
                  })}
                </div>
              </>
            ) : (
              <div className="py-4 text-center text-sm text-zinc-500">
                No videos generated yet. Run a batch or legacy generate to start.
              </div>
            )}
          </Card>

          <Card className="p-4">
            <SectionHeader
              title="Incoming videos (AI UGC)"
              action={
                <button
                  type="button"
                  onClick={loadAvatar}
                  className="rounded-lg p-1 text-zinc-400 transition hover:bg-zinc-100 hover:text-zinc-700"
                >
                  <RefreshCw size={16} />
                </button>
              }
            />
            {incomingVideos.length > 0 ? (
              <div className="max-h-48 space-y-2 overflow-y-auto">
                {incomingVideos.map(video => {
                  const videoUrl = getIncomingVideoUrl(video)
                  const canPreview = video.status === 'completed' && videoUrl
                  return (
                    <div key={video.id} className="flex items-center gap-2 rounded-lg bg-zinc-50 p-2 ring-1 ring-inset ring-zinc-200">
                      {canPreview ? (
                        <button
                          type="button"
                          onClick={() => openPreview(videoUrl, `Incoming - ${video.id.slice(0, 8)}`)}
                          className="flex h-8 w-10 items-center justify-center rounded bg-zinc-200 transition hover:bg-zinc-300"
                        >
                          <Play size={14} className="text-zinc-700" />
                        </button>
                      ) : (
                        <div className="flex h-8 w-10 items-center justify-center rounded bg-zinc-200">
                          <Video size={14} className="text-zinc-500" />
                        </div>
                      )}
                      <div
                        className={`min-w-0 flex-1 ${canPreview ? 'cursor-pointer' : ''}`}
                        onClick={() => canPreview && openPreview(videoUrl, `Incoming - ${video.id.slice(0, 8)}`)}
                      >
                        <span className="block truncate text-sm text-zinc-900">{video.id.slice(0, 8)}…</span>
                      </div>
                      <Badge
                        tone={
                          video.status === 'completed' ? 'emerald' :
                          video.status === 'processing' ? 'amber' :
                          video.status === 'failed' ? 'rose' :
                          'default'
                        }
                      >
                        {video.status}
                      </Badge>
                    </div>
                  )
                })}
              </div>
            ) : (
              <div className="py-4 text-center text-sm text-zinc-500">
                <p>No incoming videos yet.</p>
                <p className="mt-1 text-xs">
                  Webhook:{' '}
                  <code className="rounded bg-zinc-100 px-1 text-zinc-700">
                    /api/webhook/receive/{avatar.id}
                  </code>
                </p>
              </div>
            )}
          </Card>
        </main>
      </div>

      {/* Video Preview Modal */}
      {previewUrl && (
        <VideoPreviewModal url={previewUrl} title={previewTitle} onClose={closePreview} />
      )}

      {/* AI Auto-Edit Plan Preview Modal */}
      {currentPlan && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-900/40 p-4 backdrop-blur-sm">
          <Card className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden p-0">
            <div className="flex items-center justify-between border-b border-zinc-200 px-4 py-3">
              <div className="flex items-center gap-2">
                <Sparkles size={20} className="text-zinc-700" />
                <h2 className="font-semibold text-zinc-900">AI edit plan review</h2>
                <Badge tone="default">{currentPlan.model}</Badge>
              </div>
              <button
                type="button"
                onClick={handleRejectPlan}
                className="rounded-lg p-1 text-zinc-400 transition hover:bg-zinc-100 hover:text-zinc-700"
              >
                <X size={18} />
              </button>
            </div>
            <div className="flex-1 space-y-4 overflow-y-auto p-4">
              <div className="rounded-lg bg-zinc-50 p-3 ring-1 ring-inset ring-zinc-200">
                <div className="mb-1 text-xs font-medium uppercase text-zinc-500">Hook caption</div>
                <div className="text-lg font-semibold text-zinc-900">“{currentPlan.plan.hookCaption}”</div>
              </div>
              <div className="grid grid-cols-3 gap-2 text-center">
                {[
                  { label: 'Duration', value: `${currentPlan.plan.totalDurationSec.toFixed(1)}s` },
                  { label: 'Clips used', value: String(currentPlan.plan.clips.length) },
                  { label: 'Music mood', value: currentPlan.plan.musicMood },
                ].map((item) => (
                  <div key={item.label} className="rounded-lg bg-zinc-50 p-2 ring-1 ring-inset ring-zinc-200">
                    <div className="text-xs text-zinc-500">{item.label}</div>
                    <div className="font-semibold capitalize text-zinc-900">{item.value}</div>
                  </div>
                ))}
              </div>
              <div>
                <div className="mb-2 text-xs font-medium uppercase text-zinc-500">Cuts</div>
                <div className="space-y-1">
                  {currentPlan.plan.clips.map((c, i) => {
                    const src = avatar?.clips?.find(cl => cl.id === c.clipId)
                    return (
                      <div key={i} className="flex items-center justify-between rounded bg-zinc-50 p-2 text-sm ring-1 ring-inset ring-zinc-200">
                        <span className="truncate text-zinc-900">
                          {i + 1}. {src?.filename ?? c.clipId.slice(0, 8)}
                        </span>
                        <span className="text-xs text-zinc-500">
                          {c.startSec.toFixed(1)}s → {c.endSec.toFixed(1)}s
                          <span className="ml-2">({(c.endSec - c.startSec).toFixed(1)}s)</span>
                        </span>
                      </div>
                    )
                  })}
                </div>
              </div>
              {currentPlan.plan.captions.length > 0 && (
                <div>
                  <div className="mb-2 text-xs font-medium uppercase text-zinc-500">
                    Captions ({currentPlan.plan.captions.length})
                  </div>
                  <div className="space-y-1">
                    {currentPlan.plan.captions.map((cap, i) => (
                      <div key={i} className="rounded bg-zinc-50 p-2 text-sm ring-1 ring-inset ring-zinc-200">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-zinc-900">“{cap.text}”</span>
                          <span className="shrink-0 text-xs text-zinc-500">
                            {cap.style || 'snapchat'} · {cap.position} · {cap.startSec.toFixed(1)}s–{(cap.startSec + cap.durationSec).toFixed(1)}s
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              {currentPlan.plan.captionAlternatives && currentPlan.plan.captionAlternatives.length > 1 && (
                <div>
                  <div className="mb-2 text-xs font-medium uppercase text-zinc-500">Caption variants</div>
                  <div className="flex flex-wrap gap-1">
                    {currentPlan.plan.captionAlternatives.map((alt) => (
                      <span
                        key={alt}
                        className={`rounded-full px-2 py-0.5 text-xs ${
                          alt === currentPlan.plan.hookCaption
                            ? 'bg-zinc-900 font-semibold text-white'
                            : 'bg-zinc-100 text-zinc-700'
                        }`}
                      >
                        {alt}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              <div className="rounded-lg bg-zinc-50 p-3 ring-1 ring-inset ring-zinc-200">
                <div className="mb-1 text-xs font-medium uppercase text-zinc-500">Claude&apos;s reasoning</div>
                <div className="text-sm italic text-zinc-700">{currentPlan.plan.reasoning}</div>
              </div>
              {(avatar?.introEnabled || avatar?.outroEnabled) && (
                <div className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900 ring-1 ring-inset ring-amber-200">
                  <Film size={14} className="mr-1 inline" />
                  {[avatar?.introEnabled && 'intro', avatar?.outroEnabled && 'outro'].filter(Boolean).join(' + ')}
                  {' '}will be stitched on render.
                </div>
              )}
            </div>
            <div className="flex gap-2 border-t border-zinc-200 p-4">
              <Button
                variant="secondary"
                size="md"
                className="flex-1"
                onClick={handleRejectPlan}
                disabled={renderingPlan}
              >
                Reject
              </Button>
              <Button
                variant="primary"
                size="md"
                className="flex-1"
                icon={
                  renderingPlan ? (
                    <RefreshCw className="h-4 w-4 animate-spin" />
                  ) : (
                    <Play className="h-4 w-4" />
                  )
                }
                onClick={handleRenderPlan}
                disabled={renderingPlan}
                loading={renderingPlan}
              >
                {renderingPlan ? 'Rendering…' : 'Render video'}
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  )
}

/**
 * A clip row in the Clip Bank.
 *
 * For broll/cta clips we render an inline group picker so users can tag
 * each clip with its character/voice group without leaving the list.
 * Hooks/demo clips don't participate in group matching — when `groups` is
 * empty or undefined, the picker is hidden automatically.
 */
function ClipItem({
  clip,
  groups = [],
  onDelete,
  onPreview,
  onAssignGroup,
}: {
  clip: Clip
  groups?: ClipGroup[]
  onDelete: (id: string) => void
  onPreview: (url: string, title: string) => void
  onAssignGroup?: (clipId: string, clipGroupId: string | null) => void
}) {
  const videoUrl = getClipUrl(clip)
  const supportsGroup = (clip.type === 'broll' || clip.type === 'cta') && groups.length > 0 && !!onAssignGroup

  return (
    <div className="group flex items-center gap-2 rounded-lg bg-zinc-50 p-2 ring-1 ring-inset ring-zinc-200">
      <button
        type="button"
        onClick={() => onPreview(videoUrl, clip.filename)}
        className="flex h-8 w-12 shrink-0 items-center justify-center rounded bg-zinc-200 transition hover:bg-zinc-300"
      >
        <Play size={14} className="text-zinc-700" />
      </button>
      <div className="min-w-0 flex-1 cursor-pointer" onClick={() => onPreview(videoUrl, clip.filename)}>
        <div className="truncate text-sm text-zinc-900">{clip.filename}</div>
        <div className="text-xs text-zinc-500">
          {clip.duration ? formatDuration(clip.duration) : 'No duration'}
        </div>
      </div>
      {supportsGroup && (
        <select
          value={clip.clipGroupId ?? ''}
          onChange={(e) => onAssignGroup!(clip.id, e.target.value || null)}
          onClick={(e) => e.stopPropagation()}
          className="input max-w-[90px] py-0.5 text-[11px]"
          title="Character / voice group"
        >
          <option value="">— wildcard —</option>
          {groups.map((g) => (
            <option key={g.id} value={g.id}>{g.name}</option>
          ))}
        </select>
      )}
      <button
        type="button"
        onClick={() => onDelete(clip.id)}
        className="shrink-0 rounded p-1 text-zinc-400 opacity-0 transition hover:text-rose-600 group-hover:opacity-100"
      >
        <Trash2 size={14} />
      </button>
    </div>
  )
}

/**
 * A row in the Character Groups panel.
 *
 * Shows the group name + clip counts broken down by segment type. Supports
 * inline rename (double-click the name) and delete. Deleting a group
 * un-tags its clips (clipGroupId ⇒ null); it does NOT delete the clips.
 */
function GroupRow({
  group,
  onRename,
  onDelete,
}: {
  group: ClipGroup
  onRename: (groupId: string, nextName: string) => void
  onDelete: (groupId: string) => void
}) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(group.name)
  const broll = group.byType.broll ?? 0
  const cta = group.byType.cta ?? 0
  const hook = group.byType.hook ?? 0
  return (
    <div className="group flex items-center gap-2 rounded-lg bg-zinc-50 p-2 ring-1 ring-inset ring-zinc-200">
      <Bookmark size={14} className="shrink-0 text-zinc-500" />
      <div className="flex-1 min-w-0">
        {editing ? (
          <input
            autoFocus
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onBlur={() => {
              setEditing(false)
              if (draft.trim() && draft.trim() !== group.name) onRename(group.id, draft.trim())
              else setDraft(group.name)
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter') (e.target as HTMLInputElement).blur()
              if (e.key === 'Escape') {
                setDraft(group.name)
                setEditing(false)
              }
            }}
            className="input w-full py-0.5 text-sm"
          />
        ) : (
          <div
            className="text-sm truncate cursor-text"
            onDoubleClick={() => setEditing(true)}
            title="Double-click to rename"
          >
            {group.name}
          </div>
        )}
        <div className="text-[10px] text-zinc-500">
          {broll} broll · {cta} cta{hook ? ` · ${hook} hook` : ''}
        </div>
      </div>
      <button
        onClick={() => onDelete(group.id)}
        className="shrink-0 rounded p-1 text-zinc-400 opacity-0 transition hover:text-rose-600 group-hover:opacity-100"
        title="Delete group"
      >
        <Trash2 size={14} />
      </button>
    </div>
  )
}

function VideoPreviewModal({ url, title, onClose }: { url: string; title: string; onClose: () => void }) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-900/40 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="relative max-h-[90vh] w-full max-w-4xl"
        onClick={e => e.stopPropagation()}
      >
        <Card className="overflow-hidden p-0">
        <div className="flex items-center justify-between border-b border-zinc-200 px-4 py-3">
          <h3 className="truncate font-semibold text-zinc-900">{title}</h3>
          <div className="flex items-center gap-2">
            <a
              href={url}
              download
              className="rounded-lg p-2 text-zinc-500 transition hover:bg-zinc-100 hover:text-zinc-900"
              title="Download"
            >
              <Download size={18} />
            </a>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg p-2 text-zinc-500 transition hover:bg-zinc-100 hover:text-zinc-900"
            >
              <X size={18} />
            </button>
          </div>
        </div>
        <div className="p-4">
          <video
            src={url}
            controls
            autoPlay
            className="max-h-[70vh] w-full rounded-lg bg-zinc-900"
          />
        </div>
        </Card>
      </div>
    </div>
  )
}
