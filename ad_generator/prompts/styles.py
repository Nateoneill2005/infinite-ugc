"""Per-style prompt templates for AI ad video generation.

Each template has slot variables in {curly_braces} that get filled
by the generator with product-specific details.
"""

from enum import Enum


class AdStyle(str, Enum):
    CGI_PRODUCT = "cgi_product"
    MECHANISM_ANIMATION = "mechanism_animation"
    DOCTOR_AVATAR = "doctor_avatar"
    UGC_TESTIMONIAL = "ugc_testimonial"
    VSL_HOOK = "vsl_hook"
    QUIZ_AD = "quiz_ad"
    NATIVE_LONGFORM = "native_longform"
    ADVERTORIAL_HOOK = "advertorial_hook"
    BEFORE_AFTER = "before_after"
    PRODUCT_DEMO = "product_demo"
    LIFESTYLE_MOOD = "lifestyle_mood"


STYLE_TEMPLATES: dict[AdStyle, dict] = {
    # ─────────────────────────────────────────────────────────────────
    # CGI PRODUCT SHOTS
    # Best for: supplements, beauty, tech, energy drinks
    # Model: Seedance 2.0
    # ─────────────────────────────────────────────────────────────────
    AdStyle.CGI_PRODUCT: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "templates": [
            (
                "Cinematic CGI product shot of {product_name}. The {product_form} "
                "floats in center frame against a pure {background_color} background. "
                "Camera slowly orbits 180 degrees around the product. Dramatic studio "
                "lighting from above creates sharp highlights and deep shadows. "
                "Particles of {ingredient_visual} swirl around the product like a "
                "galaxy. Ultra-realistic 3D render. Commercial quality. Shallow depth "
                "of field. Lens flare. 9:16 vertical."
            ),
            (
                "Extreme macro close-up CGI shot. A {product_form} splits open in "
                "ultra slow motion revealing glowing {ingredient_color} contents "
                "inside. Liquid {ingredient_visual} pours out in zero gravity, "
                "forming perfect spheres that float upward. Each sphere contains "
                "microscopic particles that shimmer with light. Pure black "
                "background. Single dramatic rim light from behind. Photorealistic "
                "4K render. Commercial beauty shot. 9:16 vertical."
            ),
            (
                "CGI camera dive — starting from a bird's eye view of {product_name} "
                "on a sleek marble surface, the camera plunges INTO the product at "
                "impossible speed. We pass through the outer shell into the molecular "
                "structure inside — glowing {ingredient_color} molecules connect in "
                "geometric lattice patterns. Camera continues diving deeper until we "
                "see individual atoms pulsing with energy. Science-fiction meets "
                "pharmaceutical commercial. Dramatic volumetric lighting. 9:16."
            ),
            (
                "Satisfying slow-motion CGI. {product_name} drops into perfectly "
                "still water from above. The splash creates a symmetrical crown "
                "formation. As the splash rises, it transforms into {ingredient_visual} "
                "— each droplet becomes a glowing particle of {ingredient_color}. "
                "The particles freeze at their peak then gently fall back down like "
                "snow. Ultra slow 1000fps. Studio lighting. Pure white background. "
                "Product beauty shot. Hyper-realistic. 9:16 vertical."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # MECHANISM ANIMATION
    # Best for: supplements (how it works in body), skincare, health tech
    # Model: Seedance 2.0
    # ─────────────────────────────────────────────────────────────────
    AdStyle.MECHANISM_ANIMATION: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "templates": [
            (
                "Medical animation style. A {product_form} dissolves in the stomach "
                "— camera follows the {ingredient_visual} molecules as they enter "
                "the bloodstream. The molecules glow {ingredient_color} as they "
                "travel through veins toward {target_area}. When they arrive, they "
                "attach to cells and create a visible healing/activation effect — "
                "the cells light up one by one in a cascade. Clean medical "
                "illustration style on dark blue background. Anatomical accuracy. "
                "Smooth camera follow. Educational yet cinematic. 9:16 vertical."
            ),
            (
                "Split-screen animation showing BEFORE and AFTER at cellular level. "
                "Left side: {problem_visual} — damaged/inflamed/depleted cells in "
                "muted grey-red tones. A dividing line sweeps across the frame. "
                "Right side: After {product_name} — healthy vibrant cells glowing "
                "{ingredient_color}, actively regenerating, smooth and plump. "
                "Camera slowly zooms out to reveal this is happening inside "
                "{target_area}. Clean medical animation style. Professional "
                "pharmaceutical commercial look. 9:16 vertical."
            ),
            (
                "Time-lapse animation of {product_name}'s effect on the body over "
                "30 days. Day 1: {ingredient_visual} molecules begin absorbing. "
                "Day 7: visible changes at cellular level — cells becoming more "
                "active, {benefit_visual}. Day 14: the effect spreads throughout "
                "{target_area}. Day 30: full transformation — everything glows "
                "with health and vitality. Counter in corner shows days passing. "
                "Clean infographic animation style. Bright {ingredient_color} "
                "accents. Professional medical explainer. 9:16 vertical."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # DOCTOR AVATAR
    # Best for: supplements, weight loss, skincare, dental, health tech
    # Model: Kling 3.0 (lip sync)
    # ─────────────────────────────────────────────────────────────────
    AdStyle.DOCTOR_AVATAR: {
        "model": "kling",
        "duration": 8,
        "aspect_ratio": "9:16",
        "templates": [
            (
                "[Scene] Clean modern medical office, bookshelves with medical texts "
                "in background, soft natural window light from the left. "
                "[Camera] Medium close-up, slight push-in over 8 seconds. "
                "[Doctor: {doctor_description}, authoritative calm voice]: "
                '"{doctor_script}" '
                "Doctor maintains eye contact with camera, gestures naturally with "
                "right hand for emphasis. Stethoscope around neck. Professional "
                "and trustworthy demeanor. No morphing, stable face, no distorted "
                "hands. 9:16 vertical."
            ),
            (
                "[Scene] Hospital corridor or lab setting, slightly blurred background "
                "with medical equipment visible. Clinical fluorescent lighting. "
                "[Camera] Close-up face shot, static with subtle handheld feel. "
                "[Doctor: {doctor_description}, concerned serious voice]: "
                '"{doctor_script}" '
                "Doctor leans slightly toward camera for emphasis on key point. "
                "Wearing scrubs with hospital ID badge visible. Genuine concern "
                "in expression. No morphing, stable face. 9:16 vertical."
            ),
            (
                "[Scene] Home office setup — bookshelf, desk lamp, casual but "
                "professional. Warm lighting. Feels like a video call. "
                "[Camera] Webcam angle, eye-level, static shot. "
                "[Doctor: {doctor_description}, friendly conversational voice]: "
                '"{doctor_script}" '
                "Doctor speaks directly to camera as if on a personal video call "
                "with a patient. Relaxed but professional. Occasional nod. "
                "Glasses pushed up on forehead. Relatable expert. "
                "No morphing, stable face. 9:16 vertical."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # UGC TESTIMONIAL
    # Best for: all verticals, especially DTC/ecom
    # Model: Kling 3.0 (talking head)
    # ─────────────────────────────────────────────────────────────────
    AdStyle.UGC_TESTIMONIAL: {
        "model": "kling",
        "duration": 8,
        "aspect_ratio": "9:16",
        "templates": [
            (
                "[Scene] {ugc_setting} — natural messy background, phone selfie "
                "angle, slightly too close to face. Ring light reflection in eyes. "
                "[Camera] Selfie POV, static, slightly off-center framing. "
                "[Person: {ugc_person_description}, excited genuine voice]: "
                '"{ugc_script}" '
                "Person holds {product_name} up to camera briefly. Authentic "
                "energy — not scripted-feeling. Jump cut feeling. Natural "
                "imperfections. No morphing, stable face. 9:16 vertical."
            ),
            (
                "[Scene] Kitchen counter or bathroom mirror — everyday domestic "
                "setting. Morning natural light. Slightly messy real-life background. "
                "[Camera] Phone propped up on counter, slight low angle. "
                "[Person: {ugc_person_description}, casual storytelling voice]: "
                '"{ugc_script}" '
                "Person demonstrates using {product_name} while talking. Shows "
                "the product, applies/uses it naturally. Authentic unpolished "
                "energy. Real person vibes. No morphing, stable face. 9:16."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # VSL HOOK
    # Best for: lead gen, high-ticket, supplements
    # Model: Seedance 2.0 or Kling 3.0
    # ─────────────────────────────────────────────────────────────────
    AdStyle.VSL_HOOK: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "templates": [
            (
                "Dramatic reveal shot. Camera starts on extreme close-up of "
                "{hook_visual_element} — mysterious, intriguing. Camera slowly "
                "pulls back to reveal {reveal_context}. Dramatic lighting shift "
                "from dark to bright at the moment of reveal. Cinematic lens "
                "flare. The shot creates an information gap — viewer NEEDS to "
                "know what this is about. Dark moody atmosphere transitioning "
                "to hopeful warm tones. Film grain. 9:16 vertical."
            ),
            (
                "Split-screen before/after transformation. Left side shows "
                "{problem_visual} in desaturated cold tones — struggling, "
                "suffering, frustrated. A light sweep crosses the frame left "
                "to right. Right side reveals {solution_visual} in warm vibrant "
                "colors — thriving, happy, transformed. The contrast is stark "
                "and immediate. Numbers appear: '{stat_claim}'. Bold white text "
                "on screen. Cinematic grading. 9:16 vertical."
            ),
            (
                "Shocking pattern interrupt. Screen flashes {flash_color} for "
                "0.5 seconds. Then cuts to extreme close-up of {shock_element}. "
                "Camera is shaking slightly — urgency and energy. Quick zoom "
                "out to reveal context of {product_context}. Everything happens "
                "fast — 3 visual changes in 5 seconds. Creates adrenaline and "
                "curiosity. Fast-paced editing feel within a single shot. Dark "
                "background, neon accents. 9:16 vertical."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # QUIZ AD
    # Best for: supplements, skincare, health, fitness
    # Model: Seedance 2.0
    # ─────────────────────────────────────────────────────────────────
    AdStyle.QUIZ_AD: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "templates": [
            (
                "Clean UI animation showing a phone screen with a quiz interface. "
                "A finger taps through quiz questions about {quiz_topic}. Each tap "
                "triggers a satisfying micro-animation — buttons pulse, progress "
                "bar fills, checkmarks appear. After 3 questions, the results "
                "screen slides in showing '{quiz_result}' with a personalized "
                "product recommendation. Bright clean design. White background "
                "with {brand_color} accents. Smooth 60fps transitions. 9:16."
            ),
            (
                "Person looking confused at their phone, then curiosity lights "
                "up their face as they scroll through a quiz. Camera over "
                "shoulder shows quiz questions about {quiz_topic} on screen. "
                "Their expression changes to surprise/delight when they see "
                "their personalized results. Natural living room setting. "
                "Warm afternoon lighting. Authentic reaction. The quiz "
                "interface glows with {brand_color} accents. 9:16 vertical."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # NATIVE LONG-FORM (hook clip)
    # Best for: story-driven brands, personal brands
    # Model: Kling 3.0
    # ─────────────────────────────────────────────────────────────────
    AdStyle.NATIVE_LONGFORM: {
        "model": "kling",
        "duration": 10,
        "aspect_ratio": "9:16",
        "templates": [
            (
                "[Scene] {native_setting} — casual real environment. Natural "
                "lighting. Feels like an organic social media post, not an ad. "
                "[Camera] Selfie angle or tripod at eye level, static. "
                "[Person: {native_person_description}, vulnerable honest voice]: "
                '"{native_hook_script}" '
                "Person speaks directly to camera with raw honesty. Slight "
                "nervous energy. This feels like a confession or important "
                "announcement. No polish, no editing tricks. Just a real person "
                "sharing something important. No morphing, stable face. 9:16."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # ADVERTORIAL HOOK
    # Best for: health, finance, info products
    # Model: Seedance 2.0 or Kling 3.0
    # ─────────────────────────────────────────────────────────────────
    AdStyle.ADVERTORIAL_HOOK: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "templates": [
            (
                "News broadcast style. A news desk setup with professional "
                "lighting. 'BREAKING' text graphic slides in from the left in "
                "red. Below it appears: '{headline}'. Camera slowly pushes in "
                "on the headline. Background shows blurred news monitors. "
                "Urgent energy. Professional broadcast quality. Lower-third "
                "graphic bar at bottom. 9:16 vertical."
            ),
            (
                "Documentary-style reveal. Camera pans across a {research_setting} "
                "— lab, office, or study. Scientific papers visible. A hand "
                "points to key data on a chart showing {data_visual}. Camera "
                "zooms in on the chart — the numbers are compelling. Clinical "
                "cool-toned lighting. Feels like an investigative documentary "
                "uncovering hidden information. Slight handheld camera movement "
                "for authenticity. 9:16 vertical."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # BEFORE/AFTER
    # Best for: beauty, fitness, supplements, cleaning products
    # Model: Seedance 2.0
    # ─────────────────────────────────────────────────────────────────
    AdStyle.BEFORE_AFTER: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "templates": [
            (
                "Dramatic before/after reveal. Camera holds on {before_visual} — "
                "dull, damaged, problematic. Desaturated color grading. After 2 "
                "seconds, a clean wipe transition sweeps across frame revealing "
                "{after_visual} — vibrant, healthy, transformed. Colors become "
                "rich and saturated. Same angle, same lighting, same framing — "
                "only the subject has changed. The contrast is undeniable. "
                "Clean studio lighting. 9:16 vertical."
            ),
            (
                "Time-lapse transformation. Starting with {before_visual}, the "
                "camera holds steady as time accelerates. Day counter appears "
                "in corner. Over 5 seconds we watch the transformation happen: "
                "{transformation_description}. By day 30, the result is "
                "{after_visual}. Smooth continuous shot — no cuts. Natural "
                "lighting that shifts slightly with time of day. Documentary "
                "realism. 9:16 vertical."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # PRODUCT DEMO
    # Best for: all physical products, beauty, tech
    # Model: Seedance 2.0
    # ─────────────────────────────────────────────────────────────────
    AdStyle.PRODUCT_DEMO: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "templates": [
            (
                "Hands-on product demonstration. Clean hands with {nail_style} "
                "pick up {product_name} from a {surface_type} surface. They "
                "open/apply/use the product with satisfying movements. Close-up "
                "shows the {texture_visual} — creamy, smooth, luxurious. "
                "The product goes onto {application_area} with a satisfying "
                "glide. ASMR-satisfying visuals. Bright natural top-down "
                "lighting. Clean minimal aesthetic. 9:16 vertical."
            ),
            (
                "Unboxing reveal. A {package_type} package sits on a {surface_type} "
                "surface. Hands slide it open — camera catches every detail of the "
                "premium packaging. Inside, {product_name} is nestled perfectly. "
                "Hands lift it out — the product catches the light beautifully. "
                "A gentle rotation shows all angles. Satisfying tactile movements. "
                "ASMR energy. Soft diffused lighting from above. Clean background. "
                "9:16 vertical."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # LIFESTYLE/MOOD
    # Best for: fashion, luxury, lifestyle brands
    # Model: Seedance 2.0
    # ─────────────────────────────────────────────────────────────────
    AdStyle.LIFESTYLE_MOOD: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "templates": [
            (
                "Cinematic lifestyle shot. A {model_description} wearing/using "
                "{product_name} in {lifestyle_setting}. Golden hour sunlight "
                "creates lens flares and warm skin tones. Camera tracks in "
                "slow motion as they {lifestyle_action}. Hair and fabric move "
                "in slow-motion wind. Every frame looks like a magazine cover. "
                "Film grain. Cinematic aspect ratio bars (subtle). Color graded "
                "warm with crushed blacks. Aspirational mood. 9:16 vertical."
            ),
            (
                "Quick-cut lifestyle montage energy. {model_description} in "
                "3 different {lifestyle_setting} scenarios in 5 seconds — each "
                "lasting about 1.5s. Cut 1: walking confidently. Cut 2: laughing "
                "with friends. Cut 3: solo moment of satisfaction. Each cut "
                "features {product_name} prominently but naturally. Fast-paced "
                "energy. Warm color grading. Pop music video aesthetic. Every "
                "frame is aspirational. 9:16 vertical."
            ),
        ],
    },
}
