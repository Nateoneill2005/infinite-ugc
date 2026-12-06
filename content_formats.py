"""Minimal UGC content format registry (Seedance multi-clip styles)."""

CONTENT_FORMATS = [
    {
        "id": "walking_selfie_3clip_45s",
        "name": "Walking Selfie Story (3×15s)",
        "description": "Hook → reveal → CTA walking selfie with @video_1 multi-clip continuity.",
        "clip_count": 3,
        "target_seconds": 45,
        "output_format": "tiktok",
        "avatar_style": "ugc_talking_head",
        "seedance_style_id": "walking_selfie_default",
        "clips": [
            {"label": "Hook", "duration_s": 15, "segment_role": "establishing"},
            {"label": "Reveal", "duration_s": 15, "segment_role": "continuation"},
            {"label": "CTA", "duration_s": 15, "segment_role": "continuation"},
        ],
    },
    {
        "id": "walking_selfie_4clip_60s",
        "name": "Walking Selfie Story (4×15s)",
        "description": "60s UGC ad — 4 stitched Seedance clips anchored to first 15s reference.",
        "clip_count": 4,
        "target_seconds": 60,
        "output_format": "tiktok",
        "avatar_style": "ugc_talking_head",
        "seedance_style_id": "walking_selfie_default",
        "clips": [
            {"label": "Hook", "duration_s": 15, "segment_role": "establishing"},
            {"label": "Body 1", "duration_s": 15, "segment_role": "continuation"},
            {"label": "Body 2", "duration_s": 15, "segment_role": "continuation"},
            {"label": "CTA", "duration_s": 15, "segment_role": "continuation"},
        ],
    },
    {
        "id": "b2b_desk_demo_3clip",
        "name": "B2B Desk Demo (3×15s)",
        "description": "Seated founder demo — face + laptop screen, all segments seated.",
        "clip_count": 3,
        "target_seconds": 45,
        "output_format": "tiktok",
        "avatar_style": "product_demo",
        "seedance_style_id": "b2b_desk_demo",
        "clips": [
            {"label": "Hook", "duration_s": 15, "segment_role": "establishing"},
            {"label": "Demo", "duration_s": 15, "segment_role": "continuation"},
            {"label": "CTA", "duration_s": 15, "segment_role": "continuation"},
        ],
    },
    {
        "id": "podcast_clip_3segment",
        "name": "Podcast Clip (3 segments)",
        "description": "Home podcast — full S1, lean S2/S3 continuations.",
        "clip_count": 3,
        "target_seconds": 45,
        "output_format": "tiktok",
        "avatar_style": "yapper",
        "seedance_style_id": "podcast_s1",
        "clips": [
            {"label": "Establishing", "duration_s": 15, "segment_role": "establishing"},
            {"label": "Clip 2", "duration_s": 15, "segment_role": "continuation"},
            {"label": "Clip 3", "duration_s": 15, "segment_role": "continuation"},
        ],
    },
    {
        "id": "testimonial_3clip",
        "name": "Testimonial Story (3 clips)",
        "description": "Couch testimonial arc: problem → discovery → recommendation.",
        "clip_count": 3,
        "target_seconds": 15,
        "output_format": "tiktok",
        "avatar_style": "casual_selfie",
        "clips": [
            {
                "label": "Setup / Problem",
                "duration_s": 5,
                "seedance_prompt": (
                    "A person on a beige couch speaking to camera, slightly concerned, "
                    "gesturing with one hand. Natural daylight from a window left. "
                    "iPhone selfie angle, cozy living room, shallow depth of field, "
                    "authentic home video feel."
                ),
            },
            {
                "label": "Discovery",
                "duration_s": 5,
                "seedance_prompt": (
                    "Same person on same couch, more hopeful, holds product toward camera, "
                    "expression shifts surprised. Same daylight and iPhone selfie angle, "
                    "authentic conversational body language."
                ),
            },
            {
                "label": "Result / CTA",
                "duration_s": 5,
                "seedance_prompt": (
                    "Same person smiling warmly, holds product near face, genuine "
                    "recommendation to camera. Relaxed happy body language, same room and angle."
                ),
            },
        ],
        "voiceover_template": (
            "I have to talk about this because {problem}. I'd tried everything. "
            "Then I found {product} and after {timeframe}, {result}. If you're dealing "
            "with {problem}, just try it."
        ),
    },
    {
        "id": "curiosity_product",
        "name": "Curiosity Product Reveal",
        "description": "Dark-room product worship — spotlight, orbit, hero close-up.",
        "clip_count": 3,
        "target_seconds": 15,
        "output_format": "tiktok",
        "avatar_style": None,
        "clips": [
            {
                "label": "Mysterious reveal",
                "duration_s": 5,
                "seedance_prompt": (
                    "Supplement bottle on black reflective surface in dark room. "
                    "Dramatic spotlight fades in from above. Static camera, premium fragrance ad."
                ),
            },
            {
                "label": "Orbit",
                "duration_s": 5,
                "seedance_prompt": (
                    "Camera slowly orbits 180° around bottle on dark reflective surface. "
                    "Single key light left, subtle lens flare, cinematic, no people."
                ),
            },
            {
                "label": "Hero close-up",
                "duration_s": 5,
                "seedance_prompt": (
                    "Extreme close-up of product, camera pushes in, rim lighting glow, "
                    "light particles in dark background, luxury commercial depth of field."
                ),
            },
        ],
    },
    {
        "id": "problem_solution",
        "name": "Problem / Solution",
        "description": "Bedroom insomnia arc: restless → discovery → peaceful sleep.",
        "clip_count": 3,
        "target_seconds": 15,
        "output_format": "tiktok",
        "avatar_style": "bedroom_selfie",
        "clips": [
            {
                "label": "Problem",
                "duration_s": 5,
                "seedance_prompt": (
                    "Person in bed in dark room, restless, blue phone light on frustrated face. "
                    "Cold blue grading, insomnia energy, close-up static camera slightly above."
                ),
            },
            {
                "label": "Discovery",
                "duration_s": 5,
                "seedance_prompt": (
                    "Same person picks up phone, scrolling slows, curious then relieved. "
                    "Phone light warms from cold blue to soft amber, deliberate tap."
                ),
            },
            {
                "label": "Solution",
                "duration_s": 5,
                "seedance_prompt": (
                    "Same person peaceful in bed, eyes closed, warm amber room light, "
                    "phone face-down on nightstand, camera slowly pulls back, serene."
                ),
            },
        ],
    },
]


def get_content_format(fmt_id: str) -> dict | None:
    fid = (fmt_id or "").strip()
    for fmt in CONTENT_FORMATS:
        if fmt["id"] == fid:
            return fmt
    return None
