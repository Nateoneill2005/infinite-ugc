# Seedance UGC Prompt Creation Guide

A practical step-by-step guide for producing prompts in each supported format.

This guide is the **operator manual** for the skill — it tells you HOW to assemble a prompt. The `SKILL.md` file is the **rulebook** that defines the canonical blocks and 65 rules referenced here.

---

## Step 1 — Pick a format

| Content type | Format to use |
|---|---|
| Talking head, walking through a room, holding ONE prop (mug, glass, bottle) | **Walking yapper** (default) |
| Walking-into-the-shot product reveal — walks to a desk, sets phone into tabletop tripod, then does a two-handed product demo | **Walking-to-tripod hybrid** (Rule 65) |
| Eating, drinking from a glass while gesturing, applying skincare/makeup, cooking, anything requiring TWO HANDS on objects (pure tripod, no walking) | **Tripod seated** (Rule 61) |
| Long-form video stitched from 5+ clips totaling 60+ seconds | **Tripod seated** (eliminates arm fatigue drift) |
| Sitting behind a podcast mic, intimate interview-style delivery | **Podcast** |

Rule of thumb:
- If the avatar holds the phone the entire clip and only one free-hand prop: **Walking yapper**
- If she walks INTO the shot, then needs two hands at her desk: **Walking-to-tripod hybrid** (Rule 65)
- If she's already seated with the phone on a tripod from the start: **Tripod seated** (Rule 61)
- If she's at a podcast mic: **Podcast**

---

## Step 2 — Gather your persona variables

Every prompt needs these filled in before you start assembling. Lock them per-persona and never change them across a series of videos for the same avatar:

| Variable | Example |
|---|---|
| **Persona-specific tone** | "bratty chronically-online feminine voice with theatrical exaggeration" |
| **3 conversational hedges** | "y'all," "I'm like," "literally" |
| **Iris color** | "hazel-brown," "blue-grey," "warm brown," "amber" |
| **Persona-locked face imperfection** | "small natural beauty mark just below her left jawline" — pick ONE, reuse forever |
| **Hairstyle (with anti-slick language)** | "soft brunette hair pulled into a low loose bun with stray strands at the temples, NOT slicked back, NOT a tight polished ponytail, lived-in undone hair" |
| **Wardrobe** | "oversized faded denim button-down shirt with the sleeves rolled to her elbows" |
| **Jewelry** | "small gold huggie earrings, a delicate gold chain resting just below her collarbone" |
| **Free-hand object** (walking only) | "small ceramic mug of green tea" |
| **Two-handed object arrangement** (tripod only) | "left hand grips the rim of a clear plastic container, right hand holds a fork by the handle" |

---

## Step 3 — Gather your scene variables

| Variable | Example |
|---|---|
| **Setting** | "sunlit sunroom on a slow morning" |
| **Light source + direction** | "soft morning daylight from floor-to-ceiling sunroom windows camera-left" |
| **Color temperature** | "warm color temperature around five thousand kelvin with a slight golden cast" |
| **5–10 setting items** with dynamic descriptors | "a low rattan couch with a slightly crumpled cream linen throw pillow leaning to one side, a tall fiddle leaf fig with one slightly browning leaf..." |
| **3 environmental motion sources** | "dust motes drifting in window light, pothos vines swaying from a faint air vent draft, eucalyptus stems shifting gently" |
| **4 ambient sound sources** | outdoor + appliance + material-specific footstep (or seated body sound) + fabric rustle |

---

## Step 4 — Write the dialogue script

**Rules:**
- 45–60 words total for a 15-second clip (proven sweet spot)
- 4–5 dialogue lines max
- Hook → body (escalating list works great) → CTA / sign-off
- Each line followed by ONE physical action cue (max 2 hand actions per beat — Rule 62)
- Use contractions: "I'm," "you're," "gonna"
- Use hedges from your persona slot
- **NO em-dashes inside spoken quotes** (TTS trips on them) — use periods or commas
- **NO TTS-breaker words:** apparently, specifically, particularly, simultaneously, essentially
- **NO digits:** spell out numbers ("twenty twenty six," not "2026")
- **NO question marks on statements** that aren't actual questions

**Per-line delivery notes are mandatory** — give every quoted line a specific pitch/emphasis/pacing direction:
- "lifts playful on [phrase]"
- "drops measured and final, weight on [word]"
- "rolls off staccato"
- "dips lazily with a slight vocal fry on the trailing word"
- At least ONE line must echo mic proximity dynamics: "with mic proximity warming as she leans in"

---

## Step 5 — Assemble the prompt (by format)

### Format A: WALKING YAPPER

Paste these blocks in this order, with your variables filled in:

1. **Lead-position phrase** (verbatim, once only — never twice):
   ```
   UGC creator, iPhone handheld, real person on iPhone.
   ```

2. **Format declaration + camera continuity clause** (paste verbatim from `SKILL.md` line 203 with `[LIGHT SOURCE]` placeholder filled). This is the long opening paragraph that includes positive arm-visibility (Rule 44), iPhone artifacts (Rule 19), bokeh (Rule 36), phone-hand micro-tremor (Rule 55), and the single-take lockout (Rule 63).

3. **Opening shot** — `The clip opens with @image_1 captured from a low upward selfie angle in [SETTING]` then describe wardrobe, hair, iris detail, lip texture, tear film, screen reflection in pupils, face imperfection, and free-hand object grip.

4. **Phone-lift + walking section** — "She lifts the phone up to a normal selfie angle as she starts walking slowly [direction] with violent raw human walking movement..." Use the simple walking language from Rule 40.

5. **Energy intro + dialogue with action cues** — `She looks directly into the camera with [PERSONA ENERGY] and says, "[LINE 1]." [ACTION CUE]. "[LINE 2]." [ACTION CUE]. "[LINE 3]." [ACTION CUE]. "[LINE 4]." [ACTION CUE].`

6. **Voice direction block** (paste verbatim from `SKILL.md` line 135 with `[Persona-specific tone]`, `[hedge 1/2/3]`, and per-line delivery notes filled in).

7. **Lighting block** — single source + direction + color temp + shadow side + Rule 32 skin oil interaction + "no fill light, no ring light, no studio lighting" + ambient bounce surface.

8. **Setting block** — 5–10 lived-in items + "three distinct visual layers" depth + 3 environmental motion sources.

9. **Expression arc** — "Expression starts [START], builds into [MIDDLE], ends with [END]" + eye blink rate (Rule 23) + eye gaze darts (Rule 35).

10. **Realism guardrails block** (paste verbatim from `SKILL.md` line 194 with `[IRIS COLOR]`, `[FACE IMPERFECTION]`, and 4 ambient sound placeholders filled).

11. **Final spec line** (paste verbatim from `SKILL.md` line 197).

**Reference template:** `SKILL.md` → MODERN BASELINE 3 (Sunroom) or MODERN BASELINE 4 (Yoga Corner). Copy verbatim and swap only the persona/setting/script/hedges/iris-color/face-imperfection.

---

### Format B: TRIPOD SEATED

Paste these blocks in this order:

1. **Lead-position phrase** (verbatim, once only):
   ```
   UGC creator, iPhone handheld, real person on iPhone.
   ```

2. **Tripod format declaration** — `Vertical 9:16 seated selfie video filmed on an iPhone propped on a small tabletop tripod, NOT handheld — the iPhone is held steady by the tripod with no outstretched arm geometry, both her hands are free for [SPECIFIC TWO-HANDED ACTION].`

3. **Tripod camera continuity clause** (paste verbatim from `SKILL.md` line 237 onward — the canonical tripod block with `[SPECIFIC TWO-HANDED ACTION]`, `[GRIP DETAILS]`, and `[LIGHT SOURCE]` filled). This block includes Rule 64 grip continuity + Rule 63 single-take lockout baked in.

4. **Tripod opening shot** — `The clip opens with @image_1 framed at face level from her tripod-mounted iPhone — she sits at her [DESK/COUNTER/TABLE] with both hands free, the iPhone propped on a small tabletop tripod just in front of her with no outstretched arm visible.` Then describe wardrobe, hair, all face detail (iris, lip, tear film, screen reflection, face imperfection), and the two-handed object arrangement with explicit grip per Rule 64.

5. **Dialogue with action cues** — `She looks directly into the camera with [PERSONA ENERGY] and says, "[LINE 1]." [ACTION CUE]. "[LINE 2]." [ACTION CUE].` Enforce Rule 62 strictly: **max ONE eating beat per segment** if it's an eating video.

6. **Voice direction block** (same as walking, but Rule 49 mic proximity says "tripod-lean-distance variation" instead of "arm-distance variation").

7. **Lighting block** (same as walking).

8. **Setting block** (same as walking, but described from her seated POV).

9. **Expression arc** (same as walking).

10. **Tripod realism guardrails block** (paste verbatim from `SKILL.md` line 237 — within the tripod canonical block). This drops Rule 44 arm-visibility, drops Rule 55 micro-tremor, drops walking-shake language, and bakes in Rule 64 grip + Rule 63 single-take lockout.

11. **Tripod final spec line** (paste verbatim from `SKILL.md` line 237 — within the tripod canonical block, "static tripod framing locked at face level with subtle natural micro-shift only from desk vibration").

**Which rules to DROP for tripod:** Rule 40 (walking shake), Rule 44 (arm-visibility), Rule 55 (phone-hand micro-tremor), Rule 52 (material-specific footstep — replace with seated body-shift sound).

**Which rules to ADAPT for tripod:** Rule 49 (mic proximity → tripod-lean-distance), Rule 33 (body shifts → in-chair shifts), Rule 24 (hair physics → head-turn only, no walking bounce).

**Which rules to APPLY UNCHANGED:** All skin/eye/lip rules (28–32, 50, 51, 53, 56, 57, 59), all audio rules except 49 (8, 9, 26, 46, 47, 54), held object continuity (Rule 41), action stack lockout (Rule 62), single-take lockout (Rule 63), grip continuity (Rule 64), multi-segment continuity (Rule 7).

---

### Format C: PODCAST

Paste these blocks in this order:

1. **Lead-position phrase** (verbatim, once only).

2. **Locked Podcast Setup block** (paste verbatim from `SKILL.md` line 264). This includes setting, wardrobe baseline, mic description, framing, camera language, lighting language, anti-production realism lock, skin/eye/lip carryover, audio carryover for podcast, and the list of rules that do NOT apply to podcast format.

3. **Dialogue with action cues** — same pattern as other formats.

4. **Voice direction block** — uses the podcast-specific framing from Rule 16: "Her voice is captured through a real podcast condenser mic — warm, full, intimate close-mic sound — but realistic human voice characteristics throughout."

5. **Realism guardrails block** — paste the Locked Podcast Setup's realism foundation.

6. **Final spec line** — static tripod framing for podcast.

**Which rules DROP for podcast:** Rule 40 (no walking), Rule 44 (no arm-visibility — tripod), Rule 50 (no screen reflection in pupils — she's looking at host/mic, not phone), Rule 52 (no footstep — seated), Rule 55 (no micro-tremor — phone on tripod), Rule 10 (no camera lift even on S1 — static throughout).

---

### Format D: WALKING-TO-TRIPOD HYBRID (Rule 65)

Use when she walks into the shot, arrives at her desk, sets the iPhone into a tabletop tripod, then does a two-handed product reveal. Three-phase structure.

Paste these blocks in this order:

1. **Lead-position phrase** (verbatim, once only):
   ```
   UGC creator, iPhone handheld, real person on iPhone.
   ```

2. **Hybrid format declaration** — paste verbatim from `SKILL.md` line 206 onward — the canonical walking-to-tripod block with `[TWO-HANDED PRODUCT INTERACTION]` filled.

3. **Hybrid camera continuity clause** (paste verbatim from `SKILL.md` line 206 onward) — covers all three phases: walking → set-down → tripod.

4. **Hybrid opening shot pattern** (paste verbatim from `SKILL.md` line 206 onward with `[STARTING SETTING/POSITION]`, wardrobe, hair, all face detail, `[PRODUCT VISUAL DESCRIPTION]` filled).

5. **Action sequence** — 4-beat choreography:
   - Phase 1: Walking with dialogue lines 1–2 (free hand swings naturally, walking-shake active)
   - Phase 2: Arrival beat (walking stops, pre-positioned tabletop tripod visible on desk)
   - Phase 3: Phone set-down beat (1 continuous arm-down motion, ~1–2 seconds, NOT a cut)
   - Phase 4: Tripod product reveal with remaining dialogue (both hands free, two-handed product lift with Rule 64 grip continuity)

6. **Voice direction block** — paste verbatim with `[Persona-specific tone]`, hedges, per-line delivery. Note that Rule 49 mic proximity NATURALLY ADAPTS across phases: arm-distance during walking → tripod-lean during tripod phase.

7. **Lighting block** — same as walking/tripod (single source + direction + color temp + Rule 32 skin oil interaction).

8. **Setting block** — must include the pre-positioned tabletop tripod visible on the desk as one of the 5–10 setting items, plus 3 environmental motion sources + 3-layer depth.

9. **Expression arc** — typically starts walking-energy (excited/conspiratorial during walk), shifts to product-reveal energy after set-down, ends with confident closer.

10. **Hybrid realism guardrails block** (paste verbatim from `SKILL.md` line 206 onward) — covers all 3 phases, drops walking-phase rules after set-down, adds tripod-phase rules with grip continuity.

11. **Hybrid final spec line** (paste verbatim from `SKILL.md` line 206 onward) — covers walking + set-down + tripod stability language.

**Which rules apply WALKING PHASE ONLY (then DROP after set-down):** Rule 24 hair physics with walking, Rule 40 walking-shake, Rule 44 arm-visibility, Rule 52 material-specific footstep, Rule 55 phone-hand micro-tremor — all explicitly prefixed with "during the walking phase" in the prompt.

**Which rules apply TRIPOD PHASE ONLY (after set-down):** Rule 61 tripod adaptations, Rule 64 grip continuity on the picked-up product.

**Which rules ADAPT across phases:** Rule 33 body weight shifts (foot-to-foot → in-chair micro-sway), Rule 49 mic proximity (arm-distance → tripod-lean-distance), Rule 41 held-object continuity (free hand empty during walking → product becomes held item during tripod phase).

**CRITICAL CONSTRAINT:** The tabletop tripod MUST be pre-positioned and visible on the desk from arrival. She does NOT unfold or assemble the tripod — she simply lowers her arm and sets the iPhone into the already-set-up tripod. The phone set-down is ONE continuous physical motion captured by the camera (NOT a cut, NOT an edit).

---

## Step 6 — Extend to multi-segment (45-second, 60-second, 75-second stitched videos)

For ANY format, segments 2+ require this addition at the very top:

1. **Lead phrase + avatar identity reference** (once only — NEVER duplicate the lead phrase):
   ```
   UGC creator, iPhone handheld, real person on iPhone. [Image1] / @image_1 is the avatar identity reference — the on-camera person MUST match this face, hair, skin tone, and build exactly. Ignore any conflicting person description in the scene text.
   ```

2. **Multi-segment continuation block** (paste verbatim from `SKILL.md` line 146).

**Critical rule:** Every `[BRACKETED]` placeholder in the continuation block MUST be filled with the actual S1 value. Examples:
- ❌ Leave `[PERSONA-LOCKED FACE IMPERFECTION FROM S1 — e.g. small natural beauty mark on her right cheek near the corner of her mouth]` as-is → avatar drift
- ✅ Fill with your actual S1 value: `small natural beauty mark on her right cheek near the corner of her mouth`

The example default values in the continuation block are FROM Baseline 3's persona. If your S1 used a different persona, leaving the defaults causes the model to average your S1 with the continuation block's defaults → completely different avatar in S2+.

**Anti-duplication rule:** The `UGC creator, iPhone handheld, real person on iPhone.` phrase appears EXACTLY ONCE at the top of each prompt. Do not repeat it.

**For tripod multi-segment:** This is the recommended format for 5+ segment stitches because:
- Tripod automatically satisfies Rule 10 (no camera lift on S2+)
- No arm-position has to match across segments (Rule 44 dropped)
- No micro-tremor continuity required (Rule 55 dropped)
- Avatar drift is rarer

**Attach both references to S2+ generations:**
- `@image_1` = original persona reference photo
- `@video_1` = final frame of the previous segment

---

## Step 7 — Pre-flight validation checklist

Before sending any prompt to Seedance:

### Universal checks (all formats)
- [ ] Lead phrase `UGC creator, iPhone handheld, real person on iPhone.` appears EXACTLY ONCE
- [ ] Dialogue is 45–60 words, 4–5 lines, hook → body → CTA
- [ ] No em-dashes inside spoken quotes (use periods/commas)
- [ ] No TTS-breaker words (apparently / specifically / particularly / simultaneously / essentially)
- [ ] Numbers spelled out, no digits
- [ ] Persona slot, 3 hedges, iris color, face imperfection ALL filled (no remaining brackets)
- [ ] Per-line delivery notes for every quoted line, at least one with "mic proximity warming as she leans in"
- [ ] No negative POV lockdowns ("no MagSafe ring," "no phone case," etc.) — Rule 48 says these BACKFIRE
- [ ] No hair-touch action cues (Rule 58 — they cause big arm-up-to-head movement that breaks composition)

### Walking-format specific
- [ ] Rule 44 positive arm-visibility repeated 5× (opening sentence + camera continuity + opening shot + walking section + realism guardrails)
- [ ] Rule 55 micro-tremor triple-locked (camera continuity + walking section + realism guardrails)
- [ ] 4 ambient sounds: outdoor + appliance + material-specific footstep + fabric rustle

### Tripod-format specific
- [ ] Format declaration says "tabletop tripod, NOT handheld"
- [ ] Rule 44 arm-visibility language DROPPED entirely
- [ ] Rule 55 micro-tremor language DROPPED entirely
- [ ] Rule 40 walking-shake language DROPPED entirely
- [ ] Rule 64 grip continuity present in opening shot AND realism guardrails — describes the SPECIFIC GRIP POINT (e.g. "her left hand visibly grips the side of the clear plastic container at the rim with her fingers wrapped around the lip throughout the entire clip, never floating")
- [ ] Rule 63 single-take lockout present in camera continuity AND realism guardrails ("single continuous unedited take from start to finish, NO mid-clip cuts, NO costume changes mid-clip")
- [ ] Rule 62 action cap: max 2 hand actions per beat; if eating video, max ONE eating beat per segment
- [ ] Rule 49 mic proximity adapted to "tripod-lean-distance variation"
- [ ] 4 ambient sounds adapted for seated: outdoor + appliance + seated body shift (NOT footstep) + fabric rustle

### Walking-to-tripod hybrid specific (Rule 65)
- [ ] Format declaration explicitly mentions 3 phases (walking + set-down + tripod)
- [ ] Phase 1 walking rules (Rule 40 walking-shake + Rule 44 arm-visibility + Rule 52 footstep + Rule 55 micro-tremor) prefixed with "during the walking phase"
- [ ] Phase 2 phone set-down beat described as ONE continuous arm-down motion, explicitly stated as "NOT a cut, NOT an edit"
- [ ] Pre-positioned tabletop tripod visible on desk from arrival — she does NOT unfold/assemble it
- [ ] Phase 3 tripod rules (Rule 61 adaptations + Rule 64 grip continuity) apply from set-down forward
- [ ] Rule 49 mic proximity language reflects natural shift (arm-distance during walk → tripod-lean during tripod phase)
- [ ] Rule 33 body weight shifts adapt across phases (foot-to-foot → in-chair micro-sway)
- [ ] Ambient sound 3 transitions from footstep (walking phase) to chair-creak/body-shift (tripod phase)
- [ ] Rule 41 held-object continuity: free hand empty during walking → both hands free during tripod phase, product becomes held item
- [ ] Dialogue phase mapping: lines 1–2 walking, line 3 (or transition) arrival + set-down, remaining lines tripod product reveal

### Multi-segment specific
- [ ] EVERY `[BRACKETED]` placeholder in the continuation block filled with actual S1 values
- [ ] `@video_1` reference will be attached at generation time
- [ ] Same persona/wardrobe/setting/light values as S1 — no overrides
- [ ] S2+ format declaration explicitly says "stays at normal eye-level selfie angle from start to finish — no low-angle opening, no camera rise, no phone lift" (Rule 10)

---

## Troubleshooting common failures

| Symptom | Likely cause | Fix |
|---|---|---|
| Avatar looks like a different person in S2+ | Continuation block placeholders left at Baseline 3 defaults | Fill EVERY `[BRACKETED]` slot with actual S1 values |
| 3 arms / floating fork | Action stack lockout violation (Rule 62) | Cap at 2 hand actions per beat; switch to tripod for eating/two-handed content |
| Floating prop / hovering container | Tripod format missing Rule 64 grip continuity | Add explicit grip-point description (fingers wrapped around rim/handle) in opening shot + realism guardrails |
| Mid-clip wardrobe change / "edit feel" | Rule 63 single-take lockout missing | Add "single continuous unedited take" language in camera continuity + realism guardrails |
| Back of phone / MagSafe ring visible | Negative POV lockdown summoning unwanted elements | Replace with Rule 44 positive arm-visibility pattern (5× repetition) |
| Background warping | Anti-bokeh language forcing sharp render of every item | Restore Rule 36 bokeh language; use positive descriptions throughout |
| Plastic / glass lip rendering | Missing Rule 57 lip micro-line texture | Double-lock vertical micro-lines + dryness + asymmetric corner |
| Flat painted iris | Missing Rule 56 iris detail | Double-lock radial striations + color flecks + limbal ring; specify iris color |
| Dry eyes / glass eye look | Missing Rule 53 tear film moisture sheen | Double-lock tear film at corners + lower waterline |
| Voice volume flat / "in a booth" | Missing Rule 49 mic proximity + Rule 47 four ambient sounds | Add proximity dynamics in voice direction; list 4 specific ambient sources |
| Slicked-back tight ponytail despite "messy bun" | Missing Rule 59 anti-slick lockout | Add "NOT slicked back, NOT a tight polished ponytail, lived-in undone hair" to hair description |
| Hair-touch action cue rendered as big head-grab | Rule 58 violation — hair touches are high-risk | Replace with other free-hand gestures (palm-flip, finger counting, point at lens, shrug) |

---

## Quick reference: Persona menu

Mix and match across these to build new personas while keeping continuity across a series:

**Persona tones:**
- "bratty chronically-online feminine voice with theatrical exaggeration, mid-pitched slightly nasal"
- "warm calm conspiratorial best-friend-on-FaceTime energy, measured and unhurried"
- "warm dry quietly-fed-up older-sister wisdom-drop energy"
- "enthusiastic college student tone with genuine friendly warmth"
- "calm matter-of-fact slightly amused older-sister energy"
- "playful chronically-online bratty Gen Z energy"

**Iris colors:** hazel-brown, blue-grey, warm brown, amber, deep brown, green-hazel

**Face imperfections (pick ONE per persona, lock forever):**
- small natural beauty mark just below her left jawline
- small natural beauty mark on her right cheek near the corner of her mouth
- small healing blemish on her chin from a recent breakout
- faint thin scar above her right eyebrow
- small natural mole on her right cheek near the corner of her mouth

**Hairstyles (always add anti-slick language per Rule 59):**
- soft messy bun with stray baby hairs around her temples
- low loose ponytail with stray strands at the temples
- half-up half-down with a claw clip
- hair down past her shoulders in soft natural waves
- soft brunette hair pulled back into a low loose bun with stray strands at the nape

---

## File reference

- **Skill file** (canonical rules + paste-verbatim blocks): `C:\Users\natha\.claude\skills\seedance-ugc-prompts\SKILL.md`
- **This guide**: `C:\Users\natha\.claude\skills\seedance-ugc-prompts\PROMPT-CREATION-GUIDE.md`

**Key SKILL.md line references (verified against current SKILL.md):**
- Voice direction opener (line 135) — paste for all formats
- Multi-segment continuation block (line 146) — paste at top of S2+
- Anti-duplication note (line 151)
- Realism guardrails block, walking format (line 194)
- Final spec line, walking format (line 197)
- Camera continuity clause, walking format (line 203)
- **Walking-to-tripod hybrid format canonical block (line 206)** — Rule 65, all hybrid sub-blocks
- **Tripod-mounted seated format canonical block (line 237)** — Rule 61, all tripod sub-blocks
- Locked Podcast Setup block (line 264)
- MODERN BASELINE 3 (Sunroom + walking yapper) — current gold standard
- MODERN BASELINE 4 (Yoga Corner + walking yapper) — persona variety reference

**Rule index quick reference:**
- Rules 1–48 — foundational walking-yapper rules
- Rules 49–57 — recent realism upgrades (mic proximity, screen reflection in pupils, beauty mark, footstep specificity, tear film, fabric rustle, micro-tremor, iris detail, lip texture)
- Rule 58 — hair-touch action cues BANNED
- Rule 59 — anti-slick hair language MANDATORY
- Rule 60 — podcast clip iPhone framing
- Rule 61 — TRIPOD FORMAT meta-rule
- Rule 62 — action stack lockout (max 2 hand actions per beat)
- Rule 63 — single-take no-edit lockout (all formats)
- Rule 64 — tripod-held object grip continuity
- **Rule 65 — WALKING-TO-TRIPOD HYBRID FORMAT meta-rule**

Total: **65 rules** as of latest update.
