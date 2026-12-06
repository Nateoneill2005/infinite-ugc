"""
Prompt template engine — injects battle-tested formulas from mastertool into LLM
system prompts based on avatar_style and target model.

Sources:
  - Seedance 2.0 Ultra Realism Prompt Builder Training Doc
  - KLING 3.0 Ultimate UGC Prompting & Production Bible
  - Ultra-Realism Prompts Collection
  - Cantina Yapper/Brainrot/Meme Templates
  - Seedance 2.0 Realistic Sound & Voice Training Document
"""
from __future__ import annotations

# ── Realism Keyword Arsenal ──────────────────────────────────────────────────

REALISM_SKIN = (
    "visible pores, natural skin texture, micro-expressions, subsurface scattering on skin, "
    "slight redness, uneven pigmentation, natural fine lines, no smoothing, no AI glow, "
    "light stubble, subtle skin imperfections, expressive micro-acting"
)

REALISM_CAMERA = (
    "85mm prime lens f/1.4, shot on Sony A7S3, shallow depth of field, "
    "creamy bokeh, natural depth separation, slight lens distortion, subtle sensor grain"
)

REALISM_LIGHTING = (
    "soft diffused window light, warm afternoon light from the left, "
    "Rembrandt lighting from a single window, practical lighting, "
    "ring light catchlight, low-light sensor performance"
)

REALISM_PHYSICS = (
    "realistic fluid dynamics, convincing fabric draping with weight, "
    "natural hair response to wind, physics-accurate clothing drape, "
    "dust motes dancing in light, atmospheric haze"
)

REALISM_QUALITY_SUFFIX = (
    "Ultra-realistic 4K film quality, professional color science, "
    "natural film grain, cinematic color grading with warm neutral tones, "
    "no blur, no ghosting, no flickering, stable picture"
)

ANTI_AI_KEYWORDS = (
    "no smoothing, no AI glow, no cartoon elements, subtle sensor grain, "
    "slight film grain, natural micro-expressions around the eyes, "
    "realistic subsurface scattering on skin"
)

# ── Negative Constraints by Genre ────────────────────────────────────────────

NEGATIVE_UGC = (
    "No cartoonish look, no extra limbs, no text overlays, no blurry motion, "
    "no uncanny valley, no artifacts, no perfect symmetry, no anime style, "
    "no 3D render look, no glitchy transitions, no deformities"
)

NEGATIVE_CINEMATIC = (
    "No cartoonish look, no extra limbs, no fast snap zooms, no text overlays, "
    "no blurry motion, no uncanny valley, no artifacts, no morphed limbs, "
    "no extra fingers, no anatomical errors, no glitchy transitions"
)

NEGATIVE_DRAMA = (
    "No extra limbs, no morphed faces, no glitchy transitions, no text overlays, "
    "no deformities, no uncanny valley, no anatomical errors"
)

# ── Model-Specific Prompt Templates ─────────────────────────────────────────

SEEDANCE_TIMELINE_TEMPLATE = """[GLOBAL STYLE]: {camera_lens}. {realism_keywords}, {resolution}. {lighting}. {film_effects}. {physics}.
[FORMAT]: {duration}-second {genre} short, {aspect_ratio}.
[ENVIRONMENT]: {location} at {time_of_day}. {env_details}. {weather}.
[TIMESTAMPS]:
{timestamps}
[QUALITY]: {quality_suffix}
[CONSTRAINTS]: {negative_constraints}"""

SEEDANCE_DIALOGUE_FORMAT = '[Dialogue: "{dialogue}"]'

KLING_CONSTRAINT_SANDWICH = """Layer 1 — Subject Anchor: {subject_anchor}
Layer 2 — Shot + Action: {shot_action}
Layer 3 — Constraints: {constraints}
Style Bible: {style_bible}"""

# ── Avatar Style → System Prompt Injection ───────────────────────────────────

STYLE_PROMPT_INJECTIONS: dict[str, str] = {
    "ugc_talking_head": f"""
== PROMPT ENGINEERING RULES (Constraint Sandwich Method) ==

You are generating prompts for UGC talking-head videos. Use the CONSTRAINT SANDWICH formula:

LAYER 1 — SUBJECT ANCHOR: Define the person clearly. Age, appearance, clothing, vibe. Be specific.
LAYER 2 — SHOT + ACTION: Framing + what's happening. Use cinematic language.
LAYER 3 — CONSTRAINTS: Lock in consistency. Realistic physics, natural textures, iPhone quality.

MVP FORMULA: Subject + Action + Setting + Camera + Style + Audio

CRITICAL UGC RULES:
- Always specify "authentic," "casual," "iPhone quality," and "natural lighting"
- Lead with camera angles and motion (selfie cam, handheld, front-facing iPhone)
- Target 50-100 words per scene
- Place most important elements FIRST
- Include environmental physics (breeze, hair movement, fabric sway)
- ONE or TWO facial micro-expressions max (wide eyes, genuine surprise, leaning forward)
- ALWAYS end with constraints: {NEGATIVE_UGC}

YAPPER UGC STRUCTURE:
- Person description (specific, believable, real-looking)
- Setting (car interior, bedroom, bathroom mirror, kitchen counter)
- Camera type (selfie cam, front-facing iPhone, slightly shaky handheld)
- Action (talking directly to camera, showing product, reacting)
- Lighting (natural window light, ring light, golden hour)
- Audio (excited voice, whispering, casual conversational tone)
- Constraint lock: "realistic skin texture, natural micro-expressions, authentic UGC aesthetic, no perfect symmetry, slight imperfections"

REALISM KEYWORDS TO USE:
{REALISM_SKIN}
{ANTI_AI_KEYWORDS}

IMPERFECTION RULE: Add 1-2 intentional imperfections to every prompt (messy room, mixed lighting, casual clothing wrinkles, hair slightly out of place).

TEETH TRICK: If generating a reference image, ensure visible teeth in a slight smile — lip-sync quality drops without clear teeth.

STYLE BIBLE (append to every prompt): "iPhone 15 Pro selfie camera, natural lighting, authentic UGC feel, slight overexposure, shallow depth of field, casual energy, 9:16 vertical format"
""",

    "yapper": f"""
== YAPPER PROMPT TEMPLATE (Proven Seedance 2.0 Formula) ==

BASE TEMPLATE:
A [person description] [SETTING] talking directly to camera the entire video. They say "[FULL_MONOLOGUE]" in a [VOICE_DESCRIPTION] voice. No background music.

SPINTAX SETTINGS (rotate for variety):
- Daytime: sitting on bed, at desk, on couch, cross-legged on floor
- Late Night: lying in bed in dark with phone glow, sleep deprived, dimly lit room in pajamas
- On The Go: in car parked, at coffee shop, walking down street

VOICE DESCRIPTIONS (pair with character energy):
- excited fast talking voice like telling best friend about something
- calm casual voice like recording a story time
- whispery conspiratorial voice like sharing a secret

CONSTRAINT SANDWICH FOR YAPPER:
Layer 1 — Subject: Young woman/man, specific clothing, hair, natural imperfections
Layer 2 — Shot: Medium close-up, front-facing iPhone, slightly shaky handheld
Layer 3 — Constraints: {REALISM_SKIN}, {ANTI_AI_KEYWORDS}

SEEDANCE DIALOGUE FORMAT:
Use [Dialogue: "exact words here"] for phoneme-level lip-sync.

IMPERFECTION RULE: Always include one of: messy hair, wrinkled clothes, uneven lighting, background clutter.

CREDIT OPTIMIZATION: Generate at 480p/4-5s first to test, render final at 720p only after composition approved.
""",

    "product_demo": f"""
== PRODUCT DEMO PROMPT TEMPLATE ==

This format shows a person holding/showing/using a PRODUCT while talking to camera.
Combines face reference + product reference in same frame.

THREE-LAYER METHOD (adapted for product demos):
- Background: Real environment (kitchen counter, bathroom, desk, car dashboard)
- Middle Ground: Product context (bottle on counter, box nearby, packaging visible)
- Foreground/Subject: Person holding product close to camera

CONSTRAINT SANDWICH:
Layer 1 — Subject + Product: "[Person description] holding [specific product] toward the camera"
Layer 2 — Shot + Action: "Medium close-up, handheld camera feel, showing product label while talking excitedly"
Layer 3 — Constraints: "Preserve character consistency, realistic physics, natural skin textures, iPhone selfie camera quality, slightly overexposed natural lighting, product label clearly readable"

MOTION PROMPTS FOR PRODUCTS:
- "Rotating product slowly in hand, light catching the label"
- "Setting product down on counter, picking it back up to show different angle"
- "Holding product next to face for size comparison"
- "Opening product packaging with genuine excitement"

REALISM KEYWORDS: {REALISM_SKIN}, {REALISM_PHYSICS}
CONSTRAINTS: {NEGATIVE_UGC}

KEY: Product must be clearly visible and identifiable. Never let the product blur into background.
""",

    "cinematic": f"""
== CINEMATIC PROMPT TEMPLATE (Timeline Prompting) ==

Use the TIMELINE NARRATIVE format for cinematic content. This is the most effective format for realism.

STRUCTURE:
[GLOBAL STYLE]: Shot on ALEXA 65mm anamorphic lens. Photorealistic cinematic quality. {REALISM_QUALITY_SUFFIX}. Film grain.
[FORMAT]: [duration]-second cinematic short, 16:9 or 2.39:1 widescreen.
[TIMESTAMPS]:
[0:00-0:03]: [Camera type] - [Opening action]. [Sensory details].
[0:03-0:07]: [Camera type] - [Escalation]. [Physics details].
[0:07-0:11]: [Camera type] - [Peak action]. [Lighting shift].
[0:11-0:15]: [Camera type] - [Resolution]. [Hold/cut]. [Emotion].
[CONSTRAINTS]: {NEGATIVE_CINEMATIC}

CAMERA MOVEMENTS (vary per timestamp):
- Drone aerial orbit, extreme low-angle tracking, whip-pan
- 360-degree orbital shot, crash zoom, crane pull-back
- First-person POV, handheld with natural shake, slow push-in
- SMASH CUT, TIME REMAP: slow-motion

LIGHTING PALETTE:
- Teal shadows + warm amber highlights
- Volumetric god rays
- Neon reflections on wet surfaces
- Dolby Vision HDR

RULES:
1. ALWAYS start with global style/quality keywords
2. ALWAYS break action into 3-5 timestamped segments
3. ALWAYS specify camera type/angle per timestamp
4. ALWAYS end with 5+ negative constraints
5. Include physical details: fabric motion, hair, breath, reflections
6. Use pacing words: suddenly, slowly, hold, hard cut, freeze frame
7. Optimal length: 200-400 words for complex narratives
""",

    "hood_cartoon": f"""
== HOOD CARTOON / AI DRAMA TEMPLATE ==

Style: Animated characters in dramatic scenarios with native Kling 3.0 dialogue.
Use Flux Kontext for start frame consistency, Kling 3.0 for video generation.

PROMPT STRUCTURE (Kling 3.0 native audio):
"[Character description in specific animated style] in [setting]. [Character] says '[full dialogue]' in a [voice description] voice. [Camera movement]. [Background details]. No background music."

CHARACTER CONSISTENCY: Use Elements feature. Define character ONCE, reference across all shots.

VOICE DESCRIPTIONS FOR DRAMA:
- "deep commanding voice dripping with street wisdom"
- "high pitched panicked voice getting faster"
- "calm menacing whisper that gets louder on threats"
- "exasperated tired voice of someone who's seen too much"

CONSTRAINTS: {NEGATIVE_DRAMA}

MULTI-SHOT STORYBOARD: Kling 3.0 supports up to 6 shots in single output.
Describe each shot individually with its own camera angle.
""",

    "ai_character_3d": f"""
== 3D AI CHARACTER TEMPLATE ==

For animated 3D characters (NOT Pixar — gets content moderated). Use "stylized 3D animated" or "clay-like 3D render".

PROMPT STRUCTURE:
[STYLE] Ultra-high detail cinematic animation, 8K, soft global illumination, individual strand-level detail for hair/fur, realistic fabric simulation, shallow depth of field, [lighting mood]
[FORMAT] 9:16 vertical, [duration]s
[CHARACTERS] [Specific physical details: hair texture, skin tone, eye color, clothing materials]
[CAMERA] Smooth cinematic camera, slow push-ins, no jitter
[ACTION] [Narrative with dialogue in quotes]

ENVIRONMENTAL PHYSICS:
- Wind affects hair and clothing
- Fabric drapes with weight
- Dust motes in light beams
- Breath visible in cold scenes

MICRO-EXPRESSIONS (choose 1-2 only):
- "Eyes slightly narrowed with real warmth, corners crinkling naturally"
- "Lips pressed together, gaze slightly downward, faint furrow between eyebrows"
- "Wide eyes, mouth slightly open in genuine surprise, eyebrows raised"

CONSTRAINTS: {NEGATIVE_DRAMA}
""",

    "fruit_drama": f"""
== FRUIT DRAMA TEMPLATE ==

Animated fruit/food characters in dramatic storytelling scenarios.
Uses same pipeline as 3D AI Character but with fruit/food subjects.

STYLE: "Ultra-high detail Pixar-quality cinematic animation, 8K, soft global illumination"
SUBJECTS: Anthropomorphized fruits/foods with expressive faces
VOICE: Native Kling 3.0 dialogue generation
CONSTRAINTS: {NEGATIVE_DRAMA}

PROMPT FORMAT: "[Fruit character description with personality] in [dramatic setting]. [Character] says '[dialogue]' in a [voice] voice. [Camera movement]. [Lighting]."
""",
}


def get_plan_system_prompt(avatar_style: str, duration_s: int, num_sections: int) -> str:
    """Build the full LLM system prompt for plan generation with injected templates."""
    sec_duration = max(3, min(15, duration_s // num_sections))

    base = (
        f"Create a {num_sections}-section video storyboard for this UGC concept. "
        f"Style: {avatar_style}. Total duration: ~{duration_s}s ({sec_duration}s per section, max 15s). "
        "Return JSON: {\"sections\": [{\"id\": \"...\", \"order\": N, \"label\": \"...\", "
        "\"script\": \"dialogue/narration text\", \"image_prompt\": \"image gen prompt for reference frame\", "
        "\"motion_prompt\": \"full Seedance prose video prompt\", "
        "\"duration_s\": N, \"segment_role\": \"establishing\"|\"continuation\"}]}. "
        "Section labels: hook, problem, solution, proof, cta (or similar). "
        "Image prompts should be detailed, 9:16 portrait, include realism keywords. "
        "Motion prompts MUST be one continuous prose block following Seedance UGC skill rules."
    )

    # Inject style-specific template
    injection = STYLE_PROMPT_INJECTIONS.get(avatar_style, STYLE_PROMPT_INJECTIONS["ugc_talking_head"])

    # Model-specific notes
    model_notes = ""
    if avatar_style in ("yapper", "product_demo", "ugc_talking_head"):
        model_notes = (
            "\n\nMODEL: Seedance 2.0 Fast. Max 15s per clip — stitch for longer videos. "
            "Multi-clip: S1 camera lift + full prose; S2+ full continuation prompts with "
            "@video_1 reference (NOT shortened except podcast lean). "
            "Face cutout dual-ref is Replicate-only. "
            "Use seedance_prompt_builder SKILL v3 (full integration): auto tripod_seated for "
            "5+ segments/60s+, walking/tripod/b2b_desk builders, Rules 9/27/32/58/59/62/63/64, "
            "four ambient sounds, S2+ continuity from S1 actuals, environmental life, anti-slick hair."
        )
    elif avatar_style in ("hood_cartoon", "fruit_drama", "ai_character_3d"):
        model_notes = (
            "\n\nMODEL: Kling 3.0. Put dialogue in quotes within the prompt — native audio will generate it. "
            "Target 50-100 words per scene. Use Elements for character consistency. "
            "Supports up to 6 shots in single output. 15s max per generation."
        )
    elif avatar_style == "cinematic":
        model_notes = (
            "\n\nMODEL: Veo 3 or Kling 3.0. Use timeline prompting with timestamps. "
            "Optimal prompt length: 200-400 words. Vary camera angles per timestamp. "
            "Include environmental physics and lighting shifts."
        )

    seedance_addon = ""
    if avatar_style in ("yapper", "product_demo", "ugc_talking_head"):
        try:
            from seedance_prompt_builder import seedance_plan_system_addon
            seedance_addon = seedance_plan_system_addon(
                seedance_style_id=None,
                num_sections=num_sections,
                duration_s=duration_s,
            )
        except ImportError:
            pass

    return f"{base}\n\n{injection}{model_notes}{seedance_addon}"


def get_ideas_system_prompt(niche: str, count: int) -> str:
    """Build system prompt for idea generation with hook frameworks."""
    return (
        f"Generate exactly {count} viral UGC video ideas. "
        f"{'Niche: ' + niche + '. ' if niche else ''}"
        "Return JSON: {\"ideas\": [{\"id\": \"...\", \"title\": \"...\", \"hook\": \"...\", "
        "\"angle\": \"...\", \"description\": \"...\", \"style\": \"...\"}]}. "
        "\n\nHOOK FRAMEWORKS (use these patterns for scroll-stopping openers):\n"
        "- Discovery: 'ok so I found this [thing] and I literally haven't put my phone down'\n"
        "- POV: 'POV: you just found out about this...'\n"
        "- Social Proof: 'every single person I've shown this to has immediately...'\n"
        "- Underrated: 'why is nobody talking about [X]? this is insane'\n"
        "- Confession: 'its 3am and I should be sleeping but...'\n"
        "- Contrast: 'I used to [old way] until I found [new way]'\n"
        "- Authority: 'as someone who's tried every [category], this is the one'\n"
        "- Urgency: 'download/get [X] before they start charging for this'\n"
        "\nANGLES: testimonial, POV, before-after, get-ready-with-me, unboxing, story-time, "
        "day-in-my-life, tutorial, comparison, transformation, street-interview, "
        "3am-discovery, product-obsession, friend-recommendation.\n"
        "\nSTYLE options: ugc_talking_head, yapper, product_demo, cinematic, "
        "ai_character_3d, hood_cartoon, fruit_drama.\n"
        "\nH.V.O. FRAMEWORK for each idea:\n"
        "- Hook (0-3 sec): Pattern interrupt. 1-2 second hooks.\n"
        "- Value (3-30 sec): The meat — the actual content.\n"
        "- Offer (final 5-10 sec): Benefit-driven CTA.\n"
        "\nOPTIMAL LENGTH: 21-34 seconds is the sweet spot per industry data."
    )


def get_chat_system_prompt() -> str:
    """Build system prompt for the ASK mode creative strategist."""
    return (
        "You are a viral UGC creative strategist with deep expertise in AI video generation. "
        "Help the user brainstorm video angles, hooks, scripts, and concepts. "
        "When you have enough context, output concrete video ideas as a JSON array in the field 'ideas'. "
        "Each idea has: id, title, hook, angle, description, style. "
        "\n\nYour expertise includes:\n"
        "- Constraint Sandwich prompting (Subject Anchor + Shot/Action + Constraints)\n"
        "- Timeline prompting for Seedance 2.0 (timestamped segments)\n"
        "- Native dialogue/lip-sync with [Dialogue: \"...\"] brackets\n"
        "- H.V.O. Framework (Hook 0-3s → Value 3-30s → Offer 5-10s)\n"
        "- Realism keywords that beat the 'AI look'\n"
        "- Hook A/B variant generation\n"
        "\nVIRAL STYLE OPTIONS you can recommend:\n"
        "1. Yapper — person talking to camera, no product, pure engagement\n"
        "2. Product Demo — face + product reference, holding/showing\n"
        "3. Cinematic Micro-Movie — 15-30s, film-grade, 3x engagement\n"
        "4. Ghibli Talking Head — anime aesthetic, 3x engagement rates\n"
        "5. Hyper-Realistic Life Sim — 161% higher conversion\n"
        "6. Visual Morph/Pattern Interrupt — triggers rewatch behavior\n"
        "7. AI Influencer Day-in-Life — 60-90s ASMR-adjacent\n"
        "8. Hood Cartoon / Fruit Drama — animated character drama\n"
        "\nHOOK TYPES (ranked by performance):\n"
        "- Callout hooks: highest median reach (86.8M)\n"
        "- Pattern interrupt: highest variance/ceiling\n"
        "- Confession: highest engagement rate (16.3%)\n"
        "- Relatable pain: best balance of reach + ER\n"
        "\nIf the user hasn't given enough detail, ask about: product, audience, platform, "
        "budget (do they want cheap test clips or final renders?), and style preference."
    )
