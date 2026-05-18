"""Hook formula templates for ad video generation.

Each hook type has:
- Script templates (for talking-head / VO hooks)
- Visual templates (for visual-only hooks)
- Slot variables to fill per product
"""

from enum import Enum


class HookType(str, Enum):
    PATTERN_INTERRUPT = "pattern_interrupt"
    RESULT_FIRST = "result_first"
    QUESTION = "question"
    CONTROVERSY = "controversy"
    CURIOSITY = "curiosity"


HOOK_TEMPLATES: dict[HookType, dict] = {
    # ─────────────────────────────────────────────────────────────────
    # PATTERN INTERRUPT
    # Visually unexpected. Stops the scroll with shock/surprise.
    # Best for: all verticals, especially crowded feeds
    # ─────────────────────────────────────────────────────────────────
    HookType.PATTERN_INTERRUPT: {
        "description": (
            "Start with something visually unexpected — a zoom, color flash, "
            "text filling screen, unusual sound, impossible visual."
        ),
        "script_templates": [
            "STOP scrolling. You need to see this.",
            "Wait — did you know about this?",
            "Okay this is gonna sound crazy but hear me out.",
            "I was today years old when I found out {shocking_fact}.",
            "This is the {product_category} nobody is talking about.",
            "Delete every {competitor_category} you own. Now.",
        ],
        "visual_templates": [
            (
                "Screen FLASH — bright {flash_color} fills entire frame for 0.3 "
                "seconds. Hard cut to extreme close-up of {product_detail}. Camera "
                "is shaking with urgency. Rapid zoom out reveals {product_name} in "
                "full context. Everything happens in 3 seconds. High energy. Dark "
                "background, neon accents. 9:16 vertical."
            ),
            (
                "Object falls from top of frame and SMASHES on surface in ultra "
                "slow motion. Fragments explode outward. As debris clears, "
                "{product_name} is revealed underneath — pristine, untouched, "
                "glowing. Dramatic reveal energy. Studio black background. "
                "Single spotlight from above. 9:16 vertical."
            ),
            (
                "Impossible physics — {product_name} levitates and slowly rotates "
                "in center of frame. Around it, everyday objects (phone, keys, "
                "coins) orbit like satellites. Zero gravity environment. "
                "Everything is in slow motion. Creates immediate curiosity — "
                "WHY is this happening? Dark background, dramatic rim lighting. "
                "9:16 vertical."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # RESULT FIRST
    # Show the end result immediately. Then explain how.
    # Best for: fitness, beauty, supplements, cleaning
    # ─────────────────────────────────────────────────────────────────
    HookType.RESULT_FIRST: {
        "description": (
            "Show the end result FIRST. Before/after. The number. The outcome. "
            "Then explain how. Creates immediate proof + curiosity about method."
        ),
        "script_templates": [
            "I {achieved_result} in {timeframe}. Here's exactly how.",
            "{number} people have tried this. Here's what happened.",
            "This is what {timeframe} of {product_name} looks like.",
            "Day 1 vs Day 30. The difference is insane.",
            "Before I found {product_name} vs after. Let me explain.",
            "My {target_metric} went from {before_number} to {after_number}.",
        ],
        "visual_templates": [
            (
                "Side-by-side comparison fills the frame. Left: '{before_label}' — "
                "{before_visual} in cold desaturated tones. Right: '{after_label}' — "
                "{after_visual} in warm vibrant colors. A pulsing highlight draws "
                "attention to the key difference. Big bold number '{stat_claim}' "
                "appears center screen. Clean white background. High contrast. "
                "9:16 vertical."
            ),
            (
                "Counter animation starts at {before_number} and rapidly ticks up "
                "to {after_number}. Behind the numbers, a blurred transformation "
                "is happening — going from {before_visual} to {after_visual}. "
                "When the counter hits the final number, everything snaps into "
                "focus. Satisfying. Dramatic. Music swell implied by visual "
                "energy. 9:16 vertical."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # QUESTION
    # Create an information gap that demands closure.
    # Best for: education, supplements, finance, health
    # ─────────────────────────────────────────────────────────────────
    HookType.QUESTION: {
        "description": (
            "Ask a question that creates an information gap. The viewer "
            "MUST keep watching to get the answer. Engagement bait that works."
        ),
        "script_templates": [
            "Did you know {surprising_stat}?",
            "What if I told you everything you know about {topic} is wrong?",
            "Why do {group_of_people} all use this one {product_category}?",
            "Can you guess what {celebrity/expert} uses for {problem}?",
            "What's the #1 mistake people make with {category}?",
            "Why is {country/group} {positive_metric} while we're {negative_metric}?",
        ],
        "visual_templates": [
            (
                "Bold white text on black background: '{question_text}' — "
                "appears word by word, building suspense. After the full "
                "question appears, a question mark PULSES large in center "
                "frame. Then quick cut to {answer_visual} beginning to be "
                "revealed. Creates irresistible information gap. Minimalist "
                "design. High contrast. 9:16 vertical."
            ),
            (
                "Person with confused/intrigued expression looking at "
                "{mystery_object} that is intentionally blurred or partially "
                "hidden. Camera slowly pushes in on their face as realization "
                "dawns. Their expression shifts from confusion to shock/delight. "
                "The mystery object remains unrevealed — forcing continued "
                "viewing. Natural lighting. Authentic reaction. 9:16 vertical."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # CONTROVERSY
    # Take a contrarian position. Polarizing but effective.
    # Best for: expert positioning, supplements, fitness, lifestyle
    # ─────────────────────────────────────────────────────────────────
    HookType.CONTROVERSY: {
        "description": (
            "Take a contrarian position. 'Stop doing X' / 'Why X is dead' — "
            "polarizing but effective for stopping the scroll. Creates debate."
        ),
        "script_templates": [
            "Stop taking {common_product}. Seriously.",
            "Your {professional} is lying to you about {topic}.",
            "Why I threw away all my {competitor_category}.",
            "{popular_advice} is actually making your {problem} worse.",
            "The {industry} doesn't want you to know this.",
            "I used to recommend {old_solution}. I was wrong. Here's why.",
        ],
        "visual_templates": [
            (
                "Dramatic destruction shot. A pile of {competitor_products} sits "
                "on a surface. A hand sweeps them ALL off the table in one "
                "aggressive motion — they scatter and fall. Camera follows them "
                "hitting the ground. Then pans up to reveal {product_name} "
                "standing alone on the now-empty surface, lit dramatically. "
                "The king remains. Dark moody lighting. 9:16 vertical."
            ),
            (
                "Red 'X' stamps appear one by one over images of "
                "{common_solutions} — each getting rejected with a satisfying "
                "stamp sound implied by visual impact. After 3-4 X's, a green "
                "checkmark appears over {product_name}. The only survivor. "
                "Bold. Decisive. Clean graphic design aesthetic. High contrast "
                "red and green against dark background. 9:16 vertical."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # CURIOSITY
    # Incomplete information that forces continued watching.
    # Best for: all verticals, especially info products and DTC
    # ─────────────────────────────────────────────────────────────────
    HookType.CURIOSITY: {
        "description": (
            "Present incomplete information. 'This one change...' / "
            "'The secret that...' — creates anticipation and open loops "
            "that can only be closed by watching."
        ),
        "script_templates": [
            "This one {product_category} changed everything for me...",
            "There's a reason {successful_people} don't tell you about this.",
            "I shouldn't be sharing this but...",
            "My {professional} told me something I wasn't supposed to hear.",
            "The {ingredient/method} that {big_brands} hope you never find.",
            "What happened after I tried {product_name} for {timeframe}...",
        ],
        "visual_templates": [
            (
                "Mysterious reveal in progress. A blurred/obscured {product_name} "
                "is slowly coming into focus — but the clip ENDS before full "
                "reveal. Camera is slowly pushing in on something compelling but "
                "unclear. Dramatic lighting creates silhouette. Fog/haze in the "
                "air. Everything says 'keep watching to find out.' Dark moody "
                "atmosphere. Intentionally incomplete. 9:16 vertical."
            ),
            (
                "A closed {container_type} sits center frame. It's sealed, "
                "mysterious, premium-looking. Golden light emanates from the "
                "seams as if something powerful is inside. Hands reach toward "
                "it slowly. Just as they're about to open it — the camera "
                "cuts to black. Incomplete. Irresistible. Must click to see "
                "what's inside. Dark background, volumetric light. 9:16."
            ),
        ],
    },
}
