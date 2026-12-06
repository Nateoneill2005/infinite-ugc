"""Burned-in TikTok-style subtitles — character-attributed + word-by-word.

Two modes:
  1. Timeline-based (preferred): uses original dialogue text + character metadata
     from the pipeline. No Whisper needed, character colors preserved.
  2. Whisper fallback: transcribes audio when no timeline is available.

Styling: Impact bold, 3-word groups, color-coded per character, lower-middle third.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

WHISPER_MODEL = (os.environ.get("WHISPER_MODEL") or "small").strip() or "small"
WHISPER_DEVICE = (os.environ.get("WHISPER_DEVICE") or "cpu").strip() or "cpu"
WHISPER_COMPUTE = (os.environ.get("WHISPER_COMPUTE_TYPE") or "int8").strip() or "int8"

if TYPE_CHECKING:
    from faster_whisper import WhisperModel as _WhisperModelType

# Module-level singleton — avoids re-loading model weights on every episode
_whisper_model: "_WhisperModelType | None" = None


def _get_whisper() -> "_WhisperModelType":
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel
        _whisper_model = WhisperModel(
            WHISPER_MODEL, device=WHISPER_DEVICE, compute_type=WHISPER_COMPUTE,
        )
    return _whisper_model


def reset_whisper_model() -> None:
    """Drop cached Whisper weights (e.g. before caption burn retry after a failed load)."""
    global _whisper_model
    _whisper_model = None


# Character colors for subtitle attribution (ASS format: &H00BBGGRR)
CHAR_COLORS = [
    "&H00FFFFFF",  # 0: white  (narrator / default)
    "&H0000CFFF",  # 1: gold   (#FFCF00)
    "&H00FFFF00",  # 2: cyan   (#00FFFF)
    "&H0055FF55",  # 3: lime   (#55FF55)
    "&H000088FF",  # 4: orange (#FF8800)
    "&H00B469FF",  # 5: pink   (#FF69B4)
    "&H005555FF",  # 6: red    (#FF5555)
    "&H00FF9955",  # 7: blue   (#5599FF)
]

# Template for one ASS V4+ style line (all 23 fields)
_STYLE_TPL = (
    "{name},Impact,82,{color},&H000000FF,&H00000000,&H80000000,"
    "1,0,0,0,100,100,0,0,1,5,2,2,80,80,250,1"
)


def _build_ass_header(caption_style: str = "tiktok_bounce") -> str:
    """Build ASS header with per-character color styles."""
    fontsize = 82
    fontname = "Impact"
    if caption_style in ("clean_sans", "whisper_minimal", "ali_abdaal"):
        fontsize = 64
        fontname = "Arial"
    elif caption_style in ("cinema_serif", "typewriter"):
        fontsize = 58
        fontname = "Georgia"
    elif caption_style in ("hormozi", "mr_beast", "impact_classic"):
        fontsize = 92
    style_tpl = (
        "{name},{font},{size},{color},&H000000FF,&H00000000,&H80000000,"
        "1,0,0,0,100,100,0,0,1,5,2,2,80,80,250,1"
    )
    parts = [
        "[Script Info]\n",
        "ScriptType: v4.00+\n",
        "PlayResX: 1080\n",
        "PlayResY: 1920\n\n",
        "[V4+ Styles]\n",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n",
    ]
    parts.append(
        f"Style: {style_tpl.format(name='Default', font=fontname, size=fontsize, color=CHAR_COLORS[0])}\n")
    for i, color in enumerate(CHAR_COLORS[1:], 1):
        parts.append(
            f"Style: {style_tpl.format(name=f'Char{i}', font=fontname, size=fontsize, color=color)}\n")
    parts.append("\n[Events]\n")
    parts.append(
        "Format: Layer, Start, End, Style, Name, "
        "MarginL, MarginR, MarginV, Effect, Text\n")
    return "".join(parts)


def _fmt_ts(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"


def _word_groups(words: list[str], size: int = 3) -> list[list[str]]:
    """Split word list into display groups of ~size."""
    return [words[i:i + size] for i in range(0, len(words), size)]


# ---------------------------------------------------------------------------
# Mode 1: Timeline-based subtitles (character-attributed, no Whisper)
# ---------------------------------------------------------------------------

def timeline_to_ass(timeline: list[dict], out_path: Path,
                    group_size: int = 3) -> Path:
    """Generate ASS subtitles from dialogue timeline with character colors.

    timeline: [{text, character_id, character_name, start, end}, ...]
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Assign a unique color index to each character
    seen: dict[str, int] = {}
    idx = 1
    for e in timeline:
        cid = e.get("character_id") or "default"
        if cid not in seen:
            seen[cid] = min(idx, len(CHAR_COLORS) - 1)
            idx += 1

    events: list[str] = [_build_ass_header()]

    for entry in timeline:
        text = (entry.get("text") or "").strip()
        if not text:
            continue
        cid = entry.get("character_id") or "default"
        cidx = seen.get(cid, 0)
        style = f"Char{cidx}" if cidx > 0 else "Default"

        line_start = entry["start"]
        line_end = entry["end"]
        duration = max(line_end - line_start, 0.20)

        words = text.split()
        if not words:
            continue

        groups = _word_groups(words, group_size)
        total_chars = max(1, sum(len(" ".join(g)) for g in groups))

        t = line_start
        for g in groups:
            chunk = " ".join(g).upper()
            frac = len(chunk) / total_chars
            chunk_dur = max(frac * duration, 0.15)
            events.append(
                f"Dialogue: 0,{_fmt_ts(t)},{_fmt_ts(min(t + chunk_dur, line_end))},"
                f"{style},,0,0,0,,{chunk}\n")
            t += chunk_dur

    out_path.write_text("".join(events), encoding="utf-8")
    return out_path


# ---------------------------------------------------------------------------
# Mode 2: Whisper fallback (no character info — single white style)
# ---------------------------------------------------------------------------

def transcribe_to_words(audio_path: Path) -> list[dict]:
    """Returns [{word, start, end}, ...] with word-level timing."""
    model = _get_whisper()
    segments, _info = model.transcribe(
        str(audio_path), word_timestamps=True, beam_size=1)
    words = []
    for seg in segments:
        for w in (seg.words or []):
            words.append({"word": w.word.strip(), "start": w.start, "end": w.end})
    return words


def words_to_ass(words: list[dict], out_path: Path,
                 group_size: int = 3, caption_style: str = "tiktok_bounce") -> Path:
    """Group words into subtitle events (Whisper fallback, no character info)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [_build_ass_header(caption_style)]
    for i in range(0, len(words), group_size):
        chunk = words[i:i + group_size]
        if not chunk:
            continue
        text = " ".join(w["word"] for w in chunk).upper()
        start = _fmt_ts(chunk[0]["start"])
        end = _fmt_ts(chunk[-1]["end"])
        lines.append(
            f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}\n")
    out_path.write_text("".join(lines), encoding="utf-8")
    return out_path


# ---------------------------------------------------------------------------
# Burn subtitles into video
# ---------------------------------------------------------------------------

def burn_subtitles(video_in: Path, ass_path: Path, video_out: Path) -> Path:
    """ffmpeg burn ASS subs into video."""
    ass_arg = str(ass_path).replace("\\", "/").replace(":", "\\:")
    try:
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(video_in),
            "-vf", f"subtitles='{ass_arg}'",
            "-c:a", "copy", str(video_out),
        ], check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        stderr = e.stderr.decode(errors="replace")
        raise RuntimeError(f"ffmpeg subtitle burn failed: {stderr[-500:]}") from e
    return video_out


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------

def add_subtitles_from_timeline(video_in: Path, timeline: list[dict],
                                video_out: Path) -> Path:
    """Preferred: character-attributed subtitles from dialogue timeline."""
    work = video_out.parent / "_subs_tmp"
    work.mkdir(parents=True, exist_ok=True)
    if not timeline:
        video_out.write_bytes(video_in.read_bytes())
        return video_out
    ass = timeline_to_ass(timeline, work / "subs.ass")
    return burn_subtitles(video_in, ass, video_out)


def add_subtitles(video_in: Path, audio_in: Path, video_out: Path) -> Path:
    """Fallback: Whisper-transcribed subtitles (no character attribution)."""
    work = video_out.parent / "_subs_tmp"
    work.mkdir(parents=True, exist_ok=True)
    words = transcribe_to_words(audio_in)
    if not words:
        video_out.write_bytes(video_in.read_bytes())
        return video_out
    ass = words_to_ass(words, work / "subs.ass")
    return burn_subtitles(video_in, ass, video_out)


# ---------------------------------------------------------------------------
# Caption Styles — full catalog matching frontend captions.ts
# ---------------------------------------------------------------------------

# ASS alignment values: 1=bottom-left 2=bottom-center 3=bottom-right
# 4=middle-left 5=center 6=middle-right 7=top-left 8=top-center 9=top-right
_POSITION_MAP = {
    "bottom-center": 2, "center": 5, "top-center": 8,
    "bottom-left": 1, "bottom-right": 3,
    "top-left": 7, "top-right": 9,
}

# Hex color string (#RRGGBB) to ASS BGR (&H00BBGGRR)
def _hex_to_ass(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return "&H00FFFFFF"
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"&H00{b:02X}{g:02X}{r:02X}"


CAPTION_STYLES = {
    "tiktok_bounce": {"font": "Montserrat", "size": 78, "pos": "bottom-center",
        "color": "#FFFFFF", "outline": "#000000", "ow": 5, "shadow": 2,
        "bold": True, "italic": False, "upper": True, "anim": "pop",
        "highlight": "#FFFF00", "wpg": 1},
    "hormozi": {"font": "Anton", "size": 90, "pos": "center",
        "color": "#FFFFFF", "outline": "#000000", "ow": 6, "shadow": 0,
        "bold": True, "italic": False, "upper": True, "anim": "pop",
        "highlight": "#FFD700", "wpg": 1},
    "mr_beast": {"font": "Impact", "size": 96, "pos": "center",
        "color": "#FFFFFF", "outline": "#000000", "ow": 7, "shadow": 3,
        "bold": True, "italic": False, "upper": True, "anim": "bounce",
        "highlight": "#FF0000", "wpg": 1},
    "ali_abdaal": {"font": "Inter", "size": 64, "pos": "bottom-center",
        "color": "#FFFFFF", "outline": "#1a1a1a", "ow": 3, "shadow": 1,
        "bold": True, "italic": False, "upper": False, "anim": "fade",
        "highlight": "#60A5FA", "wpg": 3},
    "ig_reels": {"font": "Poppins", "size": 72, "pos": "center",
        "color": "#FFFFFF", "outline": "#000000", "ow": 4, "shadow": 2,
        "bold": True, "italic": False, "upper": True, "anim": "pop",
        "highlight": "#E040FB", "wpg": 2},
    "clean_sans": {"font": "Inter", "size": 56, "pos": "bottom-center",
        "color": "#FFFFFF", "outline": "#000000", "ow": 2, "shadow": 0,
        "bold": False, "italic": False, "upper": False, "anim": "fade",
        "highlight": None, "wpg": 4},
    "subtitle_bar": {"font": "SF Pro", "size": 48, "pos": "bottom-center",
        "color": "#FFFFFF", "outline": "#000000", "ow": 0, "shadow": 0,
        "bold": False, "italic": False, "upper": False, "anim": "none",
        "highlight": None, "wpg": 6},
    "whisper_minimal": {"font": "Inter", "size": 42, "pos": "bottom-left",
        "color": "#E0E0E0", "outline": "#000000", "ow": 1, "shadow": 0,
        "bold": False, "italic": True, "upper": False, "anim": "fade",
        "highlight": None, "wpg": 5},
    "lower_third": {"font": "Manrope", "size": 44, "pos": "bottom-left",
        "color": "#FFFFFF", "outline": "#000000", "ow": 0, "shadow": 0,
        "bold": True, "italic": False, "upper": False, "anim": "slide-up",
        "highlight": None, "wpg": 5},
    "impact_classic": {"font": "Impact", "size": 82, "pos": "bottom-center",
        "color": "#FFFFFF", "outline": "#000000", "ow": 5, "shadow": 2,
        "bold": True, "italic": False, "upper": True, "anim": "none",
        "highlight": None, "wpg": 3},
    "neon_glow": {"font": "Montserrat", "size": 72, "pos": "center",
        "color": "#00FF88", "outline": "#003322", "ow": 4, "shadow": 8,
        "bold": True, "italic": False, "upper": True, "anim": "glow",
        "highlight": "#00FFAA", "wpg": 2},
    "fire_red": {"font": "Anton", "size": 88, "pos": "center",
        "color": "#FF3333", "outline": "#000000", "ow": 6, "shadow": 3,
        "bold": True, "italic": False, "upper": True, "anim": "bounce",
        "highlight": "#FF6600", "wpg": 1},
    "gradient_pop": {"font": "Poppins", "size": 76, "pos": "center",
        "color": "#667EEA", "outline": "#000000", "ow": 5, "shadow": 2,
        "bold": True, "italic": False, "upper": True, "anim": "pop",
        "highlight": "#764BA2", "wpg": 2},
    "brand_box": {"font": "Manrope", "size": 52, "pos": "bottom-center",
        "color": "#FFFFFF", "outline": "#000000", "ow": 0, "shadow": 0,
        "bold": True, "italic": False, "upper": False, "anim": "slide-up",
        "highlight": None, "wpg": 4},
    "pill_tag": {"font": "Inter", "size": 44, "pos": "top-center",
        "color": "#FFFFFF", "outline": "#000000", "ow": 0, "shadow": 0,
        "bold": True, "italic": False, "upper": True, "anim": "fade",
        "highlight": None, "wpg": 3},
    "cta_banner": {"font": "Poppins", "size": 56, "pos": "bottom-center",
        "color": "#FFFFFF", "outline": "#000000", "ow": 0, "shadow": 0,
        "bold": True, "italic": False, "upper": True, "anim": "slide-up",
        "highlight": None, "wpg": 4},
    "cinema_serif": {"font": "Playfair Display", "size": 60,
        "pos": "bottom-center", "color": "#F5F0E8", "outline": "#1a1a1a",
        "ow": 2, "shadow": 1, "bold": False, "italic": True,
        "upper": False, "anim": "fade", "highlight": None, "wpg": 5},
    "typewriter": {"font": "Courier New", "size": 52, "pos": "bottom-center",
        "color": "#E8E8E8", "outline": "#000000", "ow": 2, "shadow": 0,
        "bold": False, "italic": False, "upper": False, "anim": "typewriter",
        "highlight": "#FFD700", "wpg": 1},
    "noir": {"font": "Georgia", "size": 54, "pos": "bottom-center",
        "color": "#C0C0C0", "outline": "#000000", "ow": 3, "shadow": 4,
        "bold": False, "italic": True, "upper": False, "anim": "fade",
        "highlight": None, "wpg": 4},
    "anime_bold": {"font": "Impact", "size": 85, "pos": "top-center",
        "color": "#FFFFFF", "outline": "#FF0066", "ow": 6, "shadow": 3,
        "bold": True, "italic": False, "upper": True, "anim": "bounce",
        "highlight": "#FF0066", "wpg": 1},
}


def build_styled_ass(words: list[dict], out_path: Path,
                     style_id: str = "tiktok_bounce") -> Path:
    """Build ASS subtitle file using a named caption style."""
    cfg = CAPTION_STYLES.get(style_id, CAPTION_STYLES["tiktok_bounce"])

    alignment = _POSITION_MAP.get(cfg["pos"], 2)
    primary = _hex_to_ass(cfg["color"])
    outline_c = _hex_to_ass(cfg["outline"])
    highlight_c = _hex_to_ass(cfg["highlight"]) if cfg.get("highlight") else primary
    bold_flag = 1 if cfg["bold"] else 0
    italic_flag = 1 if cfg.get("italic") else 0

    margin_v = 60 if "bottom" in cfg["pos"] else (60 if "top" in cfg["pos"] else 10)

    header = (
        "[Script Info]\nScriptType: v4.00+\n"
        "PlayResX: 720\nPlayResY: 1280\nWrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Word,{cfg['font']},{cfg['size']},{primary},&H000000FF,"
        f"{outline_c},&H00000000,{bold_flag},{italic_flag},0,0,100,100,"
        f"2,0,1,{cfg['ow']},{cfg['shadow']},{alignment},10,10,{margin_v},1\n"
        f"Style: Active,{cfg['font']},{cfg['size']},{highlight_c},&H000000FF,"
        f"{outline_c},&H00000000,{bold_flag},{italic_flag},0,0,100,100,"
        f"2,0,1,{cfg['ow']},{cfg['shadow']},{alignment},10,10,{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, "
        "MarginL, MarginR, MarginV, Effect, Text\n"
    )

    # Animation tags
    anim_map = {
        "pop": r"{\fscx115\fscy115\t(0,60,\fscx100\fscy100)}",
        "bounce": r"{\fscx120\fscy120\t(0,80,\fscx100\fscy100)\t(80,120,\fscx105\fscy105)\t(120,160,\fscx100\fscy100)}",
        "fade": r"{\fad(100,50)}",
        "slide-up": r"{\move(360,680,360,640,0,100)}",
        "typewriter": r"{\fscx0\t(0,40,\fscx100)}",
        "glow": r"{\blur6\t(0,200,\blur0)}",
        "none": "",
    }
    anim_tag = anim_map.get(cfg["anim"], "")

    events = []
    wpg = cfg.get("wpg", 1)

    # Group words
    for i in range(0, len(words), wpg):
        group = words[i:i + wpg]
        if not group:
            continue
        text_parts = [w["word"] for w in group]
        text = " ".join(text_parts)
        if cfg.get("upper"):
            text = text.upper()
        start = group[0]["start"]
        end = group[-1]["end"]
        ts_s, ts_e = _fmt_ts(start), _fmt_ts(end)

        style = "Active" if cfg.get("highlight") else "Word"
        events.append(
            f"Dialogue: 1,{ts_s},{ts_e},{style},,0,0,0,,{anim_tag}{text}\n"
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(header + "".join(events), encoding="utf-8")
    return out_path


def add_styled_subtitles(video_in: Path, audio_in: Path, video_out: Path,
                         style_id: str = "tiktok_bounce") -> Path:
    """Transcribe audio and burn styled captions into video."""
    work = video_out.parent / "_subs_tmp"
    work.mkdir(parents=True, exist_ok=True)
    words = transcribe_to_words(audio_in)
    if not words:
        video_out.write_bytes(video_in.read_bytes())
        return video_out
    ass = build_styled_ass(words, work / "subs_styled.ass", style_id)
    return burn_subtitles(video_in, ass, video_out)
