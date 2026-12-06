import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Upload, Type, Play, Download,
  AlertCircle, RotateCcw, Loader2,
} from 'lucide-react'
import {
  startTextOverlay,
  getTextOverlayStatus,
  textOverlayOutputUrl,
  type TextOverlayPosition,
  type TextOverlayStyle,
  type TextOverlayStatus,
} from '@/lib/brollApi'
import { Button, Card, PageHeader } from '@/components/ui'
import { BrollBackLink, BrollPageShell } from './BrollPageShell'

const POSITIONS: { id: TextOverlayPosition; label: string }[] = [
  { id: 'top', label: 'Top' },
  { id: 'center', label: 'Center' },
  { id: 'bottom', label: 'Bottom' },
]

const STYLES: { id: TextOverlayStyle; label: string; hint: string }[] = [
  { id: 'snapchat', label: 'Snapchat', hint: 'Full-width black bar, white text' },
  { id: 'bold', label: 'Bold box', hint: 'White on tight dark box' },
]

interface BrollTextOverlayProps {
  embedded?: boolean
}

export default function BrollTextOverlay({ embedded = false }: BrollTextOverlayProps) {
  const navigate = useNavigate()
  const [videoFile, setVideoFile] = useState<File | null>(null)
  const [overlayText, setOverlayText] = useState('')
  const [position, setPosition] = useState<TextOverlayPosition>('top')
  const [style, setStyle] = useState<TextOverlayStyle>('snapchat')
  const [jobId, setJobId] = useState<string | null>(null)
  const [status, setStatus] = useState<TextOverlayStatus | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current)
    }
  }, [])

  useEffect(() => {
    if (!jobId) return
    pollRef.current = setInterval(async () => {
      try {
        const s = await getTextOverlayStatus(jobId)
        setStatus(s)
        if (s.status === 'done' || s.status === 'error') {
          if (pollRef.current) clearInterval(pollRef.current)
        }
      } catch {
        /* retry on next tick */
      }
    }, 1500)
    return () => {
      if (pollRef.current) clearInterval(pollRef.current)
    }
  }, [jobId])

  async function handleSubmit() {
    if (!videoFile || !overlayText.trim()) return
    setSubmitting(true)
    setStatus(null)
    setJobId(null)
    try {
      const { jobId: id } = await startTextOverlay(videoFile, overlayText.trim(), position, style)
      setJobId(id)
      setStatus({ id, status: 'queued', progress: { phase: 'queued' }, createdAt: Date.now() })
    } catch (err) {
      setStatus({
        id: '',
        status: 'error',
        progress: { phase: 'error' },
        createdAt: Date.now(),
        error: String(err),
      })
    } finally {
      setSubmitting(false)
    }
  }

  function handleReset() {
    setJobId(null)
    setStatus(null)
    setVideoFile(null)
    setOverlayText('')
  }

  const isDone = status?.status === 'done'
  const isError = status?.status === 'error'
  const isRunning = status?.status === 'queued' || status?.status === 'running'

  const form = (
    <div className="space-y-5">
      <label className="block">
        <span className="mb-2 block text-sm font-medium text-zinc-700">Video clip</span>
        <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-zinc-200 px-4 py-2 transition hover:bg-zinc-50">
          <Upload size={16} />
          {videoFile ? videoFile.name : 'Choose video'}
          <input
            type="file"
            accept="video/*"
            className="hidden"
            onChange={(e) => setVideoFile(e.target.files?.[0] ?? null)}
          />
        </label>
      </label>

      <label className="block">
        <span className="mb-2 block text-sm font-medium text-zinc-700">Overlay text</span>
        <textarea
          value={overlayText}
          onChange={(e) => setOverlayText(e.target.value)}
          placeholder="POV: you finally found the app everyone's talking about"
          rows={3}
          className="input w-full resize-none"
        />
      </label>

      <div>
        <span className="mb-2 block text-sm font-medium text-zinc-700">Style</span>
        <div className="inline-flex rounded-lg border border-zinc-200 bg-zinc-50 p-1">
          {STYLES.map((s) => (
            <button
              key={s.id}
              type="button"
              onClick={() => setStyle(s.id)}
              title={s.hint}
              className={`rounded-md px-4 py-1.5 text-sm font-medium transition ${
                style === s.id
                  ? s.id === 'snapchat'
                    ? 'bg-zinc-900 text-white shadow-sm'
                    : 'bg-white text-zinc-900 shadow-sm'
                  : 'text-zinc-600 hover:text-zinc-900'
              }`}
            >
              {s.label}
            </button>
          ))}
        </div>
      </div>

      <div>
        <span className="mb-2 block text-sm font-medium text-zinc-700">Position</span>
        <div className="inline-flex rounded-lg border border-zinc-200 bg-zinc-50 p-1">
          {POSITIONS.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => setPosition(p.id)}
              className={`rounded-md px-4 py-1.5 text-sm font-medium transition ${
                position === p.id
                  ? 'bg-white text-zinc-900 shadow-sm'
                  : 'text-zinc-600 hover:text-zinc-900'
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex gap-3">
        <Button
          variant="primary"
          size="lg"
          icon={
            submitting || isRunning ? (
              <Loader2 size={16} className="animate-spin" />
            ) : (
              <Play size={16} />
            )
          }
          onClick={handleSubmit}
          disabled={!videoFile || !overlayText.trim() || submitting || isRunning}
        >
          {isRunning ? 'Processing…' : 'Apply overlay'}
        </Button>
        {(isDone || isError) && (
          <Button variant="secondary" size="lg" icon={<RotateCcw size={16} />} onClick={handleReset}>
            Start over
          </Button>
        )}
      </div>

      {isError && status?.error && (
        <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          <AlertCircle size={18} className="mt-0.5 shrink-0" />
          {status.error}
        </div>
      )}

      {isDone && jobId && (
        <Card className="overflow-hidden p-0">
          <video src={textOverlayOutputUrl(jobId)} controls className="w-full bg-zinc-900" />
          <div className="flex justify-end p-4">
            <Button
              variant="primary"
              size="md"
              icon={<Download size={16} />}
              onClick={() => {
                const a = document.createElement('a')
                a.href = textOverlayOutputUrl(jobId)
                a.download = `text-overlay-${jobId}.mp4`
                a.click()
              }}
            >
              Download
            </Button>
          </div>
        </Card>
      )}
    </div>
  )

  if (embedded) {
    return <div className="p-4 md:p-6">{form}</div>
  }

  return (
    <BrollPageShell maxWidth="max-w-3xl">
      <BrollBackLink to="/broll" label="All formats" />
      <PageHeader
        icon={<Type className="h-5 w-5" />}
        title="Text overlay B-roll"
        description="Burn a hook caption onto any clip — safe-zone positioned."
      />
      {form}
    </BrollPageShell>
  )
}
