"""Trending AI video effect prompt templates (2026).

These are the viral visual effect styles dominating TikTok,
Reels, and Shorts in 2026. Each produces highly shareable,
thumb-stopping content.

Categories:
- Satisfying/ASMR (Cakeify, Squish, Melt, Inflate)
- Floating Product / Impossible Physics
- Style Transfer (Ghibli, Anime, Retro)
- Quiet Flex / Aesthetic
- Impossible Actions (person-based)
- Luxury Parody
"""

from enum import Enum


class TrendingEffect(str, Enum):
    CAKEIFY = "cakeify"
    SQUISH = "squish"
    MELT = "melt"
    INFLATE = "inflate"
    FLOATING_PRODUCT = "floating_product"
    IMPOSSIBLE_PHYSICS = "impossible_physics"
    GHIBLI_STYLE = "ghibli_style"
    QUIET_FLEX = "quiet_flex"
    SPLIT_TRANSFORM = "split_transform"
    IMPOSSIBLE_PERSON = "impossible_person"
    LUXURY_PARODY = "luxury_parody"
    MINIATURE_WORLD = "miniature_world"


TRENDING_EFFECT_TEMPLATES: dict[TrendingEffect, dict] = {
    # ─────────────────────────────────────────────────────────────────
    # CAKEIFY — "Is it cake?" reveals
    # Everything is secretly cake. Knife cuts through → sponge inside.
    # Engagement bait. Oddly satisfying. Massive shares.
    # ─────────────────────────────────────────────────────────────────
    TrendingEffect.CAKEIFY: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "category": "satisfying",
        "virality_driver": "Unexpected reveal + satisfaction + shareability",
        "templates": [
            (
                "Hyper-realistic {object} sitting on a white marble surface. "
                "A hand enters frame holding a sharp chef's knife. The knife "
                "presses down and cuts cleanly through the {object} — revealing "
                "it is entirely made of layered sponge cake inside. Multi-colored "
                "cake layers visible in cross-section. Crumbs fall. Frosting "
                "oozes slightly. The exterior was a perfect fondant replica. "
                "Studio lighting. Clean white background. Ultra-realistic 4K. "
                "Oddly satisfying. 9:16 vertical."
            ),
            (
                "Close-up of a perfectly realistic {object} on a cutting board. "
                "Dramatic pause — then a serrated knife saws through it in slow "
                "motion. Inside: rich chocolate cake with layers of ganache and "
                "raspberry filling. The knife lifts a slice showing the perfect "
                "cross-section. Crumbs scatter. The outside fondant shell was "
                "indistinguishable from the real thing. Warm bakery lighting. "
                "ASMR-satisfying. 9:16 vertical."
            ),
            (
                "A {object} sits on a restaurant table. A fork pierces it — and "
                "it gives way like soft sponge. The fork pulls up revealing "
                "vanilla cake with sprinkles inside. Everyone at the table reacts "
                "with shock. The {object} was cake the entire time. Bright "
                "natural restaurant lighting. Social media reaction energy. "
                "9:16 vertical."
            ),
        ],
        "slot_variables": {
            "object": [
                "Nike Air Jordan sneaker",
                "iPhone 16 Pro",
                "luxury handbag",
                "potted succulent plant",
                "car steering wheel",
                "stack of money bills",
                "gaming controller",
                "bottle of perfume",
                "pair of AirPods",
                "Rolex watch",
            ],
        },
    },
    # ─────────────────────────────────────────────────────────────────
    # SQUISH — Rigid objects become soft/jelly
    # Tactile ASMR satisfaction. Fingers press into solid objects.
    # ─────────────────────────────────────────────────────────────────
    TrendingEffect.SQUISH: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "category": "satisfying",
        "virality_driver": "Tactile ASMR + impossible physics + satisfaction",
        "templates": [
            (
                "A {object} sits on a flat surface. A hand reaches in and "
                "presses down on it with one finger — the {object} compresses "
                "like soft memory foam, deforming under the pressure. When the "
                "finger lifts, it slowly bounces back to its original shape. "
                "Hyper-realistic material simulation. The texture looks like "
                "silicone or jelly. Satisfying slow-motion bounce-back. Studio "
                "lighting. Clean background. ASMR energy. 9:16 vertical."
            ),
            (
                "Hands pick up a {object} and SQUEEZE it like a stress ball. "
                "The normally rigid object deforms completely — fingers sink "
                "deep into its surface as if made of marshmallow. It oozes "
                "slightly between the fingers. When released, it slowly "
                "re-inflates to original shape. Ultra slow motion. Satisfying "
                "texture detail. Soft studio lighting. ASMR. 9:16 vertical."
            ),
            (
                "A finger pokes the center of a {object}. It dimples inward "
                "like a balloon filled with gel. Ripples spread across the "
                "surface in slow motion. The indent slowly fills back in "
                "with a jelly-like wobble. Repeat from a different angle. "
                "Every detail is photorealistic except the impossible softness. "
                "Clean white surface. Dramatic side lighting. 9:16 vertical."
            ),
        ],
        "slot_variables": {
            "object": [
                "concrete brick",
                "glass marble",
                "metal car",
                "ceramic coffee mug",
                "basketball",
                "crystal perfume bottle",
                "metal padlock",
                "diamond ring",
                "bowling ball",
                "laptop computer",
            ],
        },
    },
    # ─────────────────────────────────────────────────────────────────
    # MELT — Subject dissolves into liquid pool
    # Surreal transitions. Fashion/art/music video aesthetic.
    # ─────────────────────────────────────────────────────────────────
    TrendingEffect.MELT: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "category": "satisfying",
        "virality_driver": "Surreal visual + artistic + satisfying physics",
        "templates": [
            (
                "A {subject} begins melting from the top down like hot wax. "
                "The material liquefies in thick glossy streams — {melt_color} "
                "liquid flows down the form and pools at the base. The melting "
                "is slow and satisfying — every drip catches the light. By the "
                "end, the subject has completely dissolved into a shiny puddle "
                "of {melt_color} liquid on a reflective black surface. "
                "Dramatic studio lighting from above. Cinematic. 9:16 vertical."
            ),
            (
                "Close-up of a {subject}. Starting from the top, it begins to "
                "dissolve like sugar in water — but the dissolution releases "
                "vibrant {melt_color} smoke/liquid that cascades downward in "
                "slow motion. The transformation is gradual and beautiful. "
                "Particles of the original form float upward while liquid "
                "flows down. Two-directional dissolution. Dark background "
                "with rim lighting. Artistic and surreal. 9:16 vertical."
            ),
        ],
        "slot_variables": {
            "subject": [
                "human face sculpture",
                "luxury sneaker",
                "crystal skull",
                "rose flower",
                "chess piece (king)",
                "perfume bottle",
                "fashion mannequin head",
                "gold bar",
            ],
            "melt_color": [
                "chrome silver metallic",
                "deep royal purple",
                "molten gold",
                "iridescent rainbow",
                "glossy black ink",
                "electric neon pink",
                "liquid mercury",
            ],
        },
    },
    # ─────────────────────────────────────────────────────────────────
    # INFLATE — Object/person inflates like a balloon
    # Playful, high-energy. Great for promos and attention-grabbing.
    # ─────────────────────────────────────────────────────────────────
    TrendingEffect.INFLATE: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "category": "satisfying",
        "virality_driver": "Playful + unexpected + high visual impact",
        "templates": [
            (
                "A {object} sits on a surface. Suddenly it begins inflating "
                "like a balloon — growing larger and larger, its surface "
                "becoming shiny and taut like stretched latex. It inflates to "
                "3x its original size, wobbles slightly, then gently lifts off "
                "the surface and floats upward. Playful physics. Bright "
                "colorful lighting. The inflation is smooth and satisfying. "
                "Clean background. 9:16 vertical."
            ),
            (
                "A {object} on the ground starts to rapidly inflate — its "
                "proportions becoming cartoonishly round and puffy. The surface "
                "becomes glossy and balloon-like. It grows until it fills most "
                "of the frame, wobbling with each expansion pulse. Just when "
                "it seems like it'll pop — it gently deflates back to normal "
                "size with a satisfying hiss. Clean studio. Bright lighting. "
                "9:16 vertical."
            ),
        ],
        "slot_variables": {
            "object": [
                "tiny rubber duck",
                "house cat",
                "sports car",
                "human hand",
                "cactus plant",
                "running shoe",
                "pizza slice",
                "puppy",
            ],
        },
    },
    # ─────────────────────────────────────────────────────────────────
    # FLOATING PRODUCT — Zero-gravity product beauty shots
    # Ecom gold. Product hovers, rotates, cinematic lighting shifts.
    # ─────────────────────────────────────────────────────────────────
    TrendingEffect.FLOATING_PRODUCT: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "category": "ecom_ads",
        "virality_driver": "Magic realism + premium feel + thumb-stopping",
        "templates": [
            (
                "Cinematic studio lighting. {product} hovering in mid-air, "
                "slowly rotating 360 degrees. Zero gravity. Soft shadows cast "
                "below on a reflective dark surface. Particles of {particle_type} "
                "drift around the product in slow motion. Dramatic lighting shift "
                "from cool blue to warm gold as the product rotates. Ultra "
                "premium commercial feel. 8K resolution. Shallow depth of field. "
                "9:16 vertical."
            ),
            (
                "{product} levitating above a minimalist pedestal. Camera "
                "slowly orbits the floating product. Ethereal glow emanates "
                "from beneath. Ingredients/components slowly separate and "
                "orbit the main product like a planetary system, then reassemble. "
                "Each component is labeled with floating holographic text. "
                "Premium tech-commercial aesthetic. Dark background. Dramatic "
                "volumetric light rays. 9:16 vertical."
            ),
            (
                "A hand releases {product} — instead of falling, it hovers "
                "in place. Camera pushes in slowly as the product begins a "
                "graceful slow rotation. Light catches every surface detail. "
                "Background blurs into bokeh. One by one, key features "
                "illuminate — a glow travels across the product surface "
                "highlighting craftsmanship. Luxury commercial energy. "
                "9:16 vertical."
            ),
        ],
        "slot_variables": {
            "product": [
                "matte black wireless earbuds",
                "glass perfume bottle with gold cap",
                "sleek smartwatch",
                "supplement bottle",
                "premium skincare serum dropper",
                "leather wallet",
                "energy drink can",
                "sunglasses",
            ],
            "particle_type": [
                "golden dust particles",
                "water droplets",
                "flower petals",
                "light orbs",
                "ingredient molecules",
                "sparkles",
            ],
        },
    },
    # ─────────────────────────────────────────────────────────────────
    # IMPOSSIBLE PHYSICS — Products doing impossible things
    # Defying gravity, phasing through objects, multiplying.
    # ─────────────────────────────────────────────────────────────────
    TrendingEffect.IMPOSSIBLE_PHYSICS: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "category": "ecom_ads",
        "virality_driver": "Curiosity + impossible = must watch twice",
        "templates": [
            (
                "{product} falls from above in slow motion — but instead of "
                "hitting the surface, it phases THROUGH the table like a ghost "
                "and reappears falling from above again. Infinite loop. Each "
                "pass through the surface creates a ripple effect in the table "
                "as if it were liquid. Dramatic lighting. Slow motion. "
                "Impossible physics that demand a rewatch. 9:16 vertical."
            ),
            (
                "A single {product} sits center frame. It begins to multiply — "
                "splitting into two, then four, then eight copies that drift "
                "apart in zero gravity forming a perfect geometric pattern. "
                "All copies rotate in sync. Then they rush back together and "
                "merge into the single original product. Satisfying. Clean "
                "dark background. Dramatic spotlighting. 9:16 vertical."
            ),
            (
                "{product} sits on a surface. Gravity reverses — it falls "
                "UPWARD toward the ceiling in slow motion. Water droplets, "
                "dust, and small objects around it also fall upward. The "
                "product hits the ceiling and the camera follows it up. "
                "Everything is reversed but photorealistic. Creates a "
                "disorienting satisfying effect. Natural room lighting. "
                "9:16 vertical."
            ),
        ],
        "slot_variables": {
            "product": [
                "luxury watch",
                "sneaker",
                "skincare bottle",
                "energy drink can",
                "smartphone",
                "protein bar",
            ],
        },
    },
    # ─────────────────────────────────────────────────────────────────
    # GHIBLI STYLE — Real footage → hand-painted anime aesthetic
    # Nostalgia. Lifestyle. Travel. Extremely shareable.
    # ─────────────────────────────────────────────────────────────────
    TrendingEffect.GHIBLI_STYLE: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "category": "style_transfer",
        "virality_driver": "Nostalgia + beauty + shareability + saves",
        "templates": [
            (
                "Studio Ghibli aesthetic, hand-painted watercolor texture. "
                "{scene_description}. Soft golden morning sunlight filtering "
                "through clouds. Lush green environment with impossibly "
                "detailed foliage. Gentle wind moves through grass and leaves. "
                "Warm color palette. Dreamy atmosphere. Smooth subtle animation "
                "of natural elements. Painterly brushstroke texture visible. "
                "Nostalgic and peaceful. 9:16 vertical."
            ),
            (
                "Ghibli-inspired hand-drawn animation style. {scene_description}. "
                "Dramatic cumulus clouds fill the sky with impossible beauty. "
                "Light rays pierce through in god-ray beams. Every surface has "
                "visible brushstroke texture. Colors are slightly more saturated "
                "than reality. Wind blows gently through the scene. A sense of "
                "wonder and magic permeates everything. Miyazaki-esque attention "
                "to mundane beauty. 9:16 vertical."
            ),
        ],
        "slot_variables": {
            "scene_description": [
                "A girl walking through a wildflower meadow carrying a basket",
                "A cozy European cafe with outdoor tables and hanging flowers",
                "A winding coastal path overlooking a turquoise sea",
                "A quiet Japanese neighborhood street after rain with puddle reflections",
                "A person reading a book under a massive ancient tree",
                "A small bakery with steam rising from fresh bread in the window",
                "A girl on a bicycle riding through a sun-dappled forest path",
                "A rooftop garden at sunset with a city skyline in the distance",
            ],
        },
    },
    # ─────────────────────────────────────────────────────────────────
    # QUIET FLEX — Cozy aspirational aesthetic
    # #1 TikTok aesthetic trend of 2026. Anti-loud. Calm luxury.
    # ─────────────────────────────────────────────────────────────────
    TrendingEffect.QUIET_FLEX: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "category": "lifestyle",
        "virality_driver": "Aspirational + calming + anti-fatigue aesthetic",
        "templates": [
            (
                "Slow-motion morning routine aesthetic. {action} in golden "
                "hour light. Neutral earth-tone palette — beige, cream, soft "
                "brown. Everything moves at half speed. Warm soft lighting "
                "through linen curtains. Steam rises from a ceramic mug. "
                "Minimal, intentional, calm. Every surface is textured — "
                "linen, wood, ceramic, cashmere. No text, no voice. Pure "
                "visual calm. Film grain. Shallow depth of field. 9:16."
            ),
            (
                "Ultra-smooth slow motion. {action}. Soft neutral palette — "
                "whites, warm greys, muted gold accents. Single shaft of "
                "morning sunlight creates a beam through the frame. Dust "
                "particles float lazily in the light. Time feels suspended. "
                "Every movement is deliberate and graceful. Quiet luxury. "
                "Magazine editorial quality. No bright colors. No chaos. "
                "9:16 vertical."
            ),
        ],
        "slot_variables": {
            "action": [
                "Pouring oat milk into a glass espresso cup, latte art forming",
                "Hands carefully folding a cashmere sweater on a wooden shelf",
                "Opening a leather-bound journal and uncapping a fountain pen",
                "Running fingers through a rack of neutral-toned clothing",
                "Lighting a single candle in a minimalist bathroom",
                "Placing a single flower stem in a ceramic vase on a windowsill",
                "Slicing avocado on a marble cutting board, knife gliding through",
                "A person wrapping themselves in an oversized linen blanket on a balcony",
            ],
        },
    },
    # ─────────────────────────────────────────────────────────────────
    # SPLIT-SCREEN TRANSFORMATION — Before/After wipe reveals
    # Beauty, fitness, cleaning, home reno.
    # ─────────────────────────────────────────────────────────────────
    TrendingEffect.SPLIT_TRANSFORM: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "category": "transformation",
        "virality_driver": "Dramatic contrast + satisfaction + proof",
        "templates": [
            (
                "Split-screen transformation. Left half shows {before_state} — "
                "desaturated, messy, imperfect. A glowing vertical line sweeps "
                "from left to right across the frame. As it passes, everything "
                "transforms to {after_state} — vibrant, clean, perfect. The "
                "contrast is dramatic and satisfying. Same camera angle on "
                "both sides. The sweep takes 3 seconds — smooth and steady. "
                "Bright natural lighting. 9:16 vertical."
            ),
            (
                "Camera holds steady on {before_state}. After 1 second, a "
                "hand snaps fingers — instant cut to {after_state}. Same "
                "exact camera position. The transformation is jarring and "
                "dramatic. Colors shift from cold/grey to warm/vibrant. "
                "Everything is cleaner, brighter, better. One-second "
                "reaction shot of amazement. Clean simple lighting. "
                "9:16 vertical."
            ),
        ],
        "slot_variables": {
            "before_state": [
                "dull tired skin with visible pores and redness",
                "messy cluttered room with clothes on floor",
                "faded sun-damaged hair with split ends",
                "dirty sneakers caked with mud",
                "overgrown wild garden with weeds",
                "chipped peeling nail polish",
            ],
            "after_state": [
                "glowing flawless dewy skin radiating health",
                "perfectly organized minimalist room with everything in place",
                "glossy healthy hair with salon-perfect bounce and shine",
                "brand-new pristine white sneakers gleaming",
                "manicured lush garden with blooming flowers",
                "perfect fresh gel manicure with glass-like shine",
            ],
        },
    },
    # ─────────────────────────────────────────────────────────────────
    # IMPOSSIBLE PERSON — Humans doing physics-defying things
    # Entertainment, shares, comments, debates ("is this real?")
    # ─────────────────────────────────────────────────────────────────
    TrendingEffect.IMPOSSIBLE_PERSON: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "category": "entertainment",
        "virality_driver": "Uncanny valley + debate + shareability",
        "templates": [
            (
                "A person walking down a sidewalk suddenly shrinks to the "
                "size of an ant — camera stays wide as they continue walking "
                "at miniature scale between the feet of normal-sized "
                "pedestrians. They navigate around shoes and puddles like a "
                "tiny adventure. Photorealistic. Natural city lighting. "
                "Continuous unbroken shot. No cuts. 9:16 vertical."
            ),
            (
                "A person reaches into their phone screen and pulls out a "
                "physical object — it materializes from 2D to 3D as their "
                "hand passes through the glass. They hold the now-real object "
                "up to camera with amazement. Seamless transition between "
                "digital and physical. Natural room lighting. Continuous "
                "shot. Photorealistic. 9:16 vertical."
            ),
            (
                "A person walking suddenly separates into two copies of "
                "themselves — one keeps walking left, the other walks right. "
                "They look at each other with surprise, then both shrug and "
                "continue in opposite directions. Photorealistic duplication. "
                "Outdoor natural lighting. Busy street background. Continuous "
                "shot. 9:16 vertical."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # LUXURY PARODY — Fake high-fashion ads that look absurd
    # Comedy + shareability + brand recognition.
    # ─────────────────────────────────────────────────────────────────
    TrendingEffect.LUXURY_PARODY: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "category": "entertainment",
        "virality_driver": "Comedy + brand recognition + shareability",
        "templates": [
            (
                "Fake luxury fashion ad. A model in absurdly avant-garde "
                "high fashion — {ridiculous_outfit} — poses dramatically in "
                "a {setting}. Camera slowly orbits them with deadly serious "
                "cinematic energy. Wind blows fabric. Lens flare. Color graded "
                "like a Balenciaga campaign. The contrast between the absurd "
                "outfit and the serious production value is the joke. "
                "9:16 vertical."
            ),
            (
                "Luxury commercial parody. Extreme close-up of {mundane_object} "
                "shot like it costs ten thousand dollars. Dramatic music energy "
                "implied by visual gravitas. Slow dolly push-in. Volumetric "
                "light. Lens flare. Shallow depth of field. Color graded "
                "dark and moody like a Tom Ford ad. The mundane object is "
                "treated with absurd reverence. 9:16 vertical."
            ),
        ],
        "slot_variables": {
            "ridiculous_outfit": [
                "a dress made entirely of pool noodles",
                "a suit made of aluminum foil",
                "wearing three trash bags as a gown",
                "a coat made of rubber gloves",
                "a full outfit made of bubble wrap",
            ],
            "setting": [
                "a parking garage",
                "a laundromat",
                "a gas station at night",
                "a McDonald's parking lot",
                "a suburban backyard with a garden hose",
            ],
            "mundane_object": [
                "a plastic fork",
                "a roll of toilet paper",
                "a yellow rubber duck",
                "a half-eaten granola bar",
                "a crumpled receipt",
            ],
        },
    },
    # ─────────────────────────────────────────────────────────────────
    # MINIATURE WORLD — Tilt-shift / tiny world effect
    # Makes real scenes look like toy models.
    # ─────────────────────────────────────────────────────────────────
    TrendingEffect.MINIATURE_WORLD: {
        "model": "seedance",
        "duration": 5,
        "aspect_ratio": "9:16",
        "category": "aesthetic",
        "virality_driver": "Novel perspective + satisfaction + saves",
        "templates": [
            (
                "Tilt-shift miniature effect. A {scene} filmed from above — "
                "but with extreme shallow depth of field that makes everything "
                "look like a tiny toy model. Cars move at slightly faster speed. "
                "People look like figurines. Colors are over-saturated like "
                "painted models. Everything has a plastic sheen. The scene "
                "looks like a carefully crafted diorama. Bright overhead "
                "lighting. 9:16 vertical."
            ),
            (
                "A giant hand reaches down from above and picks up a "
                "{tiny_object} from a {scene} — revealing the entire scene "
                "is actually a miniature model on a tabletop. Camera pulls "
                "back to show the tiny world from above. Forced perspective. "
                "The model is incredibly detailed. Warm craft-room lighting. "
                "Satisfying scale reveal. 9:16 vertical."
            ),
        ],
        "slot_variables": {
            "scene": [
                "busy city intersection with taxis and pedestrians",
                "beach with tiny sunbathers and colorful umbrellas",
                "construction site with cranes and bulldozers",
                "airport runway with planes taking off",
                "train station with passengers on platforms",
            ],
            "tiny_object": [
                "car",
                "person",
                "tree",
                "building",
                "boat",
            ],
        },
    },
}
