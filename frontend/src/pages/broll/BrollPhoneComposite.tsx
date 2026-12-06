import { useEffect, useRef, useState } from 'react'
import {
  Upload, Smartphone, Film, Play, Download,
  AlertCircle, RotateCcw, Loader2,
} from 'lucide-react'
import {
  DEFAULT_PHONE_COMPOSITE_KNOBS,
  getPhoneCompositeStatus,
  phoneCompositeOutputUrl,
  startPhoneComposite,
  type PhoneCompositeKnobs,
  type PhoneCompositeStatus,
} from '@/lib/brollApi'
import {
  Button,
  Card,
  SectionHeader,
  StatusPill,
  PageHeader,
} from '@/components/ui'
import { BrollBackLink, BrollPageShell } from './BrollPageShell'

interface KnobSpec {
  key: keyof PhoneCompositeKnobs
  label: string
  hint: string
  min: number
  max: number
  step: number
}

const VFX_KNOBS: KnobSpec[] = [
  {
    key: 'reflection',
    label: 'Screen reflections',
    hint: 'Overlay glass glare from the phone green region — the main realism cue.',
    min: 0, max: 1.5, step: 0.05,
  },
  {
    key: 'darken',
    label: 'Screen darkening',
    hint: 'Dim the inner content like a real phone under ambient light.',
    min: 0, max: 1, step: 0.02,
  },
  {
    key: 'ambient',
    label: 'Ambient color tint',
    hint: 'Blend toward room color temperature so the screen does not look too fresh.',
    min: 0, max: 1, step: 0.02,
  },
  {
    key: 'motionBlur',
    label: 'Motion blur',
    hint: 'Directional blur synced to per-frame corner velocity.',
    min: 0, max: 2, step: 0.05,
  },
  {
    key: 'grain',
    label: 'Sensor grain',
    hint: 'Transfer natural noise from the phone footage onto the inner.',
    min: 0, max: 1.5, step: 0.05,
  },
  {
    key: 'vignette',
    label: 'Bezel vignette',
    hint: 'Subtle inward shadow around screen edges.',
    min: 0, max: 0.6, step: 0.02,
  },
]

const TRACKING_KNOBS: KnobSpec[] = [
  {
    key: 'savgolWindow',
    label: 'Smoothing window (frames)',
    hint: 'Savitzky-Golay window. Higher = smoother, slower to respond.',
    min: 3, max: 31, step: 2,
  },
  {
    key: 'savgolPoly',
    label: 'Smoothing polynomial order',
    hint: 'Lower = smoother; higher preserves motion curvature.',
    min: 1, max: 5, step: 1,
  },
  {
    key: 'medianWindow',
    label: 'Outlier median (frames)',
    hint: 'Median filter after Savitzky-Golay. 0 disables.',
    min: 0, max: 11, step: 1,
  },
  {
    key: 'crf',
    label: 'Encode quality (CRF)',
    hint: 'x264 CRF. Lower = better quality. 16 near-lossless, 23 YouTube-level.',
    min: 10, max: 28, step: 1,
  },
]

type UploadSlot = 'phone' | 'inner'

interface BrollPhoneCompositeProps {
  embedded?: boolean
  variant?: 'phone' | 'screen_record'
}

const VARIANT_COPY = {
  phone: {
    title: 'Phone Composite',
    subtitle: 'Composite any video onto a greenscreen phone with VFX-grade realism.',
    phoneLabel: 'Phone greenscreen',
    phoneSublabel: 'Hand holding a phone with a green screen.',
    innerLabel: 'Inner content',
    innerSublabel: 'Video that should appear on the phone screen.',
  },
  screen_record: {
    title: 'Screen Recording POV',
    subtitle: 'Composite a screen recording into a handheld device frame.',
    phoneLabel: 'Device footage',
    phoneSublabel: 'Handheld phone or greenscreen device frame.',
    innerLabel: 'Screen recording',
    innerSublabel: 'App scroll, demo, or screen capture clip.',
  },
} as const

export default function BrollPhoneComposite({ embedded = false, variant = 'phone' }: BrollPhoneCompositeProps) {
  const copy = VARIANT_COPY[variant]
  const [phoneFile, setPhoneFile] = useState<File | null>(null)
  const [innerFile, setInnerFile] = useState<File | null>(null)
  const [knobs, setKnobs] = useState<PhoneCompositeKnobs>(DEFAULT_PHONE_COMPOSITE_KNOBS)
  const [jobId, setJobId] = useState<string | null>(null)
  const [status, setStatus] = useState<PhoneCompositeStatus | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const phoneInputRef = useRef<HTMLInputElement>(null)
  const innerInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!jobId) return
    if (status?.status === 'done' || status?.status === 'error') return
    const t = setInterval(async () => {
      try {
        const s = await getPhoneCompositeStatus(jobId)
        setStatus(s)
      } catch (err) {
        console.error('status poll failed', err)
      }
    }, 1500)
    return () => clearInterval(t)
  }, [jobId, status?.status])

  function pickFile(slot: UploadSlot, file: File | null) {
    if (!file) return
    if (slot === 'phone') setPhoneFile(file)
    else setInnerFile(file)
  }

  async function handleSubmit() {
    if (!phoneFile || !innerFile) {
      setError('Both the phone greenscreen and inner content files are required.')
      return
    }
    setSubmitting(true)
    setError(null)
    setStatus(null)
    setJobId(null)
    try {
      const { jobId: id } = await startPhoneComposite(phoneFile, innerFile, knobs)
      setJobId(id)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'failed to start job')
    } finally {
      setSubmitting(false)
    }
  }

  function resetKnobs() {
    setKnobs(DEFAULT_PHONE_COMPOSITE_KNOBS)
  }

  function reset() {
    setPhoneFile(null)
    setInnerFile(null)
    setJobId(null)
    setStatus(null)
    setError(null)
    if (phoneInputRef.current) phoneInputRef.current.value = ''
    if (innerInputRef.current) innerInputRef.current.value = ''
  }

  const isRunning = Boolean(jobId && status && (status.status === 'queued' || status.status === 'running'))
  const isDone = status?.status === 'done'
  const isError = status?.status === 'error'

  const content = (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
      <div className="space-y-6 lg:col-span-2">
        <Card className="p-5">
          <SectionHeader title="Inputs" />
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <FilePicker
              label={copy.phoneLabel}
              sublabel={copy.phoneSublabel}
              icon={<Smartphone size={20} />}
              file={phoneFile}
              inputRef={phoneInputRef}
              onPick={(f) => pickFile('phone', f)}
            />
            <FilePicker
              label={copy.innerLabel}
              sublabel={copy.innerSublabel}
              icon={<Film size={20} />}
              file={innerFile}
              inputRef={innerInputRef}
              onPick={(f) => pickFile('inner', f)}
            />
          </div>
        </Card>

        <Card className="p-5">
          <SectionHeader
            title="VFX realism"
            action={
              <button
                type="button"
                onClick={resetKnobs}
                className="flex items-center gap-1 text-[11px] text-zinc-500 transition hover:text-zinc-800"
              >
                <RotateCcw size={12} /> Reset defaults
              </button>
            }
          />
          <div className="grid grid-cols-1 gap-x-6 gap-y-5 md:grid-cols-2">
            {VFX_KNOBS.map((k) => (
              <KnobSlider
                key={k.key}
                spec={k}
                value={knobs[k.key]}
                onChange={(v) => setKnobs((prev) => ({ ...prev, [k.key]: v }))}
              />
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <SectionHeader title="Tracking & encode (advanced)" />
          <div className="grid grid-cols-1 gap-x-6 gap-y-5 md:grid-cols-2">
            {TRACKING_KNOBS.map((k) => (
              <KnobSlider
                key={k.key}
                spec={k}
                value={knobs[k.key]}
                onChange={(v) => setKnobs((prev) => ({ ...prev, [k.key]: v }))}
              />
            ))}
          </div>
        </Card>

        <div className="flex flex-wrap items-center gap-3">
          <Button
            variant="primary"
            size="lg"
            icon={
              submitting || isRunning ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Play className="h-4 w-4" />
              )
            }
            onClick={handleSubmit}
            disabled={!phoneFile || !innerFile || submitting || isRunning}
          >
            {isRunning ? 'Compositing…' : submitting ? 'Starting…' : 'Run composite'}
          </Button>
          {(jobId || error) && (
            <Button variant="ghost" size="md" onClick={reset}>
              Start over
            </Button>
          )}
          {error && (
            <div className="flex items-center gap-2 text-sm text-rose-600">
              <AlertCircle size={16} /> {error}
            </div>
          )}
        </div>
      </div>

      <div className="space-y-6">
        <Card className="sticky top-6 p-5">
          <SectionHeader title="Status" />
          {!jobId && (
            <p className="text-[13px] text-zinc-600">
              Upload both videos and hit <span className="font-medium text-zinc-900">Run composite</span>.
            </p>
          )}
          {jobId && status && (
            <>
              <div className="mb-2 font-mono text-[11px] text-zinc-500">
                job {jobId.slice(0, 8)}
              </div>
              <StatusPill status={status.status} />
              {status.progress?.phase && (
                <div className="mt-3">
                  <div className="text-sm font-medium capitalize text-zinc-900">
                    {status.progress.phase}
                  </div>
                  {status.progress.detail && (
                    <div className="mt-1 truncate text-[11px] text-zinc-500">
                      {status.progress.detail}
                    </div>
                  )}
                </div>
              )}
              {status.logTail?.length > 0 && (
                <div className="mt-4 max-h-48 space-y-0.5 overflow-y-auto rounded-lg bg-zinc-50 p-2 font-mono text-[11px] ring-1 ring-inset ring-zinc-200">
                  {status.logTail.slice(-15).map((line, i) => (
                    <div key={i} className="whitespace-pre text-zinc-600">
                      {line}
                    </div>
                  ))}
                </div>
              )}
              {isError && status.error && (
                <div className="mt-3 flex items-start gap-2 text-sm text-rose-600">
                  <AlertCircle size={14} className="mt-0.5 shrink-0" />
                  {status.error}
                </div>
              )}
              {isDone && jobId && (
                <div className="mt-4 space-y-3">
                  <video
                    src={phoneCompositeOutputUrl(jobId)}
                    controls
                    className="w-full rounded-lg bg-zinc-900"
                  />
                  <Button
                    variant="primary"
                    size="lg"
                    className="w-full"
                    icon={<Download size={16} />}
                    onClick={() => {
                      const a = document.createElement('a')
                      a.href = phoneCompositeOutputUrl(jobId)
                      a.download = `phone-composite-${jobId.slice(0, 8)}.mp4`
                      a.click()
                    }}
                  >
                    Download
                  </Button>
                </div>
              )}
            </>
          )}
        </Card>
      </div>
    </div>
  )

  if (embedded) {
    return <div className="p-4 md:p-6">{content}</div>
  }

  return (
    <BrollPageShell maxWidth="max-w-6xl">
      <BrollBackLink to="/broll" label="All formats" />
      <PageHeader
        icon={<Smartphone className="h-5 w-5" />}
        title={copy.title}
        description={copy.subtitle}
      />
      {content}
    </BrollPageShell>
  )
}

interface FilePickerProps {
  label: string
  sublabel: string
  icon: React.ReactNode
  file: File | null
  inputRef: React.RefObject<HTMLInputElement | null>
  onPick: (file: File | null) => void
}

function FilePicker({ label, sublabel, icon, file, inputRef, onPick }: FilePickerProps) {
  const previewUrl = file ? URL.createObjectURL(file) : null
  useEffect(() => () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl)
  }, [previewUrl])

  return (
    <label className="block cursor-pointer">
      <div className="rounded-xl border-2 border-dashed border-zinc-200 bg-zinc-50/80 p-4 transition hover:border-zinc-400">
        <div className="flex items-center gap-2 text-sm font-medium text-zinc-900">
          {icon}
          {label}
        </div>
        <div className="mb-3 mt-1 text-[11px] text-zinc-500">{sublabel}</div>
        {previewUrl ? (
          <video src={previewUrl} className="w-full rounded-md bg-zinc-900" muted loop playsInline />
        ) : (
          <div className="flex h-32 items-center justify-center text-[13px] text-zinc-500">
            Click to choose a video…
          </div>
        )}
        <input
          ref={inputRef}
          type="file"
          accept="video/*"
          className="hidden"
          onChange={(e) => onPick(e.target.files?.[0] || null)}
        />
        {file && (
          <div className="mt-2 truncate text-[11px] text-zinc-500">
            {file.name} · {(file.size / 1024 / 1024).toFixed(1)} MB
          </div>
        )}
      </div>
    </label>
  )
}

interface KnobSliderProps {
  spec: KnobSpec
  value: number
  onChange: (v: number) => void
}

function KnobSlider({ spec, value, onChange }: KnobSliderProps) {
  return (
    <div>
      <div className="mb-1 flex items-center justify-between">
        <label className="text-[13px] font-medium text-zinc-900">{spec.label}</label>
        <span className="font-mono text-[11px] text-zinc-500">
          {value.toFixed(spec.step < 1 ? 2 : 0)}
        </span>
      </div>
      <input
        type="range"
        min={spec.min}
        max={spec.max}
        step={spec.step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="h-2 w-full cursor-pointer accent-zinc-900"
      />
      <div className="mt-1 text-[11px] leading-snug text-zinc-500">{spec.hint}</div>
    </div>
  )
}
