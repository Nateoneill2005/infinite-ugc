import { useNavigate } from 'react-router-dom'
import { Film, ChevronRight, Clock, ExternalLink } from 'lucide-react'
import {
  BROLL_FORMATS,
  type BrollFormatDef,
  type BrollFormatStatus,
} from '@/lib/brollFormats'
import {
  Badge,
  Card,
  EmptyState,
  PageHeader,
  SectionHeader,
} from '@/components/ui'
import { BrollFormatIcon, BrollPageShell, BrollStepCards } from './BrollPageShell'

const STATUS_LABEL: Record<BrollFormatStatus, { label: string; tone: 'default' | 'amber' | 'blue' } | null> = {
  ready: null,
  beta: { label: 'Beta', tone: 'blue' },
  coming_soon: { label: 'Soon', tone: 'amber' },
}

function FormatCard({ format, onOpen }: { format: BrollFormatDef; onOpen: () => void }) {
  const Icon = format.icon
  const status = STATUS_LABEL[format.status]

  return (
    <Card hover className="p-0">
      <button
        type="button"
        onClick={onOpen}
        className="group flex h-full w-full flex-col p-5 text-left transition"
      >
      <div className="mb-4 flex items-start justify-between gap-3">
        <BrollFormatIcon icon={Icon} />
        {status && <Badge tone={status.tone}>{status.label}</Badge>}
      </div>
      <h3 className="mb-1 text-[15px] font-semibold text-zinc-900 group-hover:text-zinc-700">
        {format.title}
      </h3>
      <p className="mb-3 flex-1 text-[13px] leading-relaxed text-zinc-600">
        {format.description}
      </p>
      <div className="mb-4 flex flex-wrap gap-1.5">
        {format.tags.map((tag) => (
          <Badge key={tag} tone="default">
            {tag}
          </Badge>
        ))}
      </div>
      <span className="inline-flex items-center gap-1 text-[12px] font-medium text-zinc-700">
        Open studio
        <ChevronRight
          size={14}
          className="transition group-hover:translate-x-0.5"
        />
      </span>
      </button>
    </Card>
  )
}

export default function BrollDashboard() {
  const navigate = useNavigate()

  const ready = BROLL_FORMATS.filter((f) => f.status === 'ready')
  const other = BROLL_FORMATS.filter((f) => f.status !== 'ready')

  function openFormat(format: BrollFormatDef) {
    if (format.externalRoute && format.status === 'beta') {
      navigate(format.externalRoute)
      return
    }
    navigate(format.studioRoute)
  }

  return (
    <BrollPageShell maxWidth="max-w-5xl">
      <PageHeader
        icon={<Film className="h-5 w-5" />}
        title="B-Roll Editor"
        description="Pick a content format, build hook / b-roll / CTA libraries per actor, and generate every variant."
      />

      <BrollStepCards
        steps={[
          { step: '1', title: 'Choose format', desc: 'Phone composite, shorts, POV, and more.' },
          { step: '2', title: 'Pick actor', desc: 'One avatar = one clip library.' },
          { step: '3', title: 'Generate variants', desc: 'Cycle hook × broll × CTA combos.' },
        ]}
      />

      <section>
        <SectionHeader title="Formats" />
        {ready.length === 0 ? (
          <EmptyState
            icon={<Film className="h-5 w-5" />}
            title="No formats available"
            description="Check back soon for new B-roll workflows."
          />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            {ready.map((format) => (
              <FormatCard key={format.id} format={format} onOpen={() => openFormat(format)} />
            ))}
          </div>
        )}
      </section>

      {other.length > 0 && (
        <section>
          <SectionHeader title="More formats" />
          <div className="grid gap-4 sm:grid-cols-2">
            {other.map((format) => (
              <FormatCard key={format.id} format={format} onOpen={() => openFormat(format)} />
            ))}
          </div>
        </section>
      )}

      <p className="flex flex-wrap items-center gap-4 text-[11px] text-zinc-500">
        <span className="inline-flex items-center gap-1">
          <Clock size={12} />
          Coming soon formats open the studio with a preview workflow.
        </span>
        <span className="inline-flex items-center gap-1">
          <ExternalLink size={12} />
          Beta AI formats open UGC Studio.
        </span>
      </p>
    </BrollPageShell>
  )
}
