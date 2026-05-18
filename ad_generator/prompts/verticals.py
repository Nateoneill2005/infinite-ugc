"""Vertical-specific prompt configurations and slot defaults.

Each vertical defines:
- Default slot values for prompt templates
- Best-performing style + hook combinations
- Doctor script templates
- UGC script templates
"""

from enum import Enum


class Vertical(str, Enum):
    SUPPLEMENTS = "supplements"
    BEAUTY = "beauty"
    FASHION = "fashion"
    FITNESS = "fitness"
    FINANCE = "finance"
    SAAS = "saas"
    FOOD_BEVERAGE = "food_beverage"


VERTICAL_TEMPLATES: dict[Vertical, dict] = {
    # ─────────────────────────────────────────────────────────────────
    # SUPPLEMENTS
    # ─────────────────────────────────────────────────────────────────
    Vertical.SUPPLEMENTS: {
        "best_styles": [
            "cgi_product",
            "doctor_avatar",
            "mechanism_animation",
            "ugc_testimonial",
            "before_after",
        ],
        "best_hooks": ["controversy", "result_first", "question"],
        "default_slots": {
            "product_form": "capsule",
            "background_color": "dark navy blue",
            "ingredient_color": "glowing amber-gold",
            "target_area": "the gut lining and bloodstream",
            "surface_type": "white marble",
            "package_type": "sleek matte black bottle",
        },
        "doctor_scripts": [
            (
                "As a physician, I've seen hundreds of patients struggle with "
                "{problem}. Most supplements on the market are poorly absorbed — "
                "your body only uses about 10 percent. But {product_name} uses "
                "{mechanism} which increases absorption by {absorption_claim}. "
                "That's why I recommend it to my patients."
            ),
            (
                "I need to tell you something your doctor probably hasn't "
                "mentioned. {problem} isn't caused by what most people think. "
                "New research shows it's actually linked to {root_cause}. "
                "{product_name} targets this directly with {ingredient}. "
                "I've been recommending it for {timeframe} now."
            ),
            (
                "If you're taking {common_supplement} for {problem}, "
                "please stop and watch this. A new study from {institution} "
                "found that {finding}. {product_name} is the first formula "
                "that addresses this with {mechanism}. My patients are seeing "
                "results in as little as {timeframe}."
            ),
        ],
        "ugc_scripts": [
            (
                "Okay I was SO skeptical about this but I have to be honest — "
                "after {timeframe} of taking {product_name} my {benefit_area} "
                "is completely different. Like I actually feel {specific_feeling}. "
                "I don't know what's in this stuff but it works."
            ),
            (
                "Day one versus day thirty of {product_name}. I can't even — "
                "look at the difference. My {benefit_area} has never looked "
                "like this. I've tried literally everything and THIS is the "
                "one that actually worked."
            ),
            (
                "My friend kept telling me to try {product_name} and I was "
                "like yeah sure another supplement. But after {timeframe} I "
                "literally woke up feeling {specific_feeling} for the first "
                "time in years. I'm ordering three more bottles."
            ),
        ],
        "problem_visuals": {
            "gut_health": "inflamed intestinal lining with redness and irritation",
            "energy": "depleted mitochondria barely producing ATP, dim and sluggish",
            "skin": "dehydrated skin cells with visible gaps and cracks",
            "joints": "worn cartilage with bone-on-bone friction points",
            "sleep": "overactive neurons firing chaotically, stress hormones flooding",
            "immunity": "weakened immune cells failing to respond to threats",
        },
    },
    # ─────────────────────────────────────────────────────────────────
    # BEAUTY / SKINCARE
    # ─────────────────────────────────────────────────────────────────
    Vertical.BEAUTY: {
        "best_styles": [
            "product_demo",
            "before_after",
            "ugc_testimonial",
            "cgi_product",
            "mechanism_animation",
        ],
        "best_hooks": ["result_first", "curiosity", "pattern_interrupt"],
        "default_slots": {
            "product_form": "serum dropper bottle",
            "background_color": "soft blush pink gradient",
            "ingredient_color": "translucent pearl-white",
            "ingredient_visual": "hyaluronic acid molecules like water droplets",
            "target_area": "the dermis layer of skin",
            "surface_type": "pink marble vanity",
            "package_type": "minimalist glass bottle with gold cap",
            "nail_style": "clean natural manicure",
            "texture_visual": "silky lightweight gel that catches light",
            "application_area": "back of hand then face",
        },
        "ugc_scripts": [
            (
                "POV you finally found a {product_category} that actually works. "
                "Look at my skin right now. This is {timeframe} of {product_name}. "
                "Zero filter. I'm actually shook."
            ),
            (
                "I've spent over five hundred dollars on skincare this year and "
                "THIS is the only thing I'm repurchasing. My dermatologist "
                "literally asked me what I was using. It's {product_name}."
            ),
            (
                "Okay the texture of this — look. Look at that. It absorbs in "
                "like two seconds and my skin is GLOWING. This is the {product_name} "
                "everyone's been talking about. I get it now."
            ),
            (
                "Real talk — I have {skin_concern} and nothing has worked like "
                "this. {timeframe} in and my skin is the clearest it's been "
                "since I was {age}. {product_name} is different."
            ),
        ],
        "doctor_scripts": [
            (
                "As a dermatologist, I see patients waste money on products "
                "that can't penetrate past the outer skin layer. {product_name} "
                "uses {mechanism} to deliver {ingredient} directly to the "
                "dermis where collagen production actually happens. That's "
                "the difference between a moisturizer and real results."
            ),
        ],
        "problem_visuals": {
            "aging": "thin wrinkled skin with visible collagen breakdown",
            "acne": "inflamed pores with bacteria buildup and redness",
            "dryness": "cracked dehydrated skin cells with gaps between them",
            "dark_spots": "concentrated melanin clusters in skin layers",
            "pores": "enlarged pores filled with sebum and dead cells",
        },
    },
    # ─────────────────────────────────────────────────────────────────
    # FASHION
    # ─────────────────────────────────────────────────────────────────
    Vertical.FASHION: {
        "best_styles": [
            "lifestyle_mood",
            "product_demo",
            "ugc_testimonial",
            "before_after",
        ],
        "best_hooks": ["curiosity", "result_first", "pattern_interrupt"],
        "default_slots": {
            "background_color": "warm golden sunset",
            "surface_type": "rustic wooden table",
            "package_type": "branded tissue-paper wrapped box",
            "model_description": "confident stylish woman in her late 20s",
        },
        "ugc_scripts": [
            (
                "This dress got me five compliments in one night and I need "
                "everyone to know about it. The quality at this price? Insane. "
                "It's from {brand_name}. You're welcome."
            ),
            (
                "Outfit check — everything on my body right now is under "
                "{price_point} and people think I spent a fortune. This "
                "{product_name} from {brand_name} is the hero piece."
            ),
            (
                "PSA — {brand_name} just dropped their {collection_name} and "
                "it's already selling out. I grabbed {product_name} and look. "
                "The fit. The fabric. The way it moves. Run don't walk."
            ),
            (
                "I get asked about this {product_name} every single time I "
                "wear it. It's from {brand_name}. I have it in three colors "
                "now because I have no self-control."
            ),
        ],
        "lifestyle_settings": [
            "golden hour rooftop bar with city skyline in background",
            "cobblestone European street with cafe tables and flowers",
            "minimalist loft apartment with floor-to-ceiling windows",
            "beach boardwalk at sunset, hair moving in ocean breeze",
            "art gallery opening with clean white walls and warm spotlights",
        ],
        "lifestyle_actions": [
            "walks confidently toward camera, fabric flowing with movement",
            "turns to look over shoulder with a subtle smile",
            "steps out of a car door, revealing the full outfit",
            "does a casual spin showing all angles of the piece",
            "sits down at a cafe table, crossing legs elegantly",
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # FITNESS
    # ─────────────────────────────────────────────────────────────────
    Vertical.FITNESS: {
        "best_styles": [
            "before_after",
            "ugc_testimonial",
            "cgi_product",
            "mechanism_animation",
            "lifestyle_mood",
        ],
        "best_hooks": ["result_first", "controversy", "pattern_interrupt"],
        "default_slots": {
            "product_form": "powder tub or shaker bottle",
            "background_color": "intense dark with red/orange accents",
            "ingredient_color": "electric blue energy",
            "target_area": "muscle fibers and mitochondria",
            "surface_type": "gym bench",
        },
        "ugc_scripts": [
            (
                "Before {product_name} versus after. Same workout. Same diet. "
                "The only thing I changed was adding this. {timeframe} apart. "
                "I'm never going back."
            ),
            (
                "My trainer asked me what I'm on because my {metric} went up "
                "{percentage} in {timeframe}. It's {product_name}. That's it. "
                "No secret. Just this stuff."
            ),
        ],
        "doctor_scripts": [
            (
                "As a sports medicine physician, I've tested dozens of "
                "{product_category} products. Most are underdosed garbage. "
                "{product_name} uses {dosage} of {ingredient} — that's the "
                "clinically effective dose that actual studies are based on. "
                "There's a difference between what works and what's marketed."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # FINANCE / FINTECH
    # ─────────────────────────────────────────────────────────────────
    Vertical.FINANCE: {
        "best_styles": [
            "advertorial_hook",
            "ugc_testimonial",
            "mechanism_animation",
            "native_longform",
        ],
        "best_hooks": ["question", "controversy", "curiosity"],
        "default_slots": {
            "background_color": "deep navy with gold accents",
            "ingredient_color": "green (money) transitioning to gold",
        },
        "ugc_scripts": [
            (
                "Okay I don't usually talk about money on here but I have to. "
                "I started using {product_name} {timeframe} ago and my "
                "{financial_metric} has {result}. I literally cannot believe "
                "I didn't know about this sooner."
            ),
            (
                "Someone explain to me why nobody told me about {product_name}. "
                "I've been {old_method} like an idiot for {duration} when I "
                "could have been {new_benefit} this whole time."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # SAAS / SOFTWARE
    # ─────────────────────────────────────────────────────────────────
    Vertical.SAAS: {
        "best_styles": [
            "product_demo",
            "native_longform",
            "ugc_testimonial",
            "before_after",
        ],
        "best_hooks": ["result_first", "question", "pattern_interrupt"],
        "default_slots": {
            "background_color": "clean white with subtle gradients",
        },
        "ugc_scripts": [
            (
                "I just saved {time_saved} hours this week using {product_name}. "
                "Let me show you what it does — look. This used to take me "
                "{old_time}. Now it's {new_time}. I'm actually angry nobody "
                "told me about this sooner."
            ),
            (
                "My team switched to {product_name} {timeframe} ago. Our "
                "{metric} went from {before} to {after}. This isn't an ad, "
                "I'm genuinely obsessed with this tool."
            ),
        ],
    },
    # ─────────────────────────────────────────────────────────────────
    # FOOD & BEVERAGE
    # ─────────────────────────────────────────────────────────────────
    Vertical.FOOD_BEVERAGE: {
        "best_styles": [
            "cgi_product",
            "product_demo",
            "lifestyle_mood",
            "ugc_testimonial",
        ],
        "best_hooks": ["pattern_interrupt", "curiosity", "result_first"],
        "default_slots": {
            "product_form": "bottle or can",
            "background_color": "vibrant brand-colored gradient",
            "ingredient_color": "natural fruit/ingredient hues",
            "surface_type": "wet condensation-covered surface",
            "texture_visual": "crisp refreshing liquid with bubbles",
        },
        "ugc_scripts": [
            (
                "I'm actually addicted to this flavor. It's {product_name} "
                "and it tastes like {taste_description} but with {benefit}. "
                "This is my third one today. No shame."
            ),
        ],
    },
}
