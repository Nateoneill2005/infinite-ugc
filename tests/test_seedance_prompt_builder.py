"""Tests for SKILL v3 seedance_prompt_builder."""

from seedance_prompt_builder import (
    AVATAR_IDENTITY_REF,
    DEFAULT_IRIS_COLOR,
    LEAD_POSITION_BIAS,
    apply_avatar_identity_prefix,
    apply_skill_v3_motion_to_plan,
    build_b2b_desk_s1_prompt,
    build_conditional_product_grip_clause,
    build_s1_motion_from_section,
    build_s2_continuation_prompt,
    build_tripod_s1_prompt,
    build_walking_selfie_s1_prompt,
    build_walking_to_tripod_s1_prompt,
    continuation_block,
    ensure_guardrails,
    ensure_lead_bias_once,
    extract_s1_continuity,
    finalize_section_prompt,
    is_full_seedance_prompt,
    parse_continuity_from_motion_prompt,
    preview_prompt_from_section,
    sanitize_tts_breakers,
    skill_v3_compliance_issues,
    strip_hair_touch_cues,
    with_anti_slick_hair,
)
from seedance_styles import effective_seedance_style_id


def test_continuation_uses_s1_context_not_hardcoded_baseline():
    s1 = {
        "hairstyle": "soft blonde clipped back with claw clip",
        "wardrobe": "blue athletic Chelsea soccer jersey",
        "face_imperfection": "beauty mark on her right cheek",
        "iris_color": "blue-grey",
        "held_object": "clear plastic container of pineapple chunks",
    }
    block = continuation_block(1, 3, 45, s1_context=s1, format_mode="walking")
    assert "blue athletic Chelsea soccer jersey" in block
    assert "blue-grey" in block
    assert "beauty mark on her right cheek" in block
    assert "beauty mark just below her left jawline" not in block


def test_hybrid_s1_has_rule_65_markers():
    p = build_walking_to_tripod_s1_prompt(
        setting="sunlit bedroom desk nook",
        wardrobe="grey crewneck, soft loose messy bun with flyaways",
        opening_expression="curious smirk",
        delivery_energy="excited energy",
        dialogue_block='"Hey y\'all." Small head tilt then she lifts the headphones.',
        persona_voice="casual voice",
        per_line_delivery="",
        two_handed_action="picking up the JBL headphones from the desk with both hands",
        product_on_desk="matte black JBL Tour One M3 over-ear headphones sitting on the wooden desk",
        product_name="JBL Tour One M3",
        iris_color="warm brown",
    )
    assert "walking-to-tripod" in p.lower()
    assert "three distinct phases" in p
    assert not skill_v3_compliance_issues(p, format_mode="walking_to_tripod", segment_index=0)


def test_tripod_s1_has_canonical_14_component_structure():
    p = build_tripod_s1_prompt(
        setting="cozy college bedroom at her desk",
        wardrobe="black tank top",
        opening_expression="a curious smirk",
        delivery_energy="calm energy",
        dialogue_block='"Okay so listen." then a small head tilt.',
        persona_voice="casual voice",
        per_line_delivery='"Okay so listen" delivered fast.',
        lighting="natural window light only, warm neutral tone",
        setting_objects="desk details.",
        expression_arc="starts curious, ends warm",
        two_handed_action="eating from a container",
        held_object="a clear plastic container",
        product_name="Bose SoundLink Max",
    )
    assert p.startswith(LEAD_POSITION_BIAS)
    assert AVATAR_IDENTITY_REF.strip() in p
    assert p.index(LEAD_POSITION_BIAS) < p.index(AVATAR_IDENTITY_REF)
    assert p.index(AVATAR_IDENTITY_REF) < p.index("@image_1")
    assert "tabletop tripod" in p
    assert "NOT handheld" in p
    assert "no visible outstretched arm geometry" in p.lower()
    assert "single continuous unedited take" in p
    dialogue_pos = p.index('"Okay so listen."')
    voice_pos = p.index("Voice direction:")
    lighting_pos = p.index("Lighting:")
    guard_pos = p.index("Realism guardrails:")
    final_pos = p.index("Preserve exact photorealistic")
    assert dialogue_pos < voice_pos < lighting_pos < guard_pos < final_pos
    assert "Expression starts" in p
    assert "Setting:" in p
    assert p.count("Realism guardrails:") == 1
    assert "rapid-fire like she's mid-rant" in p
    assert "measured" not in p.lower()
    assert p.count(DEFAULT_IRIS_COLOR) >= 2
    assert "hazel-brown" not in p
    assert "lift beats only" in p
    assert p.endswith("9:16 vertical.")


def test_walking_s1_includes_final_spec_and_avatar_order():
    p = build_walking_selfie_s1_prompt(
        setting="sunlit apartment",
        wardrobe="grey hoodie",
        opening_expression="curious smile",
        delivery_energy="excited energy",
        dialogue_block='"Hey y\'all." Small head tilt.',
        persona_voice="casual voice",
        per_line_delivery="",
    )
    assert p.index(LEAD_POSITION_BIAS) < p.index(AVATAR_IDENTITY_REF)
    assert "Preserve exact photorealistic" in p
    assert p.count("Realism guardrails:") == 1
    assert is_full_seedance_prompt(p)


def test_ensure_guardrails_skips_complete_prompt():
    full = build_tripod_s1_prompt(
        setting="desk nook",
        wardrobe="grey crewneck",
        opening_expression="smirk",
        delivery_energy="energy",
        dialogue_block='"Hi."',
        persona_voice="casual",
        per_line_delivery="",
    )
    again = ensure_guardrails(full, format_mode="tripod")
    assert again.count("Realism guardrails:") == 1
    assert again.count("Preserve exact photorealistic") == 1


def test_apply_avatar_identity_prefix_after_lead():
    motion = f"{LEAD_POSITION_BIAS} Vertical 9:16 seated selfie."
    out = apply_avatar_identity_prefix(motion, AVATAR_IDENTITY_REF)
    assert out.startswith(LEAD_POSITION_BIAS)
    assert out.index(LEAD_POSITION_BIAS) < out.index("[Image1]")
    assert out.count("avatar identity reference") == 1


def test_build_conditional_product_grip_clause():
    grip = build_conditional_product_grip_clause("Bose SoundLink Max")
    assert "lift beats only" in grip
    assert "thumbs wrapped around the front grille edges" in grip
    assert "rests on the desk surface" in grip


def test_finalize_s2_tripod_uses_tripod_continuation_opening():
    s1 = {
        "wardrobe": "black tank top",
        "iris_color": "brown",
        "setting": "college bedroom desk",
    }
    s2 = finalize_section_prompt(
        "Vertical 9:16 seated selfie video filmed on an iPhone propped on a small tabletop tripod. "
        'She says, "More dialogue here."',
        segment_index=1,
        total_segments=3,
        total_seconds=45,
        seedance_style_id="tripod_seated",
        s1_section=s1,
    )
    assert "stays locked at face level" in s2
    assert "black tank top" in s2
    assert "this is segment 2" in s2.lower()


def test_ensure_lead_bias_deduplicates():
    dup = f"{LEAD_POSITION_BIAS} {LEAD_POSITION_BIAS} Vertical 9:16 video."
    fixed = ensure_lead_bias_once(dup)
    assert fixed.lower().count("ugc creator, iphone handheld") == 1


def test_extract_s1_continuity():
    sec = {"wardrobe": "denim shirt", "iris_color": "green", "ambient_sound_3": "chair creak"}
    ctx = extract_s1_continuity(sec)
    assert ctx["wardrobe"] == "denim shirt"
    assert ctx["iris_color"] == "green"


def test_anti_slick_hair_appended():
    out = with_anti_slick_hair("soft low loose bun")
    assert "NOT slicked back" in out


def test_sanitize_tts_breakers():
    assert "turns out" in sanitize_tts_breakers("She said apparently this works.")


def test_strip_hair_touch_cues():
    raw = 'She says hi, brushing a stray strand behind her ear, then waves.'
    assert "brushing a stray strand" not in strip_hair_touch_cues(raw).lower()


def test_b2b_s1_has_laptop_ui_shape():
    p = build_b2b_desk_s1_prompt(dialogue_block='"Check this inbox."')
    assert "three-quarter angle" in p
    assert "no charts" in p.lower()
    assert "ticket rows" in p
    assert "Preserve exact photorealistic" in p
    assert "rapid-fire like she's mid-rant" in p


def test_auto_tripod_finalize():
    s2 = finalize_section_prompt(
        "Vertical 9:16 seated selfie on tripod. She says more.",
        segment_index=1,
        total_segments=5,
        total_seconds=75,
        seedance_style_id=effective_seedance_style_id(
            "walking_selfie_default", num_sections=5, duration_s=75
        ),
    )
    assert "stays locked at face level" in s2


def test_build_s1_from_section_always_skill_compliant():
    sec = {
        "script": "Your speaker sounds like a tin can?",
        "setting": "cozy home office at her desk",
        "product_name": "Bose SoundLink Max",
    }
    p = build_s1_motion_from_section(sec, format_mode="tripod")
    assert is_full_seedance_prompt(p, format_mode="tripod")
    assert not skill_v3_compliance_issues(p, format_mode="tripod", segment_index=0)


def test_preview_s1_rebuilds_instead_of_raw_llm_prose():
    broken = (
        "UGC creator, iPhone handheld. She says hi. Realism guardrails: short block only."
    )
    sec = {
        "motion_prompt": broken,
        "script": '"Then I got the Bose SoundLink Max." She lifts the speaker.',
        "seedance_style_id": "tripod_seated",
        "product_name": "Bose SoundLink Max",
    }
    p = preview_prompt_from_section(
        sec,
        segment_index=0,
        total_segments=1,
        total_seconds=15,
        seedance_style_id="tripod_seated",
    )
    assert "Voice direction:" in p
    assert "Lighting:" in p
    assert broken not in p
    assert is_full_seedance_prompt(p, format_mode="tripod")


def test_apply_skill_v3_motion_to_plan():
    plan = {
        "target_seconds": 30,
        "sections": [
            {
                "script": "Hook line here.",
                "seedance_style_id": "walking_selfie_default",
            },
            {
                "script": "Continuation line.",
                "motion_prompt": "Vertical 9:16 walking selfie. She says more.",
                "seedance_style_id": "walking_selfie_default",
            },
        ],
    }
    out = apply_skill_v3_motion_to_plan(plan, duration_s=30)
    s1 = out["sections"][0]["motion_prompt"]
    assert is_full_seedance_prompt(s1, format_mode="walking")
    assert "this is segment 2" in out["sections"][1]["motion_prompt"].lower()


def test_s2_lean_rebuild_not_llm_essay():
    s1 = {
        "wardrobe": "soft grey crewneck",
        "iris_color": "warm brown",
        "face_imperfection": "beauty mark below left jawline",
        "setting": "sunlit desk nook",
        "product_name": "JBL Tune 770NC",
        "motion_prompt": build_tripod_s1_prompt(
            setting="sunlit desk nook",
            wardrobe="soft grey crewneck",
            opening_expression="smirk",
            delivery_energy="excited energy",
            dialogue_block='"Hook line."',
            persona_voice="casual voice",
            per_line_delivery="",
            product_name="JBL Tune 770NC",
        ),
    }
    essay = (
        "Vertical 9:16 walking selfie video filmed on an iPhone. "
        "Vertical 9:16 seated selfie on tripod. She wears a cream sweater. "
        "Realism guardrails: short."
    )
    s2 = preview_prompt_from_section(
        {
            "script": '"And the ANC is actually insane," she leans in.',
            "motion_prompt": essay,
            "seedance_style_id": "tripod_seated",
            "product_name": "JBL Tune 770NC",
        },
        segment_index=1,
        total_segments=2,
        total_seconds=30,
        seedance_style_id="tripod_seated",
        s1_section=s1,
    )
    lower = s2.lower()
    assert "this is segment 2" in lower
    assert "voice direction:" in lower
    assert "warm brown" in lower
    assert "cream sweater" not in lower
    assert "walking selfie video filmed" not in lower
    assert essay not in s2
    assert "@image_2" in lower or "jbl tune 770nc" in lower


def test_build_s2_continuation_tripod():
    s1 = {"wardrobe": "black tank", "iris_color": "brown", "setting": "desk"}
    p = build_s2_continuation_prompt(
        {"script": '"More here."', "product_name": "JBL Tune 770NC"},
        segment_index=1,
        total_segments=2,
        total_seconds=30,
        s1_section=s1,
        format_mode="tripod",
    )
    assert p.index(LEAD_POSITION_BIAS) < p.lower().index("this is segment 2")
    assert "stays locked at face level" in p
    assert "Voice direction:" in p
    assert "black tank" in p


def test_extract_s1_from_motion_prompt():
    motion = (
        "across her blue-grey irises and a small natural beauty mark on her right cheek. "
        "four specific ambient sources of the cozy bedroom: birds outside, vent hum, "
        "chair creak, fabric rustle."
    )
    ctx = extract_s1_continuity({"motion_prompt": motion})
    assert ctx["iris_color"] == "blue-grey"
    assert "right cheek" in ctx["face_imperfection"]
