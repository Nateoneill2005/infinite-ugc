# UGC Realism Prompt Engineering — Seedance / Wan / Higgsfield

Source: `data/output/coaqua_v1/SKILL (1).md`

## When to use

Any time generating AI UGC video prompts for:
- Product review talking-heads (CoAqua, supplements, SaaS, crypto)
- Creator-style selfie content
- Avatar persona variants
- Hook + body + CTA short-form ads (5-15 seconds)

---

## The 14-Component Structure (always in this order, never trim)

1. **Format declaration** — `Vertical 9:16 [walking selfie / video] filmed on an iPhone`
2. **Opening camera motion** — `starting from a low-angle shot then rising up` OR `propped at face level on [surface]`
3. **Reference image hook** — `The clip opens with @image_1 captured from [angle] in [SETTING]`
4. **Opening shot description** — phone position, expression, wardrobe + appearance details
5. **Phone-lift transition** — walking: `She lifts the phone up to a normal selfie angle as she starts walking slowly [direction]` / static: `The phone stays propped, slight ambient [room] tone`
6. **Camera follow + handheld bounce** — `The camera follows her face as she moves, slight natural handheld bounce`
7. **Delivery energy intro** — `She looks directly into the camera with [ENERGY] and says,`
8. **Dialogue with action cues** — every quoted line followed by a physical action cue (from the behavior menu below)
9. **Voice direction block** — verbatim opener + persona description + per-line delivery notes + verbatim closer
10. **Lighting block** — single natural source, direction, color temp, shadow side, no fill/ring/studio
11. **Setting details + Expression arc** — 3+ specific named objects, then start/middle/end expression states
12. **Realism guardrails block** — paste verbatim (see below)
13. **Final spec line** — paste verbatim (see below)
14. **Closing** — `9:16 vertical.`

---

## Mandatory Verbatim Blocks (NEVER edit these)

### Voice direction opener
```
Voice direction: realistic human voice with no robotic AI tone, no flat synthesis, natural breath and micro-pauses between words.
```

### Voice direction closer
```
No filler words, no "um," no awkward pauses.
```

### Realism guardrails block
```
Realism guardrails: realistic human voice with no robotic AI tone, realistic natural movement with weight and physics, realistic visuals — natural window light only, off-center slightly imperfect framing with her face not perfectly centered, subtle phone-camera grain, visible pores across forehead and nose, uneven skin texture with natural patchiness, facial asymmetry with one eye slightly different from the other, faint under-eye darkness, soft smile lines around the mouth, mild nose redness, a few controlled flyaways in her hair, no smoothing, no AI glow, no plastic skin.
```

### Final spec line (walking selfie)
```
Preserve exact photorealistic features, lifelike human skin with zero stylization — must look indistinguishable from a real human. Raw authentic feel, slight natural handheld camera movement as she walks, no filter, no captions, no text overlays. 9:16 vertical.
```

### Final spec line (static propped phone)
```
Preserve exact photorealistic features, lifelike human skin with zero stylization — must look indistinguishable from a real human. Raw authentic feel, static propped phone with subtle ambient [room] tone, no filter, no captions, no text overlays. 9:16 vertical.
```

### Lighting block template
```
Lighting: natural [window/daylight] light only, single soft daylight source from [a tall window camera-left], [warm neutral color temperature around five thousand kelvin], gentle directional shadows on the [right] side of her face, no fill light, no ring light, no studio lighting, soft ambient bounce from [white cabinets and marble countertops].
```

---

## Skin Texture Keywords (for Seedream portrait generation)

```
Ultra realistic human skin texture with visible natural pores, subtle peach fuzz,
soft micro-details, realistic skin elasticity, gentle unevenness, natural blush tones,
physically accurate subsurface scattering, high dynamic range skin tones,
ultra detailed hair strands, realistic baby hairs kept minimal and natural,
visible pores across forehead and nose, uneven skin texture with natural patchiness,
facial asymmetry with one eye slightly different from the other, faint under-eye
darkness, soft smile lines around the mouth, mild nose redness,
no plastic skin, no over-smoothing, no airbrushed effect, no AI glow,
hyper realistic facial detail
```

---

## Dialogue Writing Rules

### Flow (15-second sweet spot = ~45-50 words)
- **Hook** (5-8 words) — pattern interrupt, addresses viewer, no setup
- **Body** (2-3 short lines) — deliver content, vary sentence length
- **CTA** (5-10 words) — clipped, confident, never asks
- **Tag closer** (1-3 words) — dismissive sign-off

### Duration guidance
- **5 seconds** = ~10-15 words, hook + CTA only
- **10 seconds** = ~30 words, hook + one body beat + CTA
- **15 seconds** = ~45-50 words, hook + two body beats + CTA (sweet spot)

### Sentence-length variance (anti-AI rhythm)
Mix deliberately — one long flowing sentence, then a 2-3 word punch, then medium, then punch again.

### Conversational connectors (open lines with these)
`Okay so` / `No because` / `Wait` / `Hi baby` / `So listen` / `Look` / `Be honest` / `Bro` / `Y'all` / `Babe` / `Hot take` / `Plot twist` / `I'm sorry but`

### Self-interruption patterns
- `Which means — I'm sorry — I'm not entertaining broke men this season`
- `And before you ask — no this is not a sponsor`
- `Like — okay — let me start over`

### Direct address (every line aimed at viewer)
- Flirty: `baby` / `sweetie` / `babe` / `honey`
- Bro: `bro` / `man` / `dude`
- Sassy: `y'all` / `weirdos` / `freaks`
- Always `you`, never `people` or `everyone`

### What NOT to write
- Formal copy / marketing words ("revolutionary", "game-changing")
- Question marks on non-questions (TTS reads as questions)
- Ellipses (TTS reads as awkward pauses)
- Em-dashes inside spoken quotes
- Numbers as digits — spell out ("fourteen hundred" not "$1,400")
- Hashtags, URLs with slashes — spell phonetically

### Pronunciation guardrails
- Respell brand names phonetically inside dialogue only
- `Dapital` → `Dappital`, `Maxfusion.AI` → `Maxfusion dot AI`
- Spell out numbers: "twenty five percent" not "25%"
- Spell out acronyms: `BFF` → `B F F`, `UGC` → `U G C`

---

## Natural Human Behavior Menu (action cues)

Every dialogue line must be followed by a physical action cue. Never repeat the same cue twice in one prompt.

### Head
Small head tilt / Slow knowing smirk → head tilt / Slow nod on emphasis / Double-take / Glance away then back / Look down then back up / Tip head back with small laugh / Quick shocked headshake / Slow disbelieving headshake

### Hair
Tuck strand behind ear / Push hair back / Run hand through hair / Twirl strand around finger / Brush hair out of eye

### Face
Quick eyebrow raise / Slow knowing eyebrow raise / Eye roll (small) / Smirk / Suppressed smirk / Lip bite / Small bashful smile / Suppressed laugh / Wide-eyed surprised look / Slow blink / Soft sigh

### Hands/Arms
Small dismissive hand flick / Open-hand gesture toward lens / Hand to chest / Hand to forehead (mock-pained) / Finger to lips "shh" / Confident shoulder shrug / Tap counter/desk once / Adjust sleeve/collar

### Body
Lean toward lens / Lean back / Step closer / Small sway / Walk past [object] / Half-turn glance over shoulder

### Breath/Sound
Soft amused laugh / Soft amused exhale / Suppressed snort / Small breathless laugh / Quiet sigh / Small mock gasp

### Object Interaction
Swirl glass / Sip drink / Hold product up to lens / Run thumb along object edge / Set item down on surface

### Composite Micro-beats
- "Slow knowing smirk, keeps walking"
- "Small playful eyebrow raise, leans slightly toward the lens"
- "Soft laugh, looks down then back up"
- "Quick eyebrow raise, walks past the monitors"

### Persona-to-behavior matching
- **Confident queen** → slow movements, knowing smirks, half-lidded looks, wine swirls
- **Bratty/online** → big eye rolls, dismissive flicks, suppressed snorts, finger waves
- **Flirty girl-next-door** → bashful smiles, hair tuck, lip bites, glances over shoulder
- **Alpha-leaker/crypto** → quick eyebrow raises, confident shrugs, lean into lens
- **Dominant boss** → slow blinks, chin lifts, single deliberate gestures
- **Shocked reveal** → wide-eyed stares, hand to chest, mouth-open gasps
- **Dry deadpan** → minimal movement, slow blinks, faint smirks

---

## Anti-AI Tells to Avoid

- Word "perfect" anywhere
- Unreadable on-screen text
- More than one person in frame
- Multiple light sources
- Word "fast" describing motion — use "energetic" or "quick"
- Typing, eating, hugging, hair flips, finger counting
- Multi-action sequences ("walks in, sits down, opens laptop")
- Multi-segment B-roll in a single prompt

---

## Format Selection Guide

| Scene Type | Pattern | Camera |
|-----------|---------|--------|
| Indoor walking | Walking selfie, low-angle rise | Handheld follow |
| Kitchen/cooking | Phone propped on counter (EX15) | Static |
| Vehicle parked | Phone propped on dashboard (EX3) | Static |
| Vehicle moving | Phone in dashboard mount (EX14) | Slight vibration |
| Outdoor walking | Walking selfie (EX4, EX17) | Handheld follow |
| Bathroom mirror | Phone held in front of mirror (EX7) | Static held |
| Tripod/full-body | Phone propped across room (EX8) | Static |
| Bed/cozy | Phone held by headboard (EX13) | Static held |
| Vanity/GRWM | Phone propped on vanity (EX10) | Static |
| Office/WFH | Phone propped against monitor (EX24) | Static |
| Golden hour | Walking selfie outdoors (EX12) | Handheld follow |
| Pool/beach | Phone held above lounger (EX21) | Static held |

---

## Output Checklist (verify before every prompt)

- [ ] Format declaration present
- [ ] Camera motion arc described
- [ ] @image_1 reference hook
- [ ] Wardrobe + appearance in opening shot
- [ ] Phone transition (walking or static) noted
- [ ] Camera follow + handheld bounce
- [ ] Energy descriptor before dialogue
- [ ] Dialogue follows hook → body → CTA
- [ ] Opens with conversational connector
- [ ] Direct address used (you/babe/bro/y'all)
- [ ] Contractions throughout
- [ ] Tag-on closer included
- [ ] No formal copy, no marketing words, no digits, no question marks on non-questions
- [ ] At least one action cue between every dialogue line, no cue repeated
- [ ] Action cues match persona energy
- [ ] **Voice direction block verbatim opener** present
- [ ] **Per-line delivery direction** for every quoted line
- [ ] **Voice direction block verbatim closer** present
- [ ] **Lighting block** with single source, no fill/ring/studio
- [ ] Setting has 3+ named objects
- [ ] Expression arc (start/middle/end)
- [ ] **Realism guardrails block** pasted verbatim
- [ ] Brand names respelled phonetically
- [ ] Numbers spelled out
- [ ] **Final spec line** pasted verbatim
- [ ] Ends with `9:16 vertical.`
- [ ] Output is one continuous block of prose, no headers/bullets/markdown
