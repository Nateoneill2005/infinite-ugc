# Seedance UGC — Format Creation Guide

A guide for adding new formats to the Seedance UGC prompt system (`SKILL.md`). Built for SaaS integration — meant to be referenced by both human developers building format-creation UIs and by Claude when generating new format prompts.

---

## What is a "format"?

A **format** is a complete recipe for generating one specific type of UGC video. Each format defines:

1. **A capture style** — how the camera physically interacts with the subject (handheld at arm's length, propped on tripod, mounted in vehicle, mirror reflection, etc.)
2. **A position/movement profile** — what the avatar is physically doing (walking, sitting, standing, moving in a vehicle, etc.)
3. **A canonical block** — a paste-verbatim text template with `[PLACEHOLDERS]` for per-prompt variables
4. **A rule-applicability matrix** — which of the 65 existing rules apply unchanged, which adapt, and which drop entirely

The current skill ships with **5 production-ready formats**:

| Format | Canonical block location | Use case |
|--------|-------------------------|----------|
| **Walking yapper (handheld)** | MODERN BASELINE 3 + 4 (in legacy reference section) | Default — indoor home, walking through rooms, talking-head opinion content with ONE free-hand prop |
| **Walking-to-tripod hybrid** | Line 206 (Rule 65) | Walks into the shot, sets phone into pre-positioned tabletop tripod, then two-handed product reveal — 3-phase structure (walking → set-down → tripod) |
| **Tripod seated** | Line 237 (Rule 61) | Pure tripod from start — eating, drinking, skincare, cooking, two-handed content, long stitched videos (5+ segments) |
| **Podcast (tripod beside mic)** | Line 264 | Podcast clips, interview format, conversation snippets |
| **B2B seated desk demo** | EX25 (legacy section) | SaaS product demos showing screen + face |

---

## When do you need a NEW format?

You need a new format when **at least 2 of these apply**:

- The capture style is fundamentally different (vehicle mount, mirror reflection, drone, GoPro chest mount, etc.)
- The avatar's primary position is different (lying down, standing at counter, in motion outdoors, etc.)
- The default Rule 44 positive arm-visibility pattern doesn't physically fit (vehicle, mirror reflection, etc.)
- The held-object or hand-action choreography is fundamentally different
- The lighting environment is fundamentally different (e.g. underwater, dim nightclub, outdoor crowd)

You do **NOT** need a new format for:
- Different settings within the same capture style (kitchen vs living room are both walking yapper)
- Different personas (bratty vs calm wisdom-drop are both walking yapper)
- Different scripts/topics
- Different garments
- Different times of day

Those are all **variables within an existing format** — handled by `[PLACEHOLDERS]` in the canonical block.

---

## The 8-step format creation process

### Step 1 — Define the capture spec

Write a one-sentence definition. Must answer:
- Where is the phone physically located?
- Is the front or back camera active? (For UGC realism: always front camera.)
- Is the camera static or moving?

**Example (vehicle dashboard format):**
> The iPhone is propped in a dashboard mount facing the driver/passenger seat, the front-facing selfie camera is the only active lens, static framing locked to dashboard angle, the avatar is seated in the driver or passenger seat with seatbelt visible.

### Step 2 — Identify the rule applicability matrix

Go through the rules list in `SKILL.md` (currently Rules 1–64) and categorize each rule as:

- **APPLY UNCHANGED** — the rule works as-is in the new format
- **ADAPT** — the rule's intent applies but the implementation needs modification (e.g. Rule 49 mic proximity dynamics adapts from "arm-distance" to "tripod-lean-distance" in tripod format)
- **DROP** — the rule physically can't apply to this format (e.g. Rule 40 walking shake doesn't apply to a seated format)
- **REPLACE** — the rule needs a different positive equivalent (e.g. Rule 44 outstretched arm replaced by Rule 64 grip continuity in tripod format)

**Rule categories to evaluate for every new format:**

| Category | Rules to check |
|----------|---------------|
| Format declaration | 1, 2, 5, 17 |
| Camera physics | 19, 22, 36, 44, 55 |
| Walking motion | 24, 40, 52 |
| Audio | 8, 9, 26, 46, 47, 49, 54 |
| Skin/face realism | 28–32, 50, 51, 53, 56, 57, 59 |
| Movement | 23, 33, 34, 35 |
| Setting | 27, 37 |
| Multi-segment | 7, 10, 13, 15 |
| Continuity | 41, 63, 64 |
| Lockouts | 18, 21, 25 |
| Composition | 11, 12, 14 |
| Meta | 48, 62 |
| Format meta-rules | 61 (tripod), 65 (walking-to-tripod hybrid) |

### Step 3 — Write the format declaration

The opening sentence of every prompt. Must specify:
- Aspect ratio (`Vertical 9:16`)
- Capture style (`seated selfie video filmed on an iPhone propped on a dashboard mount`, etc.)
- Avatar position (`from the driver's seat`)
- Whether handheld or static

**Pattern:** `Vertical 9:16 [POSITION] selfie video filmed on an iPhone [CAPTURE-METHOD], [HANDHELD/STATIC STATEMENT], [ANY ENVIRONMENT-SPECIFIC LOCKOUTS].`

### Step 4 — Write the camera continuity clause

This replaces the standard walking-format camera continuity clause. Must include:
- Single-camera lens lock (Rule 5)
- iPhone artifact language (Rule 19) — HDR, chromatic aberration, focus breathing, lens flare
- Bokeh language (Rule 36) — natural shallow DoF
- Format-specific positive-visibility language (replaces Rule 44 if not handheld)
- Format-specific stability language (replaces Rule 55 micro-tremor if not handheld)
- Rule 63 single-take lockout (always applies)

**Required structure:**
```
the iPhone's front-facing selfie camera is the only active lens the entire clip, 
[CAPTURE-SPECIFIC PHYSICS — where/how the phone is positioned],
[ARM-VISIBILITY OR REPLACEMENT POSITIVE LANGUAGE per Rule 44/64 equivalent],
[STABILITY LANGUAGE per Rule 55 equivalent — static, shake, vibration, etc.],
[Rule 63 single-take lockout language],
[iPhone artifacts per Rule 19],
[Rule 36 bokeh language]
```

### Step 5 — Write the realism guardrails block

Adapt the canonical realism guardrails (line 188) for the new format. Keep ALL skin/face realism rules unchanged unless physically impossible (e.g. underwater format might soften some skin detail). Adjust ambient sounds for the environment.

**Always include in realism guardrails:**
- Audio realism line (Rule 46)
- Format-specific position/stability language
- Format-specific grip/visibility language (Rule 44 or 64 equivalent)
- Rule 63 single-take lockout — wardrobe/setting/lighting continuity
- All skin/iris/lip rules (28–32, 50, 51, 53, 56, 57, 59)
- Rule 27 environmental motion sources adapted for the setting
- Rule 47 ambient sound sources adapted for the setting
- Rule 18 anti-3D/CGI lockouts (always)
- Rule 21 anti-commercial-polish closer (always)

### Step 6 — Write the final spec line

Format-specific stability language for the closer. The default walking-format line is:
> Raw authentic feel, violent raw natural handheld camera movement as she walks with natural arm-shake and step-impact bounce...

Adapt for the new format:
- **Static tripod:** `Raw authentic feel, static tripod framing locked at face level with subtle natural micro-shift only from desk vibration...`
- **Vehicle dashboard:** `Raw authentic feel, natural dashboard mount framing with subtle road vibration micro-shifts as she drives/sits...`
- **Mirror reflection:** `Raw authentic feel, natural handheld phone visible in mirror with slight arm-tremor reflected in the glass...`

Always include:
- Rule 25 end-of-clip natural pause
- Rule 21 anti-commercial-polish closer
- Closing `9:16 vertical.` tag

### Step 7 — Add format selection guide entry

In `SKILL.md` at the Format selection guide section (line 795+), add a row:

```
| [USE CASE DESCRIPTION] | **[NEW FORMAT NAME] (Rule [N] + canonical block at line [X])** | [BRIEF ADAPT/DROP SUMMARY] |
```

### Step 8 — Add a new Rule entry + canonical block

In `SKILL.md`:
1. Add a new numbered Rule (currently next number is 66) defining the format + its adapt/drop matrix
2. Add the canonical block under `## Mandatory blocks` section with paste-verbatim sub-blocks for camera continuity, opening shot pattern, realism guardrails, voice direction adaptations, final spec line
3. Update the End-of-skill closer to reference the new format

---

## Rule applicability matrix template

For every new format, fill out this matrix:

```yaml
format_name: [e.g. "Vehicle dashboard format"]
format_rule_number: [e.g. 66]
canonical_block_line: [line number in SKILL.md after insertion]

apply_unchanged:
  - Rule 8 — no music
  - Rule 9 — no TTS-breaker words
  - Rule 18 — anti-3D/CGI
  - Rule 19 — iPhone artifacts
  - Rule 21 — anti-commercial-polish closer
  - Rule 25 — end-of-clip natural pause
  - Rule 26 — vocal fry/breath catch/mouth click
  - Rule 28 — skin zone variation
  - Rule 29 — subsurface scattering
  - Rule 30 — neck/hand match
  - Rule 31 — hairline detail
  - Rule 32 — light interaction with skin oil
  - Rule 34 — chest breathing
  - Rule 35 — eye gaze darts
  - Rule 36 — bokeh
  - Rule 46 — voice direction opener verbatim
  - Rule 48 — positive descriptions over negatives
  - Rule 50 — phone screen reflection in pupils (if she's looking at the phone)
  - Rule 51 — persona-locked face imperfection
  - Rule 53 — eye tear film moisture sheen
  - Rule 56 — iris detail
  - Rule 57 — lip micro-line texture
  - Rule 59 — anti-slick hair
  - Rule 62 — action stack lockout (max 2 hand actions)
  - Rule 63 — single-take no-edit lockout (mandatory all formats)
  - Rule 64 — held-object grip continuity (if she holds any prop)
  - Rule 58 — hair-touch action cues banned
  - Rule 59 — anti-slick hair language

adapt:
  - Rule 33 — body weight shifts (adjust to seated/lying/standing as appropriate)
  - Rule 49 — mic proximity dynamics (adjust distance reference)
  - Rule 27 — environmental motion sources (3 sources matched to new setting)
  - Rule 47 — four ambient sounds (matched to new setting)

drop:
  - Rule 24 — hair physics with walking (if not walking)
  - Rule 40 — walking shake (if not walking)
  - Rule 52 — material-specific footstep (if not walking)
  - Rule 55 — phone-hand micro-tremor (if not handheld)

replace:
  - Rule 44 positive arm-visibility → [NEW POSITIVE-VISIBILITY RULE for the new format]
  - [Any other rule that needs a positive equivalent]

multi_segment_notes:
  - Rule 10 applicability: [does the format have a camera lift that could vary by segment?]
  - Continuity placeholders to fill in continuation block: [list specific items unique to this format]
```

---

## Canonical block template

Use this skeleton for any new format's canonical block:

```markdown
### [FORMAT NAME] canonical block (paste verbatim for any [FORMAT NAME] prompt)

> **Use this when:** [BULLETED LIST OF USE CASES]
>
> **Format declaration:** `Vertical 9:16 [POSITION] selfie video filmed on an iPhone [CAPTURE-METHOD], [HANDHELD/STATIC], [POSITION-SPECIFIC LOCKOUTS].`
>
> **[FORMAT NAME] camera continuity clause (paste verbatim, includes Rule 63 single-take lockout):**
> > [Camera continuity text — see Step 4]
>
> **[FORMAT NAME] opening shot pattern (paste verbatim):**
> > The clip opens with @image_1 [FRAMING DESCRIPTION] — [POSITION], [PHONE LOCATION], catching her [EXPRESSION], [HAIRSTYLE per Rule 59], [WARDROBE], [JEWELRY], fresh face with [PERSONA-LOCKED FACE IMPERFECTION per Rule 51], detailed iris texture with visible thin radial striations running outward from the pupil, tiny natural color flecks across her [IRIS COLOR] irises, a slightly darker limbal ring around the iris edge, no flat painted-on iris color, subtle natural tear film moisture sheen on her eyes catching the [LIGHT SOURCE] with tiny wet highlights at the corners and along the lower eyelid waterline, a faint rectangular pale glow of the phone screen subtly reflected in her pupils as she looks at the lens, natural lip texture with visible vertical micro-lines across the surface of both lips, faint subtle dryness lines on the lower lip, slight natural asymmetry between the two lips with one corner slightly higher than the other, no smoothed glass-lip rendering, no painted-on lip surface. [POSITION/HOLDING DESCRIPTION — Rule 44 or 64 equivalent].
>
> **[FORMAT NAME] realism guardrails block (paste verbatim, includes Rule 63 single-take lockout):**
> > [Realism guardrails text — see Step 5]
>
> **[FORMAT NAME] voice direction adaptation:**
> > [Voice direction text — adapt Rule 49 mic proximity for the new capture distance]
>
> **[FORMAT NAME] final spec line:**
> > [Final spec text — see Step 6]
>
> **Which of the 65 rules apply / drop / adapt for [FORMAT NAME]:**
> [Rule applicability matrix as filled out in Step 2]
```

---

## Testing & validation protocol

Before locking a new format into the skill:

1. **Generate 3 test prompts using the new format** with different personas/settings/scripts
2. **Render each test prompt through Seedance** (or your SaaS's chosen video model)
3. **Check each rendered video against the standard failure modes:**
   - Avatar identity drift (face matches @image_1?)
   - Wardrobe consistency throughout clip (Rule 63)
   - Held object grip visible if applicable (Rule 64)
   - No floating phone / 3rd arm / teleporting objects
   - Voice clean and conversational with vocal fry
   - All 4 ambient sounds audible
   - Background stable (no warping)
   - Skin/iris/lip detail visible at face close-ups
4. **Iterate** — if any failure mode shows, the format's rule applicability matrix or canonical block needs adjustment
5. **Lock in only after 3 consecutive clean test renders**

---

## Common pitfalls when creating new formats

| Pitfall | Cause | Fix |
|---------|-------|-----|
| Avatar drifts to a different person | New format's continuation block has hardcoded values from another format's persona | Use `[BRACKETED PLACEHOLDERS]` for all per-persona values, never hardcode |
| Floating prop / hovering object | New format dropped Rule 44 arm-visibility but didn't add replacement grip-visibility | Add a positive grip-continuity rule equivalent to Rule 64 |
| Mid-clip costume change | Rule 63 single-take lockout missing | Always include Rule 63 in BOTH camera continuity AND realism guardrails |
| Background warping | Anti-bokeh language accidentally added OR negative POV lockdown stacked | Keep Rule 36 bokeh, never add "no MagSafe / no phone case" style negatives |
| 3rd arm / extra limb | Rule 62 action stack violated | Cap at 2 simultaneous hand actions per dialogue beat |
| Flat painted iris / dry eyes | Rule 56 or Rule 53 missing in adaptation | Apply unchanged — eye realism rules are universal across all formats |
| Hair renders slicked | Rule 59 anti-slick missing | Always include anti-slick lockout language in hair description |
| Voice flat / booth-recording feel | Rule 49 dropped instead of adapted | Adapt mic proximity dynamics to the new capture distance, don't drop entirely |
| Prompt over 1500 words after adding new format language | Stacking too much new content on top of canonical | Trim canonical-block redundancy first, never let new format inflate total length past ~1200 words |
| Avatar not matching @image_1 | Avatar identity line missing or weak | Always start with `[Image1] / @image_1 is the avatar identity reference — the on-camera person MUST match this face, hair, skin tone, and build exactly. Ignore any conflicting person description in the scene text.` |

---

## SaaS integration — data structure

If your SaaS lets users define new formats, structure the format object like this:

```json
{
  "id": "format-uuid",
  "name": "Vehicle Dashboard Mount",
  "description": "Phone propped in dashboard mount, driver or passenger seat, seatbelt visible",
  "capture_spec": {
    "phone_position": "dashboard_mount",
    "camera_lens": "front_facing_selfie",
    "framing": "static",
    "avatar_position": "seated_driver_or_passenger"
  },
  "rule_applicability": {
    "apply_unchanged": [8, 9, 18, 19, 21, 25, 26, 28, 29, 30, 31, 32, 34, 35, 36, 46, 48, 50, 51, 53, 56, 57, 58, 59, 62, 63, 64],
    "adapt": {
      "33": "body weight shifts → seatbelt-restricted small upper-body shifts",
      "49": "mic proximity → dashboard-distance fixed",
      "27": "environmental life → road motion in windows",
      "47": "ambient sounds → traffic + engine + AC vents + seatbelt fabric"
    },
    "drop": [24, 40, 52, 55],
    "replace": {
      "44": "Positive seatbelt-and-steering-wheel visibility instead of arm visibility"
    }
  },
  "canonical_block": {
    "format_declaration": "Vertical 9:16 seated selfie video filmed on an iPhone propped in a dashboard mount...",
    "camera_continuity_clause": "...",
    "opening_shot_pattern": "...",
    "realism_guardrails": "...",
    "voice_direction_adaptation": "...",
    "final_spec_line": "..."
  },
  "placeholders": [
    {"name": "PERSONA_TONE", "description": "Voice direction persona slot"},
    {"name": "HEDGE_1", "description": "First conversational hedge"},
    {"name": "HEDGE_2", "description": "Second conversational hedge"},
    {"name": "HEDGE_3", "description": "Third conversational hedge"},
    {"name": "IRIS_COLOR", "description": "Specific iris color e.g. hazel-brown, blue-grey"},
    {"name": "PERSONA_FACE_IMPERFECTION", "description": "Persona-locked beauty mark / scar / mole position"},
    {"name": "LIGHT_SOURCE", "description": "Single natural light source description"},
    {"name": "SETTING_ITEMS", "description": "5-10 setting-specific items with dynamic descriptors"},
    {"name": "AMBIENT_SOUND_1", "description": "Outdoor through window or equivalent"},
    {"name": "AMBIENT_SOUND_2", "description": "Appliance/vent hum or equivalent"},
    {"name": "AMBIENT_SOUND_3", "description": "Body-shift / footstep / position-specific sound"},
    {"name": "AMBIENT_SOUND_4", "description": "Fabric rustle matched to garment"},
    {"name": "GARMENT", "description": "Wardrobe description"},
    {"name": "HELD_OBJECT", "description": "Free-hand object (mug, glass, bottle, etc.)"},
    {"name": "GRIP_POINT", "description": "Specific grip description for the held object (Rule 64)"}
  ],
  "test_renders_passed": 3,
  "locked_in_at": "2026-XX-XX",
  "version": "1.0.0"
}
```

This structure lets your SaaS:
- Validate new formats against the rule system before allowing use
- Render the canonical block with user-provided placeholder values
- Track which rules apply for each format (for analytics/debugging)
- Version formats as the underlying skill evolves
- A/B test format variations

---

## Checklist before adding a new format to production

- [ ] Format definition written (one-sentence capture spec)
- [ ] Rule applicability matrix completed (all 65 rules categorized)
- [ ] Camera continuity clause written with Rule 63 baked in
- [ ] Opening shot pattern written with all skin/face rules baked in
- [ ] Realism guardrails block written with Rule 63 + Rule 27 + Rule 47 baked in
- [ ] Voice direction adaptation written with Rule 49 distance reference adjusted
- [ ] Final spec line written with format-specific stability language
- [ ] All `[BRACKETED PLACEHOLDERS]` defined and documented
- [ ] If walking-format rules drop (24, 40, 52, 55): replacements documented
- [ ] If Rule 44 drops: positive-visibility replacement documented (see Rule 64 as example)
- [ ] 3 test prompts generated with different personas/settings/scripts
- [ ] 3 test renders pass all failure-mode checks
- [ ] Common failure modes table updated with format-specific entries
- [ ] Output checklist updated with format-specific checks
- [ ] Format selection guide entry added
- [ ] New Rule definition added to SKILL.md
- [ ] Canonical block added to Mandatory blocks section in SKILL.md
- [ ] End-of-skill closer updated to reference new format
- [ ] SaaS data structure populated with format object
- [ ] Version tagged and committed

---

**End of guide.** This document is meant to be evergreen — update it as the underlying `SKILL.md` rules evolve. When you add a new format successfully, consider extracting the lessons learned into the Common pitfalls table at the bottom so future format creators benefit.
