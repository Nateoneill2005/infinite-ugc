/** Shared layout for B-Roll Editor pages — uses the same AppPage shell as Sequences / Dashboard. */
import { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, type LucideIcon } from 'lucide-react'
import { AppPage } from '@/components/layout/AppPage'
import { Card } from '@/components/ui'
import { cn } from '@/lib/utils'
import { BrollServerBanner } from '@/components/broll/BrollServerBanner'

export function BrollPageShell({
  children,
  className,
  maxWidth = 'max-w-5xl',
  flush,
}: {
  children: ReactNode
  className?: string
  maxWidth?: string
  /** Full-height editor layouts skip vertical padding. */
  flush?: boolean
}) {
  return (
    <AppPage
      className={cn(
        maxWidth,
        flush && 'flex min-h-full flex-col !py-0',
        className,
      )}
    >
      <BrollServerBanner />
      {children}
    </AppPage>
  )
}

export function BrollBackLink({ to, label }: { to: string; label: string }) {
  return (
    <Link
      to={to}
      className="inline-flex items-center gap-1.5 text-[12px] text-zinc-500 transition hover:text-zinc-800"
    >
      <ArrowLeft className="h-3.5 w-3.5" />
      {label}
    </Link>
  )
}

export function BrollFormatIcon({
  icon: Icon,
  className,
}: {
  icon: LucideIcon
  className?: string
}) {
  return (
    <div
      className={cn(
        'flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-zinc-200 bg-zinc-50 text-zinc-700',
        className,
      )}
    >
      <Icon className="h-5 w-5" />
    </div>
  )
}

export function BrollStepCards({
  steps,
}: {
  steps: { step: string; title: string; desc: string }[]
}) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
      {steps.map((s) => (
        <Card key={s.step} className="p-4">
          <div className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-zinc-500">
            Step {s.step}
          </div>
          <div className="text-sm font-medium text-zinc-900">{s.title}</div>
          <div className="mt-0.5 text-[12px] text-zinc-500">{s.desc}</div>
        </Card>
      ))}
    </div>
  )
}
