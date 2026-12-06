"""Generate Infinite UGC favicon assets (zinc-900 + clapperboard mark)."""
from pathlib import Path

from PIL import Image, ImageDraw

BG = (24, 24, 27, 255)


def draw_icon(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    radius = max(2, int(size * 0.22))
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=BG)
    pad = size * 0.2
    inner = [pad, pad * 1.15, size - pad, size - pad]
    d.rounded_rectangle(
        inner,
        radius=max(2, int(size * 0.1)),
        outline=(255, 255, 255, 255),
        width=max(1, size // 12),
    )
    x1, x2 = size * 0.38, size * 0.62
    y0, y1 = pad * 1.35, size - pad * 1.1
    w = max(1, size // 14)
    d.line([(x1, y0), (x1, y1)], fill=(255, 255, 255, 255), width=w)
    d.line([(x2, y0), (x2, y1)], fill=(255, 255, 255, 255), width=w)
    return img


def main() -> None:
    out = Path(__file__).resolve().parents[1] / "public"
    out.mkdir(parents=True, exist_ok=True)
    for name, sz in [
        ("favicon-32", 32),
        ("apple-touch-icon", 180),
        ("icon-192", 192),
        ("icon-512", 512),
    ]:
        draw_icon(sz).save(out / f"{name}.png")
    ico_sizes = [16, 32, 48]
    imgs = [draw_icon(s) for s in ico_sizes]
    imgs[0].save(out / "favicon.ico", format="ICO", sizes=[(s, s) for s in ico_sizes])
    print("Wrote", sorted(p.name for p in out.iterdir()))


if __name__ == "__main__":
    main()
