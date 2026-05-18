"""Script generation for ad creatives.

Generates complete ad scripts (hook + body + CTA) for different
styles and verticals using slot-filling and optional LLM expansion.
"""

from dataclasses import dataclass, field


@dataclass
class AdScript:
    """A complete ad script with hook, body, and CTA segments."""

    hook_text: str
    body_text: str
    cta_text: str
    hook_type: str
    style: str
    vertical: str
    duration_seconds: int = 30
    slots_used: dict = field(default_factory=dict)

    @property
    def full_script(self) -> str:
        """Combined script for voiceover or talking-head generation."""
        return f"{self.hook_text} {self.body_text} {self.cta_text}"

    @property
    def timing_breakdown(self) -> dict:
        """Approximate timing split for a 15-30s ad."""
        total = self.duration_seconds
        return {
            "hook": {"start": 0, "end": 3, "text": self.hook_text},
            "body": {"start": 3, "end": total - 5, "text": self.body_text},
            "cta": {"start": total - 5, "end": total, "text": self.cta_text},
        }


# ─────────────────────────────────────────────────────────────────────────────
# CTA TEMPLATES
# ─────────────────────────────────────────────────────────────────────────────

CTA_TEMPLATES = {
    "urgency": [
        "Tap the link below before it sells out.",
        "Limited stock — grab yours now.",
        "This offer ends tonight. Don't miss it.",
        "Only {quantity} left at this price.",
    ],
    "risk_reversal": [
        "Try it risk-free for 30 days. Full refund if you don't love it.",
        "Money-back guarantee. You literally can't lose.",
        "Zero risk. Full refund if it doesn't work for you.",
    ],
    "social_proof": [
        "Join {customer_count} people who already made the switch.",
        "{customer_count} five-star reviews can't be wrong.",
        "See why {customer_count} people chose {product_name}.",
    ],
    "direct": [
        "Click the link below to get started.",
        "Tap shop now to see pricing.",
        "Link in bio. You'll thank me later.",
        "Get yours at the link below.",
    ],
    "discount": [
        "Use code {discount_code} for {discount_percent} off your first order.",
        "{discount_percent} off today only. Link below.",
        "First-time buyers get {discount_percent} off automatically.",
    ],
}

# ─────────────────────────────────────────────────────────────────────────────
# BODY TEMPLATES (per style)
# ─────────────────────────────────────────────────────────────────────────────

BODY_TEMPLATES = {
    "mechanism": [
        (
            "Here's why it works. Most {competitor_category} products only "
            "address the symptoms. {product_name} targets the root cause — "
            "{root_cause}. Using {mechanism}, it {action} in as little as "
            "{timeframe}."
        ),
        (
            "{product_name} contains {dosage} of {ingredient}. That's "
            "{comparison} more than leading brands. And because of "
            "{mechanism}, your body absorbs {absorption_rate} of it."
        ),
    ],
    "story": [
        (
            "I struggled with {problem} for {duration}. I tried everything — "
            "{failed_solutions}. Nothing worked. Then {discovery_moment}. "
            "Within {timeframe}, I noticed {first_result}. After {longer_time}, "
            "{full_result}."
        ),
        (
            "My {relationship} kept telling me about {product_name}. I "
            "ignored it for months. Finally tried it and within {timeframe} "
            "my {metric} completely changed. I've been using it for "
            "{duration} now and I'm never going back."
        ),
    ],
    "social_proof": [
        (
            "Over {customer_count} people have switched to {product_name}. "
            "Average rating: {rating} stars. Here's what they're saying: "
            "'{testimonial_quote}' — {customer_name}"
        ),
        (
            "{expert_type} {expert_name} recommends {product_name}. "
            "'{expert_quote}'. Join the {customer_count} people who "
            "already made the switch."
        ),
    ],
    "comparison": [
        (
            "Compared to {competitor_name}: {product_name} has "
            "{advantage_1}, {advantage_2}, and {advantage_3}. "
            "At {price_comparison} the price. There's a reason "
            "{customer_count} people switched."
        ),
    ],
    "demo": [
        (
            "Watch this. I'm going to {demo_action} using {product_name}. "
            "See how {demo_result}? That's {mechanism} in action. "
            "No other {product_category} does this."
        ),
    ],
}

# ─────────────────────────────────────────────────────────────────────────────
# DOCTOR AVATAR FULL SCRIPTS
# Complete scripts for Kling 3.0 lip-sync generation
# ─────────────────────────────────────────────────────────────────────────────

DOCTOR_FULL_SCRIPTS = {
    "authority_recommend": (
        "As a {specialty} with {years} years of experience, I've seen "
        "patients try everything for {problem}. Most products on the "
        "market are poorly formulated — they simply can't deliver results "
        "because {reason_competitor_fails}. {product_name} is different. "
        "It uses {mechanism} to deliver {ingredient} directly where your "
        "body needs it. I've been recommending it to my patients for "
        "{timeframe} and the results speak for themselves. If you're "
        "serious about {goal}, give it a try."
    ),
    "warning_reveal": (
        "I need to warn you about something. If you're currently taking "
        "{common_product} for {problem}, you should know that recent "
        "research from {institution} found that {negative_finding}. "
        "That's why I now recommend {product_name} instead. It "
        "{mechanism_explanation} without {common_side_effect}. My "
        "patients have reported {positive_result} within {timeframe}."
    ),
    "myth_buster": (
        "There's a myth I hear every day in my practice — that "
        "{common_myth}. The truth is {actual_truth}. This is exactly "
        "why {product_name} was formulated the way it was. Instead of "
        "{old_approach}, it {new_approach}. The science is clear on "
        "this. If you've been struggling with {problem}, this is the "
        "approach I'd recommend."
    ),
    "personal_use": (
        "I don't usually recommend specific brands, but I have to make "
        "an exception for {product_name}. I actually use it myself — "
        "every day. As a {specialty}, I understand what the body needs "
        "at a cellular level, and this formula checks every box. "
        "{dosage} of {ingredient}, {mechanism} for absorption, and "
        "no {negative_ingredient}. It's what I give my own family."
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# DOCTOR DESCRIPTIONS (for Kling 3.0 character prompts)
# ─────────────────────────────────────────────────────────────────────────────

DOCTOR_DESCRIPTIONS = [
    "Male doctor in his 50s, silver hair, wire-frame glasses, white lab coat, warm authoritative voice",
    "Female doctor in her 40s, dark hair in a professional bun, stethoscope, calm reassuring voice",
    "Male doctor in his 40s, clean-shaven, blue scrubs, friendly approachable voice",
    "Female doctor in her 30s, blonde hair, modern clinic setting, energetic confident voice",
    "Male doctor in his 60s, distinguished grey beard, reading glasses on nose, wise grandfatherly voice",
]

# ─────────────────────────────────────────────────────────────────────────────
# UGC PERSON DESCRIPTIONS (for Kling 3.0 character prompts)
# ─────────────────────────────────────────────────────────────────────────────

UGC_PERSON_DESCRIPTIONS = [
    "Woman in her late 20s, casual t-shirt, messy bun, no makeup, relatable everyday look",
    "Man in his early 30s, hoodie, stubble, speaking from his apartment",
    "Woman in her 40s, put-together but casual, kitchen background, mom energy",
    "Guy in his mid-20s, athletic build, gym clothes, post-workout glow",
    "Woman in her early 30s, stylish but approachable, natural makeup, bedroom background",
    "Man in his late 30s, business casual, home office background, professional but relaxed",
]

UGC_SETTINGS = [
    "bedroom with unmade bed visible in background, morning light through curtains",
    "bathroom mirror selfie angle, ring light visible, toiletries on counter",
    "kitchen counter with coffee mug and morning mess, natural window light",
    "car parked, phone mounted on dashboard, natural daylight",
    "living room couch, throw blanket, TV visible in background, cozy vibes",
    "backyard patio, afternoon sun, plants visible, casual outdoor setting",
]
