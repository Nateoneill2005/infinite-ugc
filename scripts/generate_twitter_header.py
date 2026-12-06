#!/usr/bin/env python3
"""Generate Infinite UGC Twitter/X header images (1500x500 + @2x)."""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
PUBLIC = FRONTEND / "public"
OUT_DIR = PUBLIC / "marketing"
TMP_DIR = ROOT / "data" / "tmp"
FAVICON = PUBLIC / "favicon.svg"

WIDTH = 1500
HEIGHT = 500
SCALE = 2

# Brand tokens (Landing.tsx)
BRAND = "Infinite UGC"
TAGLINE = "50 UGC ads from one product URL"
SUBLINE = "Scripts, AI actors, lip-sync & captions — Meta & TikTok in 10 min."
ACCENT = "#1e40af"
LIGHT_BG = "#fafaf9"
DARK_BG = "#09090b"
DARK_TEXT = "#fafafa"
DARK_MUTED = "#a1a1aa"

FONT_SANS = Path(r"C:\Windows\Fonts\segoeui.ttf")
FONT_SANS_BOLD = Path(r"C:\Windows\Fonts\segoeuib.ttf")
FONT_SERIF = Path(r"C:\Windows\Fonts\georgiai.ttf")


def capture_hero_screenshot(out_path: Path, url: str = "http://localhost:5173/") -> None:
    from playwright.sync_api import sync_playwright

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1100, "deviceScaleFactor": 2})
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        page.wait_for_selector("h1", timeout=30_000)
        page.wait_for_selector("#product", timeout=30_000)
        page.add_style_tag(
            content="""
            *, *::before, *::after {
              animation-duration: 0s !important;
              animation-delay: 0s !important;
              transition-duration: 0s !important;
            }
            """
        )
        page.wait_for_timeout(600)
        hero = page.locator("section").filter(has=page.locator("#product")).first
        hero.screenshot(path=str(out_path))
        browser.close()


def load_font(path: Path, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if path.exists():
        return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def draw_dot_pattern(draw: ImageDraw.ImageDraw, w: int, h: int, dot: str, spacing: int = 24) -> None:
    for y in range(0, h, spacing):
        for x in range(0, w, spacing):
            draw.ellipse((x, y, x + 2, y + 2), fill=dot)


def draw_macbook(
    base: Image.Image,
    screen_img: Image.Image,
    box: tuple[int, int, int, int],
    *,
    dark: bool = False,
) -> None:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    shell = "#3f3f46" if dark else "#b4b4b8"
    bezel = "#18181b" if dark else "#1c1c1e"
    chin = "#52525b" if dark else "#9ca3af"
    highlight = "#ffffff18" if dark else "#ffffff55"

    pad = max(8, w // 60)
    screen_x0 = x0 + pad
    screen_y0 = y0 + pad
    screen_x1 = x1 - pad
    screen_y1 = y1 - int(h * 0.08)

    radius = max(12, w // 40)
    d.rounded_rectangle((x0, y0, x1, y1), radius=radius, fill=shell)
    d.rounded_rectangle((screen_x0, screen_y0, screen_x1, screen_y1), radius=max(8, radius - 4), fill=bezel)

    sw, sh = screen_x1 - screen_x0 - 6, screen_y1 - screen_y0 - 6
    fitted = screen_img.copy()
    fitted.thumbnail((sw, sh), Image.Resampling.LANCZOS)
    sx = screen_x0 + 3 + (sw - fitted.width) // 2
    sy = screen_y0 + 3 + (sh - fitted.height) // 2
    layer.paste(fitted, (sx, sy))

    notch_w = max(36, w // 14)
    notch_h = max(8, h // 40)
    notch_x = (x0 + x1) // 2 - notch_w // 2
    d.rounded_rectangle(
        (notch_x, screen_y0 + 2, notch_x + notch_w, screen_y0 + 2 + notch_h),
        radius=notch_h // 2,
        fill=bezel,
    )

    base_h = max(10, h // 18)
    base_y0 = y1 - base_h + 2
    d.rounded_rectangle((x0 + w // 8, base_y0, x1 - w // 8, y1 + base_h // 2), radius=base_h // 2, fill=chin)
    d.line([(x0 + pad, screen_y1), (x1 - pad, screen_y1)], fill=highlight, width=1)

    shadow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((x0 + 8, y0 + 12, x1 + 8, y1 + 12), radius=radius, fill=(0, 0, 0, 55 if dark else 35))
    base.alpha_composite(shadow)
    base.alpha_composite(layer)


def paste_logo(base: Image.Image, pos: tuple[int, int], size: int, *, dark: bool = False) -> None:
    logo = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(logo)
    bg = "#fafafa" if dark else "#18181b"
    d.rounded_rectangle((0, 0, size, size), radius=int(size * 0.22), fill=bg)
    inset = int(size * 0.18)
    inner = size - inset * 2
    d.rounded_rectangle((inset, inset, inset + inner, inset + inner), radius=int(size * 0.08), outline="#ffffff" if not dark else "#18181b", width=max(2, size // 16))
    mid = size // 2
    d.line([(mid - size // 5, inset + 2), (mid - size // 5, size - inset - 2)], fill="#ffffff" if not dark else "#18181b", width=max(2, size // 16))
    d.line([(mid + size // 5, inset + 2), (mid + size // 5, size - inset - 2)], fill="#ffffff" if not dark else "#18181b", width=max(2, size // 16))
    base.paste(logo, pos, logo)


def render_header(
    hero_path: Path,
    out_path: Path,
    *,
    dark: bool = False,
    width: int = WIDTH,
    height: int = HEIGHT,
) -> None:
    hero = Image.open(hero_path).convert("RGBA")
    img = Image.new("RGBA", (width, height), DARK_BG if dark else LIGHT_BG)
    draw = ImageDraw.Draw(img)

    dot = "#ffffff12" if dark else "#18181b18"
    draw_dot_pattern(draw, width, height, dot)

    if dark:
        glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse((width // 3, -height // 2, width, height), fill="#312e8133")
        img = Image.alpha_composite(img, glow)
        draw = ImageDraw.Draw(img)

    text_x = int(width * 0.06)
    text_y = int(height * 0.18)
    logo_size = int(height * 0.13)
    paste_logo(img, (text_x, text_y), logo_size, dark=dark)

    brand_font = load_font(FONT_SANS_BOLD, int(height * 0.11))
    tag_font = load_font(FONT_SANS_BOLD, int(height * 0.075))
    sub_font = load_font(FONT_SANS, int(height * 0.038))
    serif_font = load_font(FONT_SERIF, int(height * 0.075))

    primary = DARK_TEXT if dark else "#18181b"
    muted = DARK_MUTED if dark else "#52525b"

    brand_y = text_y + logo_size + int(height * 0.04)
    draw.text((text_x, brand_y), BRAND, font=brand_font, fill=primary)

    tag_y = brand_y + int(height * 0.15)
    draw.text((text_x, tag_y), "50 UGC ads from ", font=tag_font, fill=primary)
    prefix_w = draw.textlength("50 UGC ads from ", font=tag_font)
    draw.text((text_x + prefix_w, tag_y), "one", font=serif_font, fill=primary)
    one_w = draw.textlength("one", font=serif_font)
    draw.text((text_x + prefix_w + one_w, tag_y), " product URL", font=tag_font, fill=primary)

    sub_y = tag_y + int(height * 0.12)
    draw.text((text_x, sub_y), SUBLINE, font=sub_font, fill=muted)

    accent_y = sub_y + int(height * 0.11)
    draw.rounded_rectangle(
        (text_x, accent_y, text_x + int(width * 0.22), accent_y + int(height * 0.055)),
        radius=int(height * 0.028),
        fill=ACCENT,
    )
    cta_font = load_font(FONT_SANS_BOLD, int(height * 0.034))
    cta = "infiniteugc.io"
    cta_w = draw.textlength(cta, font=cta_font)
    draw.text(
        (text_x + (int(width * 0.22) - cta_w) // 2, accent_y + int(height * 0.012)),
        cta,
        font=cta_font,
        fill="#ffffff",
    )

    laptop_w = int(width * 0.52)
    laptop_h = int(height * 0.82)
    laptop_x = width - laptop_w - int(width * 0.05)
    laptop_y = int(height * 0.09)
    draw_macbook(img, hero, (laptop_x, laptop_y, laptop_x + laptop_w, laptop_y + laptop_h), dark=dark)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, "PNG", optimize=True)
    print(f"Wrote {out_path} ({width}x{height})")


def main() -> int:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    hero_path = TMP_DIR / "twitter_hero_capture.png"
    url = os.environ.get("LANDING_URL", "http://localhost:5173/")

    try:
        capture_hero_screenshot(hero_path, url=url)
    except Exception as exc:
        print(f"Playwright capture failed ({exc}); using fallback render.", file=sys.stderr)
        hero_path = TMP_DIR / "twitter_hero_fallback.png"
        fallback = Image.new("RGB", (1200, 700), "#f4f4f5")
        d = ImageDraw.Draw(fallback)
        d.rounded_rectangle((40, 40, 1160, 660), radius=24, fill="#ffffff", outline="#e4e4e7", width=2)
        d.text((80, 80), "Infinite UGC Studio", fill="#18181b")
        fallback.save(hero_path)

    render_header(hero_path, OUT_DIR / "twitter-header.png", dark=False)
    render_header(hero_path, OUT_DIR / "twitter-header-dark.png", dark=True)
    render_header(hero_path, OUT_DIR / "twitter-header@2x.png", dark=False, width=WIDTH * SCALE, height=HEIGHT * SCALE)
    render_header(hero_path, OUT_DIR / "twitter-header-dark@2x.png", dark=True, width=WIDTH * SCALE, height=HEIGHT * SCALE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
