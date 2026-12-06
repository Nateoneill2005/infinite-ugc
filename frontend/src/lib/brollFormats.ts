import {
  Smartphone,
  Type,
  Layers,
  MonitorSmartphone,
  Sparkles,
  Package,
  UserRound,
  type LucideIcon,
} from 'lucide-react'

export type BrollFormatId =
  | 'phone_composite'
  | 'screen_record'
  | 'text_overlay'
  | 'shorts_studio'
  | 'lifestyle_broll'
  | 'product_shot'
  | 'talking_head_cutaway'

export type BrollFormatStatus = 'ready' | 'beta' | 'coming_soon'

export interface BrollFormatDef {
  id: BrollFormatId
  title: string
  description: string
  icon: LucideIcon
  /** Primary entry: unified studio (actor + libraries + variants). */
  studioRoute: string
  /** External tool URL for beta formats that live outside broll studio. */
  externalRoute?: string
  status: BrollFormatStatus
  gradient: string
  tags: string[]
}

export const DEFAULT_BROLL_WORKSPACE_NAME = 'My B-Roll Projects'

/** Core combo-cycling formats share hook × broll × CTA batch generation. */
export const STUDIO_FORMAT_IDS: BrollFormatId[] = [
  'shorts_studio',
  'phone_composite',
  'screen_record',
  'text_overlay',
  'talking_head_cutaway',
]

export function brollStudioRoute(formatId: BrollFormatId): string {
  return `/broll/studio/${formatId}`
}

export function brollStudioAvatarRoute(formatId: BrollFormatId, avatarId: string): string {
  return `/broll/studio/${formatId}/${avatarId}`
}

export const BROLL_FORMATS: BrollFormatDef[] = [
  {
    id: 'shorts_studio',
    title: 'Vertical Shorts',
    description: 'Upload hook, b-roll, and CTA clips — mass-generate every hook × broll × CTA combo.',
    icon: Layers,
    studioRoute: brollStudioRoute('shorts_studio'),
    status: 'ready',
    gradient: 'from-pink-500 to-rose-600',
    tags: ['Batch', 'Hook + CTA'],
  },
  {
    id: 'phone_composite',
    title: 'Phone Composite',
    description: 'Device-mockup b-roll: composite screen content onto a greenscreen phone, then batch all variants.',
    icon: Smartphone,
    studioRoute: brollStudioRoute('phone_composite'),
    status: 'ready',
    gradient: 'from-violet-500 to-purple-600',
    tags: ['VFX', 'Device mockup'],
  },
  {
    id: 'screen_record',
    title: 'Screen Recording POV',
    description: 'App-demo POV in a handheld frame — prep screen recordings, then cycle hook × broll × CTA combos.',
    icon: MonitorSmartphone,
    studioRoute: brollStudioRoute('screen_record'),
    status: 'ready',
    gradient: 'from-cyan-500 to-blue-600',
    tags: ['App demo', 'POV'],
  },
  {
    id: 'text_overlay',
    title: 'Caption B-Roll',
    description: 'Burn hook captions onto clips as part of the variant pipeline — not a separate silo.',
    icon: Type,
    studioRoute: brollStudioRoute('text_overlay'),
    status: 'ready',
    gradient: 'from-amber-500 to-orange-600',
    tags: ['Captions', 'Hook text'],
  },
  {
    id: 'talking_head_cutaway',
    title: 'Talking Head Cutaway',
    description: 'Reaction shots and speaker inserts — same library workflow; auto face-track coming soon.',
    icon: UserRound,
    studioRoute: brollStudioRoute('talking_head_cutaway'),
    status: 'coming_soon',
    gradient: 'from-zinc-400 to-zinc-600',
    tags: ['Reaction', 'Insert'],
  },
  {
    id: 'lifestyle_broll',
    title: 'Lifestyle B-Roll',
    description: 'Generate ambient lifestyle clips with AI — kitchen walks, unboxings, day-in-life cutaways.',
    icon: Sparkles,
    studioRoute: brollStudioRoute('lifestyle_broll'),
    externalRoute: '/studio?mode=build',
    status: 'beta',
    gradient: 'from-emerald-500 to-teal-600',
    tags: ['AI generate', 'UGC Studio'],
  },
  {
    id: 'product_shot',
    title: 'Product Shots',
    description: 'Cinematic product close-ups — generate in UGC Studio or upload clips into any studio format.',
    icon: Package,
    studioRoute: brollStudioRoute('product_shot'),
    externalRoute: '/studio?mode=build',
    status: 'beta',
    gradient: 'from-indigo-500 to-violet-600',
    tags: ['Product', 'Hero'],
  },
]

export function getBrollFormat(id: string): BrollFormatDef | undefined {
  return BROLL_FORMATS.find((f) => f.id === id)
}

export function isStudioFormat(id: string): boolean {
  return STUDIO_FORMAT_IDS.includes(id as BrollFormatId)
}
