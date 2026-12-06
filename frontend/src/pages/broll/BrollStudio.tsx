import { useState, useEffect } from 'react'
import { useNavigate, useParams, Navigate } from 'react-router-dom'
import {
  Plus, Trash2, User, Layers, ChevronRight, Clock, Wrench, Loader2, Check,
} from 'lucide-react'
import {
  ensureDefaultWorkspace,
  createAvatar,
  deleteAvatar,
  type Avatar,
  type ClipType,
} from '@/lib/brollApi'
import {
  avatars as avatarApi,
  characters as charApi,
  avatarImageUrl,
  type Character,
} from '@/lib/api'
import { useClientContext } from '@/hooks/useClientContext'
import {
  getBrollFormat,
  brollStudioAvatarRoute,
  type BrollFormatId,
} from '@/lib/brollFormats'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  PageHeader,
  SectionHeader,
  Skeleton,
} from '@/components/ui'
import BrollPhoneComposite from './BrollPhoneComposite'
import BrollTextOverlay from './BrollTextOverlay'
import {
  BrollBackLink,
  BrollFormatIcon,
  BrollPageShell,
  BrollStepCards,
} from './BrollPageShell'

function LibraryActorGrid({
  castChars,
  genAvatars,
  builtinAvatars,
  selected,
  onSelect,
}: {
  castChars: Character[]
  genAvatars: { id: string; url: string; filename: string; label?: string; source?: string }[]
  builtinAvatars: { id: string; url: string; filename: string; label?: string; source?: string }[]
  selected: { name: string; description?: string; previewUrl?: string } | null
  onSelect: (item: { name: string; description?: string; previewUrl?: string }) => void
}) {
  type Row = { key: string; name: string; description: string; previewUrl?: string; badge: string }

  const rows: Row[] = [
    ...castChars.map((c) => ({
      key: `char-${c.id}`,
      name: c.name,
      description: `ugc:character:${c.id}`,
      previewUrl: c.reference_image_path ? avatarImageUrl(c.reference_image_path) : undefined,
      badge: 'Cast',
    })),
    ...genAvatars.map((a) => ({
      key: `gen-${a.id}`,
      name: a.label || a.filename.replace(/\.[^.]+$/, ''),
      description: `ugc:avatar:${a.id}`,
      previewUrl: avatarImageUrl(a.url),
      badge: 'Library',
    })),
    ...builtinAvatars.map((a) => ({
      key: `bi-${a.id}`,
      name: a.label || a.filename.replace(/\.[^.]+$/, ''),
      description: `ugc:builtin:${a.id}`,
      previewUrl: avatarImageUrl(a.url),
      badge: 'Built-in',
    })),
  ]

  if (rows.length === 0) {
    return (
      <p className="py-6 text-center text-[13px] text-zinc-500">
        No actors in your library yet. Use the Custom name tab, or add faces in Actor Library / Cast.
      </p>
    )
  }

  return (
    <div className="grid max-h-64 grid-cols-3 gap-2 overflow-y-auto sm:grid-cols-4">
      {rows.map((row) => {
        const isSelected = selected?.name === row.name && selected?.description === row.description
        return (
          <button
            key={row.key}
            type="button"
            onClick={() =>
              onSelect({ name: row.name, description: row.description, previewUrl: row.previewUrl })
            }
            className={`relative overflow-hidden rounded-lg ring-1 ring-inset transition ${
              isSelected
                ? 'ring-2 ring-zinc-900'
                : 'ring-zinc-200 hover:ring-zinc-300'
            }`}
            title={row.name}
          >
            <div className="aspect-square bg-zinc-100">
              {row.previewUrl ? (
                <img src={row.previewUrl} alt="" className="h-full w-full object-cover" />
              ) : (
                <div className="flex h-full items-center justify-center text-zinc-400">
                  <User size={20} />
                </div>
              )}
            </div>
            <div className="truncate px-1.5 py-1 text-left text-[11px] font-medium text-zinc-800">
              {row.name}
            </div>
            <span className="absolute left-1 top-1 rounded bg-black/60 px-1 py-0.5 text-[9px] text-white">
              {row.badge}
            </span>
            {isSelected && (
              <span className="absolute right-1 top-1 flex h-5 w-5 items-center justify-center rounded-full bg-zinc-900 text-white">
                <Check size={12} />
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}

function clipCounts(avatar: Avatar): Record<'hook' | 'broll' | 'cta', number> {
  const clips = avatar.clips ?? []
  return {
    hook: clips.filter((c) => c.type === 'hook').length,
    broll: clips.filter((c) => c.type === 'broll').length,
    cta: clips.filter((c) => c.type === 'cta').length,
  }
}

function ClipBadge({ type, count }: { type: ClipType; count: number }) {
  const labels: Record<string, string> = { hook: 'Hooks', broll: 'B-Roll', cta: 'CTAs' }
  const tone =
    type === 'hook' ? 'rose' as const :
    type === 'cta' ? 'emerald' as const :
    'default' as const
  return (
    <Badge tone={tone}>
      {labels[type] ?? type} {count}
    </Badge>
  )
}

export default function BrollStudio() {
  const { formatId = '' } = useParams<{ formatId: string }>()
  const navigate = useNavigate()
  const format = getBrollFormat(formatId)
  const { clientId } = useClientContext()

  const [avatars, setAvatars] = useState<Avatar[]>([])
  const [loading, setLoading] = useState(true)
  const [creating, setCreating] = useState(false)
  const [newName, setNewName] = useState('')
  const [showModal, setShowModal] = useState(false)
  const [showClipUtility, setShowClipUtility] = useState(false)
  const [actorTab, setActorTab] = useState<'library' | 'custom'>('library')
  const [libraryLoading, setLibraryLoading] = useState(false)
  const [castChars, setCastChars] = useState<Character[]>([])
  const [genAvatars, setGenAvatars] = useState<
    { id: string; url: string; filename: string; label?: string; source?: string }[]
  >([])
  const [builtinAvatars, setBuiltinAvatars] = useState<
    { id: string; url: string; filename: string; label?: string; source?: string }[]
  >([])
  const [selectedLibrary, setSelectedLibrary] = useState<{
    name: string
    description?: string
    previewUrl?: string
  } | null>(null)

  useEffect(() => {
    if (!showModal || actorTab !== 'library') return
    setLibraryLoading(true)
    Promise.all([
      charApi.list(clientId).catch(() => [] as Character[]),
      avatarApi.listGenerated().catch(() => []),
      avatarApi.listBuiltin().catch(() => ({ actors: [], count: 0 })),
    ])
      .then(([chars, generated, builtinRes]) => {
        setCastChars(chars.filter((c) => c.reference_image_path))
        setGenAvatars(generated)
        setBuiltinAvatars(
          (builtinRes.actors || []).map((a) => ({
            id: a.id,
            url: a.url,
            filename: a.filename,
            label: a.label,
            source: 'builtin' as const,
          })),
        )
      })
      .finally(() => setLibraryLoading(false))
  }, [showModal, actorTab, clientId])

  async function loadAvatars() {
    setLoading(true)
    try {
      const { avatars: list } = await ensureDefaultWorkspace()
      setAvatars(list)
    } catch (err) {
      console.error('Failed to load actors:', err)
      alert(err instanceof Error ? err.message : 'Failed to load B-roll actors')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (!format || format.status === 'coming_soon') return
    if (format.status === 'beta' && format.externalRoute) return
    loadAvatars()
  }, [formatId])

  async function handleCreate() {
    if (!format) return
    const name =
      actorTab === 'library'
        ? selectedLibrary?.name.trim()
        : newName.trim()
    if (!name) return
    setCreating(true)
    try {
      const { clientId: workspaceId } = await ensureDefaultWorkspace()
      const description =
        actorTab === 'library' ? selectedLibrary?.description : undefined
      const avatar = await createAvatar(workspaceId, name, undefined, description)
      await loadAvatars()
      setNewName('')
      setSelectedLibrary(null)
      setShowModal(false)
      navigate(brollStudioAvatarRoute(formatId as BrollFormatId, avatar.id))
    } catch (err) {
      console.error('Failed to create actor:', err)
      alert(err instanceof Error ? err.message : 'Failed to create actor')
    } finally {
      setCreating(false)
    }
  }

  function openNewActorModal() {
    setActorTab('library')
    setSelectedLibrary(null)
    setNewName('')
    setShowModal(true)
  }

  function selectLibraryActor(item: {
    name: string
    description?: string
    previewUrl?: string
  }) {
    setSelectedLibrary(item)
  }

  async function handleDelete(id: string, e: React.MouseEvent) {
    e.stopPropagation()
    if (!confirm('Delete this actor and all its clips?')) return
    try {
      await deleteAvatar(id)
      setAvatars((prev) => prev.filter((a) => a.id !== id))
    } catch (err) {
      console.error('Failed to delete actor:', err)
    }
  }

  if (!format) {
    return <Navigate to="/broll" replace />
  }

  if (format.status === 'coming_soon') {
    const Icon = format.icon
    return (
      <BrollPageShell maxWidth="max-w-lg">
        <div className="pt-8 text-center">
          <BrollBackLink to="/broll" label="All formats" />
          <div className="mx-auto mb-6 mt-8">
            <BrollFormatIcon icon={Icon} className="mx-auto h-16 w-16 [&_svg]:h-8 [&_svg]:w-8" />
          </div>
          <Badge tone="amber" className="mb-4">
            <Clock className="mr-1 inline h-3 w-3" />
            Coming soon
          </Badge>
          <h1 className="mb-2 text-xl font-semibold text-zinc-900">{format.title}</h1>
          <p className="text-[13px] leading-relaxed text-zinc-600">{format.description}</p>
          <Button
            variant="primary"
            size="md"
            className="mt-6"
            onClick={() => navigate('/broll/studio/shorts_studio')}
          >
            Use Vertical Shorts studio
          </Button>
        </div>
      </BrollPageShell>
    )
  }

  if (format.status === 'beta' && format.externalRoute) {
    return <Navigate to={format.externalRoute} replace />
  }

  const Icon = format.icon
  const hasClipUtility =
    formatId === 'phone_composite' || formatId === 'screen_record' || formatId === 'text_overlay'

  return (
    <BrollPageShell maxWidth="max-w-4xl">
      <BrollBackLink to="/broll" label="All formats" />

      <PageHeader
        icon={<Icon className="h-5 w-5" />}
        title={format.title}
        description={format.description}
      />

      <BrollStepCards
        steps={[
          { step: '1', title: 'Pick actor', desc: 'Libraries are per avatar' },
          { step: '2', title: 'Upload libraries', desc: 'Hooks, b-roll, CTAs + hook bank' },
          { step: '3', title: 'Generate variants', desc: 'Every hook × broll × CTA combo' },
        ]}
      />

      <section>
        <SectionHeader
          title="Actors"
          action={
            <Button
              variant="primary"
              size="md"
              icon={<Plus className="h-3.5 w-3.5" />}
              onClick={() => openNewActorModal()}
            >
              New actor
            </Button>
          }
        />

        {showModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-900/40 p-4 backdrop-blur-sm">
            <Card className="flex max-h-[85vh] w-full max-w-lg flex-col overflow-hidden p-0">
              <div className="border-b border-zinc-200 px-6 py-4">
                <h2 className="text-lg font-semibold text-zinc-900">Add actor</h2>
                <p className="mt-1 text-[13px] text-zinc-600">
                  Pick from your Actor Library or create a custom name.
                </p>
                <div className="mt-3 flex gap-1 rounded-lg bg-zinc-100 p-1">
                  <button
                    type="button"
                    onClick={() => setActorTab('library')}
                    className={`flex-1 rounded-md px-3 py-1.5 text-[13px] font-medium transition ${
                      actorTab === 'library'
                        ? 'bg-white text-zinc-900 shadow-sm'
                        : 'text-zinc-600 hover:text-zinc-900'
                    }`}
                  >
                    From library
                  </button>
                  <button
                    type="button"
                    onClick={() => setActorTab('custom')}
                    className={`flex-1 rounded-md px-3 py-1.5 text-[13px] font-medium transition ${
                      actorTab === 'custom'
                        ? 'bg-white text-zinc-900 shadow-sm'
                        : 'text-zinc-600 hover:text-zinc-900'
                    }`}
                  >
                    Custom name
                  </button>
                </div>
              </div>

              <div className="flex-1 overflow-y-auto px-6 py-4">
                {actorTab === 'library' ? (
                  libraryLoading ? (
                    <div className="flex items-center justify-center gap-2 py-8 text-[13px] text-zinc-500">
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Loading your actors…
                    </div>
                  ) : (
                    <LibraryActorGrid
                      castChars={castChars}
                      genAvatars={genAvatars}
                      builtinAvatars={builtinAvatars}
                      selected={selectedLibrary}
                      onSelect={selectLibraryActor}
                    />
                  )
                ) : (
                  <input
                    type="text"
                    placeholder="Actor name (e.g. Sarah, Fitness Guy)"
                    value={newName}
                    onChange={(e) => setNewName(e.target.value)}
                    className="input w-full"
                    autoFocus
                    onKeyDown={(e) => e.key === 'Enter' && handleCreate()}
                  />
                )}
              </div>

              <div className="flex justify-end gap-2 border-t border-zinc-200 px-6 py-4">
                <Button
                  variant="ghost"
                  size="md"
                  onClick={() => {
                    setShowModal(false)
                    setNewName('')
                    setSelectedLibrary(null)
                  }}
                >
                  Cancel
                </Button>
                <Button
                  variant="primary"
                  size="md"
                  onClick={handleCreate}
                  disabled={
                    creating ||
                    (actorTab === 'library' ? !selectedLibrary : !newName.trim())
                  }
                  loading={creating}
                >
                  {creating ? 'Creating…' : 'Create & open'}
                </Button>
              </div>
            </Card>
          </div>
        )}

        {loading ? (
          <div className="space-y-2">
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
          </div>
        ) : avatars.length === 0 ? (
          <EmptyState
            icon={<Layers className="h-5 w-5" />}
            title="No actors yet"
            description="Create an actor, upload hook / b-roll / CTA libraries, then generate all variant combinations."
            action={
              <Button
                variant="primary"
                size="md"
                icon={<Plus className="h-3.5 w-3.5" />}
                onClick={() => openNewActorModal()}
              >
                Create first actor
              </Button>
            }
          />
        ) : (
          <div className="space-y-2">
            {avatars.map((avatar) => {
              const counts = clipCounts(avatar)
              const ready = counts.hook > 0 && counts.broll > 0 && counts.cta > 0
              return (
                <Card key={avatar.id} hover className="p-0">
                  <div
                    role="button"
                    tabIndex={0}
                    className="group flex cursor-pointer items-center justify-between p-4"
                  onClick={() =>
                    navigate(brollStudioAvatarRoute(formatId as BrollFormatId, avatar.id))
                  }
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      navigate(brollStudioAvatarRoute(formatId as BrollFormatId, avatar.id))
                    }
                  }}
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-zinc-200 bg-zinc-50 text-zinc-600">
                      <User size={18} />
                    </div>
                    <div className="min-w-0">
                      <span className="block truncate font-medium text-zinc-900">{avatar.name}</span>
                      <div className="mt-1 flex flex-wrap gap-1">
                        <ClipBadge type="hook" count={counts.hook} />
                        <ClipBadge type="broll" count={counts.broll} />
                        <ClipBadge type="cta" count={counts.cta} />
                        {ready && (
                          <Badge tone="emerald" dot>
                            Ready to batch
                          </Badge>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <span className="hidden text-[12px] text-zinc-500 sm:inline">
                      Open library
                    </span>
                    <ChevronRight size={16} className="text-zinc-400" />
                    <button
                      type="button"
                      onClick={(e) => handleDelete(avatar.id, e)}
                      className="rounded-lg p-1.5 text-zinc-400 opacity-0 transition hover:bg-zinc-100 hover:text-rose-600 group-hover:opacity-100"
                      title="Delete actor"
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                  </div>
                </Card>
              )
            })}
          </div>
        )}
      </section>

      {hasClipUtility && (
        <section>
          <Card className="overflow-hidden p-0">
            <button
              type="button"
              onClick={() => setShowClipUtility((v) => !v)}
              className="flex w-full items-center justify-between gap-2 px-4 py-3 text-left text-[13px] font-medium text-zinc-900 transition hover:bg-zinc-50"
            >
              <span className="flex items-center gap-2 text-zinc-700">
                <Wrench size={14} />
                Prepare clips for this format
              </span>
              <ChevronRight
                size={14}
                className={`shrink-0 text-zinc-400 transition ${showClipUtility ? 'rotate-90' : ''}`}
              />
            </button>
            {showClipUtility && (
              <div className="border-t border-zinc-200">
                {formatId === 'phone_composite' && <BrollPhoneComposite embedded />}
                {formatId === 'screen_record' && (
                  <BrollPhoneComposite embedded variant="screen_record" />
                )}
                {formatId === 'text_overlay' && <BrollTextOverlay embedded />}
              </div>
            )}
          </Card>
        </section>
      )}
    </BrollPageShell>
  )
}
