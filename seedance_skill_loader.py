"""Load UGC SKILL.md files and extract rules for LLM prompts."""

from __future__ import annotations

import logging
import re
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent

SEEDANCE_SKILL_PATHS = (
    ROOT / "skills" / "SKILL (4).md",
    ROOT / ".cursor" / "skills" / "seedance-ugc-prompts" / "SKILL.md",
    ROOT / "new skill" / "SKILL.md",
    ROOT / "SKILL.md",
)

HUMANIZER_SKILL_PATHS = (
    ROOT / ".cursor" / "skills" / "humanizer" / "SKILL.md",
    ROOT / "skills" / "humanizer" / "SKILL.md",
)

# Cap injected dialogue rules (~4k tokens) — full skill is too large for every call.
MAX_DIALOGUE_PROMPT_CHARS = 14_000
MAX_PLAN_RULES_CHARS = 12_000
MAX_HUMANIZER_PROMPT_CHARS = 10_000


def _read_first_existing(paths: tuple[Path, ...]) -> tuple[str, Path | None]:
    for path in paths:
        if path.is_file():
            try:
                return path.read_text(encoding="utf-8"), path
            except OSError as exc:
                logger.warning("skill read failed %s: %s", path, exc)
    return "", None


@lru_cache(maxsize=1)
def load_seedance_skill_text() -> str:
    """Read canonical Seedance SKILL.md from disk."""
    text, _ = _read_first_existing(SEEDANCE_SKILL_PATHS)
    return text


def skill_file_path() -> Path | None:
    _, path = _read_first_existing(SEEDANCE_SKILL_PATHS)
    return path


@lru_cache(maxsize=1)
def load_humanizer_skill_text() -> str:
    text, _ = _read_first_existing(HUMANIZER_SKILL_PATHS)
    return text


def humanizer_skill_path() -> Path | None:
    _, path = _read_first_existing(HUMANIZER_SKILL_PATHS)
    return path


def _section_between(text: str, start_heading: str, end_heading: str) -> str:
    start = text.find(start_heading)
    if start < 0:
        return ""
    end = text.find(end_heading, start + len(start_heading))
    chunk = text[start:end] if end > 0 else text[start:]
    return chunk.strip()


def _extract_rule_number(text: str, num: int) -> str:
    """Pull one numbered rule from the CRITICAL non-negotiable list."""
    pattern = rf"^{num}\.\s+\*\*(.+?)\*\*(.+?)(?=^\d+\.\s+\*\*|\Z)"
    m = re.search(pattern, text, re.MULTILINE | re.DOTALL)
    if not m:
        return ""
    title = m.group(1).strip()
    body = re.sub(r"\s+", " ", m.group(2).strip())
    return f"Rule {num} — {title}: {body}"


@lru_cache(maxsize=1)
def extract_dialogue_rules_for_llm() -> str:
    """
    Dialogue + anti-salesy rules from SKILL.md for injection into system prompts.
    Cached; re-read skill file on process restart only.
    """
    text = load_seedance_skill_text()
    if not text:
        return _FALLBACK_DIALOGUE_RULES

    parts: list[str] = []

    critical = _section_between(text, "## CRITICAL", "## Canonical")
    if not critical:
        critical = _section_between(text, "## CRITICAL", "## ")
    for n in (6, 9):
        rule = _extract_rule_number(critical, n)
        if rule:
            parts.append(rule)

    naturalistic = _section_between(
        text,
        "### Naturalistic dialogue rules",
        "### Realism guardrails block",
    )
    if naturalistic:
        parts.append("### Naturalistic dialogue (from SKILL)\n" + naturalistic)

    dialogue_section = _section_between(
        text,
        "## Dialogue writing rules",
        "## Natural human behavior menu",
    )
    if dialogue_section:
        parts.append(dialogue_section)

    combined = "\n\n".join(p for p in parts if p).strip()
    if not combined:
        return _FALLBACK_DIALOGUE_RULES
    if len(combined) > MAX_DIALOGUE_PROMPT_CHARS:
        combined = combined[:MAX_DIALOGUE_PROMPT_CHARS] + "\n\n[... dialogue rules truncated ...]"
    return combined


@lru_cache(maxsize=1)
def extract_plan_format_rules_for_llm() -> str:
    """Format selection + compliance rules for LLM plan / URL→Ad generation."""
    text = load_seedance_skill_text()
    if not text:
        return _FALLBACK_PLAN_RULES

    parts: list[str] = []

    hybrid = _section_between(
        text,
        "### Walking-to-tripod hybrid format canonical block",
        "### Tripod-mounted seated format canonical block",
    )
    if hybrid:
        parts.append(
            "### Walking-to-tripod hybrid (Rule 65) — use for desk product reveals after walking\n"
            + hybrid[:4000]
        )

    critical = _section_between(text, "## CRITICAL", "## Canonical")
    if not critical:
        critical = _section_between(text, "## CRITICAL", "## ")
    for n in (7, 10, 12, 13, 41, 58, 61, 62, 63, 64, 65):
        rule = _extract_rule_number(critical, n)
        if rule:
            parts.append(rule)

    combined = "\n\n".join(p for p in parts if p).strip()
    if len(combined) > MAX_PLAN_RULES_CHARS:
        combined = combined[:MAX_PLAN_RULES_CHARS] + "\n\n[... format rules truncated ...]"
    return combined


@lru_cache(maxsize=1)
def extract_humanizer_rules_for_llm() -> str:
    """Humanizer skill body for script_humanizer.py system prompt."""
    text = load_humanizer_skill_text()
    if not text:
        return _FALLBACK_HUMANIZER_RULES

    body = _section_between(text, "## UGC voice target", "## Reference")
    if not body:
        body = text
    # Strip YAML frontmatter if present
    if body.startswith("---"):
        end = body.find("---", 3)
        if end > 0:
            body = body[end + 3 :].strip()
    if len(body) > MAX_HUMANIZER_PROMPT_CHARS:
        body = body[:MAX_HUMANIZER_PROMPT_CHARS] + "\n\n[... humanizer rules truncated ...]"
    return body.strip()


def dialogue_system_addon(*, context: str = "general") -> str:
    """Formatted block to append to LLM system prompts."""
    rules = extract_dialogue_rules_for_llm()
    path = skill_file_path()
    source = str(path) if path else "embedded fallback"
    header = (
        "== SEEDANCE UGC DIALOGUE RULES (from SKILL.md) ==\n"
        f"Source: {source}\n"
        f"Context: {context}\n"
        "Apply to ALL spoken lines (hook_text, full_script, dialogue_with_action_cues, section scripts).\n"
        "NEVER performance-marketer / brochure / NPR voice. Friend-at-a-party energy (Rule 6).\n\n"
    )
    return header + rules


def plan_format_rules_addon(*, context: str = "plan_generation") -> str:
    """Format + compliance rules from SKILL for motion prompt planning."""
    rules = extract_plan_format_rules_for_llm()
    path = skill_file_path()
    source = str(path) if path else "embedded fallback"
    header = (
        "\n\n== SEEDANCE FORMAT & COMPLIANCE RULES (from SKILL.md) ==\n"
        f"Source: {source}\n"
        f"Context: {context}\n"
        "Segment 1 motion_prompt MUST be assembled via SKILL v3 builder — never raw LLM essay.\n"
        "Format routing: walking default | tripod_seated (eat/skincare/cook) | "
        "walking_to_tripod_hybrid (headphones/speakers desk reveal, Rule 65) | b2b_desk_demo.\n\n"
    )
    return header + rules


def humanizer_system_prompt() -> str:
    """System prompt for script_humanizer.py — loaded from humanizer SKILL.md."""
    path = humanizer_skill_path()
    source = str(path) if path else "embedded fallback"
    rules = extract_humanizer_rules_for_llm()
    return (
        "You humanize UGC ad copy and spoken dialogue for Infinite UGC (short-form creator ads).\n"
        f"Rules source: {source}\n\n"
        "Rewrite ONLY the text values you receive. Return valid JSON with the exact same keys.\n"
        "Do NOT rewrite motion prompts, JSON structure, timestamps, or image prompts.\n\n"
        + rules
        + "\n\nReturn JSON only — same keys, humanized string values."
    )


def hooks_analysis_system_prompt() -> str:
    """System prompt for URL → Ad product analysis (hooks + scripts)."""
    return (
        "You are a UGC script strategist for short-form creator ads (Seedance 2.0).\n"
        "Return ONLY valid JSON. No markdown fences.\n"
        "Product facts must be accurate from page context, but ALL spoken copy must follow "
        "the dialogue rules below — not performance-marketer ad copy.\n\n"
        + dialogue_system_addon(context="url_to_ad_product_analysis")
    )


def creative_fields_system_prompt(*, num_sections: int = 2) -> str:
    """System prompt for URL → Ad creative fields JSON."""
    multiseg = ""
    if int(num_sections or 1) >= 2:
        multiseg = (
            "URL-TO-AD uses MULTI-CLIP (2 segments / ~30s total):\n"
            "- s1_dialogue_with_action_cues (alias dialogue_with_action_cues): Segment 1 ONLY — "
            "hook + body (~8-12s spoken). NO product reveal, NO CTA, NO desk pickup. "
            "Walking/handheld action cues only.\n"
            "- s2_dialogue_with_action_cues: Segment 2 ONLY — product reveal + one key benefit + CTA "
            "(~8-12s). Continue the conversation; do NOT repeat the S1 hook.\n"
            "For desk products (headphones, speakers): S1 = walking hook while approaching desk; "
            "S2 = seated at desk, two-handed product lift + CTA. Do NOT cram hybrid Rule 65 "
            "walk+tripod+product into S1 when num_sections>=2.\n\n"
        )
    else:
        multiseg = (
            "Single-clip mode: dialogue_with_action_cues may include hook + body + CTA.\n"
            "If product needs desk pickup with both hands, choreograph Rule 65 hybrid in one clip.\n\n"
        )
    return (
        "You extract creative fields for a Seedance UGC ad. Return JSON only.\n"
        "Each quoted spoken line is followed by a physical action cue (max 2 hand actions per beat).\n"
        "NO voice direction inside the quoted dialogue.\n"
        f"{multiseg}"
        + dialogue_system_addon(context="url_to_ad_creative_fields")
        + plan_format_rules_addon(context="url_to_ad_creative_fields")
    )


def plan_script_dialogue_addon() -> str:
    """Extra rules for storyboard plan `script` fields (multi-segment)."""
    return (
        "\n\n"
        + dialogue_system_addon(context="ugc_plan_section_scripts")
        + plan_format_rules_addon(context="ugc_plan_section_scripts")
        + "\n\n"
        "MULTI-SEGMENT SCRIPT RULES:\n"
        "- Default single-plan: Segment 1 may include hook + body + CTA when num_sections=1.\n"
        "- URL-to-ad (2 clips): Segment 1 = hook + body ONLY (no CTA, no product reveal). "
        "Segment 2 = product reveal + benefit + CTA.\n"
        "- Segments 2+: continue the conversation — do NOT re-introduce the product or repeat the S1 hook.\n"
        "- motion_prompt carries visual/audio template; script is spoken words only (plus action cues in S1 dialogue field).\n"
    )


_FALLBACK_DIALOGUE_RULES = """Rule 6 — Dialogue: friend at a party, not ad copy, not NPR, not corporate.
Contractions, casual hedges (y'all, I'm like, literally, honestly), self-interrupts, no marketing speak.
Rule 9 — No TTS-breakers: apparently, specifically, particularly, simultaneously, essentially; simplify 4+ syllable words.
Flow: Hook (5-8 words) → Body (2-3 lines, varied length) → CTA (5-10 words, confident, never asks) → optional tag (Bye. / Trust.).
Mix long comma-spliced sentences with 2-3 word punches. Direct address (you, babe, bro, y'all). Spell out numbers.
Banned: formal copy, ellipses in quotes, em-dashes in quotes, revolutionary/game-changing/innovative, digits in speech."""

_FALLBACK_PLAN_RULES = """Rule 61 — Tripod when both hands needed (eat, skincare, cook).
Rule 65 — Walking-to-tripod hybrid: walk talking → set phone in pre-positioned tripod → two-handed desk product reveal.
Rule 62 — Max 2 hand actions per dialogue beat.
Rule 63 — Single continuous take, no mid-clip wardrobe changes.
Rule 64 — Visible grip on held props during tripod phase."""

_FALLBACK_HUMANIZER_RULES = """Voice: friend at a party, not NPR or ad brochure.
Remove: game-changer, revolutionary, seamlessly, pivotal, delve, landscape, fostering.
No em dashes or en dashes in final copy.
Hooks: mid-thought, specific, scroll-stopping. CTAs: one clear action."""
