"""LLM Script Generator — expands a 1-line concept into a full Flashloop config.

Usage:
    from script_generator import generate_script
    config = generate_script("Shrek catches Fiona texting Donkey")

Returns a complete episode config dict ready for build_episode_flashloop().
"""
from __future__ import annotations

import keys as _byok

import json
import os
import re
from typing import Any

import requests

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
except Exception:
    pass

OPENAI_BASE = os.environ.get("OPENAI_BASE") or "https://api.openai.com/v1"
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-5-20250929")
OPENAI_CHAT_MODEL = os.environ.get("OPENAI_CHAT_MODEL", "gpt-4o-mini")


def llm_available() -> bool:
    return bool(_byok.get("ANTHROPIC_API_KEY") or _byok.get("OPENAI_API_KEY"))


def llm_provider() -> str | None:
    if _byok.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if _byok.get("OPENAI_API_KEY"):
        return "openai"
    return None


def _strip_json_fences(text: str) -> str:
    content = (text or "").strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)
    return content.strip()


def _split_chat_messages(
    messages: list[dict[str, str]],
) -> tuple[str, list[dict[str, str]]]:
    """Extract system prompt(s) and remaining chat turns."""
    system_parts: list[str] = []
    turns: list[dict[str, str]] = []
    for m in messages:
        role = (m.get("role") or "user").lower()
        content = m.get("content") or ""
        if role == "system":
            if content.strip():
                system_parts.append(content.strip())
            continue
        if role in ("user", "assistant"):
            turns.append({"role": role, "content": content})
        else:
            turns.append({"role": "user", "content": content})
    system = "\n\n".join(system_parts) if system_parts else "You are a helpful assistant."
    return system, turns


def _llm_anthropic(
    prompt: str,
    *,
    temperature: float,
    max_tokens: int,
    system: str | None,
    messages: list[dict[str, str]] | None = None,
    timeout: int = 90,
) -> str:
    r = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": _byok.get("ANTHROPIC_API_KEY") or "",
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
        json={
            "model": ANTHROPIC_MODEL,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "system": system or "You are a helpful assistant.",
            "messages": messages if messages else [{"role": "user", "content": prompt}],
        },
        timeout=timeout,
    )
    r.raise_for_status()
    data = r.json()
    parts = data.get("content") or []
    return "".join(p.get("text", "") for p in parts if p.get("type") == "text")


def _llm_openai(prompt: str, *, model: str, temperature: float, max_tokens: int,
                system: str | None) -> str:
    msgs: list[dict[str, str]] = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.append({"role": "user", "content": prompt})
    r = requests.post(
        f"{OPENAI_BASE}/chat/completions",
        headers={
            "Authorization": f"Bearer {_byok.get("OPENAI_API_KEY")}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": msgs,
            "temperature": temperature,
            "max_tokens": max_tokens,
        },
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def call_llm(
    messages: list[dict[str, str]],
    *,
    json_mode: bool = False,
    temperature: float = 0.7,
    max_tokens: int = 4000,
    model: str | None = None,
    timeout: int | None = None,
) -> str:
    """Chat-style LLM call. Prefers Anthropic when ANTHROPIC_API_KEY is set."""
    if not llm_available():
        raise RuntimeError(
            "No LLM API key configured (set ANTHROPIC_API_KEY or OPENAI_API_KEY)"
        )

    system, turns = _split_chat_messages(messages)
    if json_mode:
        system = (
            f"{system}\n\nRespond with valid JSON only. No markdown fences or commentary."
        )

    if _byok.get("ANTHROPIC_API_KEY"):
        if not turns:
            turns = [{"role": "user", "content": "Respond to the system instructions."}]
        return _strip_json_fences(
            _llm_anthropic(
                "",
                temperature=temperature,
                max_tokens=max_tokens,
                system=system,
                messages=turns,
                timeout=timeout if timeout is not None else 90,
            )
        )

    openai_model = model or OPENAI_CHAT_MODEL
    payload: dict[str, Any] = {
        "model": openai_model,
        "messages": [{"role": "system", "content": system}, *turns],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    r = requests.post(
        f"{OPENAI_BASE}/chat/completions",
        headers={
            "Authorization": f"Bearer {_byok.get("OPENAI_API_KEY")}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=timeout if timeout is not None else 120,
    )
    r.raise_for_status()
    return _strip_json_fences(r.json()["choices"][0]["message"]["content"])


def _llm(prompt: str, *, model: str = "gpt-4o-mini",
         temperature: float = 0.8, max_tokens: int = 1200,
         system: str | None = None) -> str:
    """Single-prompt LLM call. Prefers Anthropic when ANTHROPIC_API_KEY is set."""
    msgs: list[dict[str, str]] = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.append({"role": "user", "content": prompt})
    try:
        return call_llm(
            msgs,
            temperature=temperature,
            max_tokens=max_tokens,
            model=model,
        )
    except RuntimeError:
        return '["(stub) hook 1", "(stub) hook 2", "(stub) hook 3"]'


# Character DB lookup (lazy loaded)
_char_cache: dict[str, dict] | None = None


def _load_characters() -> dict[str, dict]:
    """Load all characters from DB into a name->record dict."""
    global _char_cache
    if _char_cache is not None:
        return _char_cache
    import sqlite3
    db_path = os.path.join(os.path.dirname(__file__), "data", "studio.db")
    c = sqlite3.connect(db_path)
    c.row_factory = sqlite3.Row
    rows = c.execute("SELECT id, name, description, voice_id, reference_image_path FROM characters").fetchall()
    _char_cache = {r["name"].lower(): dict(r) for r in rows}
    c.close()
    return _char_cache


def _find_character(name_hint: str) -> dict | None:
    """Fuzzy match a character name from the DB."""
    chars = _load_characters()
    hint = name_hint.lower().strip()
    # Exact match
    if hint in chars:
        return chars[hint]
    # Partial match
    for k, v in chars.items():
        if hint in k or k in hint:
            return v
    return None


SYSTEM_PROMPT = """You are a viral AI microdrama scriptwriter for TikTok hood cartoons.
You write 45-second episodes that feed into Kling 3.0 image-to-video with native audio.

EPISODE FORMAT:
- 8 scenes, 5-6 seconds each (40-48s total)
- FAST PACING — every scene pushes ONE dramatic beat, no dead air
- Each scene has 1-3 short dialogue lines max (5-10 words per line)
- Alternate between close-ups (emotion) and medium shots (confrontation)
- BRIGHT colorful settings — bright = more views

STORY STRUCTURE (8 beats):
1. HOOK (0-5s) — Drop viewer MID-CRISIS. No setup. Shocking visual or line.
2. CONTEXT (5-10s) — One line that explains the situation. Viewer now understands stakes.
3. ESCALATION (10-15s) — Stakes get higher. New information or confrontation.
4. REACTION (15-20s) — Emotional response. Character processes what happened.
5. TWIST (20-25s) — Unexpected turn. Third person arrives, secret revealed, evidence shown.
6. CONFRONTATION (25-30s) — Direct face-to-face. Most intense dialogue exchange.
7. PEAK (30-40s) — Biggest emotional moment. Shouting, crying, or power move.
8. CLIFFHANGER (40-45s) — UNRESOLVED. Cut to black mid-sentence or mid-action. Demands Part 2.

DIALOGUE RULES:
- Hood slang, punchy, quotable. Every line could be a TikTok comment.
- Lines people would screenshot: "You been my day one and you did THIS?"
- Characters interrupt each other. Overlapping energy.
- Emotional range: whisper → normal → shouting across the episode
- NO monologues. NO explaining. Characters REACT, don't narrate.
- Examples of GOOD lines:
  "Nah... tell me that ain't your car outside her crib."
  "I seen the texts. ALL of them."
  "You got 10 seconds to explain before I show everyone."
  "That's crazy cause she told me the same thing about YOU."
  "We done. Don't call me. Don't text me. We DONE."

KLING 3.0 MOTION PROMPT FORMAT:
Dialogue goes INSIDE the motion_prompt. Use POSITION LABELS so Kling knows who speaks:
  [Character on the left: appearance description, voice tone]: "Dialogue line."
  [Character on the right: appearance description, voice tone]: "Response."
Put dialogue in QUOTATION MARKS — this is critical for lip sync.
Include camera movement and SFX cues. Keep prompts dense but clear.
Add context about what characters are DOING (not just talking).
End every prompt with: "No morphing, stable face, no distorted hands, no sliding feet."
Example:
  "Bright bedroom, neon pink lights, phone screen glowing. Extreme close-up on face, slow push-in. [Character on the left: large green ogre in Nike tech, quiet shaking voice]: \"Nah... this can't be real.\" Fingers grip phone tightly. Phone notification SFX. No morphing, stable face, no distorted hands."

IMAGE PROMPT FORMAT:
Describe a single keyframe still for Flux Kontext:
- Which characters are present (by APPEARANCE DESCRIPTION, not name)
- Setting, lighting, mood — ALWAYS bright and colorful
- Camera angle varies per scene (close-up / medium / wide)
- End with: "3D Pixar-style cartoon, 9:16 vertical, cinematic lighting."

VIRAL THEMES (relationship drama ONLY — these get 10M+ views):
- Cheating / caught cheating (#1 viral theme by far)
- Love triangles / "who you texting?"
- Best friend betrayal / snake behavior
- Revenge comeback / glow-up return
- Secret double life exposed
- "I seen the screenshots" / receipts drama

OUTPUT FORMAT (strict JSON, no markdown):
{
  "title": "Episode title — short, dramatic, clickbait",
  "cast": [
    {"name": "Character Name", "appearance": "visual description for prompts"}
  ],
  "scenes": [
    {
      "beat": "HOOK|CONTEXT|ESCALATION|REACTION|TWIST|CONFRONTATION|PEAK|CLIFFHANGER",
      "image_prompt": "Flux Kontext keyframe...",
      "motion_prompt": "Kling 3.0 prompt with inline [Character: desc, tone]: dialogue...",
      "duration": 5
    }
  ]
}"""


def generate_script(
    concept: str,
    characters: list[str] | None = None,
    model: str = "gpt-4o",
    humanize: bool | None = None,
) -> dict[str, Any]:
    """Generate a full Flashloop episode config from a 1-line concept.

    Args:
        concept: 1-line story concept (e.g. "Shrek catches Fiona texting Donkey")
        characters: Optional list of character names to use
        model: OpenAI model when Anthropic is not configured
        humanize: When True, post-process spoken dialogue in motion prompts.
            Defaults to HUMANIZE_SCRIPTS env (off).

    Returns:
        Complete episode config dict for build_episode_flashloop()
    """
    if not llm_available():
        return _template_fallback(concept, characters)

    char_context = ""
    if characters:
        char_context = "\n\nCHARACTERS TO USE (use these exact appearance descriptions in prompts):\n"
        for name in characters:
            ch = _find_character(name)
            if ch:
                desc = ch.get("description") or ""
                char_context += f"- {ch['name']}: {desc}\n" if desc else f"- {ch['name']}\n"

    user_msg = f"CONCEPT: {concept}{char_context}\n\nGenerate the full episode JSON."
    content = call_llm(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        json_mode=True,
        temperature=0.9,
        max_tokens=3000,
        model=model,
    )
    script = json.loads(content)
    try:
        from script_humanizer import humanize_enabled, humanize_episode_script

        if humanize_enabled(humanize):
            script = humanize_episode_script(script)
    except Exception:
        pass
    return _script_to_config(script, concept)


def _script_to_config(script: dict, concept: str) -> dict:
    """Convert LLM script output into pipeline-ready config."""
    scenes = []
    cast = script.get("cast", [])

    # Map cast names to character records
    char_map: dict[str, dict] = {}
    for c in cast:
        name = c.get("name", "")
        ch = _find_character(name)
        if ch:
            char_map[name] = ch

    for i, scene in enumerate(script.get("scenes", [])):
        # Find first character's reference image for this scene
        ref_image = None
        for c in cast:
            ch = char_map.get(c.get("name", ""))
            if ch and ch.get("reference_image_path"):
                ref_image = ch["reference_image_path"]
                break

        scene_config = {
            "image_prompt": scene.get("image_prompt", ""),
            "motion_prompt": scene.get("motion_prompt", ""),
            "duration": int(scene.get("duration", 5)),
        }
        if ref_image:
            scene_config["reference_image"] = ref_image

        scenes.append(scene_config)

    return {
        "title": script.get("title", concept),
        "video_model": "kling-v3",
        "video_mode": "hybrid",
        "tts_voiceover": False,
        "music_track": "trap_808",
        "music_volume": 0.20,
        "scenes": scenes,
    }


def _find_character_by_id(cid: int) -> dict | None:
    """Find character by ID."""
    chars = _load_characters()
    for ch in chars.values():
        if ch["id"] == cid:
            return ch
    return None


def generate_and_save(
    concept: str,
    characters: list[str] | None = None,
    music_selection: dict | None = None,
    humanize: bool | None = None,
) -> int:
    """Generate script and save to DB as draft episode. Returns episode ID."""
    import database as db

    config = generate_script(concept, characters, humanize=humanize)
    if isinstance(music_selection, dict) and music_selection:
        config["music_selection"] = music_selection
    title = config.get("title", concept)
    return db.create_episode(title, config)


# ---------------------------------------------------------------------------
# Template-based fallback (no OpenAI key needed)
# ---------------------------------------------------------------------------

# Viral story templates with slot variables
_TEMPLATES = [
    {
        "title": "{char_a} catches {char_b} texting {char_c}",
        "theme": "cheating",
        "beats": [
            {"beat": "HOOK", "action": "stares at phone screen in shock, close-up on face",
             "lines_a": ["Nah... what the HELL is this?"], "lines_b": [], "lines_c": []},
            {"beat": "CONTEXT", "action": "scrolls through messages, hands shaking",
             "lines_a": ["Hearts. Kiss emojis. Miss you texts.", "To {char_c}?!"], "lines_b": [], "lines_c": []},
            {"beat": "ESCALATION", "action": "storms into room where partner is sitting",
             "lines_a": ["Who is this?!"], "lines_b": ["Babe what are you talking about?"], "lines_c": []},
            {"beat": "REACTION", "action": "holds up phone, close-up on screen",
             "lines_a": ["Don't babe me. I seen EVERYTHING."], "lines_b": ["Let me explain..."], "lines_c": []},
            {"beat": "TWIST", "action": "phone buzzes with new message from third person",
             "lines_b": ["That's... that's not what you think."],
             "lines_a": ["Oh there's MORE?!"], "lines_c": []},
            {"beat": "CONFRONTATION", "action": "face to face, intense close-up",
             "lines_a": ["You been my day one and you did THIS?"],
             "lines_b": ["It was one time I swear!"], "lines_c": []},
            {"beat": "PEAK", "action": "door opens, third person walks in",
             "lines_c": ["Hey babe I got your text what's the—"],
             "lines_a": [], "lines_b": []},
            {"beat": "CLIFFHANGER", "action": "all three freeze, wide shot silence",
             "lines_a": ["So BOTH of y'all been—"],
             "lines_b": [], "lines_c": []},
        ],
    },
    {
        "title": "{char_a} finds {char_b} at the club with {char_c}",
        "theme": "caught_cheating",
        "beats": [
            {"beat": "HOOK", "action": "walks into bright neon club, freezes at what they see",
             "lines_a": ["Nah... tell me that ain't them."], "lines_b": [], "lines_c": []},
            {"beat": "CONTEXT", "action": "watches from across the room, partner dancing with someone",
             "lines_a": ["That's my girl... with {char_c}.", "In OUR spot."], "lines_b": [], "lines_c": []},
            {"beat": "ESCALATION", "action": "pulls out phone, starts recording",
             "lines_a": ["Everybody gonna see this."], "lines_b": [], "lines_c": []},
            {"beat": "REACTION", "action": "partner and third person laughing, oblivious",
             "lines_b": ["You're so funny!"], "lines_c": ["I been wanting to tell you something."], "lines_a": []},
            {"beat": "TWIST", "action": "walks straight up to them on dance floor",
             "lines_a": ["Having fun?"], "lines_b": ["Oh my god... babe?!"], "lines_c": []},
            {"beat": "CONFRONTATION", "action": "three-way standoff under club lights",
             "lines_b": ["It's not what it looks like!"],
             "lines_a": ["It's EXACTLY what it looks like."], "lines_c": []},
            {"beat": "PEAK", "action": "holds up phone showing the recording",
             "lines_a": ["Already sent this to everyone we know."],
             "lines_b": ["You didn't... no no no no."], "lines_c": []},
            {"beat": "CLIFFHANGER", "action": "phone starts blowing up with notifications",
             "lines_b": ["My mom is calling me right now—"],
             "lines_a": [], "lines_c": []},
        ],
    },
    {
        "title": "{char_b} tells {char_a} the truth about {char_c}",
        "theme": "betrayal_reveal",
        "beats": [
            {"beat": "HOOK", "action": "urgent phone call, running through colorful street",
             "lines_b": ["Yo you need to come outside RIGHT NOW."], "lines_a": [], "lines_c": []},
            {"beat": "CONTEXT", "action": "meets up, out of breath, panicked expression",
             "lines_a": ["What happened? You good?"],
             "lines_b": ["{char_c} been playing you this whole time."], "lines_c": []},
            {"beat": "ESCALATION", "action": "shows phone with screenshots",
             "lines_b": ["Look at these messages.", "They been talking to your ex."],
             "lines_a": ["Nah... you lying."], "lines_c": []},
            {"beat": "REACTION", "action": "sits down on curb, processing, head in hands",
             "lines_a": ["I trusted them with everything."], "lines_b": [], "lines_c": []},
            {"beat": "TWIST", "action": "third person pulls up in a car behind them",
             "lines_c": ["What y'all doing out here?"], "lines_a": [], "lines_b": []},
            {"beat": "CONFRONTATION", "action": "stands up, turns to face third person",
             "lines_a": ["Is it true? You been talking to my ex?"],
             "lines_c": ["Who told you that?!"], "lines_b": []},
            {"beat": "PEAK", "action": "holds phone screen toward their face",
             "lines_a": ["I got the receipts. Every. Single. One."],
             "lines_c": ["That's... those are old—"], "lines_b": []},
            {"beat": "CLIFFHANGER", "action": "phone rings, incoming call from the ex",
             "lines_a": ["Oh look. They calling you right now."],
             "lines_b": [], "lines_c": []},
        ],
    },
    {
        "title": "{char_a} comes back different and {char_b} wants them back",
        "theme": "revenge_comeback",
        "beats": [
            {"beat": "HOOK", "action": "luxury car pulls up, door opens, dramatic reveal",
             "lines_b": ["Wait... is that...?!"], "lines_a": [], "lines_c": []},
            {"beat": "CONTEXT", "action": "steps out dripping in designer, sunglasses, confident walk",
             "lines_a": ["Miss me?"], "lines_b": ["Where did you... how did you..."], "lines_c": []},
            {"beat": "ESCALATION", "action": "ex approaches, regret all over their face",
             "lines_b": ["Can we talk? Please?"],
             "lines_a": ["Now you wanna talk huh. Interesting."], "lines_c": []},
            {"beat": "REACTION", "action": "flashback expression, remembering the pain",
             "lines_a": ["You left me with nothing.", "Said I'd never be nothing."], "lines_b": [], "lines_c": []},
            {"beat": "TWIST", "action": "new partner walks up, links arms",
             "lines_c": ["Babe who is this?"],
             "lines_a": ["Nobody. Just someone from my old life."], "lines_b": []},
            {"beat": "CONFRONTATION", "action": "ex's face drops, close-up on devastation",
             "lines_b": ["You replaced me?!"],
             "lines_a": ["Nah. I upgraded."], "lines_c": []},
            {"beat": "PEAK", "action": "ex starts crying, grabs their arm",
             "lines_b": ["I made a mistake! Take me back PLEASE."],
             "lines_a": ["Should've thought about that six months ago."], "lines_c": []},
            {"beat": "CLIFFHANGER", "action": "walks back to car, ex screaming behind them",
             "lines_b": ["I'M PREGNANT!"],
             "lines_a": [], "lines_c": []},
        ],
    },
    {
        "title": "{char_c} exposes {char_a}'s double life to {char_b}",
        "theme": "secret_exposed",
        "beats": [
            {"beat": "HOOK", "action": "group chat notification, everyone typing",
             "lines_b": ["Who just sent this in the group chat?!"], "lines_a": [], "lines_c": []},
            {"beat": "CONTEXT", "action": "opens phone, sees screenshot of partner with someone else",
             "lines_b": ["That's... that's {char_a}.", "With another person?!"], "lines_a": [], "lines_c": []},
            {"beat": "ESCALATION", "action": "calls partner, pacing around bright room",
             "lines_b": ["Where are you right now?"],
             "lines_a": ["I'm at work why?"], "lines_c": []},
            {"beat": "REACTION", "action": "looks at screenshot timestamp — taken 5 minutes ago",
             "lines_b": ["At work huh.", "That's crazy."], "lines_a": [], "lines_c": []},
            {"beat": "TWIST", "action": "third person sends more photos to the chat",
             "lines_c": ["Oh I got more. Way more."],
             "lines_b": ["How long has this been going on?!"], "lines_a": []},
            {"beat": "CONFRONTATION", "action": "partner shows up at the door",
             "lines_a": ["Babe I can explain—"],
             "lines_b": ["Explain WHAT? The whole group chat seen it!"], "lines_c": []},
            {"beat": "PEAK", "action": "throws phone at them, screenshots on screen",
             "lines_b": ["You said you was at WORK!"],
             "lines_a": ["It's not what you think!"], "lines_c": []},
            {"beat": "CLIFFHANGER", "action": "third person video calls in",
             "lines_c": ["Oh y'all finally talking? Good. Cause I got a video too."],
             "lines_a": [], "lines_b": []},
        ],
    },
]


def _template_fallback(concept: str, characters: list[str] | None = None) -> dict:
    """Generate episode config from templates (no LLM needed)."""
    import random

    # Resolve characters
    char_names = characters or []
    resolved = []
    for name in char_names:
        ch = _find_character(name)
        if ch:
            resolved.append(ch)

    # If no characters specified, try to extract from concept
    if not resolved:
        chars = _load_characters()
        for name, ch in chars.items():
            if name in concept.lower() or ch["name"].lower() in concept.lower():
                resolved.append(ch)
        if len(resolved) < 2:
            # Default to Family Guy cast
            for name in ["hood peter", "hood lois", "hood quagmire"]:
                ch = _find_character(name)
                if ch and ch not in resolved:
                    resolved.append(ch)

    # Ensure at least 3 characters
    while len(resolved) < 3:
        all_chars = list(_load_characters().values())
        pick = random.choice(all_chars)
        if pick not in resolved:
            resolved.append(pick)

    char_a, char_b, char_c = resolved[0], resolved[1], resolved[2]

    # Pick best matching template based on concept keywords
    template = random.choice(_TEMPLATES)
    concept_lower = concept.lower()
    for t in _TEMPLATES:
        if t["theme"] == "cheating" and any(w in concept_lower for w in ["text", "cheat", "phone", "dm"]):
            template = t
            break
        if t["theme"] == "caught_cheating" and any(w in concept_lower for w in ["club", "catch", "find", "saw"]):
            template = t
            break
        if t["theme"] == "betrayal_reveal" and any(w in concept_lower for w in ["truth", "betray", "lie", "secret"]):
            template = t
            break
        if t["theme"] == "revenge_comeback" and any(w in concept_lower for w in ["rich", "back", "revenge", "glow"]):
            template = t
            break
        if t["theme"] == "secret_exposed" and any(w in concept_lower for w in ["expose", "reveal", "secret", "screenshot"]):
            template = t
            break

    # Fill in character names
    def _fill(s):
        return (s.replace("{char_a}", char_a["name"])
                 .replace("{char_b}", char_b["name"])
                 .replace("{char_c}", char_c["name"]))

    title = _fill(template["title"])

    # Character appearance tags for Kling prompts — use DB description if available
    def _appearance(ch):
        desc = ch.get("description") or ""
        return desc if desc and desc != "none" else ch["name"]

    app_a = _appearance(char_a)
    app_b = _appearance(char_b)
    app_c = _appearance(char_c)

    # Voice tones per role — escalates through episode
    tones_by_beat = {
        "HOOK": {"a": "quiet shocked voice", "b": "nervous voice", "c": "calm voice"},
        "CONTEXT": {"a": "tense low voice", "b": "defensive voice", "c": "smooth voice"},
        "ESCALATION": {"a": "angry rising voice", "b": "panicked voice", "c": "nervous voice"},
        "REACTION": {"a": "hurt quiet voice", "b": "pleading voice", "c": "confused voice"},
        "TWIST": {"a": "shocked loud voice", "b": "desperate voice", "c": "casual voice"},
        "CONFRONTATION": {"a": "furious shouting voice", "b": "crying defensive voice", "c": "cold voice"},
        "PEAK": {"a": "explosive rage voice", "b": "sobbing voice", "c": "sarcastic voice"},
        "CLIFFHANGER": {"a": "deadly quiet voice", "b": "trembling voice", "c": "smug voice"},
    }

    # Build scenes with Kling 3.0 inline dialogue format
    scenes = []
    locations = [
        "Bright bedroom, neon pink and purple LED lights, phone screen glowing in dark",
        "Bright colorful living room, warm lamp light, colorful wall art",
        "Colorful hallway, bright overhead lights, dramatic shadows",
        "Bright kitchen, warm overhead light, close quarters",
        "Colorful urban street, bright neon signs, warm streetlights",
        "Bright dramatic room, neon lights flashing, high contrast",
        "Bright confrontation scene, colorful graffiti wall, golden hour light",
        "Wide colorful shot, bright streetlights, dramatic sky",
    ]
    cameras = [
        "Extreme close-up on face, slow push-in. Phone buzz SFX.",
        "Medium shot, slight handheld drift. Tense ambient bass.",
        "Quick medium shot, camera follows movement. Door slam SFX.",
        "Close-up on hands holding phone, rack focus to face.",
        "Wide shot, new person enters frame. Bass drop SFX.",
        "Tight two-shot, slow orbit. Heartbeat SFX building.",
        "Alternating close-ups, fast cuts. Dramatic tension peak.",
        "Wide shot, camera freezes. Complete silence. Then bass hit.",
    ]

    for i, beat in enumerate(template["beats"]):
        # Build Kling-format motion prompt with inline dialogue
        loc_idx = i % len(locations)
        cam_idx = i % len(cameras)
        motion_parts = [f"{locations[loc_idx]}. {cameras[cam_idx]}"]

        beat_name = beat.get("beat", "HOOK")
        tones = tones_by_beat.get(beat_name, tones_by_beat["HOOK"])
        # Position-label characters (left/right) so Kling assigns dialogue correctly
        for key, char_name, tone, position in [
            ("lines_a", app_a, tones["a"], "on the left"),
            ("lines_b", app_b, tones["b"], "on the right"),
            ("lines_c", app_c, tones["c"], "entering frame"),
        ]:
            for line in beat.get(key, []):
                filled = _fill(line)
                motion_parts.append(
                    f'[Character {position}: {char_name}, {tone}]: "{filled}"'
                )

        # Add negative prompt for quality
        motion_parts.append(
            "No morphing, stable face, no distorted hands, no sliding feet."
        )
        motion_prompt = " ".join(motion_parts)

        # Track which character records are in this scene (for ref image)
        scene_chars = []
        if beat.get("lines_a"):
            scene_chars.append((app_a, char_a))
        if beat.get("lines_b"):
            scene_chars.append((app_b, char_b))
        if beat.get("lines_c"):
            scene_chars.append((app_c, char_c))
        if not scene_chars:
            scene_chars = [(app_a, char_a)]

        # Build image prompt with full appearance descriptions
        char_descs = ", ".join(desc for desc, _ in scene_chars)
        image_prompt = (
            f"{_fill(beat['action'])}. "
            f"{char_descs}. "
            f"{locations[loc_idx]}. "
            f"3D Pixar-style cartoon, 9:16 vertical, cinematic lighting."
        )

        scene_config = {
            "image_prompt": image_prompt,
            "motion_prompt": motion_prompt,
            "duration": 5,
        }

        # Add reference image for primary character in scene
        for _, ch in scene_chars:
            if ch.get("reference_image_path"):
                scene_config["reference_image"] = ch["reference_image_path"]
                break

        scenes.append(scene_config)

    return {
        "title": title,
        "video_model": "kling-v3",
        "video_mode": "hybrid",
        "tts_voiceover": False,
        "music_track": "trap_808",
        "music_volume": 0.20,
        "scenes": scenes,
    }
