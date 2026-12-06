"""Tests for URL → Ad SKILL v3 prompt assembly."""

from __future__ import annotations

from url_to_ad_prompts import (
    URL_TO_AD_DURATION_S,
    URL_TO_AD_NUM_SECTIONS,
    _apply_url_to_ad_multisegment_plan,
    _sanitize_s1_dialogue,
    _sanitize_s2_dialogue,
    build_s1_prompt,
    dialogue_needs_tripod,
    generate_seedance_bundle,
    product_needs_tripod,
    product_needs_walking_to_tripod,
    resolve_multisegment_styles,
    resolve_style_id,
)
from seedance_prompt_builder import (
    _normalize_grip_phrase,
    _resolve_tripod_grip_clause,
    skill_v3_compliance_issues,
)


def test_speaker_product_uses_hybrid_style():
    analysis = {
        "product_name": "Bose SoundLink Max",
        "product_description": "Portable bluetooth speaker with deep bass",
        "key_benefits": ["20 hour battery"],
    }
    assert resolve_style_id(analysis) == "walking_to_tripod_hybrid"
    assert product_needs_walking_to_tripod(analysis) is True
    assert product_needs_tripod(analysis) is False


def test_jbl_headphones_desk_lift_forces_hybrid():
    analysis = {
        "product_name": "JBL Tune 770NC",
        "product_description": "Wireless over-ear headphones",
        "key_benefits": ["ANC", "70h battery"],
    }
    fields = {
        "dialogue_with_action_cues": (
            '"Okay so these are the JBL Tune 770NC," '
            "she reaches to the desk and picks up the black headphones with both hands."
        ),
        "two_handed_action": "lifting the headphones from the desk into frame",
    }
    assert dialogue_needs_tripod(fields["dialogue_with_action_cues"])
    assert resolve_style_id(analysis, fields=fields) == "walking_to_tripod_hybrid"


def test_build_hybrid_s1_uses_rule_65_blocks():
    analysis = {
        "product_name": "JBL Tour One M3",
        "product_description": "Wireless over-ear headphones",
        "hooks": [{"hook_text": "these headphones are insane"}],
    }
    fields = {
        "dialogue_with_action_cues": (
            '"Okay so these are the JBL Tour One M3," '
            "she walks toward her desk then picks up the black headphones with both hands."
        ),
        "two_handed_action": "picking up the JBL Tour One M3 headphones from the desk with both hands",
        "product_name": "JBL Tour One M3",
        "iris_color": "warm brown",
    }
    prompt = build_s1_prompt(analysis, "walking_to_tripod_hybrid", fields=fields)
    assert "walking-to-tripod" in prompt.lower()
    assert "three distinct phases" in prompt
    assert "pre-positioned on the desk" in prompt
    assert "set-down beat" in prompt.lower() or "sets the iPhone into" in prompt
    assert "free left hand starts empty" in prompt.lower()
    assert prompt.count("Realism guardrails:") == 1
    assert not skill_v3_compliance_issues(prompt, format_mode="walking_to_tripod", segment_index=0)


def test_build_tripod_s1_uses_skill_verbatim_blocks():
    analysis = {
        "product_name": "Bose SoundLink Max",
        "product_description": "Portable speaker",
        "hooks": [{"hook_text": "your speaker sounds like a tin can"}],
    }
    fields = {
        "dialogue_with_action_cues": (
            '"Your portable speaker sounds like a tin can?" '
            'then a beat then "Y\'all, I got the Bose SoundLink Max."'
        ),
        "per_line_delivery": (
            '"Your portable speaker sounds like a tin can?" delivered mock-incredulous. '
            '"Y\'all, I got the Bose SoundLink Max" with mic proximity warming as she leans in.'
        ),
        "expression_arc": "starts mock-incredulous, builds into excited reveal, ends confident smirk",
        "setting": "a sunlit bedroom desk nook",
        "wardrobe": "soft oversized grey crewneck, soft loose messy bun with flyaways",
        "held_object": "the Bose SoundLink Max speaker on the desk",
        "two_handed_action": "lifting the Bose SoundLink Max speaker into frame",
        "product_name": "Bose SoundLink Max",
        "iris_color": "warm brown",
    }
    prompt = build_s1_prompt(analysis, "tripod_seated", fields=fields)
    assert prompt.startswith("UGC creator, iPhone handheld, real person on iPhone.")
    assert prompt.index("UGC creator") < prompt.index("[Image1]")
    assert prompt.index("[Image1]") < prompt.index("@image_1")
    assert "tabletop tripod" in prompt.lower()
    assert "Realism guardrails:" in prompt
    assert "four specific ambient sources" in prompt
    assert "no background music" in prompt.lower() or "no music" in prompt.lower()
    assert "Voice direction:" in prompt
    assert "Lighting:" in prompt
    assert "Expression starts" in prompt
    assert "Setting:" in prompt
    assert "rapid-fire like she's mid-rant" in prompt
    assert prompt.count("warm brown") >= 2
    assert "hazel-brown" not in prompt
    assert "lift beats only" in prompt
    assert prompt.count("Realism guardrails:") == 1
    dialogue_pos = prompt.index('"Your portable speaker')
    voice_pos = prompt.index("Voice direction:")
    assert dialogue_pos < voice_pos
    guard_pos = prompt.index("Realism guardrails:")
    final_pos = prompt.index("Preserve exact photorealistic")
    assert guard_pos < final_pos
    assert prompt.endswith("9:16 vertical.")
    assert "walking selfie" not in prompt.lower()


def test_generate_bundle_defaults():
    assert URL_TO_AD_DURATION_S == 30
    assert URL_TO_AD_NUM_SECTIONS == 2


def test_multisegment_headphones_uses_walking_s1_tripod_s2():
    analysis = {
        "product_name": "JBL Tune 770NC",
        "product_description": "Wireless over-ear headphones",
        "key_benefits": ["70h battery"],
        "suggested_cta": "Link in bio.",
    }
    s1, s2 = resolve_multisegment_styles(analysis, num_sections=2)
    assert s1 == "walking_selfie_default"
    assert s2 == "tripod_seated"
    assert resolve_style_id(analysis) == "walking_to_tripod_hybrid"


def test_sanitize_s1_strips_cta_and_product_reveal():
    analysis = {
        "product_name": "Bose SoundLink Max",
        "suggested_cta": "Grab yours today.",
    }
    bloated = (
        '"Your speaker sounds like a tin can?" she walks. '
        '"Okay this is the Bose SoundLink Max," she lifts it from the desk. '
        '"Grab yours today."'
    )
    out = _sanitize_s1_dialogue(bloated, analysis, product_name="Bose SoundLink Max")
    assert "Grab yours today" not in out
    assert "Bose SoundLink Max" not in out
    assert "tin can" in out


def test_sanitize_s2_drops_repeated_hook():
    analysis = {
        "hooks": [{"hook_text": "Your speaker sounds like a tin can?"}],
        "suggested_cta": "Link in bio.",
    }
    s2 = (
        '"Your speaker sounds like a tin can?" she leans in. '
        '"This is the speaker," she lifts it. '
        '"Link in bio."'
    )
    out = _sanitize_s2_dialogue(s2, analysis)
    assert "tin can" not in out
    assert "Link in bio" in out


def test_grip_normalize_avoids_double_the():
    assert _normalize_grip_phrase("the the rim") == "the rim"
    clause = _resolve_tripod_grip_clause(
        {"grip_description": "the rim", "held_object": "ceramic mug", "product_name": ""}
    )
    assert "the the" not in clause.lower()
    assert "grips the rim of" in clause.lower()


def test_apply_multisegment_plan_splits_hook_and_cta():
    analysis = {
        "product_name": "Bose SoundLink Max",
        "product_description": "Portable bluetooth speaker",
        "key_benefits": ["Deep bass"],
        "suggested_cta": "Grab yours today.",
        "hooks": [{"hook_text": "Your speaker sounds like a tin can?"}],
    }
    fields = {
        "s1_dialogue_with_action_cues": (
            '"Your portable speaker sounds like a tin can?" she walks through her apartment '
            "with the phone in her outstretched arm."
        ),
        "s2_dialogue_with_action_cues": (
            '"Okay this is the Bose SoundLink Max," she lifts the speaker from the desk with both hands. '
            'then a beat then "Deep bass for real," she leans in. '
            'then a beat then "Grab yours today."'
        ),
        "product_name": "Bose SoundLink Max",
        "held_object": "Bose SoundLink Max speaker on the desk",
        "two_handed_action": "lifting the Bose SoundLink Max speaker into frame",
    }
    plan = {
        "sections": [
            {"label": "Full ad", "script": "old combined script with CTA"},
            {"label": "Extra", "script": "duplicate"},
        ],
        "num_sections": 2,
    }
    out = _apply_url_to_ad_multisegment_plan(
        plan, fields=fields, analysis=analysis, num_sections=2
    )
    s1, s2 = out["sections"][0], out["sections"][1]
    assert s1["seedance_style_id"] == "walking_selfie_default"
    assert s2["seedance_style_id"] == "tripod_seated"
    assert s1["label"] == "Hook"
    assert s2["label"] == "Product & CTA"
    assert "Grab yours today" not in s1["script"]
    assert "Grab yours today" in s2["script"]
    assert "two_handed_action" not in s1
    assert s2.get("two_handed_action")
    assert "motion_prompt" not in s1
    assert "motion_prompt" not in s2
    assert "held_object" not in s1
    assert s1.get("held_object_walking")


def test_generate_bundle_multisegment_motion_prompts(monkeypatch):
    analysis = {
        "product_name": "JBL Tune 770NC",
        "product_description": "Wireless over-ear headphones",
        "key_benefits": ["ANC"],
        "suggested_cta": "Link in bio.",
        "hooks": [{"hook_text": "These headphones are insane"}],
    }
    fields = {
        "s1_dialogue_with_action_cues": (
            '"These headphones are insane," she walks toward her desk holding the phone out.'
        ),
        "s2_dialogue_with_action_cues": (
            '"This is the JBL Tune 770NC," she picks them up from the desk with both hands. '
            'then a beat then "ANC is actually crazy," she leans in. '
            'then a beat then "Link in bio."'
        ),
        "product_name": "JBL Tune 770NC",
        "two_handed_action": "picking up the JBL Tune 770NC from the desk with both hands",
        "held_object": "JBL Tune 770NC headphones on the desk",
        "setting": "a sunlit bedroom desk nook",
        "wardrobe": "soft grey crewneck, messy bun",
        "iris_color": "warm brown",
    }

    def _fake_llm(*args, **kwargs):
        return fields

    def _fake_plan(concept, **kwargs):
        return {
            "sections": [
                {"label": "Combined", "script": "full ad with CTA", "duration_s": 15},
                {"label": "Part 2", "script": "more", "duration_s": 15},
            ],
            "num_sections": 2,
            "target_seconds": 30,
        }

    monkeypatch.setattr("url_to_ad_prompts.llm_creative_fields", lambda *a, **k: fields)
    monkeypatch.setattr("url_to_ad_prompts.build_s1_prompt", lambda *a, **k: "WALKING_S1_STUB")

    bundle = generate_seedance_bundle(analysis, plan_generator=_fake_plan)
    sections = bundle["sections"]
    assert len(sections) == 2
    s1_mp = sections[0]["motion_prompt"]
    s2_mp = sections[1]["motion_prompt"]
    assert "Link in bio" not in s1_mp
    assert "walking selfie" in s1_mp.lower() or "low-angle" in s1_mp.lower()
    assert "this is segment 2" in s2_mp.lower()
    assert "tabletop tripod" in s2_mp.lower() or "tripod" in s2_mp.lower()
    assert "three distinct phases" not in s1_mp.lower()
