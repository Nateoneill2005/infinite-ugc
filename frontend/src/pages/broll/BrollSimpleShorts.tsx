/**
 * Simple Vertical Shorts — three columns (hooks, b-roll, CTA), one generate button.
 * Replaces the dense BrollAvatarEditor for shorts_studio format.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { useParams, useNavigate, Navigate, Link } from 'react-router-dom'
import {
  Upload, Film, Trash2, Layers, RefreshCw, Play, Download,
} from 'lucide-react'
import {
  getAvatar,
  uploadClip,
  deleteClip,
  createHookBankEntries,
  listHookBank,
  createBatchPlans,
  renderAutoEditPlan,
  getGeneratedVideoUrl,
  getClipUrl,
  type Avatar,
  type Clip,
  type ClipType,
  type GeneratedVideo,
  type BatchGenerateResponse,
} from '@/lib/brollApi'
import { getBrollFormat, brollStudioRoute } from '@/lib/brollFormats'
import { Badge, Button, Card, Skeleton, toast } from '@/components/ui'
import { BrollBackLink } from './BrollPageShell'

type ColumnKind = 'hook' | 'broll' | 'cta'

const COLUMN: Record<
  ColumnKind,
  { title: string; hint: string; acceptVideo: boolean; textLabel?: string; textPlaceholder?: string }
> = {
  hook: {
    title: 'Hooks',
    hint: 'Opening clips (full length). Optional — we reuse b-roll if empty.',
    acceptVideo: true,
    textLabel: 'Hook captions',
    textPlaceholder: 'One hook line per video overlay:\n\nyou need to try this\nI can\'t believe this works\nwait until you see this',
  },
  broll: {
    title: 'B-Roll',
    hint: 'Main middle clips (full length each). Required.',
    acceptVideo: true,
  },
  cta: {
    title: 'CTA',
    hint: 'Closing clips (full length). Optional — we reuse b-roll if empty.',
    acceptVideo: true,
    textLabel: 'CTA captions (optional)',
    textPlaceholder: 'shop now\ntap the link\nget yours today',
  },
}

function ClipThumb({ clip, onDelete }: { clip: Clip; onDelete: () => void }) {
  const url = getClipUrl(clip)

  return (
    <div className="group flex items-center gap-2 rounded-lg border border-zinc-200 bg-zinc-50 p-2">
      <div className="relative h-12 w-9 shrink-0 overflow-hidden rounded bg-zinc-200">
        {url ? (
          <video src={url} className="h-full w-full object-cover" muted playsInline />
        ) : (
          <Film className="m-auto h-4 w-4 text-zinc-400" />
        )}
      </div>
      <span className="min-w-0 flex-1 truncate text-[11px] text-zinc-700">
        {clip.filename || clip.id.slice(0, 8)}
      </span>
      <button
        type="button"
        onClick={onDelete}
        className="rounded p-1 text-zinc-400 opacity-0 transition hover:bg-red-50 hover:text-red-600 group-hover:opacity-100"
        aria-label="Remove clip"
      >
        <Trash2 className="h-3.5 w-3.5" />
      </button>
    </div>
  )
}

function DropColumn({
  kind,
  clips,
  text,
  onTextChange,
  uploading,
  onUpload,
  onDelete,
}: {
  kind: ColumnKind
  clips: Clip[]
  text: string
  onTextChange: (v: string) => void
  uploading: boolean
  onUpload: (files: FileList) => void
  onDelete: (id: string) => void
}) {
  const meta = COLUMN[kind]
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragOver, setDragOver] = useState(false)

  return (
    <Card className="flex flex-col p-4">
      <div className="mb-3">
        <h2 className="text-[15px] font-semibold text-zinc-900">{meta.title}</h2>
        <p className="mt-0.5 text-[12px] leading-snug text-zinc-500">{meta.hint}</p>
      </div>

      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragOver(false)
          if (e.dataTransfer.files?.length) onUpload(e.dataTransfer.files)
        }}
        disabled={uploading}
        className={`mb-3 flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-8 transition ${
          dragOver
            ? 'border-zinc-900 bg-zinc-50'
            : 'border-zinc-200 bg-white hover:border-zinc-300 hover:bg-zinc-50/80'
        }`}
      >
        <Upload className="mb-2 h-6 w-6 text-zinc-400" />
        <span className="text-[13px] font-medium text-zinc-700">
          {uploading ? 'Uploading…' : 'Drop videos or click'}
        </span>
        <span className="mt-1 text-[11px] text-zinc-500">{clips.length} clip{clips.length !== 1 ? 's' : ''}</span>
      </button>
      <input
        ref={inputRef}
        type="file"
        accept="video/*"
        multiple
        className="hidden"
        onChange={(e) => {
          if (e.target.files?.length) onUpload(e.target.files)
          e.target.value = ''
        }}
      />

      <div className="mb-3 min-h-[120px] max-h-none space-y-1.5 overflow-y-auto sm:max-h-72">
        {clips.length === 0 ? (
          <p className="py-2 text-center text-[11px] text-zinc-400">No clips yet</p>
        ) : (
          clips.map((c) => (
            <ClipThumb key={c.id} clip={c} onDelete={() => onDelete(c.id)} />
          ))
        )}
      </div>

      {meta.textLabel && (
        <div className="mt-auto border-t border-zinc-100 pt-3">
          <label className="mb-1.5 block text-[11px] font-medium uppercase tracking-wide text-zinc-500">
            {meta.textLabel}
          </label>
          <textarea
            value={text}
            onChange={(e) => onTextChange(e.target.value)}
            placeholder={meta.textPlaceholder}
            rows={5}
            className="input w-full resize-none text-[13px]"
          />
        </div>
      )}
    </Card>
  )
}

export default function BrollSimpleShorts() {
  const { avatarId, formatId: formatIdParam } = useParams<{ avatarId: string; formatId?: string }>()
  const navigate = useNavigate()
  const formatId = formatIdParam ?? 'shorts_studio'
  const format = getBrollFormat(formatId)
  const studioBack = brollStudioRoute(formatId as 'shorts_studio')

  const [avatar, setAvatar] = useState<Avatar | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [uploading, setUploading] = useState<ColumnKind | null>(null)
  const [hookText, setHookText] = useState('')
  const [ctaText, setCtaText] = useState('')
  const [generating, setGenerating] = useState(false)
  const [renderProgress, setRenderProgress] = useState<string | null>(null)
  const [outputs, setOutputs] = useState<GeneratedVideo[]>([])
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)

  const loadAvatar = useCallback(async () => {
    if (!avatarId) return
    setLoading(true)
    setLoadError(null)
    try {
      const a = await getAvatar(avatarId)
      setAvatar(a)
      setOutputs(a.generatedVideos?.filter((g) => g.status === 'completed') ?? [])
      if (a.clientId) {
        try {
          const bank = await listHookBank(a.clientId)
          const seeds = bank.seeds?.map((h) => h.text).join('\n') ?? ''
          if (seeds) setHookText((prev) => prev || seeds)
        } catch {
          /* hook bank optional */
        }
      }
    } catch (err) {
      setLoadError((err as Error).message)
    } finally {
      setLoading(false)
    }
  }, [avatarId])

  useEffect(() => {
    loadAvatar()
  }, [avatarId]) // eslint-disable-line react-hooks/exhaustive-deps

  const clips = (type: ClipType) => avatar?.clips?.filter((c) => c.type === type) ?? []
  const hookClips = clips('hook')
  const brollClips = clips('broll')
  const ctaClips = clips('cta')

  const hookLines = hookText.split(/\r?\n/).map((l) => l.trim()).filter(Boolean)
  const bpv = avatar?.brollsPerVideo ?? 1
  // Exact combo math: hook × broll^bpv × cta (matches server buildCombos with brollsPerVideo=1 → hook×broll×cta)
  const nHooks = hookClips.length || (brollClips.length ? 1 : 0)
  const nBroll = brollClips.length
  const nCta = ctaClips.length || (brollClips.length ? 1 : 0)
  const brollSeqCount =
    bpv <= 1
      ? nBroll
      : Math.pow(nBroll, Math.max(1, Math.min(3, bpv)))
  const totalCombos = nHooks * brollSeqCount * nCta
  const comboLabel = `${nHooks} × ${nBroll}${bpv > 1 ? `^${bpv}` : ''} × ${nCta} = ${totalCombos}`

  const canGenerate = brollClips.length > 0

  async function handleUpload(files: FileList, type: ClipType) {
    if (!avatarId) return
    setUploading(type as ColumnKind)
    try {
      for (const file of Array.from(files)) {
        await uploadClip(avatarId, file, type)
      }
      await loadAvatar()
      toast({ title: `${COLUMN[type as ColumnKind]?.title ?? type} uploaded`, tone: 'emerald' })
    } catch (err) {
      toast({ title: 'Upload failed', description: (err as Error).message, tone: 'amber' })
    } finally {
      setUploading(null)
    }
  }

  async function handleDeleteClip(id: string) {
    try {
      await deleteClip(id)
      await loadAvatar()
    } catch (err) {
      toast({ title: 'Delete failed', description: (err as Error).message, tone: 'amber' })
    }
  }

  async function handleGenerate() {
    if (!avatarId || !avatar?.clientId || !canGenerate) return
    setGenerating(true)
    setRenderProgress(null)
    try {
      if (hookLines.length) {
        await createHookBankEntries(avatar.clientId, hookLines)
      }

      const batch: BatchGenerateResponse = await createBatchPlans(avatarId, {
        count: 0,
        all: true,
        analyzeVideos: false,
        captionVariantsPerVideo: 1,
      })

      toast({ title: `Built ${batch.generated} of ${batch.availableCombos} variants`, tone: 'emerald' })

      let done = 0
      for (const v of batch.videos) {
        done += 1
        setRenderProgress(`Rendering ${done}/${batch.videos.length}…`)
        await renderAutoEditPlan(v.id)
      }

      const refreshed = await getAvatar(avatarId)
      setOutputs(refreshed.generatedVideos?.filter((g) => g.status === 'completed') ?? [])
      toast({ title: `${batch.videos.length} shorts ready`, tone: 'emerald' })
    } catch (err) {
      toast({ title: 'Generate failed', description: (err as Error).message, tone: 'amber' })
    } finally {
      setGenerating(false)
      setRenderProgress(null)
    }
  }

  if (!format) return <Navigate to="/broll" replace />

  if (loading) {
    return (
      <div className="flex min-h-full flex-col bg-[#fafaf9] p-6">
        <Skeleton className="mb-4 h-8 w-48" />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Skeleton className="h-96" />
          <Skeleton className="h-96" />
          <Skeleton className="h-96" />
        </div>
      </div>
    )
  }

  if (loadError || !avatar) {
    return (
      <div className="flex min-h-full flex-col items-center justify-center gap-4 bg-[#fafaf9] p-8">
        <p className="text-zinc-600">{loadError || 'Project not found'}</p>
        <Button variant="secondary" onClick={() => navigate(studioBack)}>Back</Button>
      </div>
    )
  }

  const completed = outputs.length ? outputs : (avatar.generatedVideos?.filter((g) => g.status === 'completed') ?? [])

  return (
    <div className="flex h-full min-h-0 flex-col bg-[#fafaf9]">
      <header className="shrink-0 border-b border-zinc-200 bg-white px-4 py-4 sm:px-6">
        <BrollBackLink to={studioBack} label="Projects" />
        <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-semibold text-zinc-900">{avatar.name}</h1>
              <Badge tone="default">Vertical Shorts</Badge>
            </div>
            <p className="mt-0.5 text-[13px] text-zinc-600">
              Every hook × b-roll × CTA combo — <span className="font-medium text-zinc-800">{comboLabel}</span>
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Link
              to={`/broll/studio/${formatId}/${avatarId}?advanced=1`}
              className="text-[12px] text-zinc-500 underline-offset-2 hover:text-zinc-800 hover:underline"
            >
              Advanced editor
            </Link>
            <Button
              variant="primary"
              size="md"
              icon={generating ? <RefreshCw className="h-4 w-4 animate-spin" /> : <Layers className="h-4 w-4" />}
              disabled={generating || !canGenerate}
              onClick={handleGenerate}
            >
              {generating ? (renderProgress ?? 'Working…') : `Generate all ${totalCombos} shorts`}
            </Button>
          </div>
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-4 sm:p-6">
        <div className="mx-auto grid max-w-6xl grid-cols-1 gap-4 md:grid-cols-3">
          <DropColumn
            kind="hook"
            clips={hookClips}
            text={hookText}
            onTextChange={setHookText}
            uploading={uploading === 'hook'}
            onUpload={(f) => handleUpload(f, 'hook')}
            onDelete={handleDeleteClip}
          />
          <DropColumn
            kind="broll"
            clips={brollClips}
            text=""
            onTextChange={() => {}}
            uploading={uploading === 'broll'}
            onUpload={(f) => handleUpload(f, 'broll')}
            onDelete={handleDeleteClip}
          />
          <DropColumn
            kind="cta"
            clips={ctaClips}
            text={ctaText}
            onTextChange={setCtaText}
            uploading={uploading === 'cta'}
            onUpload={(f) => handleUpload(f, 'cta')}
            onDelete={handleDeleteClip}
          />
        </div>

        {!canGenerate && (
          <p className="mx-auto mt-4 max-w-6xl text-center text-[13px] text-amber-700">
            Add at least one <strong>b-roll</strong> clip to get started. Hook and CTA videos are optional — paste captions or we reuse your b-roll.
          </p>
        )}

        {completed.length > 0 && (
          <div className="mx-auto mt-8 max-w-6xl">
            <h2 className="mb-3 text-[15px] font-semibold text-zinc-900">
              Finished shorts ({completed.length})
            </h2>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
              {completed.map((v) => (
                <OutputTile
                  key={v.id}
                  video={v}
                  onPreview={setPreviewUrl}
                />
              ))}
            </div>
          </div>
        )}
      </div>

      {previewUrl && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
          onClick={() => setPreviewUrl(null)}
        >
          <video
            src={previewUrl}
            controls
            autoPlay
            className="max-h-[90vh] max-w-full rounded-lg"
            onClick={(e) => e.stopPropagation()}
          />
        </div>
      )}
    </div>
  )
}

function OutputTile({
  video,
  onPreview,
}: {
  video: GeneratedVideo
  onPreview: (url: string) => void
}) {
  const url = video.outputPath ? getGeneratedVideoUrl(video) : null

  return (
    <div className="overflow-hidden rounded-lg border border-zinc-200 bg-white">
      <button
        type="button"
        className="relative aspect-[9/16] w-full bg-zinc-100"
        onClick={() => url && onPreview(url)}
      >
        {url ? (
          <video src={url} className="h-full w-full object-cover" muted playsInline />
        ) : (
          <Film className="m-auto h-8 w-8 text-zinc-300" />
        )}
        <span className="absolute inset-0 flex items-center justify-center bg-black/0 transition hover:bg-black/20">
          <Play className="h-8 w-8 text-white opacity-0 drop-shadow transition hover:opacity-100" />
        </span>
      </button>
      <div className="p-2">
        <p className="line-clamp-2 text-[11px] text-zinc-600">{video.captionText || 'Short'}</p>
        {url && (
          <a
            href={url}
            download
            className="mt-1 inline-flex items-center gap-1 text-[11px] text-zinc-500 hover:text-zinc-800"
          >
            <Download className="h-3 w-3" /> Download
          </a>
        )}
      </div>
    </div>
  )
}
