"""Prompt knowledge base — loads training docs from prompts/ folder.

Provides:
- Studio-specific prompt scaffolds (slot-fillable banks, Kling formula, Seedance timeline)
- Few-shot examples from prompts_500_* collections
- System context injection per studio
"""
from __future__ import annotations
import re
from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent / "prompts"
VIRAL_SCRIPTS_KB_PATH = Path(__file__).parent / "VIRAL_SCRIPTS_KB.md"


# ---------- Doc loaders ----------

@lru_cache(maxsize=32)
def load_doc(name: str) -> str:
    """Load a prompt doc by filename (cached)."""
    p = PROMPTS_DIR / name
    if not p.exists():
        return ""
    return p.read_text(encoding="utf-8", errors="ignore")


def list_docs() -> list[dict]:
    """List all docs with size + summary."""
    docs = []
    for p in sorted(PROMPTS_DIR.glob("*.md")):
        text = p.read_text(encoding="utf-8", errors="ignore")
        first_line = next((l.strip("# ").strip() for l in text.split("\n")
                          if l.strip()), p.stem)
        docs.append({
            "filename": p.name,
            "title": first_line[:120],
            "size_kb": p.stat().st_size // 1024,
            "kind": "training",
        })
    for p in sorted(PROMPTS_DIR.glob("prompts_500_*.txt")):
        format_id = p.stem.replace("prompts_500_", "")
        docs.append({
            "filename": p.name,
            "title": f"500 proven prompts — {format_id.replace('_', ' ')}",
            "size_kb": p.stat().st_size // 1024,
            "kind": "prompt_library",
        })
    return docs


# ---------- Format hook/setting/CTA banks ----------
# Parsed from template docs so studios can serve them as preset slot data.

# Map short format_id -> .md filename
FORMAT_TO_DOC = {
    "phone_reveal":    "phone_reveal_template.md",
    "storytime_drama": "storytime_drama_template.md",
    "absurd_loop":     "absurd_loop_template.md",
    "meme_reaction":   "meme_reaction_template.md",
}


@lru_cache(maxsize=8)
def format_banks(format_id: str) -> dict:
    """Extract hook/setting/CTA banks from a format template doc.

    format_id: 'phone_reveal' | 'storytime_drama' | 'absurd_loop' | 'meme_reaction'
    """
    fname = FORMAT_TO_DOC.get(format_id)
    if not fname:
        return {"hooks": [], "settings": [], "ctas": [], "activities": []}
    text = load_doc(fname)
    if not text:
        return {"hooks": [], "settings": [], "ctas": [], "activities": []}

    def extract_bullets_under(heading_pattern: str) -> list[str]:
        """Find all bullets under an H2 matching the pattern.

        Walks through nested H3 sub-sections too. Stops when another H2 or H1
        is encountered.
        """
        out: list[str] = []
        lines = text.split("\n")
        in_section = False
        for ln in lines:
            stripped = ln.lstrip()
            # H2 / H1 start a new section
            if stripped.startswith("# ") or stripped.startswith("## "):
                if re.search(heading_pattern, ln, re.IGNORECASE):
                    in_section = True
                else:
                    in_section = False
                continue
            if not in_section:
                continue
            # H3 inside the section is OK — keep collecting
            if stripped.startswith("### "):
                continue
            # Match bullet
            m = re.match(r'^\s*[-*]\s+["\']?(.+?)["\']?\s*$', ln)
            if m:
                val = m.group(1).strip().strip('"').strip("'")
                if val and not val.startswith("`") and not val.startswith("**"):
                    out.append(val)
        return out

    return {
        "hooks": extract_bullets_under(r"hook bank|hook framework"),
        "settings": extract_bullets_under(r"setting bank|activity bank"),
        "activities": extract_bullets_under(r"activity bank"),
        "ctas": extract_bullets_under(r"cta bank|punchline.*cta"),
    }


# ---------- Few-shot prompts from prompts_500_* collections ----------

FORMAT_TO_LIBRARY = {
    "phone_reveal":    "prompts_500_phone_reveal.txt",
    "storytime_drama": "prompts_500_storytime_drama.txt",
    "absurd_loop":     "prompts_500_absurd_loop.txt",
    "meme_reaction":   "prompts_500_meme_reaction.txt",
    "would_you_rather": "prompts_500_would_you_rather.txt",
}


@lru_cache(maxsize=8)
def prompt_library_samples(format_id: str, limit: int = 20) -> list[str]:
    """Return up to N sample prompts from prompts_500_{format}.txt."""
    fname = FORMAT_TO_LIBRARY.get(format_id)
    if not fname:
        return []
    text = load_doc(fname)
    if not text:
        return []
    # Split on double-newline blocks; keep ones that look prompt-like
    blocks = [b.strip() for b in text.split("\n\n") if 80 < len(b.strip()) < 1500]
    return blocks[:limit]


# ---------- System prompt builder for script generator ----------

# Map our internal video modes / studios → which docs inject as context
STUDIO_TO_DOCS: dict[str, list[str]] = {
    # ── Active studios ───────────────────────────────────────────
    "drama":     ["kling3_bible.md", "video_prompt_engineering.md"],
    "ugc":       ["kling3_bible.md", "phone_reveal_template.md", "viral_styles_2026.md"],
    "product":   ["kling3_bible.md", "viral_styles_2026.md"],
    "cinematic": ["seedance_builder.md", "ultra_realism.md", "video_prompt_engineering.md"],
    # ── Legacy (old episodes still reference these) ──────────────
    "ad":             ["kling3_bible.md", "viral_styles_2026.md"],
    "micro_movie":    ["seedance_builder.md", "ultra_realism.md", "viral_styles_2026.md"],
    "hyper_real_ugc": ["seedance_builder.md", "viral_styles_2026.md", "ultra_realism.md"],
}


def system_context_for(studio_id: str, max_chars: int = 12000) -> str:
    """Build a concatenated system-prompt context block for the given studio.

    Caps total size to avoid blowing token limits.
    """
    docs = STUDIO_TO_DOCS.get(studio_id, ["viral_styles_2026.md"])
    parts: list[str] = [
        "# PROMPT TRAINING CONTEXT",
        "Use the patterns, formulas, and viral examples below to write better scripts and motion prompts.",
        "",
    ]
    used = 0
    for d in docs:
        body = load_doc(d)
        if not body:
            continue
        chunk = body[:4000]
        block = f"\n## From {d}\n\n{chunk}\n"
        if used + len(block) > max_chars:
            break
        parts.append(block)
        used += len(block)
    return "\n".join(parts)


@lru_cache(maxsize=4)
def _viral_scripts_kb_excerpt(max_chars: int = 4000) -> str:
    """Condensed hook/retention/anti-pattern excerpt for scoring rubrics."""
    try:
        text = VIRAL_SCRIPTS_KB_PATH.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""
    if not text:
        return ""
    # Pull high-signal sections by heading markers
    sections: list[str] = []
    markers = (
        "## The #1 Rule",
        "## Hook Bible",
        "## Retention Science",
        "## Platform-Specific Rules",
        "## What Does NOT Work",
        "## UGC Dialogue Writing Rules",
    )
    for marker in markers:
        start = text.find(marker)
        if start < 0:
            continue
        end = len(text)
        for other in markers:
            if other == marker:
                continue
            pos = text.find(other, start + len(marker))
            if 0 <= pos < end:
                end = pos
        chunk = text[start:end].strip()
        if chunk:
            sections.append(chunk[:800])
    block = "\n\n".join(sections)
    return block[:max_chars]


def scoring_rubric_context(max_chars: int = 3500) -> str:
    """KB block for virality scoring prompts — hooks, retention, anti-patterns."""
    parts = ["# VIRALITY SCORING RUBRIC"]
    kb = _viral_scripts_kb_excerpt(min(max_chars, 4000))
    if kb:
        parts.append(kb)
    styles = load_doc("viral_styles_2026.md")
    if styles:
        parts.append(f"\n## 2026 format trends\n{styles[:1200]}")
    block = "\n".join(parts)
    return block[:max_chars]


def feedback_learnings_block(client_id: int | None = None, max_chars: int = 2000) -> str:
    """Inject recent user thumbs/comments into LLM prompts (operator + scoring)."""
    try:
        import database as db
        rows = db.feedback_learnings_for_prompt(client_id=client_id, limit=12)
    except Exception:
        return ""
    if not rows:
        return ""
    avoid: list[str] = []
    prefer: list[str] = []
    for row in rows:
        rating = int(row.get("rating") or 0)
        comment = (row.get("comment") or "").strip()
        aspect = (row.get("aspect") or "overall").strip()
        line = comment or f"{aspect} rated {'up' if rating > 0 else 'down'}"
        if rating < 0:
            avoid.append(line[:240])
        elif rating > 0:
            prefer.append(line[:240])
    parts = ["# RECENT CREATOR FEEDBACK (apply to hooks, pacing, and prompts)"]
    if avoid:
        parts.append("Avoid repeating these patterns:")
        parts.extend(f"- {x}" for x in avoid[:6])
    if prefer:
        parts.append("Lean into what worked:")
        parts.extend(f"- {x}" for x in prefer[:6])
    block = "\n".join(parts)
    return block[:max_chars]


def fewshot_examples_for(studio_id: str, n: int = 5) -> list[str]:
    """Return curated few-shot examples for a studio (proven prompt library)."""
    fmt_map = {
        "ugc":              "phone_reveal",
        "phone_reveal":     "phone_reveal",
        "storytime_drama":  "storytime_drama",
        "absurd_loop":      "absurd_loop",
        "meme_reaction":    "meme_reaction",
    }
    fmt = fmt_map.get(studio_id)
    if not fmt:
        return []
    return prompt_library_samples(fmt, limit=n)
