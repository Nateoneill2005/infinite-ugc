/**
 * Studios + presets catalog.
 *
 * 4 studios:
 *   1. AI Drama   — hood cartoons, fruit love island, brainrot
 *   2. AI UGC     — hyper-real talking-head videos
 *   3. Product Demo — person + product, review style
 *   4. Cinematic  — flexible movie-quality clips (user controls style)
 *
 * User-saved "workflows" extend presets — they live in the backend
 * `workflows` table and are surfaced under "My Workflows".
 */
import {
  Clapperboard,
  User,
  ShoppingBag,
  Film,
  type LucideIcon,
} from "lucide-react";

export type CategoryId = "entertainment" | "marketing";

export interface Category {
  id: CategoryId;
  label: string;
  description: string;
}

export const CATEGORIES: Category[] = [
  {
    id: "entertainment",
    label: "Entertainment",
    description: "Content built for views and virality",
  },
  {
    id: "marketing",
    label: "Marketing",
    description: "Performance creatives for products & brands",
  },
];

export interface Studio {
  id: string;
  category: CategoryId;
  icon: LucideIcon;
  label: string;
  blurb: string;
  example: string;
  estCost: string;
  estDuration: string;
  gradient: string;
}

export const STUDIOS: Studio[] = [
  {
    id: "drama",
    category: "entertainment",
    icon: Clapperboard,
    label: "AI Drama",
    blurb: "Hood cartoons, fruit love island, brainrot episodes — characters talk via AI-generated dialogue and lip sync.",
    example: '"Shrek catches Fiona texting Donkey at 2am"',
    estCost: "~$2-5",
    estDuration: "30-60s",
    gradient: "from-purple-500/80 to-pink-500/80",
  },
  {
    id: "ugc",
    category: "marketing",
    icon: User,
    label: "AI UGC",
    blurb: "Hyper-realistic talking-head videos indistinguishable from real creators. Direct-to-camera selfie style.",
    example: '"POV: you just discovered a side hustle that pays $300/day"',
    estCost: "~$1.50-3",
    estDuration: "15-30s",
    gradient: "from-blue-500/80 to-cyan-500/80",
  },
  {
    id: "product",
    category: "marketing",
    icon: ShoppingBag,
    label: "Product Demo",
    blurb: "Person holding, unboxing, or reviewing your product. UGC review style with real feel.",
    example: '"Honest review of this skincare set 30 days in — is it worth $99?"',
    estCost: "~$2-4",
    estDuration: "15-30s",
    gradient: "from-emerald-500/80 to-teal-500/80",
  },
  {
    id: "cinematic",
    category: "entertainment",
    icon: Film,
    label: "Cinematic",
    blurb: "Movie-quality short clips — describe your scene, camera work, mood, and pacing. Full creative control.",
    example: '"Slow-motion rain fight in neon-lit Tokyo alley, anamorphic lens"',
    estCost: "~$3-6",
    estDuration: "10-30s",
    gradient: "from-zinc-400/80 to-zinc-600/80",
  },
];

export function studio(id: string): Studio | undefined {
  return STUDIOS.find((s) => s.id === id);
}

export function studiosByCategory(cat: CategoryId): Studio[] {
  return STUDIOS.filter((s) => s.category === cat);
}

// ── Presets ────────────────────────────────────────────────────

export interface Preset {
  id: string;
  studio: string;
  name: string;
  description: string;
  example: string;
  configOverrides?: Record<string, unknown>;
}

export const PRESETS: Preset[] = [
  // ── AI Drama ─────────────────────────────────────────────────
  {
    id: "hood_cartoon",
    studio: "drama",
    name: "Hood Cartoon",
    description: "Family Guy / Spongebob / Shrek in hood settings with relationship drama",
    example: '"Spongebob catches Patrick texting Sandy behind his back"',
  },
  {
    id: "fruit_love_island",
    studio: "drama",
    name: "Fruit Love Island",
    description: "Anthropomorphic fruits in dating-show drama — cheating, betrayal, revenge",
    example: '"Strawberry catches Banana texting Mango behind her back"',
  },
  {
    id: "brainrot_loop",
    studio: "drama",
    name: "Brainrot",
    description: "Pure absurdist chaos with hard cuts, memes, and unhinged energy",
    example: '"Skibidi toilet runs for president, debate goes wrong"',
  },

  // ── AI UGC ───────────────────────────────────────────────────
  {
    id: "ugc_talking_head",
    studio: "ugc",
    name: "Talking Head",
    description: "Selfie video, direct to camera, single take feel",
    example: '"POV: you found the $500/day side hustle no one talks about"',
  },
  {
    id: "ugc_storytime",
    studio: "ugc",
    name: "Storytime",
    description: "Confessional storytime with hook + cliffhanger",
    example: '"Storytime: how I got fired from my job in my first week"',
  },
  {
    id: "ugc_pov_reaction",
    studio: "ugc",
    name: "POV Reaction",
    description: "First-person reaction — hushed excitement, car selfie, bathroom mirror",
    example: '"OK I\'m obsessed and no one is talking about this"',
  },
  {
    id: "ugc_phone_reveal",
    studio: "ugc",
    name: "Phone Reveal",
    description: "Excited girl holding phone showcasing app or product — proven viral format",
    example: '"OK so I found this app and I literally haven\'t put my phone down"',
  },

  // ── Product Demo ─────────────────────────────────────────────
  {
    id: "product_unboxing",
    studio: "product",
    name: "Unboxing",
    description: "Excited reveal in hand, packaging shot, first impressions",
    example: '"Unboxing the new viral skincare set everyone\'s posting about"',
  },
  {
    id: "product_honest_review",
    studio: "product",
    name: "Honest Review",
    description: "30-day review style with pros, cons, and verdict",
    example: '"Honest review of [product] 30 days in — is it worth $99?"',
  },
  {
    id: "product_try_on",
    studio: "product",
    name: "Try-On / Demo",
    description: "Show product worn, used, or in action — morning routine, GRWM style",
    example: '"Trying these viral pants — be honest do they look good?"',
  },
  {
    id: "product_problem_solution",
    studio: "product",
    name: "Problem → Solution",
    description: "Classic before/after with product as the hero",
    example: '"Tired of waking up tired? This pillow fixed my sleep in 1 night"',
  },

  // ── Cinematic ────────────────────────────────────────────────
  {
    id: "cinematic_action",
    studio: "cinematic",
    name: "Action Sequence",
    description: "Fast cuts, drone shots, slow-motion impact — describe what happens",
    example: '"Slow-mo fight in the rain, neon Tokyo alley, anamorphic lens flare"',
  },
  {
    id: "cinematic_mood",
    studio: "cinematic",
    name: "Mood Piece",
    description: "Atmospheric, emotional — golden hour, intimate close-ups, minimal dialogue",
    example: '"She looked up from her book. He was already watching. Coffee shop, golden hour."',
  },
  {
    id: "cinematic_product_hero",
    studio: "cinematic",
    name: "Product Hero Shot",
    description: "CGI-quality product reveal — shattering, melting, floating, exploding",
    example: '"Running shoes shatter through a glass pane in slow motion"',
  },
];

export function presetsForStudio(studioId: string): Preset[] {
  return PRESETS.filter((p) => p.studio === studioId);
}

export function preset(id: string): Preset | undefined {
  return PRESETS.find((p) => p.id === id);
}
