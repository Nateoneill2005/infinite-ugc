"""Tests for SKILL.md loader → LLM prompt injection."""

from seedance_skill_loader import (
    creative_fields_system_prompt,
    extract_plan_format_rules_for_llm,
    humanizer_system_prompt,
    load_seedance_skill_text,
    plan_script_dialogue_addon,
    skill_file_path,
)


def test_skill_loads_from_skills_directory():
    path = skill_file_path()
    assert path is not None
    text = load_seedance_skill_text()
    assert "Rule 65" in text or "Walking-to-tripod hybrid" in text
    assert len(text) > 50_000


def test_plan_rules_include_hybrid_and_tripod():
    rules = extract_plan_format_rules_for_llm()
    assert "Rule 61" in rules or "tripod" in rules.lower()
    assert "Rule 65" in rules or "walking-to-tripod" in rules.lower()


def test_creative_fields_prompt_includes_format_rules():
    prompt = creative_fields_system_prompt()
    assert "SEEDANCE UGC DIALOGUE RULES" in prompt
    assert "FORMAT & COMPLIANCE RULES" in prompt
    assert "Rule 65" in prompt or "walking_to_tripod" in prompt


def test_plan_dialogue_addon_composes():
    addon = plan_script_dialogue_addon()
    assert "MULTI-SEGMENT SCRIPT RULES" in addon


def test_humanizer_loads_from_skill():
    prompt = humanizer_system_prompt()
    assert "humanize" in prompt.lower()
    assert "em dash" in prompt.lower() or "em dashes" in prompt.lower()
