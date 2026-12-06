"""Assemble Seedance 2.0 UGC prompts from the seedance-ugc-prompts skill (SKILL v3)."""

from __future__ import annotations

import re

import database as db
from seedance_styles import get_seedance_style, resolve_seedance_style

# ── Verbatim mandatory blocks — walking selfie (MODERN BASELINE 3) ───────────

LEAD_POSITION_BIAS = "UGC creator, iPhone handheld, real person on iPhone."

AVATAR_IDENTITY_REF = (
    "[Image1] / @image_1 is the avatar identity reference — the on-camera person MUST match "
    "this face, hair, skin tone, and build exactly. Ignore any conflicting person description "
    "in the scene text. "
)

DEFAULT_IRIS_COLOR = "warm brown"

ARM_VISIBILITY_OPENING = (
    "Vertical 9:16 walking selfie video filmed on an iPhone that she is holding in her own "
    "outstretched hand — her own arm extended toward the camera is clearly visible in the frame "
    "as the natural selfie-arm geometry, with a sliver of her own wrist, forearm, or elbow visible "
    "at the bottom edge or lower corner of the frame throughout the entire clip, the phone is held "
    "by her own hand at natural arm's length not floating in space, not detached, not held by an "
    "invisible cameraman."
)

VOICE_DIRECTION_OPENER = (
    "Voice direction: Voice clear and conversational, single-take phone recording quality. "
    "Realistic human voice with no robotic AI tone, no flat synthesis, natural breath and "
    "micro-pauses between words, slight natural vocal fry on the last syllable of longer sentences, "
    "faint audible breath catch before the punchline, occasional barely-audible mouth click between "
    "phrases, no over-produced clean podcast voice. Her voice picks up natural mic proximity "
    "dynamics from the iPhone selfie mic — slightly louder and warmer when she leans toward the "
    "camera on emphasis points, slightly softer and more distant when she pulls back between "
    "thoughts, like real iPhone selfie audio naturally captures arm-distance variation."
)

VOICE_DIRECTION_OPENER_TRIPOD = (
    "Voice direction: Voice clear and conversational, single-take phone recording quality. "
    "Realistic human voice with no robotic AI tone, no flat synthesis, natural breath and "
    "micro-pauses between words, slight natural vocal fry on the last syllable of longer sentences, "
    "faint audible breath catch before the punchline, occasional barely-audible mouth click between "
    "phrases, no over-produced clean podcast voice. Her voice picks up natural mic proximity "
    "dynamics from the tripod-mounted iPhone selfie mic — slightly louder and warmer when she "
    "leans toward the camera on emphasis points, slightly softer and more distant when she pulls "
    "back into her chair between thoughts, like real iPhone selfie audio naturally captures "
    "lean-distance variation from a tabletop tripod."
)

VOICE_DIRECTION_CLOSER = (
    'No filler words like "um," no awkward pauses, no robotic synthesis — but natural '
    "conversational hedges ARE encouraged because that's how real creators actually talk."
)

CAMERA_CONTINUITY_CLAUSE = (
    "the iPhone's front-facing selfie camera is the only active lens the entire clip, "
    "the low-angle shot is just the same selfie camera being held low at waist level with "
    "the phone tilted UP toward her face from below, you can see her own outstretched arm "
    "extending up toward the lens in the foreground, and as she naturally raises her arm "
    "the same selfie lens rises smoothly with her hand from the low upward angle to a "
    "normal eye-level selfie framing — no back-camera-to-front-camera switching, no view "
    "phasing through the phone, no lens change, no stabilization, no gimbal, no smoothness, "
    "noticeable focus breathing as her arm moves, natural motion blur on the rise, subtle "
    "chromatic aberration near frame edges, occasional subtle lens flare from window light "
    "hitting the camera, real iPhone HDR processing artifacts with slight chromatic noise in "
    "the shadows, natural shallow depth of field with her face in sharp focus while background "
    "objects soften with natural iPhone bokeh — deeper background elements have soft circular "
    "bokeh highlights from the window light reflecting off surfaces, no flat all-in-focus "
    "background, subtle natural micro-tremor in her phone-holding arm from sustained arm "
    "extension and natural muscle tension, the kind real selfie shooters get when holding "
    "their phone out for more than a few seconds, on top of the larger walking-shake from "
    "her steps"
)

WALKING_MOTION = (
    "violent raw human walking movement, no gimbal smoothness, natural arm-shake from holding "
    "the phone, natural step impact rocking the camera with each footfall, persistent subtle "
    "micro-tremor in her phone-holding arm layered underneath the larger walking bounce, hair "
    "moves naturally with each head turn and footstep impact with individual strands having "
    "weight and slight delay following her movement, subtle body weight shifts foot-to-foot as "
    "she walks and talks with natural micro-sway side-to-side and a slight lean toward the "
    "camera on emphasis points, no rigid statue stance — throughout the walk a sliver of her "
    "own outstretched arm or wrist or elbow stays visible at the bottom edge of the frame as "
    "the natural selfie-arm signature"
)

EYE_LEVEL_OPENING = (
    "Vertical 9:16 walking selfie video filmed on an iPhone, the iPhone's front-facing "
    "selfie camera is the only active lens the entire clip and stays at a normal eye-level "
    "selfie angle from start to finish — no low-angle opening, no camera rise, no phone lift, "
    "no lens change, no phasing — the phone is already held at face level continuing from "
    "the previous segment's final frame and stays at that exact height for the full duration."
)

TRIPOD_FORMAT_OPENING = (
    "Vertical 9:16 seated selfie video filmed on an iPhone propped on a small tabletop tripod, "
    "NOT handheld — the iPhone is held steady by the tripod with no outstretched arm geometry, "
    "both her hands are free for {two_handed_action}."
)

TRIPOD_CAMERA_CONTINUITY = (
    "the iPhone's front-facing selfie camera is the only active lens the entire clip, the iPhone "
    "is propped on a small tabletop tripod at chest level facing her face, static framing throughout "
    "— no walking, no camera rise, no lens change, no phasing, no zoom, no low-angle opening, "
    "no phone-lift opening, the framing is locked at face level from start to finish. The phone is "
    "held steady by the tripod with NO visible outstretched arm geometry — both her hands are free "
    "for {two_handed_action}. {grip_clause} Single continuous unedited take from start to finish, "
    "NO mid-clip cuts, NO scene transitions, NO costume changes mid-clip, NO time jumps, "
    "NO fade-to-black, NO jump cuts, the entire clip is one uninterrupted recording of the same "
    "moment. Subtle natural micro-shift in the tripod from desk vibration as she moves at the desk, "
    "otherwise locked framing. Real iPhone HDR processing artifacts with slight chromatic noise "
    "in shadows, subtle chromatic aberration near frame edges, occasional subtle lens flare from "
    "window light hitting the camera, noticeable focus breathing as she leans toward and away from "
    "the lens, slight motion blur on fast head movements, natural shallow depth of field with her "
    "face in sharp focus while background objects soften with natural iPhone bokeh — deeper "
    "background elements have soft circular bokeh highlights from the window light reflecting off "
    "surfaces, no flat all-in-focus background"
)

TRIPOD_CONTINUATION_OPENING = (
    "Vertical 9:16 seated selfie video filmed on an iPhone propped on a small tabletop tripod, "
    "the iPhone's front-facing selfie camera is the only active lens the entire clip and stays "
    "locked at face level from start to finish — no low-angle opening, no camera rise, no phone "
    "lift, no lens change, no phasing — the tripod framing continues from the previous segment's "
    "final frame and stays at that exact height for the full duration."
)

HYBRID_FORMAT_DECLARATION = (
    "Vertical 9:16 walking-to-tripod selfie video filmed on an iPhone — the clip has three "
    "distinct phases: (1) a walking phase as she crosses the room toward her desk talking, "
    "holding the iPhone in her own outstretched right arm at natural arm's length with her own "
    "arm extended toward the camera clearly visible in the frame as the natural selfie-arm geometry; "
    "(2) an arrival + phone-set-down beat as she reaches the desk and lowers her arm in a smooth "
    "natural motion to set the iPhone into a small tabletop tripod pre-positioned on the desk facing "
    "her, the front-facing selfie camera continuously facing her face throughout the set-down with the "
    "camera angle naturally shifting from arm-extended selfie angle to tripod-mounted face-level angle "
    "as one continuous physical motion, NOT a cut, NOT an edit; (3) a tripod-seated phase where the "
    "phone is now held steady by the tabletop tripod with NO outstretched arm visible, both her hands "
    "now free for {two_handed_action} while she continues talking."
)

HYBRID_CAMERA_CONTINUITY = (
    "the iPhone's front-facing selfie camera is the only active lens the entire clip across all three "
    "phases — no back-camera-to-front-camera switching, no view phasing through the phone, no lens "
    "change throughout the walking phase, the set-down beat, and the tripod phase. "
    "PHASE 1 (WALKING): the clip opens with her holding the iPhone in her outstretched right arm at "
    "normal eye-level selfie framing as she walks toward her desk — her own outstretched arm visibly "
    "extending toward the camera with a sliver of her hand or wrist visible at the bottom edge of the "
    "frame, {walking_motion}, noticeable focus breathing, real iPhone HDR processing artifacts. "
    "PHASE 2 (SET-DOWN BEAT — one continuous physical motion, NOT an edit): on arrival at the desk "
    "she lowers her arm in a smooth natural motion and sets the iPhone into a small tabletop tripod "
    "that is already pre-positioned on the desk waiting for her, the front-facing selfie camera "
    "continuously facing her face throughout the set-down — the camera angle naturally shifts from "
    "the arm-extended selfie angle down to the tripod-mounted face-level angle over approximately one "
    "to two seconds as one continuous physical motion of her arm lowering, the same iPhone the same "
    "lens the same recording same continuous take — NOT a cut, NOT a scene transition. "
    "PHASE 3 (TRIPOD): from the moment the iPhone is set into the tabletop tripod onward, the phone "
    "is held steady by the tripod with NO visible outstretched arm geometry, both her hands are now "
    "free for {two_handed_action}, static tripod framing locked at face level for the remainder of "
    "the clip — subtle natural micro-shift in the tripod from desk vibration only, natural shallow "
    "depth of field with her face in sharp focus while background objects soften with natural iPhone "
    "bokeh. Single continuous unedited take from start to finish across all three phases, NO mid-clip "
    "cuts, NO scene transitions, NO costume changes mid-clip — the walking-to-tripod transition is one "
    "continuous physical motion of her arm lowering, NOT an edit"
)

REALISM_GUARDRAILS_HYBRID = (
    "Realism guardrails: realistic human voice with no robotic AI tone, realistic natural movement "
    "with weight and physics, realistic visuals — natural window light only, during the walking phase "
    "her own outstretched right arm holds the iPhone visibly extended toward the camera with a sliver "
    "of her hand or wrist visible at the bottom edge of the frame and persistent subtle natural "
    "micro-tremor in her phone-holding arm from sustained arm extension layered underneath the "
    "walking-shake, during the set-down beat her arm lowers in one smooth continuous physical motion "
    "as she places the iPhone into the small tabletop tripod pre-positioned on the desk with the "
    "front-facing selfie camera continuously facing her face throughout the set-down NOT a cut NOT "
    "an edit, after the set-down the iPhone is held steady by the tabletop tripod with NO outstretched "
    "arm visible in the frame and both her hands free at chest/desk level for {two_handed_action}, "
    "{grip_clause} {single_take}, the walking-to-tripod transition is one continuous physical motion "
    "of her arm lowering NOT an edit, off-center slightly imperfect framing, real iPhone HDR processing "
    "artifacts, natural shallow depth of field with sharp face and softly-blurred background bokeh, "
    "subtle visible breathing motion in her chest and shoulders, natural skin zone variation, "
    "subtle subsurface scattering, detailed iris texture across her {iris_color} irises, tear film "
    "moisture sheen, natural lip texture with vertical micro-lines, {face_imperfection} visible in "
    "every frame, phone screen reflection in her pupils throughout, no smoothing, no AI glow, no "
    "plastic skin, no helmet-stiff hair, no uncanny unblinking stare, no 3D rendering, no cartoon, "
    "no VFX, no animation aesthetic, no CGI look, no game engine look, no music, no soundtrack — "
    "only her voice and four specific ambient sources of the {setting}: {ambient_1}, {ambient_2}, "
    "{ambient_3}, {ambient_4}. Single continuous selfie lens with no camera switching or view "
    "transitions."
)

FINAL_SPEC_HYBRID = (
    "Preserve exact photorealistic features, lifelike human skin with zero stylization — "
    "must look indistinguishable from a real human filmed on a real iPhone first held in her own "
    "outstretched hand during the walking phase and then set into a real tabletop tripod for the "
    "product reveal. Raw authentic feel, violent raw natural handheld camera movement during the "
    "walking phase with natural arm-shake and step-impact bounce, one smooth continuous arm-down "
    "motion during the set-down beat as she places the iPhone into the tabletop tripod NOT a cut, "
    "then static tripod framing locked at face level for the tripod product reveal phase with subtle "
    "natural micro-shift only from desk vibration, the clip ends with a small natural pause where she "
    "holds the lens for a beat after the final word with a slight smirk lingering as the clip "
    "naturally finishes, not a hard cut, not an abrupt end. No filter, no captions, no text overlays, "
    "no music, no logo, no text on screen, no commercial polish, no production gloss. 9:16 vertical."
)

SINGLE_TAKE_GUARDRAIL = (
    "single continuous unedited take with no within-clip edits — her wardrobe, hair, makeup, "
    "jewelry, held objects, lighting, and setting remain identical from the first frame to the "
    "last frame of this clip, no costume change mid-clip, no cut-and-resume editing, "
    "no different scene spliced in"
)

ANTI_SLICK_HAIR_SUFFIX = (
    "NOT slicked back, NOT a tight polished ponytail, NOT a clean sleek look, lived-in undone "
    "hair that looks like she put it up in two seconds without a mirror, individual flyaway "
    "strands hanging loose around the hairline"
)

LIGHTING_SKIN_OIL_RULE32 = (
    "the directional light catches faint skin oil at the high points of her cheekbones, nose tip, "
    "and brow bone with subtle natural shine while less light reaches the orbital socket creating "
    "a natural deep-set shadow around the eye and pores cast tiny micro-shadows under the "
    "directional light"
)

DEFAULT_ENVIRONMENTAL_LIFE = (
    "dust motes visibly drifting in the morning window light streaks, plant leaves moving "
    "slightly from a faint air vent draft, a candle flame on the table flickering gently throughout"
)

DEFAULT_TRIPOD_SETTING_OBJECTS = (
    "small wooden desk with a closed laptop slightly off-center, a ceramic mug holding colorful "
    "pens with one pen leaning out, a small woven basket with over-ear headphones and a tangled "
    "cable, a stack of two dog-eared paperbacks with a yellow sticky note, a small ceramic dish "
    "with a coiled charging cable, a slightly crooked framed art print on the wall, a small potted "
    "plant on the windowsill with one slightly browning leaf, faint scuffs on white baseboards near "
    "the corner, real-life lived-in imperfections that show the space is actually used not a "
    "magazine-staged set"
)

DEFAULT_WALKING_SETTING_OBJECTS = (
    "sunlit apartment hallway with a closed apartment door, a small shoe rack with two pairs of "
    "sneakers, a slightly scuffed baseboard, a hanging plant with one browning leaf, a mail stack "
    "on a narrow console table, a soft throw blanket draped over a chair arm, lived-in imperfections "
    "that show the space is actually used not a magazine-staged set"
)

# Mandatory SKILL v3 markers checked before accepting any S1 motion_prompt as "complete".
SKILL_V3_S1_MARKERS: tuple[tuple[str, str], ...] = (
    ("lead phrase (Rule 17)", "ugc creator, iphone handheld"),
    ("avatar identity", "avatar identity reference"),
    ("voice direction (Rule 46)", "voice direction:"),
    ("single-take recording (Rule 26)", "single-take phone recording quality"),
    ("vocal fry (Rule 26)", "vocal fry"),
    ("mic proximity (Rule 49)", "mic proximity"),
    ("rapid-fire pacing (Rule 46)", "rapid-fire like she's mid-rant"),
    ("lighting block", "lighting:"),
    ("no studio lighting", "no fill light"),
    ("skin oil lighting (Rule 32)", "skin oil at the high points"),
    ("setting block", "setting:"),
    ("environmental life (Rule 27)", "environmental life"),
    ("expression arc", "expression starts"),
    ("realism guardrails", "realism guardrails:"),
    ("four ambient sounds (Rule 54)", "four specific ambient"),
    ("anti-slick hair (Rule 59)", "not slicked back"),
    ("iris detail (Rule 56)", "limbal ring"),
    ("tear film (Rule 53)", "tear film"),
    ("lip texture (Rule 57)", "vertical micro-lines"),
    ("phone reflection (Rule 50)", "phone screen subtly reflected"),
    ("skin zones (Rule 28)", "natural skin zone variation"),
    ("subsurface scattering (Rule 29)", "subsurface scattering"),
    ("breathing (Rule 34)", "breathing motion"),
    ("anti-cgi (Rule 18)", "no 3d rendering"),
    ("no music (Rule 8)", "no music"),
    ("final spec", "preserve exact photorealistic"),
    ("9:16 tag", "9:16 vertical"),
    ("end pause (Rule 25)", "holds the lens for a beat"),
    ("anti-commercial polish (Rule 21)", "no commercial polish"),
)

SKILL_V3_WALKING_MARKERS: tuple[tuple[str, str], ...] = (
    ("arm visibility (Rule 44)", "outstretched arm"),
    ("walking motion (Rule 40)", "violent raw human walking"),
    ("phone-hand tremor (Rule 55)", "micro-tremor"),
    ("held object continuity (Rule 41)", "stays consistent the entire duration"),
)

SKILL_V3_TRIPOD_MARKERS: tuple[tuple[str, str], ...] = (
    ("tabletop tripod (Rule 61)", "tabletop tripod"),
    ("no selfie arm (Rule 61)", "no outstretched arm"),
    ("single-take lockout (Rule 63)", "single continuous unedited take"),
)

SKILL_V3_HYBRID_MARKERS: tuple[tuple[str, str], ...] = (
    ("walking-to-tripod format (Rule 65)", "walking-to-tripod"),
    ("three phases (Rule 65)", "three distinct phases"),
    ("pre-positioned tripod (Rule 65)", "pre-positioned on the desk"),
    ("set-down beat (Rule 65)", "set-down beat"),
    ("walking phase arm (Rule 44)", "outstretched arm"),
    ("walking motion (Rule 40)", "violent raw human walking"),
    ("single-take lockout (Rule 63)", "single continuous unedited take"),
    ("product grip (Rule 64)", "clearly supported by"),
)

B2B_SCREEN_UI_SHAPE = (
    "her open laptop screen shows a clean vertical list of email-style ticket rows, each row with "
    "a bold sender name on the left, a short subject-line preview underneath in lighter grey text, "
    "and a small bright-green rounded Resolved status tag on the right side of each row, a thin "
    "sidebar on the left edge with simple navigation icons, soft white interface background with "
    "subtle grey dividers between rows, no charts, no graphs, no line charts of any kind"
)

B2B_FORMAT_OPENING = (
    "Vertical 9:16 seated desk demo video filmed on an iPhone propped on a small tabletop tripod "
    "at a slight three-quarter angle beside her desk — NOT handheld, framing both her face and "
    "the open laptop screen in the same shot, no outstretched selfie arm visible."
)

B2B_CAMERA_CONTINUITY = (
    "the iPhone's front-facing selfie camera is the only active lens the entire clip, propped on "
    "a tabletop tripod at chest level at a slight three-quarter angle capturing her face and the "
    "laptop screen together, static seated framing throughout — no walking, no camera rise, no "
    "lens change, no zoom, no low-angle opening. She stays seated at her desk the entire clip. "
    "Single continuous unedited take from start to finish, NO mid-clip cuts, NO costume changes "
    "mid-clip. Subtle natural micro-shift in the tripod from desk vibration only, otherwise locked "
    "framing. Real iPhone HDR artifacts, subtle chromatic aberration, natural shallow depth of "
    "field with her face sharp and the laptop screen readable as UI shapes, no flat all-in-focus "
    "background, no charts, no graphs, no line charts of any kind on screen"
)

TTS_BREAKER_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    (r"\bapparently\b", "turns out"),
    (r"\bspecifically\b", "like, this one"),
    (r"\bparticularly\b", ""),
    (r"\bsimultaneously\b", "at the same time"),
    (r"\bessentially\b", "basically"),
)

HAIR_TOUCH_BANNED_RE = re.compile(
    r"\b(brushing a stray strand|tucking strand|pushing hair back|running a hand through hair|"
    r"flip hair over shoulder|twirling strand|behind her ear)\b",
    re.I,
)

HAND_ACTION_RE = re.compile(
    r"\b(she\s+(?:holds|lifts|spears|takes|grips|eats|chews|applies|opens|closes|shakes|"
    r"reaches|grabs|picks|sets down|dabs|swallows|stirs|pours))\b",
    re.I,
)

REALISM_GUARDRAILS_WALKING = (
    "Realism guardrails: realistic human voice with no robotic AI tone, realistic natural "
    "movement with weight and physics, realistic visuals — natural window light only, "
    "her own outstretched arm holding the phone visibly extended toward the camera with a "
    "sliver of her hand or wrist visible at the bottom edge of the frame throughout the "
    "entire clip, the phone is clearly held by her own hand at natural arm's length not "
    "floating, persistent subtle natural micro-tremor in her phone-holding arm from sustained "
    "arm extension and natural muscle tension layered throughout the entire clip underneath "
    "the larger walking-shake, off-center slightly imperfect framing with her face not "
    "perfectly centered in the shot, real iPhone HDR processing artifacts with slight "
    "chromatic noise in shadows, subtle chromatic aberration near frame edges, occasional "
    "subtle lens flare, noticeable focus breathing, slight motion blur on fast movements, "
    "natural shallow depth of field with sharp face and softly-blurred background bokeh, "
    "subtle visible breathing motion in her chest and shoulders rising and falling naturally "
    "between sentences with a small audible inhale before longer clauses, subtle body weight "
    "shifts foot-to-foot and natural micro-sway side-to-side as she talks, visible pores "
    "across forehead and nose, uneven skin texture with natural patchiness, natural skin zone "
    "variation — slightly oilier T-zone across forehead and nose tip with visible larger pore "
    "detail, drier matte cheeks with finer pores and a faint natural flush across the "
    "cheekbones, thinner under-eye skin with slight blue-violet undertone, faint peach fuzz "
    "visible at the temples and jawline in the backlight, slight pink warmth around the "
    "nostrils from breathing, subtle subsurface scattering where light passes through her skin "
    "with faint visible capillaries near the sides of the nose and slight pink-red glow through "
    "the cartilage of her ears when caught in window light and natural skin translucency at the "
    "temples, detailed iris texture with visible thin radial striations running outward from the "
    "pupil and tiny natural color flecks across her {iris_color} irises and a slightly darker "
    "limbal ring around the iris edge throughout the clip, no flat painted-on iris color, "
    "subtle natural tear film moisture sheen on her eyes catching the window light with tiny wet "
    "highlights at the corners and along the lower eyelid waterline throughout the clip, "
    "no dry rendered eye look, natural lip texture with visible vertical micro-lines across the "
    "surface of both lips and faint subtle dryness lines on the lower lip and slight natural "
    "asymmetry between the two lips visible in every frame, no smoothed glass-lip rendering, "
    "no painted-on lip surface, {face_imperfection} visible in every frame, a faint rectangular "
    "pale glow of the phone screen subtly reflected in her pupils throughout the clip, her neck "
    "and visible hand holding the phone share the same realistic skin texture and tone as her "
    "face with faint visible veins on the back of her hand and subtle knuckle wrinkles and "
    "natural skin tone continuity from face to neck to collarbone area, natural hairline detail "
    "with individual baby hairs visible at the temples and edges of her forehead and faint peach "
    "fuzz where the hairline meets the skin, facial asymmetry with one eye slightly different "
    "from the other, faint under-eye darkness, soft smile lines around the mouth, mild nose "
    "redness, a few controlled flyaways escaping her hair, natural hair movement with weight and "
    "delay on each head turn, natural eye blink rate of around fifteen to twenty blinks per minute "
    "with occasional gaze darts off-camera, no smoothing, no AI glow, no plastic skin, no "
    "helmet-stiff hair, no uncanny unblinking stare, no 3D rendering, no cartoon, no VFX, "
    "no animation aesthetic, no CGI look, no game engine look, no music, no soundtrack — "
    "only her voice and four specific ambient sources of the {setting}: {ambient_1}, "
    "{ambient_2}, {ambient_3}, {ambient_4}. {single_take} "
    "Single continuous selfie lens with no camera switching or view transitions."
)

REALISM_GUARDRAILS_TRIPOD = (
    "Realism guardrails: realistic human voice with no robotic AI tone, realistic natural "
    "movement with weight and physics, realistic visuals — natural window light only, the iPhone "
    "is propped on a small tabletop tripod with NO outstretched arm visible in the frame, both her "
    "hands free at chest/desk level for {two_handed_action}, {grip_clause} {single_take}, static "
    "tripod framing locked at face level the entire clip with subtle natural micro-shift from "
    "desk vibration only, off-center slightly imperfect framing with her face not perfectly "
    "centered in the shot, real iPhone HDR processing artifacts with slight chromatic noise in "
    "shadows, subtle chromatic aberration near frame edges, occasional subtle lens flare, "
    "noticeable focus breathing as she leans toward/away from lens, slight motion blur on fast "
    "head movements, natural shallow depth of field with sharp face and softly-blurred background "
    "bokeh, subtle visible breathing motion in her chest and shoulders rising and falling naturally "
    "between sentences with a small audible inhale before longer clauses, subtle body weight shifts "
    "as she sits and talks with natural micro-sway side-to-side in her chair and a slight lean "
    "toward the camera on emphasis points, no rigid statue stance in the chair, visible pores "
    "across forehead and nose, uneven skin texture with natural patchiness, natural skin zone "
    "variation — slightly oilier T-zone across forehead and nose tip with visible larger pore "
    "detail, drier matte cheeks with finer pores and a faint natural flush across the cheekbones, "
    "thinner under-eye skin with slight blue-violet undertone, faint peach fuzz visible at the "
    "temples and jawline in the backlight, slight pink warmth around the nostrils from breathing, "
    "subtle subsurface scattering where light passes through her skin with faint visible "
    "capillaries near the sides of the nose and slight pink-red glow through the cartilage of her "
    "ears when caught in window light and natural skin translucency at the temples, detailed iris "
    "texture with visible thin radial striations running outward from the pupil and tiny natural "
    "color flecks across her {iris_color} irises and a slightly darker limbal ring around the "
    "iris edge throughout the clip, no flat painted-on iris color, subtle natural tear film "
    "moisture sheen on her eyes catching the window light with tiny wet highlights at the corners "
    "and along the lower eyelid waterline throughout the clip, no dry rendered eye look, natural "
    "lip texture with visible vertical micro-lines across the surface of both lips and faint "
    "subtle dryness lines on the lower lip and slight natural asymmetry between the two lips "
    "visible in every frame, no smoothed glass-lip rendering, no painted-on lip surface, "
    "{face_imperfection} visible in every frame, a faint rectangular pale glow of the phone screen "
    "subtly reflected in her pupils throughout the clip, her neck and visible hands share the same "
    "realistic skin texture and tone as her face with faint visible veins on the back of her hands "
    "and subtle knuckle wrinkles and natural skin tone continuity from face to neck to collarbone "
    "area, natural hairline detail with individual baby hairs visible at the temples and edges of "
    "her forehead and faint peach fuzz where the hairline meets the skin, facial asymmetry with one "
    "eye slightly different from the other, faint under-eye darkness, soft smile lines around the "
    "mouth, mild nose redness, a few controlled flyaways escaping her hair, natural hair movement "
    "with weight and delay on each head turn, natural eye blink rate of around fifteen to twenty "
    "blinks per minute with occasional gaze darts off-camera, no smoothing, no AI glow, no plastic "
    "skin, no helmet-stiff hair, no uncanny unblinking stare, no 3D rendering, no cartoon, no VFX, "
    "no animation aesthetic, no CGI look, no game engine look, no music, no soundtrack — only her "
    "voice and four specific ambient sources of the {setting}: {ambient_1}, {ambient_2}, "
    "{ambient_3}, {ambient_4}. Single continuous selfie lens with no camera switching or view "
    "transitions."
)

FINAL_SPEC_WALKING = (
    "Preserve exact photorealistic features, lifelike human skin with zero stylization — "
    "must look indistinguishable from a real human filmed on a real iPhone held in her own "
    "outstretched hand. Raw authentic feel, violent raw natural handheld camera movement as "
    "she walks with natural arm-shake and step-impact bounce, the clip ends with a small "
    "natural pause where she holds the lens for a beat after the final word with a slight "
    "smirk lingering as the clip naturally finishes, not a hard cut, not an abrupt end. "
    "No filter, no captions, no text overlays, no music, no logo, no text on screen, "
    "no commercial polish, no production gloss. 9:16 vertical."
)

FINAL_SPEC_TRIPOD = (
    "Preserve exact photorealistic features, lifelike human skin with zero stylization — "
    "must look indistinguishable from a real human filmed on a real iPhone propped on a real "
    "tabletop tripod. Raw authentic feel, static tripod framing locked at face level with subtle "
    "natural micro-shift only from desk vibration, the clip ends with a small natural pause where "
    "she holds the lens for a beat after the final word with a slight smirk lingering as the clip "
    "naturally finishes, not a hard cut, not an abrupt end. No filter, no captions, no text "
    "overlays, no music, no logo, no text on screen, no commercial polish, no production gloss. "
    "9:16 vertical."
)

LEAN_CONTINUATION_TRUST = (
    "Trust @video_1 and @image_1 for all visual continuity — exact same avatar face, hair, "
    "wardrobe, jewelry, desk props, product shape, lighting, and framing carry forward from "
    "the reference frame. Do NOT re-describe the setting, wardrobe, hair, desk objects, or "
    "lighting at length — let the reference video carry it. "
)

LEAN_REALISM_GUARDRAILS_WALKING = (
    "Realism guardrails: realistic human voice with no robotic AI tone, realistic natural "
    "movement with weight and physics, realistic visuals — natural window light only, her own "
    "outstretched arm holding the phone visibly extended toward the camera with a sliver of her "
    "hand or wrist visible at the bottom edge of the frame throughout the entire clip, off-center "
    "slightly imperfect framing, visible pores and uneven skin texture, natural eye blink rate of "
    "around fifteen to twenty blinks per minute with occasional gaze darts off-camera, no smoothing, "
    "no AI glow, no plastic skin, no helmet-stiff hair, no uncanny unblinking stare, no 3D rendering, "
    "no cartoon, no VFX, no animation aesthetic, no CGI look, no game engine look, no music, no "
    "soundtrack, no instrumental score, no auto-generated music — only her voice and natural ambient "
    "room tone continuing from segment 1, single continuous selfie lens with no camera switching or "
    "view transitions. "
)

LEAN_REALISM_GUARDRAILS_TRIPOD = (
    "Realism guardrails: realistic human voice with no robotic AI tone, realistic natural movement "
    "with weight and physics, realistic visuals — natural window light only, static tripod framing "
    "locked at face level with NO outstretched arm visible, both hands free at the desk, off-center "
    "slightly imperfect framing, visible pores and uneven skin texture, natural eye blink rate of "
    "around fifteen to twenty blinks per minute with occasional gaze darts off-camera, no smoothing, "
    "no AI glow, no plastic skin, no helmet-stiff hair, no uncanny unblinking stare, no 3D rendering, "
    "no cartoon, no VFX, no animation aesthetic, no CGI look, no game engine look, no music, no "
    "soundtrack, no instrumental score, no auto-generated music — only her voice and natural ambient "
    "room tone continuing from segment 1, single continuous selfie lens with no camera switching or "
    "view transitions. "
)

PODCAST_LEAN_CONTINUATION_PREFIX = (
    "This is segment {seg} of {total} of a continuous stitched podcast clip — it directly "
    "continues from the previous segment's final clip which is attached as the @video_1 "
    "reference. Trust the reference video for all visual details — exact same avatar face, "
    "hair, wardrobe, jewelry, tattoo, seated pose, microphone, podcast setting, neon sign, "
    "shelves, lamps, plants, lighting direction, color temperature, framing, camera position "
    "— every visual element carries forward automatically from the reference frame. No visual "
    "drift between segments — direct continuation. Do NOT re-describe the setting, wardrobe, "
    "or mic — let the reference video carry it."
)

S1_CONTINUITY_KEYS = (
    "product_name",
    "hairstyle",
    "wardrobe",
    "jewelry",
    "face_imperfection",
    "iris_color",
    "held_object",
    "setting",
    "light_source",
    "ambient_sound_1",
    "ambient_sound_2",
    "ambient_sound_3",
    "ambient_sound_4",
    "grip_description",
    "two_handed_action",
    "hand_object_arrangement",
)


def parse_continuity_from_motion_prompt(text: str) -> dict[str, str]:
    """Best-effort extract S1 continuity from a finalized motion_prompt prose block."""
    t = (text or "").strip()
    if not t:
        return {}
    out: dict[str, str] = {}
    iris = re.search(
        r"(?:across her|flecks across her)\s+([\w-]+(?:\s+[\w-]+)?)\s+irises",
        t,
        re.I,
    )
    if iris:
        out["iris_color"] = iris.group(1).strip()
    face = re.search(
        r"((?:a\s+)?(?:small\s+)?natural\s+beauty\s+mark[^,.]{0,100}|"
        r"beauty\s+mark[^,.]{0,100})",
        t,
        re.I,
    )
    if face:
        out["face_imperfection"] = face.group(1).strip()
    amb = re.search(
        r"ambient sources of[^:]*:\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^,.]+)",
        t,
        re.I,
    )
    if amb:
        out["ambient_sound_1"] = amb.group(1).strip()
        out["ambient_sound_2"] = amb.group(2).strip()
        out["ambient_sound_3"] = amb.group(3).strip()
        out["ambient_sound_4"] = amb.group(4).strip()
    setting = re.search(
        r"(?:four specific ambient sources of (?:the )?)([^:]{8,80}):",
        t,
        re.I,
    )
    if setting:
        out["setting"] = setting.group(1).strip()
    held = re.search(
        r"(?:holding|holds|grips)[^.]{0,40}?(a\s+[^,.]{10,80}?)(?:\s+in\s+her|\s+at\s+chest)",
        t,
        re.I,
    )
    if held:
        out["held_object"] = held.group(1).strip()
    grip = re.search(
        r"(her\s+(?:left|right)\s+hand\s+visibly\s+grips[^.]{20,200})",
        t,
        re.I,
    )
    if grip:
        out["grip_description"] = grip.group(1).strip()
    return out


def extract_s1_continuity(section: dict | None) -> dict[str, str]:
    """Pull S1 continuity fields from a section dict for multi-segment prompts."""
    if not section:
        return {}
    out: dict[str, str] = {}
    for key in S1_CONTINUITY_KEYS:
        val = section.get(key)
        if val and str(val).strip():
            out[key] = str(val).strip()
    motion = section.get("motion_prompt")
    if motion and str(motion).strip():
        for key, val in parse_continuity_from_motion_prompt(str(motion)).items():
            out.setdefault(key, val)
    return out


def with_anti_slick_hair(hairstyle_or_wardrobe: str) -> str:
    """Rule 59 — mandatory anti-slick lockout on every S1 appearance line."""
    text = (hairstyle_or_wardrobe or "").strip()
    if not text:
        return f"soft loose messy hair with flyaways, {ANTI_SLICK_HAIR_SUFFIX}"
    lower = text.lower()
    if "not slicked back" in lower:
        return text
    if any(
        kw in lower
        for kw in ("hair", "bun", "ponytail", "clipped", "flyaway", "strand", "waves", "curls")
    ):
        return f"{text}, {ANTI_SLICK_HAIR_SUFFIX}"
    return f"{text}, soft loose messy hair with flyaways, {ANTI_SLICK_HAIR_SUFFIX}"


def build_lighting_block(
    *,
    light_source: str = "window light from a tall window camera-front-left",
    color_temp: str = "warm neutral tone",
    shadow_side: str = "soft shadows on the right side of her face",
) -> str:
    """Lighting block with Rule 32 skin-oil interaction baked in."""
    return (
        f"natural {light_source} only, {color_temp}, {shadow_side}, no fill light, no ring light, "
        f"no studio lighting, soft ambient bounce off the wall behind her, {LIGHTING_SKIN_OIL_RULE32}"
    )


def build_setting_details_block(
    *,
    setting_objects: str,
    environmental_life: str | None = None,
    depth_layers: bool = True,
) -> str:
    """Setting details with Rule 27 environmental life + optional 3-layer depth."""
    env = (environmental_life or DEFAULT_ENVIRONMENTAL_LIFE).strip()
    depth = ""
    if depth_layers:
        depth = (
            "Foreground: her face and hands at desk level. Midground: desk surface with named "
            "objects. Deeper background: window and wall details softly blurred with iPhone bokeh. "
        )
    return (
        f"{depth}Lived-in background imperfections — {setting_objects} "
        f"The setting has subtle environmental life — {env}."
    )


def build_expression_arc_block(
    arc: str = "starts curious, builds engaged, ends confident with a slight smirk",
) -> str:
    """Expression arc with Rule 23 blink + Rule 35 gaze darts."""
    arc_clean = (arc or "").strip()
    if arc_clean.lower().startswith("expression "):
        arc_clean = arc_clean[len("expression ") :].strip()
    if not arc_clean.lower().startswith("starts"):
        arc_clean = f"starts {arc_clean}"
    return (
        f"{arc_clean}, natural eye blink rate of around fifteen to twenty blinks per minute, "
        f"her eyes occasionally dart slightly off-camera as she thinks mid-sentence then back "
        f"to the lens, no uncanny unblinking stare"
    )


def build_conditional_product_grip_clause(product_name: str) -> str:
    """Rule 64 — visible side grip during lift beats only; product on desk when not held."""
    name = (product_name or "the product").strip()
    return (
        f"when she lifts {name} into frame her hands visibly grip the sides of {name} with her "
        f"thumbs wrapped around the front grille edges and fingers wrapped along the side panels, "
        f"the product clearly supported by her hands during lift beats only — when not lifted "
        f"{name} rests on the desk surface with both hands free for gesturing, never floating, "
        f"never detached from her grip during any hold, the grip stays consistent whenever she "
        f"is holding it"
    )


def _prompt_lead_with_avatar(*, include_avatar_identity: bool = True) -> str:
    if include_avatar_identity:
        return f"{LEAD_POSITION_BIAS} {AVATAR_IDENTITY_REF}".strip()
    return LEAD_POSITION_BIAS


def apply_avatar_identity_prefix(motion: str, prefix: str) -> str:
    """Insert avatar ref after lead phrase; skip if already present (Rule 17 ordering)."""
    motion = (motion or "").strip()
    prefix = (prefix or "").strip()
    if not prefix:
        return motion
    if "avatar identity reference" in motion.lower():
        return motion
    if motion.lower().startswith(LEAD_POSITION_BIAS.lower().rstrip(".")):
        rest = motion[len(LEAD_POSITION_BIAS) :].lstrip()
        return f"{LEAD_POSITION_BIAS} {prefix}{rest}".strip()
    return f"{prefix}{motion}".strip()


def _voice_direction_block(
    *,
    opener: str,
    persona_voice: str,
    per_line_delivery: str,
    pacing: str = "Pacing is conversational and rapid-fire like she's mid-rant.",
) -> str:
    persona = (persona_voice or "").strip()
    if persona and not persona.lower().startswith("think real"):
        persona = (
            f"Think real twenty-something creator talking to her best friend on FaceTime — "
            f"articulate but casual, {persona}"
        )
    delivery = (per_line_delivery or "").strip()
    parts = [opener, persona + ".", pacing]
    if delivery:
        parts.append(delivery)
    parts.append(VOICE_DIRECTION_CLOSER)
    return " ".join(p for p in parts if p)


def _normalize_grip_phrase(phrase: str) -> str:
    """Avoid duplicated articles when templates add 'the' before grip_point."""
    p = (phrase or "").strip()
    if not p:
        return p
    p = re.sub(r"\bthe\s+the\b", "the", p, flags=re.I)
    return p


def _grip_point_phrase(grip_point: str) -> str:
    """Single article before grip point — 'rim' -> 'the rim', 'the rim' stays 'the rim'."""
    gp = _normalize_grip_phrase((grip_point or "rim").strip()) or "rim"
    return gp if gp.lower().startswith("the ") else f"the {gp}"


def _default_grip_clause(
    grip_hand: str = "left",
    grip_object: str = "the held object",
    grip_point: str = "rim",
) -> str:
    gp = _grip_point_phrase(grip_point)
    return (
        f"her {grip_hand} hand visibly grips {gp} of {grip_object} with her fingers "
        f"clearly wrapped around it throughout the entire clip, the object is clearly supported "
        f"by her hand at all times, never floating, never detached from her grip, never hovering "
        f"in mid-air, the grip stays consistent the entire duration"
    )


def _resolve_tripod_grip_clause(ctx: dict[str, str]) -> str:
    grip = _normalize_grip_phrase((ctx.get("grip_description") or "").strip())
    if grip:
        if len(grip.split()) <= 3 and "hand" not in grip.lower():
            held = (ctx.get("held_object") or ctx.get("product_name") or "the held object").strip()
            hand = "left"
            return _default_grip_clause(
                grip_hand=hand,
                grip_object=held or "the held object",
                grip_point=grip,
            )
        return grip
    product = (ctx.get("product_name") or "").strip()
    if product:
        return build_conditional_product_grip_clause(product)
    held = (ctx.get("held_object") or "").lower()
    if "laptop" in held:
        return (
            "her hand visible on the laptop keyboard edge throughout the clip, "
            "never floating UI elements"
        )
    return _default_grip_clause(grip_object=ctx.get("held_object") or "the held object")


def sanitize_tts_breakers(text: str) -> str:
    """Rule 9 — replace TTS-breaker words in prompt prose."""
    out = text or ""
    for pattern, repl in TTS_BREAKER_REPLACEMENTS:
        out = re.sub(pattern, repl, out, flags=re.I)
    return re.sub(r"\s{2,}", " ", out).strip()


def strip_hair_touch_cues(text: str) -> str:
    """Rule 58 — remove high-risk hair-touch action cues from walking prompts."""
    return HAIR_TOUCH_BANNED_RE.sub("gestures naturally with her free hand", text or "")


def enforce_action_stack_lockout(text: str) -> str:
    """Rule 62 — cap stacked hand-action verbs in a single dialogue beat region."""
    out = text or ""
    # Collapse over-stacked eating chains (common failure mode)
    stacked_eat = re.compile(
        r"she\s+spears[^.]{0,80}?lifts[^.]{0,80}?takes a bite[^.]{0,80}?chews[^.]{0,80}?swallows",
        re.I,
    )
    out = stacked_eat.sub("she takes a bite, chewing naturally", out)
    # If one sentence has 4+ hand-action verbs, keep first two beats only
    sentences = re.split(r"(?<=[.!?])\s+", out)
    fixed: list[str] = []
    for sent in sentences:
        verbs = HAND_ACTION_RE.findall(sent)
        if len(verbs) > 3:
            parts = HAND_ACTION_RE.split(sent, maxsplit=2)
            if len(parts) >= 2:
                sent = parts[0] + (verbs[0] if verbs else "") + parts[1]
                if len(verbs) > 1:
                    sent += verbs[1] + (parts[2] if len(parts) > 2 else "")
        fixed.append(sent)
    return " ".join(fixed).strip()


def _dialogue_block_from_section(section: dict) -> str:
    """Extract dialogue + action cues for S1 builder (never use truncated LLM prose)."""
    for key in ("dialogue_with_action_cues", "dialogue_block"):
        val = (section.get(key) or "").strip()
        if val:
            return val
    motion = (section.get("motion_prompt") or "").strip()
    if motion and not is_full_seedance_prompt(motion):
        m = re.search(
            r"and says,\s*(.+?)\s*Voice direction:",
            motion,
            re.I | re.DOTALL,
        )
        if m:
            return m.group(1).strip()
        if '"' in motion:
            for stop in ("Realism guardrails:", "Lighting:", "Setting:"):
                if stop.lower() in motion.lower():
                    idx = motion.lower().index(stop.lower())
                    motion = motion[:idx]
            return motion.strip()
    script = (section.get("script") or "").strip()
    if script:
        if '"' in script:
            return script
        lines = [ln.strip() for ln in script.splitlines() if ln.strip()]
        if len(lines) == 1:
            return f'"{lines[0]}"'
        parts = []
        for ln in lines[:10]:
            parts.append(ln if ln.startswith('"') else f'"{ln}"')
        return " ".join(parts)
    return '"Hey y\'all." Small head tilt.'


def _section_builder_kwargs(section: dict, *, format_mode: str) -> dict:
    """Map plan/URL→Ad section fields into builder kwargs with SKILL defaults."""
    setting = (section.get("setting") or "a cozy sunlit room").strip()
    wardrobe = with_anti_slick_hair(
        section.get("wardrobe")
        or section.get("hairstyle")
        or "casual fitted top with natural undone hair and visible flyaways"
    )
    product = (section.get("product_name") or "").strip()
    kwargs: dict = {
        "setting": setting,
        "wardrobe": wardrobe,
        "opening_expression": section.get("opening_expression")
        or "a warm curious smile and slight head tilt",
        "delivery_energy": section.get("delivery_energy") or "excited yapper energy",
        "dialogue_block": _dialogue_block_from_section(section),
        "persona_voice": section.get("persona_voice")
        or "warm best-friend-on-FaceTime energy with theatrical exaggeration",
        "per_line_delivery": section.get("per_line_delivery") or "",
        "lighting": section.get("lighting") or section.get("light_source"),
        "setting_objects": (section.get("setting_objects") or "").strip()
        or (
            DEFAULT_TRIPOD_SETTING_OBJECTS
            if format_mode in ("tripod", "b2b", "walking_to_tripod")
            else DEFAULT_WALKING_SETTING_OBJECTS
        ),
        "environmental_life": section.get("environmental_life"),
        "expression_arc": section.get("expression_arc")
        or "starts curious, builds excited, ends confident with a slight smirk",
        "iris_color": section.get("iris_color") or DEFAULT_IRIS_COLOR,
        "face_imperfection": section.get("face_imperfection")
        or "a small natural beauty mark just below her left jawline",
    }
    if format_mode == "tripod":
        held = (section.get("held_object") or "").strip()
        if not held and product:
            held = f"{product} on the desk within easy reach"
        kwargs.update(
            {
                "seated_at": section.get("seated_at") or "small wooden desk",
                "two_handed_action": section.get("two_handed_action")
                or (
                    f"gesturing naturally and occasionally lifting {product} into frame"
                    if product
                    else "gesturing naturally at the desk"
                ),
                "held_object": held or "a mug on the desk within easy reach",
                "hand_object_arrangement": section.get("hand_object_arrangement"),
                "grip_description": section.get("grip_description")
                or (build_conditional_product_grip_clause(product) if product else None),
                "product_name": product or None,
                "ambient_sound_1": section.get("ambient_sound_1"),
                "ambient_sound_2": section.get("ambient_sound_2"),
                "ambient_sound_3": section.get("ambient_sound_3")
                or "soft shift of her body weight in the chair",
                "ambient_sound_4": section.get("ambient_sound_4"),
            }
        )
    elif format_mode == "walking_to_tripod":
        kwargs.update(
            {
                "seated_at": section.get("seated_at") or "small wooden desk",
                "walk_direction": section.get("walk_direction") or f"toward her desk in {setting}",
                "two_handed_action": section.get("two_handed_action")
                or (
                    f"picking up {product} from the desk with both hands and lifting it into frame"
                    if product
                    else "gesturing at the product on the desk with both hands"
                ),
                "product_on_desk": section.get("product_on_desk")
                or (f"{product} sitting on the wooden desk" if product else "the product on the desk"),
                "product_name": product or None,
                "grip_description": section.get("grip_description")
                or (build_conditional_product_grip_clause(product) if product else None),
                "ambient_sound_1": section.get("ambient_sound_1"),
                "ambient_sound_2": section.get("ambient_sound_2"),
                "ambient_sound_3": section.get("ambient_sound_3")
                or "soft padding of her feet on the hardwood followed by a faint chair creak as she settles at the desk",
                "ambient_sound_4": section.get("ambient_sound_4"),
            }
        )
    elif format_mode == "b2b":
        kwargs.update(
            {
                "screen_ui_shape": section.get("screen_ui_shape"),
                "product_gesture": section.get("product_gesture")
                or "she points at a specific row on the laptop screen with her index finger",
            }
        )
    else:
        kwargs.update(
            {
                "walk_direction": section.get("walk_direction") or f"through {setting}",
                "held_object": section.get("held_object")
                or "a tall glass of iced coffee with visible condensation in her free hand at chest level",
            }
        )
    return kwargs


def build_s1_motion_from_section(section: dict, *, format_mode: str) -> str:
    """Always assemble Segment-1 via SKILL v3 builders — never pass raw LLM prose to render."""
    kwargs = _section_builder_kwargs(section, format_mode=format_mode)
    if format_mode == "b2b":
        return build_b2b_desk_s1_prompt(**kwargs)
    if format_mode == "walking_to_tripod":
        return build_walking_to_tripod_s1_prompt(**kwargs)
    if format_mode == "tripod":
        return build_tripod_s1_prompt(**kwargs)
    return build_walking_selfie_s1_prompt(**kwargs)


def _strip_conflicting_format_declarations(text: str, *, format_mode: str) -> str:
    """Remove duplicate walking/tripod format openers when rebuilding S2+ lean prompts."""
    out = (text or "").strip()
    if not out:
        return out
    patterns = (
        r"Vertical 9:16 walking selfie video filmed on an iPhone[^.]*\.\s*",
        r"Vertical 9:16 seated selfie video filmed on an iPhone[^.]*\.\s*",
        r"Vertical 9:16 seated desk demo video filmed on an iPhone[^.]*\.\s*",
        r"starting from a low-angle shot then rising up[^.]*\.\s*",
    )
    for pat in patterns:
        out = re.sub(pat, "", out, flags=re.I)
    if format_mode in ("tripod", "b2b"):
        out = re.sub(
            r"Vertical 9:16 walking selfie video[^.]*\.\s*",
            "",
            out,
            flags=re.I,
        )
    else:
        out = re.sub(
            r"Vertical 9:16 seated[^.]*tripod[^.]*\.\s*",
            "",
            out,
            flags=re.I,
        )
    return re.sub(r"\s{2,}", " ", out).strip()


def build_s2_continuation_prompt(
    section: dict,
    *,
    segment_index: int,
    total_segments: int,
    total_seconds: int,
    s1_section: dict | None = None,
    format_mode: str = "walking",
    continuation_mode: str | None = None,
) -> str:
    """
    Lean SKILL v3 continuation prompt for segments 2+ (Rule 7, 13, 15).
    Uses S1 actuals in continuation_block — never appends full LLM essay prose.
    """
    s1_ctx = extract_s1_continuity(s1_section)
    cont_fmt = "tripod" if format_mode in ("tripod", "b2b") else "walking"
    seg = segment_index + 1

    if continuation_mode == "podcast_lean":
        block = PODCAST_LEAN_CONTINUATION_PREFIX.format(seg=seg, total=total_segments)
        cont_opening = (
            "Vertical 9:16 podcast clip video filmed on an iPhone propped on a small tripod "
            "beside the podcast mic, NOT a professional camera — the iPhone's front-facing selfie "
            "camera is the only active lens, static throughout, no walking, no camera rise, "
            "no lens change, no phasing, no zoom."
        )
        lean_trust = ""
        voice_opener = VOICE_DIRECTION_OPENER_TRIPOD
        lean_guard = LEAN_REALISM_GUARDRAILS_TRIPOD
        final = FINAL_SPEC_TRIPOD
    else:
        block = continuation_block(
            segment_index,
            total_segments,
            total_seconds,
            s1_context=s1_ctx,
            format_mode=cont_fmt,
        )
        cont_opening = (
            TRIPOD_CONTINUATION_OPENING
            if cont_fmt == "tripod"
            else EYE_LEVEL_OPENING
        )
        lean_trust = LEAN_CONTINUATION_TRUST
        voice_opener = (
            VOICE_DIRECTION_OPENER_TRIPOD
            if cont_fmt == "tripod"
            else VOICE_DIRECTION_OPENER
        )
        lean_guard = (
            LEAN_REALISM_GUARDRAILS_TRIPOD
            if cont_fmt == "tripod"
            else LEAN_REALISM_GUARDRAILS_WALKING
        )
        final = FINAL_SPEC_TRIPOD if cont_fmt == "tripod" else FINAL_SPEC_WALKING

    dialogue = _dialogue_block_from_section(section)
    if dialogue and not dialogue.strip().startswith('"') and '"' not in dialogue[:80]:
        script = (section.get("script") or "").strip()
        if script:
            lines = [ln.strip() for ln in script.splitlines() if ln.strip()]
            dialogue = " ".join(
                ln if ln.startswith('"') else f'"{ln}"' for ln in lines[:8]
            )

    persona = (
        section.get("persona_voice")
        or "same warm best-friend-on-FaceTime persona and mic proximity dynamics from segment 1"
    )
    per_line = section.get("per_line_delivery") or ""
    delivery = section.get("delivery_energy") or "the same energy as segment 1"
    voice_block = _voice_direction_block(
        opener=voice_opener,
        persona_voice=persona,
        per_line_delivery=per_line,
        pacing="Pacing continues conversational and rapid-fire like she's mid-rant.",
    )

    product_note = ""
    product = (section.get("product_name") or s1_ctx.get("product_name") or "").strip()
    if product:
        product_note = (
            f"When she lifts or shows {product}, match the exact product shape, color, and "
            f"packaging from @image_2 — never a different headphone model or colorway. "
        )

    body = (
        f"{_prompt_lead_with_avatar()} "
        f"{block} "
        f"{cont_opening} "
        f"{lean_trust}"
        f"The clip opens with @image_1 continuing from the @video_1 reference — "
        f"she looks directly into the camera with {delivery} and says, {dialogue} "
        f"{product_note}"
        f"{voice_block} "
        f"Lighting and setting carry forward from the reference video exactly — do not "
        f"re-render or modify any visual element from the reference. "
        f"{lean_guard}"
        f"{SINGLE_TAKE_GUARDRAIL}. "
        f"Preserve exact photorealistic features and exact continuity from the reference video. "
        f"{final}"
    )
    return sanitize_tts_breakers(enforce_action_stack_lockout(body))


def skill_v3_compliance_issues(
    text: str,
    *,
    format_mode: str = "walking",
    segment_index: int = 0,
) -> list[str]:
    """Return every missing SKILL v3 requirement (empty list = fully compliant)."""
    issues: list[str] = []
    t = (text or "").lower()
    if not t.strip():
        return ["empty motion prompt"]

    if t.count(LEAD_POSITION_BIAS.lower().rstrip(".")) > 1:
        issues.append("duplicate UGC lead phrase (Rule 17 anti-duplication)")
    if t.count("realism guardrails:") != 1:
        issues.append("must have exactly one Realism guardrails block")
    if HAND_ACTION_RE.findall(text) and len(HAND_ACTION_RE.findall(text)) > 6:
        issues.append("possible Rule 62 action-stack overload")
    for pattern, _ in TTS_BREAKER_REPLACEMENTS:
        if re.search(pattern, text, re.I):
            issues.append("TTS-breaker word still present (Rule 9)")
    if HAIR_TOUCH_BANNED_RE.search(text) and format_mode == "walking":
        issues.append("hair-touch cue in walking format (Rule 58)")

    if segment_index <= 0:
        for label, marker in SKILL_V3_S1_MARKERS:
            if marker not in t:
                issues.append(f"missing {label}")
        fmt_markers = (
            SKILL_V3_HYBRID_MARKERS
            if format_mode == "walking_to_tripod"
            else SKILL_V3_TRIPOD_MARKERS
            if format_mode in ("tripod", "b2b")
            else SKILL_V3_WALKING_MARKERS
        )
        for label, marker in fmt_markers:
            if marker not in t:
                issues.append(f"missing {label}")
        if format_mode == "walking" and t.count("outstretched arm") < 3:
            issues.append("Rule 44 arm-visibility under-repeated (need 3+ mentions)")
    else:
        if "this is segment" not in t or "@video_1" not in t:
            issues.append("missing multi-segment continuation block (Rule 7)")
        if segment_index > 0 and "low-angle opening" in t and format_mode == "walking":
            issues.append("S2+ must not reopen low-angle (Rule 10)")

    return issues


def validate_motion_prompt(
    text: str,
    *,
    format_mode: str = "walking",
    segment_index: int = 0,
) -> list[str]:
    """Return SKILL v3 validation warnings (non-fatal)."""
    return skill_v3_compliance_issues(
        text, format_mode=format_mode, segment_index=segment_index
    )


def _guardrails_format_mode(format_mode: str) -> str:
    """Map b2b / hybrid → tripod for shared seated guardrails where needed."""
    if format_mode == "b2b":
        return "tripod"
    if format_mode == "walking_to_tripod":
        return "walking_to_tripod"
    return format_mode


def _format_mode_from_style(style: dict | None) -> str:
    if not style:
        return "walking"
    if style.get("format_mode"):
        return str(style["format_mode"])
    mode = (style.get("continuation_mode") or "walking_selfie_full").strip().lower()
    override = (style.get("format_override") or "").strip().lower()
    if override == "user_format":
        return str(style.get("format_mode") or "walking")
    if override == "b2b_desk":
        return "b2b"
    if override in ("walking_to_tripod_hybrid", "walking_to_tripod"):
        return "walking_to_tripod"
    if override in ("tripod_seated", "seated_desk", "grwm") or "tripod" in mode:
        return "tripod"
    return "walking"


def continuation_block(
    segment_index: int,
    total_segments: int,
    total_seconds: int,
    *,
    s1_context: dict[str, str] | None = None,
    format_mode: str = "walking",
) -> str:
    """SKILL v3 continuation block — uses S1 actual values, not Baseline 3 defaults."""
    seg = segment_index + 1
    s1 = s1_context or {}
    hairstyle = s1.get("hairstyle") or "same hairstyle as segment 1 with identical flyaway placement"
    wardrobe = s1.get("wardrobe") or "same wardrobe as segment 1 with identical fabric folds"
    jewelry = s1.get("jewelry") or "same jewelry as segment 1 in identical positions"
    face_imp = (
        s1.get("face_imperfection")
        or "same persona-locked face imperfection as segment 1 in identical position"
    )
    iris = s1.get("iris_color") or "same iris color as segment 1"
    held = s1.get("held_object") or "same object held in the same hand at the same height as segment 1"
    setting = s1.get("setting") or "same setting as segment 1 with every object in its previous position"
    light = s1.get("light_source") or "same window light source from the same direction as segment 1"
    a1 = s1.get("ambient_sound_1") or "faint distant outdoor sound through the window"
    a2 = s1.get("ambient_sound_2") or "soft hum of an air vent or appliance"
    a3 = s1.get("ambient_sound_3") or (
        "soft shift of her body weight in the chair"
        if format_mode in ("tripod", "b2b")
        else "material-specific footstep matched to the floor from segment 1"
    )
    a4 = s1.get("ambient_sound_4") or "fabric rustle matched to garment from segment 1"

    if format_mode in ("tripod", "b2b"):
        camera_line = (
            "same static tripod framing locked at face level (NO low-angle opening, NO camera rise, "
            "NO phone lift — the tripod framing continues from the previous segment's final frame "
            "and stays locked for the full duration per Rule 10), "
        )
    else:
        camera_line = (
            "same camera framing height at normal eye-level (NO low-angle opening, NO camera rise, "
            "NO phone lift — the phone is already at face level continuing from the previous "
            "segment's final frame and stays at that exact height for the full duration per Rule 10), "
            "same handheld bounce rhythm with the same persistent phone-hand micro-tremor layered "
            "underneath, "
        )

    return (
        f"This is segment {seg} of {total_segments} of a continuous stitched "
        f"{total_seconds}-second video — it directly continues from the previous segment's "
        f"final clip which is attached as the @video_1 reference. The @image_1 avatar reference "
        f"and the @video_1 final-frame reference describe the SAME person — do not average between "
        f"any other reference. Maintain exact visual continuity with the previous segment's final "
        f"frame: same exact avatar face and skin texture matching @image_1 + @video_1, same "
        f"{hairstyle} with identical anti-slick hair texture, same {wardrobe}, same {jewelry}, "
        f"same {face_imp}, same {iris} iris with identical radial striations and limbal ring, "
        f"same lip texture with vertical micro-lines and the same asymmetric corner, same eye "
        f"tear film moisture sheen, same phone screen reflection rectangular glow in her pupils, "
        f"same {held}, same {setting}, same single {light} with the same shadow placement on the "
        f"same side of her face and the same skin oil highlight pattern, same color temperature, "
        f"{camera_line}"
        f"same pose continuity picking up exactly where the previous segment ended. The avatar "
        f"should not change face, age, hair, makeup, jewelry, wardrobe, lighting, setting, face "
        f"imperfection position, iris color, lip texture, held object, or any visual detail between "
        f"segments — this segment looks like a direct continuation of the previous clip, not a new "
        f"shoot. Pose, expression, and direction pick up from the previous segment's final frame. "
        f"All four ambient sound sources from segment 1 continue identically: {a1}, {a2}, {a3}, {a4}. "
        f"Voice direction continues the same persona-specific tone and mic proximity dynamics from "
        f"segment 1."
    )


def _render_guardrails_walking(ctx: dict[str, str]) -> str:
    held = (ctx.get("held_object") or "").strip()
    held_prefix = ""
    if held:
        held_prefix = (
            f"she holds {held} in her free hand at chest level throughout the entire clip, "
            f"the object stays consistent the entire duration, never teleports, never switches "
            f"to a different object, "
        )
    return held_prefix + REALISM_GUARDRAILS_WALKING.format(
        iris_color=ctx.get("iris_color") or DEFAULT_IRIS_COLOR,
        face_imperfection=ctx.get("face_imperfection")
        or "a small natural beauty mark just below her left jawline",
        setting=ctx.get("setting") or "the room",
        ambient_1=ctx.get("ambient_sound_1") or "faint distant outdoor traffic through the closed window",
        ambient_2=ctx.get("ambient_sound_2") or "soft hum of an air vent in the ceiling",
        ambient_3=ctx.get("ambient_sound_3")
        or "soft tap of her feet on the floor with occasional faint creak from the floorboards",
        ambient_4=ctx.get("ambient_sound_4")
        or "faint rustle of her clothing fabric as her phone-holding arm moves",
        single_take=SINGLE_TAKE_GUARDRAIL + ", ",
    )


def _render_guardrails_tripod(ctx: dict[str, str]) -> str:
    grip = _resolve_tripod_grip_clause(ctx)
    return REALISM_GUARDRAILS_TRIPOD.format(
        two_handed_action=ctx.get("two_handed_action") or "natural two-handed interaction at the desk",
        grip_clause=grip + ", ",
        single_take=SINGLE_TAKE_GUARDRAIL + ", ",
        iris_color=ctx.get("iris_color") or DEFAULT_IRIS_COLOR,
        face_imperfection=ctx.get("face_imperfection")
        or "a small natural beauty mark just below her left jawline",
        setting=ctx.get("setting") or "the room",
        ambient_1=ctx.get("ambient_sound_1") or "faint distant outdoor traffic through the closed window",
        ambient_2=ctx.get("ambient_sound_2") or "soft hum of an air vent in the ceiling",
        ambient_3=ctx.get("ambient_sound_3") or "soft shift of her body weight in the chair",
        ambient_4=ctx.get("ambient_sound_4")
        or "faint rustle of her clothing fabric as she moves at the desk",
    )


def _render_guardrails_hybrid(ctx: dict[str, str]) -> str:
    grip = _resolve_tripod_grip_clause(ctx)
    return REALISM_GUARDRAILS_HYBRID.format(
        two_handed_action=ctx.get("two_handed_action")
        or "picking up the product from the desk with both hands",
        grip_clause=grip + ", ",
        single_take=SINGLE_TAKE_GUARDRAIL + ", ",
        iris_color=ctx.get("iris_color") or DEFAULT_IRIS_COLOR,
        face_imperfection=ctx.get("face_imperfection")
        or "a small natural beauty mark just below her left jawline",
        setting=ctx.get("setting") or "the room",
        ambient_1=ctx.get("ambient_sound_1") or "faint distant outdoor traffic through the closed window",
        ambient_2=ctx.get("ambient_sound_2") or "soft hum of an air vent in the ceiling",
        ambient_3=ctx.get("ambient_sound_3")
        or "soft padding of her feet on the hardwood followed by a faint chair creak as she settles at the desk",
        ambient_4=ctx.get("ambient_sound_4")
        or "faint rustle of her clothing fabric as her phone-holding arm moves during the walking phase",
    )


def is_full_seedance_prompt(text: str, *, format_mode: str = "walking") -> bool:
    """True only when every mandatory SKILL v3 S1 marker is present."""
    return len(skill_v3_compliance_issues(text, format_mode=format_mode, segment_index=0)) == 0


def _has_continuation_block(text: str) -> bool:
    t = (text or "").lower()
    return "this is segment" in t and "@video_1" in t


def _has_format_continuation_opening(text: str, format_mode: str) -> bool:
    """True when the segment-specific camera continuation opener is already present."""
    t = (text or "").lower()
    if format_mode == "tripod":
        return "stays locked at face level from start to finish" in t
    return "stays at a normal eye-level selfie angle from start to finish" in t


def _has_guardrails(text: str) -> bool:
    return "realism guardrails:" in (text or "").lower()


def _has_no_bgm(text: str) -> bool:
    t = (text or "").lower()
    return "no background music" in t or "no music" in t or "no soundtrack" in t


def _has_single_take_lockout(text: str) -> bool:
    return "single continuous unedited take" in (text or "").lower()


def ensure_lead_bias_once(text: str) -> str:
    """Rule 17 + anti-duplication: lead phrase appears exactly once at top."""
    out = (text or "").strip()
    if not out:
        return out
    lead_lower = LEAD_POSITION_BIAS.lower()
    count = out.lower().count(lead_lower)
    if count == 0:
        return f"{LEAD_POSITION_BIAS} {out}"
    if count > 1:
        first = out.lower().find(lead_lower)
        rest = out[first + len(LEAD_POSITION_BIAS) :]
        while lead_lower in rest.lower():
            idx = rest.lower().find(lead_lower)
            rest = rest[:idx] + rest[idx + len(LEAD_POSITION_BIAS) :]
        out = f"{LEAD_POSITION_BIAS}{rest}".strip()
    return out


def apply_skill_v3_postprocess(text: str, format_mode: str) -> str:
    """Rules 9, 58, 62 + lead dedup applied to finalized motion prompts."""
    out = ensure_lead_bias_once(text)
    out = sanitize_tts_breakers(out)
    out = enforce_action_stack_lockout(out)
    if format_mode == "walking":
        out = strip_hair_touch_cues(out)
    return out


def ensure_guardrails(
    text: str,
    *,
    format_mode: str = "walking",
    continuity_ctx: dict[str, str] | None = None,
) -> str:
    ctx = continuity_ctx or {}
    guard_mode = _guardrails_format_mode(format_mode)
    out = ensure_lead_bias_once(text)
    if is_full_seedance_prompt(out):
        return apply_skill_v3_postprocess(out, format_mode)
    if not _has_guardrails(out):
        if guard_mode == "walking_to_tripod":
            block = _render_guardrails_hybrid(ctx)
        elif guard_mode == "tripod":
            block = _render_guardrails_tripod(ctx)
        else:
            block = _render_guardrails_walking(ctx)
        out = f"{out} {block}".strip()
    elif not _has_no_bgm(out):
        out = out.replace(
            "Realism guardrails:",
            "Realism guardrails: no music, no soundtrack, no instrumental score, "
            "no auto-generated music — ",
            1,
        )
    if not _has_single_take_lockout(out):
        out = f"{out} {SINGLE_TAKE_GUARDRAIL}.".strip()
    if guard_mode == "walking_to_tripod":
        final = FINAL_SPEC_HYBRID
    elif guard_mode == "tripod":
        final = FINAL_SPEC_TRIPOD
    else:
        final = FINAL_SPEC_WALKING
    if "preserve exact photorealistic" not in out.lower():
        out = f"{out} {final}".strip()
    return apply_skill_v3_postprocess(out, format_mode)


def build_walking_selfie_s1_prompt(
    *,
    setting: str,
    wardrobe: str,
    opening_expression: str,
    delivery_energy: str,
    dialogue_block: str,
    persona_voice: str,
    per_line_delivery: str,
    lighting: str | None = None,
    setting_objects: str = "",
    expression_arc: str | None = None,
    walk_direction: str = "through the space",
    held_object: str = "a tall glass of iced coffee with visible condensation in her free hand at chest level",
    iris_color: str = DEFAULT_IRIS_COLOR,
    face_imperfection: str = "a small natural beauty mark just below her left jawline",
    environmental_life: str | None = None,
    include_avatar_identity: bool = True,
) -> str:
    """Assemble a Segment-1 walking selfie prompt matching MODERN BASELINE 3."""
    wardrobe = with_anti_slick_hair(wardrobe)
    lighting_block = lighting or build_lighting_block()
    setting_details = build_setting_details_block(
        setting_objects=setting_objects or "cozy lived-in room details with 5–10 specific props",
        environmental_life=environmental_life,
    )
    expr = build_expression_arc_block(
        expression_arc or "starts curious, builds excited, ends confident"
    )
    ctx = {
        "setting": setting,
        "iris_color": iris_color,
        "face_imperfection": face_imperfection,
        "held_object": held_object,
        "ambient_sound_1": "",
        "ambient_sound_2": "",
        "ambient_sound_3": "",
        "ambient_sound_4": "",
    }
    voice_block = _voice_direction_block(
        opener=VOICE_DIRECTION_OPENER,
        persona_voice=persona_voice,
        per_line_delivery=per_line_delivery,
    )
    body = (
        f"{_prompt_lead_with_avatar(include_avatar_identity=include_avatar_identity)} "
        f"{ARM_VISIBILITY_OPENING} Starting from a low-angle shot then rising up as she lifts "
        f"the phone — {CAMERA_CONTINUITY_CLAUSE}. "
        f"The clip opens with @image_1 captured from this low upward selfie angle in {setting} — "
        f"phone tilted up at her from waist level with her own outstretched arm visibly extending "
        f"toward the camera and a sliver of her own hand and wrist visible at the bottom edge of "
        f"the frame, catching her looking down into the lens with {opening_expression}, "
        f"{wardrobe}, {face_imperfection}, detailed iris texture with visible thin radial "
        f"striations and tiny natural color flecks across her {iris_color} irises, holding "
        f"{held_object}, the object stays consistent the entire duration, never teleports. "
        f"She lifts the phone up to a normal selfie angle with her arm still visibly extended "
        f"toward the camera as she starts walking slowly {walk_direction} with {WALKING_MOTION}. "
        f"The camera follows her face as she moves, slight natural handheld bounce. "
        f"She looks directly into the camera with {delivery_energy} and says, {dialogue_block} "
        f"{voice_block} "
        f"Lighting: {lighting_block} "
        f"Setting: {setting}. {setting_details} "
        f"Expression {expr}. "
        f"{_render_guardrails_walking(ctx)} "
        f"{FINAL_SPEC_WALKING}"
    )
    return sanitize_tts_breakers(strip_hair_touch_cues(enforce_action_stack_lockout(body)))


def build_tripod_s1_prompt(
    *,
    setting: str,
    wardrobe: str,
    opening_expression: str,
    delivery_energy: str,
    dialogue_block: str,
    persona_voice: str,
    per_line_delivery: str,
    lighting: str | None = None,
    setting_objects: str = "",
    expression_arc: str | None = None,
    two_handed_action: str = "eating from a container and gesturing naturally",
    seated_at: str = "desk",
    held_object: str = "a clear plastic container at chest level",
    hand_object_arrangement: str | None = None,
    grip_description: str | None = None,
    product_name: str | None = None,
    iris_color: str = DEFAULT_IRIS_COLOR,
    face_imperfection: str = "a small natural beauty mark just below her left jawline",
    ambient_sound_1: str | None = None,
    ambient_sound_2: str | None = None,
    ambient_sound_3: str = "soft shift of her body weight in the chair",
    ambient_sound_4: str | None = None,
    environmental_life: str | None = None,
    include_avatar_identity: bool = True,
) -> str:
    """Assemble a Segment-1 tripod seated prompt (Rule 61 canonical 14-component block)."""
    wardrobe = with_anti_slick_hair(wardrobe)
    ctx = {
        "setting": setting,
        "iris_color": iris_color,
        "face_imperfection": face_imperfection,
        "two_handed_action": two_handed_action,
        "grip_description": grip_description or "",
        "held_object": held_object,
        "product_name": product_name or "",
        "ambient_sound_1": ambient_sound_1 or "",
        "ambient_sound_2": ambient_sound_2 or "",
        "ambient_sound_3": ambient_sound_3,
        "ambient_sound_4": ambient_sound_4 or "",
    }
    grip = _resolve_tripod_grip_clause(ctx)
    hands_desc = hand_object_arrangement or (
        f"both hands free at chest/desk level, {held_object} resting on the desk within easy reach"
    )
    cam = TRIPOD_CAMERA_CONTINUITY.format(
        two_handed_action=two_handed_action,
        grip_clause=grip + ". ",
    )
    lighting_block = lighting or build_lighting_block()
    setting_details = build_setting_details_block(
        setting_objects=setting_objects or "desk-level props with lived-in imperfections",
        environmental_life=environmental_life,
    )
    expr = build_expression_arc_block(
        expression_arc or "starts curious, builds engaged, ends confident"
    )
    voice_block = _voice_direction_block(
        opener=VOICE_DIRECTION_OPENER_TRIPOD,
        persona_voice=persona_voice,
        per_line_delivery=per_line_delivery,
    )
    body = (
        f"{_prompt_lead_with_avatar(include_avatar_identity=include_avatar_identity)} "
        f"{TRIPOD_FORMAT_OPENING.format(two_handed_action=two_handed_action)} "
        f"{cam} "
        f"The clip opens with @image_1 framed at face level from her tripod-mounted iPhone — "
        f"she sits at her {seated_at} in {setting} with both hands free, the iPhone propped on a "
        f"small tabletop tripod just in front of her with no outstretched arm visible, catching "
        f"her looking directly into the lens with {opening_expression}, {wardrobe}, "
        f"{face_imperfection}, detailed iris texture with visible thin radial striations and tiny "
        f"natural color flecks across her {iris_color} irises, a slightly darker limbal ring "
        f"around the iris edge, no flat painted-on iris color, subtle natural tear film moisture "
        f"sheen on her eyes catching the window light with tiny wet highlights at the corners and "
        f"along the lower eyelid waterline, a faint rectangular pale glow of the phone screen "
        f"subtly reflected in her pupils as she looks at the lens, natural lip texture with "
        f"visible vertical micro-lines across the surface of both lips, faint subtle dryness lines "
        f"on the lower lip, slight natural asymmetry between the two lips with one corner "
        f"slightly higher than the other, no smoothed glass-lip rendering, no painted-on lip "
        f"surface, her neck and visible hands share the same realistic skin texture and tone as "
        f"her face with faint visible veins on the back of her hands and subtle knuckle wrinkles "
        f"and natural skin tone continuity from face to neck to collarbone area. "
        f"Her hands are positioned naturally at chest/desk level — {hands_desc}. "
        f"She looks directly into the camera with {delivery_energy} and says, {dialogue_block} "
        f"{voice_block} "
        f"Lighting: {lighting_block} "
        f"Setting: {setting}. {setting_details} "
        f"Expression {expr}. "
        f"{_render_guardrails_tripod(ctx)} "
        f"{FINAL_SPEC_TRIPOD}"
    )
    return sanitize_tts_breakers(enforce_action_stack_lockout(body))


def build_walking_to_tripod_s1_prompt(
    *,
    setting: str,
    wardrobe: str,
    opening_expression: str,
    delivery_energy: str,
    dialogue_block: str,
    persona_voice: str,
    per_line_delivery: str,
    lighting: str | None = None,
    setting_objects: str = "",
    expression_arc: str | None = None,
    walk_direction: str = "toward her desk",
    seated_at: str = "small wooden desk",
    two_handed_action: str = "picking up the product from the desk with both hands and lifting it into frame",
    product_on_desk: str = "the product sitting on the wooden desk",
    product_name: str | None = None,
    grip_description: str | None = None,
    iris_color: str = DEFAULT_IRIS_COLOR,
    face_imperfection: str = "a small natural beauty mark just below her left jawline",
    ambient_sound_1: str | None = None,
    ambient_sound_2: str | None = None,
    ambient_sound_3: str | None = None,
    ambient_sound_4: str | None = None,
    environmental_life: str | None = None,
    include_avatar_identity: bool = True,
) -> str:
    """Assemble Segment-1 walking-to-tripod hybrid prompt (Rule 65)."""
    wardrobe = with_anti_slick_hair(wardrobe)
    ctx = {
        "setting": setting,
        "iris_color": iris_color,
        "face_imperfection": face_imperfection,
        "two_handed_action": two_handed_action,
        "grip_description": grip_description or "",
        "product_name": product_name or "",
        "ambient_sound_1": ambient_sound_1 or "",
        "ambient_sound_2": ambient_sound_2 or "",
        "ambient_sound_3": ambient_sound_3 or "",
        "ambient_sound_4": ambient_sound_4 or "",
    }
    grip = _resolve_tripod_grip_clause(ctx)
    hybrid_cam = HYBRID_CAMERA_CONTINUITY.format(
        walking_motion=WALKING_MOTION,
        two_handed_action=two_handed_action,
    )
    lighting_block = lighting or build_lighting_block()
    setting_details = build_setting_details_block(
        setting_objects=setting_objects or DEFAULT_TRIPOD_SETTING_OBJECTS,
        environmental_life=environmental_life,
    )
    expr = build_expression_arc_block(
        expression_arc or "starts curious while walking, builds excited at the desk reveal, ends confident"
    )
    voice_block = _voice_direction_block(
        opener=VOICE_DIRECTION_OPENER,
        persona_voice=persona_voice,
        per_line_delivery=per_line_delivery,
    )
    body = (
        f"{_prompt_lead_with_avatar(include_avatar_identity=include_avatar_identity)} "
        f"{HYBRID_FORMAT_DECLARATION.format(two_handed_action=two_handed_action)} "
        f"Starting from a low-angle shot then rising up as she lifts the phone — {hybrid_cam}. "
        f"The clip opens with @image_1 captured from a low upward selfie angle in {setting} — "
        f"phone tilted up at her from waist level with her own outstretched arm visibly extending "
        f"toward the camera and a sliver of her own hand and wrist visible at the bottom edge of "
        f"the frame, catching her looking down into the lens with {opening_expression}, "
        f"{wardrobe}, {face_imperfection}, detailed iris texture with visible thin radial "
        f"striations and tiny natural color flecks across her {iris_color} irises, a slightly "
        f"darker limbal ring around the iris edge, subtle natural tear film moisture sheen, "
        f"a faint rectangular pale glow of the phone screen subtly reflected in her pupils, "
        f"natural lip texture with visible vertical micro-lines. Her free left hand starts empty "
        f"at her side just below the frame edge with fingers loose and relaxed — no held object "
        f"during the walking phase, no second phone, the only filming iPhone in her outstretched "
        f"right arm. {product_on_desk} is visible ahead on the {seated_at} as she walks toward it. "
        f"She walks slowly {walk_direction} with the first dialogue lines while holding the phone "
        f"in her outstretched arm, then on arrival at the {seated_at} she lowers her arm in a smooth "
        f"natural motion and sets the iPhone into a small tabletop tripod pre-positioned on the desk, "
        f"then both hands free to {two_handed_action} for the remaining dialogue. "
        f"She looks directly into the camera with {delivery_energy} and says, {dialogue_block} "
        f"{voice_block} "
        f"Lighting: {lighting_block} "
        f"Setting: {setting}. {setting_details} "
        f"Expression {expr}. "
        f"{_render_guardrails_hybrid(ctx)} "
        f"{FINAL_SPEC_HYBRID}"
    )
    return sanitize_tts_breakers(strip_hair_touch_cues(enforce_action_stack_lockout(body)))


def build_b2b_desk_s1_prompt(
    *,
    setting: str = "a sunlit home office at her desk",
    wardrobe: str = "casual fitted top, natural hair",
    opening_expression: str = "a warm engaged smile",
    delivery_energy: str = "calm confident demo energy",
    dialogue_block: str = '"Okay so watch this."',
    persona_voice: str = "articulate SaaS creator voice talking to a friend on FaceTime",
    per_line_delivery: str = "",
    lighting: str | None = None,
    setting_objects: str = "",
    expression_arc: str | None = None,
    screen_ui_shape: str | None = None,
    product_gesture: str = "she points at a specific row on the laptop screen with her index finger",
    iris_color: str = DEFAULT_IRIS_COLOR,
    face_imperfection: str = "a small natural beauty mark just below her left jawline",
    environmental_life: str | None = None,
    include_avatar_identity: bool = True,
) -> str:
    """Rule 11 B2B seated desk demo — face + laptop screen, tripod 3/4 angle."""
    wardrobe = with_anti_slick_hair(wardrobe)
    ui = screen_ui_shape or B2B_SCREEN_UI_SHAPE
    ctx = {
        "setting": setting,
        "iris_color": iris_color,
        "face_imperfection": face_imperfection,
        "two_handed_action": "gesturing at the laptop screen with her finger and thumb",
        "grip_description": "",
        "held_object": "her open laptop on the desk",
        "ambient_sound_3": "soft shift of her body weight in the chair",
    }
    setting_details = build_setting_details_block(
        setting_objects=setting_objects
        or (
            "wooden desk with an open laptop, a closed notebook with a coffee ring stain, "
            "a small lamp turned off, dog-eared books, a plant on the windowsill with one "
            "slightly browning leaf"
        ),
        environmental_life=environmental_life,
    )
    expr = build_expression_arc_block(
        expression_arc or "starts focused, builds enthusiastic, ends confident"
    )
    voice_block = _voice_direction_block(
        opener=VOICE_DIRECTION_OPENER_TRIPOD,
        persona_voice=persona_voice,
        per_line_delivery=per_line_delivery,
    )
    body = (
        f"{_prompt_lead_with_avatar(include_avatar_identity=include_avatar_identity)} "
        f"{B2B_FORMAT_OPENING} {B2B_CAMERA_CONTINUITY} "
        f"The clip opens with @image_1 framed at face level from her tripod-mounted iPhone — "
        f"she sits at her desk in {setting} with {wardrobe}, {face_imperfection}, "
        f"detailed iris texture across her {iris_color} irises, {ui}. "
        f"{product_gesture}, max two hand actions in this beat. "
        f"She looks into the camera with {delivery_energy} and says, {dialogue_block} "
        f"{voice_block} "
        f"Lighting: {lighting or build_lighting_block()} "
        f"Setting: {setting}. {setting_details} "
        f"Expression {expr}. "
        f"{_render_guardrails_tripod(ctx)} "
        f"{FINAL_SPEC_TRIPOD}"
    )
    return sanitize_tts_breakers(enforce_action_stack_lockout(body))


def finalize_section_prompt(
    motion_prompt: str,
    *,
    segment_index: int,
    total_segments: int,
    total_seconds: int,
    seedance_style_id: str | None = None,
    continuation_mode: str | None = None,
    s1_section: dict | None = None,
) -> str:
    """Post-process LLM or template motion_prompt for Seedance multi-clip rules."""
    style = resolve_seedance_style(
        seedance_style_id,
        num_sections=total_segments,
        duration_s=total_seconds,
    )
    mode = continuation_mode or style.get("continuation_mode", "walking_selfie_full")
    format_mode = _format_mode_from_style(style)
    cont_format = (
        "tripod" if format_mode in ("tripod", "b2b", "walking_to_tripod") else "walking"
    )
    s1_ctx = extract_s1_continuity(s1_section)
    text = (motion_prompt or "").strip()
    if not text:
        return text

    if segment_index <= 0 or total_segments <= 1:
        return ensure_guardrails(text, format_mode=format_mode, continuity_ctx=s1_ctx)

    if mode == "podcast_lean":
        if not _has_continuation_block(text):
            lean = PODCAST_LEAN_CONTINUATION_PREFIX.format(
                seg=segment_index + 1,
                total=total_segments,
            )
            text = f"{lean}\n\n{text}"
        return ensure_guardrails(text, format_mode="tripod", continuity_ctx=s1_ctx)

    continuation_opening = (
        TRIPOD_CONTINUATION_OPENING if cont_format == "tripod" else EYE_LEVEL_OPENING
    )

    if not _has_continuation_block(text):
        block = continuation_block(
            segment_index,
            total_segments,
            total_seconds,
            s1_context=s1_ctx,
            format_mode=cont_format,
        )
        text = f"{block}\n\n{text}"

    lower = text.lower()
    if "starting from a low-angle" in lower or "low-angle shot then rising" in lower:
        parts = text.split("\n\n", 1)
        if len(parts) > 1 and parts[0].startswith("This is segment"):
            text = f"{parts[0]}\n\n{continuation_opening}\n\n{parts[1]}"
        else:
            text = (
                f"{continuation_block(segment_index, total_segments, total_seconds, s1_context=s1_ctx, format_mode=cont_format)}\n\n"
                f"{continuation_opening}\n\n{text}"
            )

    if not _has_format_continuation_opening(text, cont_format):
        block_end = text.find("\n\n", text.find("@video_1 reference"))
        insert_at = block_end if block_end > 0 else text.find("Vertical 9:16")
        if insert_at > 0:
            text = f"{text[:insert_at]}\n\n{continuation_opening}{text[insert_at:]}"
        else:
            text = (
                f"{continuation_block(segment_index, total_segments, total_seconds, s1_context=s1_ctx, format_mode=cont_format)}\n\n"
                f"{continuation_opening}\n\n{text}"
            )

    return ensure_guardrails(text, format_mode=format_mode, continuity_ctx=s1_ctx)


def seedance_plan_system_addon(
    *,
    seedance_style_id: str | None,
    num_sections: int,
    duration_s: int,
    avatar_style: str | None = None,
) -> str:
    """Extra system prompt text for LLM plan generation (SKILL v3 full checklist)."""
    from seedance_styles import effective_seedance_style_id

    effective_id = effective_seedance_style_id(
        seedance_style_id,
        num_sections=num_sections,
        duration_s=duration_s,
        avatar_style=avatar_style,
    )
    style = resolve_seedance_style(
        effective_id,
        avatar_style=avatar_style,
        num_sections=num_sections,
        duration_s=duration_s,
    )
    clip = style.get("clip_duration_s", 15)
    fmt = _format_mode_from_style(style)
    auto_note = ""
    if effective_id != (seedance_style_id or "").strip() and effective_id == "tripod_seated":
        auto_note = (
            f"AUTO-SELECTED seedance_style_id={effective_id} for {num_sections} segments / "
            f"{duration_s}s (Rule 61 long-form).\n"
        )
    return (
        "\n\n== SEEDANCE 2.0 UGC PROMPT RULES (SKILL v3 — full integration) ==\n"
        f"Style: {style['name']} ({style['ref']}), format_mode={fmt}, id={style['id']}.\n"
        f"Total ~{duration_s}s as {num_sections} segment(s) of up to {clip}s each.\n"
        f"{auto_note}"
        "Every motion_prompt MUST open ONCE with: UGC creator, iPhone handheld, real person on iPhone.\n"
        "Each section motion_prompt MUST be one continuous prose block (no markdown, no bullets).\n"
        "Include realism guardrails, FOUR ambient sounds (Rules 47/52/54), no-music, Rule 63 single-take.\n"
        "Rule 27: setting includes 3 environmental motion sources. Rule 32: skin-oil lighting line.\n"
        "Rule 59: anti-slick hair on every hairstyle. Rule 12: screen UI shapes never 'dashboard/chart'.\n"
        "WALKING: S1 low-angle phone lift + arm-visibility 5x + violent raw walking. One held object max.\n"
        "HYBRID (walking_to_tripod_hybrid, Rule 65): walk talking → set phone in pre-positioned tripod → "
        "two-handed desk product reveal. Free hand EMPTY during walk; product on desk ahead.\n"
        "TRIPOD (tripod_seated / grwm_vanity): tabletop tripod from start, grip-visibility Rule 64, seated ambient 3.\n"
        "B2B (b2b_desk_demo): tripod 3/4 angle, face + laptop, renderable UI list rows, no charts.\n"
        "Rule 62: max 2 hand actions per dialogue beat; ONE eating beat per segment max.\n"
        "Rule 58: no hair-touch cues in walking format.\n"
        "Rule 9: no TTS-breakers (apparently, specifically, particularly, simultaneously, essentially).\n"
        "Segments 2+: embed S1 continuity fields with ACTUAL values — rewrite after S1 if needed (Rule 13).\n"
        "Return JSON sections with: label, script, image_prompt, motion_prompt, duration_s, "
        "segment_role, seedance_style_id, hairstyle, wardrobe, jewelry, face_imperfection, iris_color, "
        "held_object, setting, light_source, ambient_sound_1..4, grip_description, two_handed_action.\n"
    ) + _plan_script_dialogue_addon()


def _plan_script_dialogue_addon() -> str:
    try:
        from seedance_skill_loader import plan_script_dialogue_addon

        return plan_script_dialogue_addon()
    except Exception:
        return ""


def preview_prompt_from_section(
    section: dict,
    *,
    segment_index: int,
    total_segments: int,
    total_seconds: int,
    seedance_style_id: str | None = None,
    s1_section: dict | None = None,
) -> str:
    """Build or finalize a section's Seedance motion prompt for preview/render."""
    style_id = section.get("seedance_style_id") or seedance_style_id
    raw = (section.get("motion_prompt") or "").strip()
    script = (section.get("script") or "").strip()
    from seedance_styles import effective_seedance_style_id

    effective_id = effective_seedance_style_id(
        style_id,
        num_sections=total_segments,
        duration_s=total_seconds,
    )
    style = get_seedance_style(effective_id or style_id) if (effective_id or style_id) else None
    style_id = (style or {}).get("id") or effective_id or style_id
    format_mode = _format_mode_from_style(style)
    s1 = s1_section
    use_custom_format = bool(style and style.get("user_format_id"))

    if style and use_custom_format and not raw:
        from seedance_format_registry import render_format_prompt, section_to_placeholder_values

        fmt = db.get_seedance_user_format(int(style["user_format_id"]))
        if fmt:
            values = section_to_placeholder_values(section)
            raw = render_format_prompt(fmt, values)

    # Segment 1: ALWAYS rebuild through SKILL v3 assembler (never trust raw LLM prose).
    if segment_index <= 0 and not use_custom_format:
        raw = build_s1_motion_from_section(section, format_mode=format_mode)
    elif segment_index > 0 and not use_custom_format:
        mode = style.get("continuation_mode") if style else "walking_selfie_full"
        if segment_index > 0 and mode == "podcast_lean":
            cont_mode = "podcast_lean"
        elif format_mode in ("tripod", "b2b", "walking_to_tripod"):
            cont_mode = "tripod_seated_full"
        else:
            cont_mode = "walking_selfie_full"
        raw = build_s2_continuation_prompt(
            section,
            segment_index=segment_index,
            total_segments=total_segments,
            total_seconds=total_seconds,
            s1_section=s1,
            format_mode=format_mode,
            continuation_mode=cont_mode if segment_index > 0 else None,
        )
    elif not raw and script:
        ctx = {
            "setting": section.get("setting") or "a sunlit room",
            "iris_color": section.get("iris_color") or DEFAULT_IRIS_COLOR,
            "face_imperfection": section.get("face_imperfection")
            or "a small natural beauty mark just below her left jawline",
        }
        if format_mode == "b2b":
            raw = build_b2b_desk_s1_prompt(
                setting=ctx["setting"],
                wardrobe=with_anti_slick_hair(
                    section.get("wardrobe") or "casual fitted top, natural hair"
                ),
                opening_expression=section.get("opening_expression") or "a warm engaged smile",
                delivery_energy=section.get("delivery_energy") or "calm demo energy",
                dialogue_block=f'"{script[:200]}"',
                persona_voice=section.get("persona_voice")
                or "articulate SaaS creator voice",
                per_line_delivery=section.get("per_line_delivery") or "",
                screen_ui_shape=section.get("screen_ui_shape"),
                product_gesture=section.get("product_gesture")
                or "she points at a row on the laptop screen with her index finger",
                iris_color=ctx["iris_color"],
                face_imperfection=ctx["face_imperfection"],
            )
        elif format_mode == "tripod":
            raw = build_tripod_s1_prompt(
                setting=ctx["setting"],
                wardrobe=section.get("wardrobe") or "casual fitted top, natural hair",
                opening_expression=section.get("opening_expression") or "a warm curious smile",
                delivery_energy=section.get("delivery_energy") or "calm conversational energy",
                dialogue_block=f'"{script[:200]}"',
                persona_voice=section.get("persona_voice")
                or "articulate but casual creator voice",
                per_line_delivery=section.get("per_line_delivery") or "",
                lighting=section.get("lighting"),
                setting_objects=section.get("setting_objects") or "cozy room details.",
                environmental_life=section.get("environmental_life"),
                expression_arc=section.get("expression_arc"),
                two_handed_action=section.get("two_handed_action")
                or "gesturing naturally at the desk",
                seated_at=section.get("seated_at") or "desk",
                held_object=section.get("held_object")
                or "a mug at chest level",
                hand_object_arrangement=section.get("hand_object_arrangement"),
                grip_description=section.get("grip_description"),
                iris_color=ctx["iris_color"],
                face_imperfection=ctx["face_imperfection"],
                ambient_sound_3=section.get("ambient_sound_3")
                or "soft shift of her body weight in the chair",
            )
        else:
            raw = build_walking_selfie_s1_prompt(
                setting=ctx["setting"],
                wardrobe=section.get("wardrobe") or "casual fitted top, natural hair",
                opening_expression=section.get("opening_expression") or "a warm curious smile",
                delivery_energy=section.get("delivery_energy") or "excited yapper energy",
                dialogue_block=f'"{script[:200]}"',
                persona_voice=section.get("persona_voice")
                or (
                    "Think real twenty-something creator talking to her best friend on FaceTime — "
                    "articulate but casual creator voice"
                ),
                per_line_delivery=section.get("per_line_delivery") or "",
                lighting=section.get("lighting"),
                setting_objects=section.get("setting_objects") or "cozy room details.",
                environmental_life=section.get("environmental_life"),
                expression_arc=section.get("expression_arc")
                or "starts curious, builds excited, ends confident",
                walk_direction=section.get("walk_direction") or "through the room",
                held_object=section.get("held_object")
                or "a tall glass of iced coffee with visible condensation in her free hand at chest level",
                iris_color=ctx["iris_color"],
                face_imperfection=ctx["face_imperfection"],
            )

    mode = style.get("continuation_mode") if style else "walking_selfie_full"
    if segment_index > 0 and mode == "podcast_lean":
        mode = "podcast_lean"
    elif segment_index > 0:
        mode = (
            "tripod_seated_full"
            if format_mode in ("tripod", "b2b", "walking_to_tripod")
            else "walking_selfie_full"
        )
    if segment_index > 0 and not use_custom_format:
        raw = _strip_conflicting_format_declarations(raw, format_mode=format_mode)

    return finalize_section_prompt(
        raw,
        segment_index=segment_index,
        total_segments=total_segments,
        total_seconds=total_seconds,
        seedance_style_id=style_id,
        continuation_mode=mode if segment_index > 0 else None,
        s1_section=s1,
    )


def apply_skill_v3_motion_to_plan(
    plan: dict,
    *,
    duration_s: int | None = None,
    seedance_style_id: str | None = None,
) -> dict:
    """Rewrite every section motion_prompt through preview/finalize (mandatory SKILL v3)."""
    sections = list(plan.get("sections") or [])
    if not sections:
        return plan
    total = len(sections)
    dur = int(duration_s or plan.get("target_seconds") or 30)
    s1 = sections[0]
    style_id = seedance_style_id or s1.get("seedance_style_id")
    for i, sec in enumerate(sections):
        sec["motion_prompt"] = preview_prompt_from_section(
            sec,
            segment_index=i,
            total_segments=total,
            total_seconds=dur,
            seedance_style_id=sec.get("seedance_style_id") or style_id,
            s1_section=s1 if i > 0 else None,
        )
    plan["sections"] = sections
    return plan


# Back-compat alias used by older imports
REALISM_GUARDRAILS = _render_guardrails_walking({})
