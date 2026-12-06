"""Auto face crop/cutout from a single reference still (Replicate dual-ref [Image2])."""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

log = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parent
FACE_CUTOUT_CACHE_DIR = _REPO_ROOT / "data" / "uploads" / "face_cutouts"

try:
    import cv2  # type: ignore[import-untyped]
    _CV2_OK = True
except ImportError:
    _CV2_OK = False

try:
    from PIL import Image as PILImage
    _PIL_OK = True
except ImportError:
    _PIL_OK = False


def _content_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()[:16]


def _expand_bbox(
    x: int, y: int, w: int, h: int,
    img_w: int, img_h: int,
    padding_ratio: float = 0.2,
) -> tuple[int, int, int, int]:
    pad_x = int(w * padding_ratio)
    pad_y = int(h * padding_ratio)
    x0 = max(0, x - pad_x)
    y0 = max(0, y - pad_y)
    x1 = min(img_w, x + w + pad_x)
    y1 = min(img_h, y + h + pad_y)
    return x0, y0, x1, y1


def _detect_face_bbox_opencv(path: Path) -> tuple[int, int, int, int] | None:
    if not _CV2_OK:
        return None
    img = cv2.imread(str(path))
    if img is None:
        return None
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    if not cascade_path.is_file():
        return None
    detector = cv2.CascadeClassifier(str(cascade_path))
    faces = detector.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(48, 48),
    )
    if len(faces) == 0:
        return None
    # Largest face (area)
    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
    ih, iw = img.shape[:2]
    return _expand_bbox(int(x), int(y), int(w), int(h), iw, ih)


def _heuristic_face_bbox(img_w: int, img_h: int) -> tuple[int, int, int, int]:
    """Center-upper region when face detection unavailable."""
    crop_w = int(img_w * 0.55)
    crop_h = int(img_h * 0.42)
    x0 = max(0, (img_w - crop_w) // 2)
    y0 = max(0, int(img_h * 0.06))
    x1 = min(img_w, x0 + crop_w)
    y1 = min(img_h, y0 + crop_h)
    return x0, y0, x1, y1


def extract_face_cutout(
    image_path: Path,
    out_path: Path | None = None,
    *,
    padding_ratio: float = 0.2,
) -> Path | None:
    """Crop face region from a reference still; cache PNG beside source hash.

    Returns path to cutout PNG, or None if the image cannot be processed.
    """
    src = Path(image_path).expanduser().resolve()
    if not src.is_file():
        log.warning("face cutout: source not found: %s", src)
        return None
    if not _PIL_OK:
        log.warning("face cutout: Pillow not installed")
        return None

    cache_key = _content_hash(src)
    cached = FACE_CUTOUT_CACHE_DIR / f"{cache_key}.png"
    if cached.is_file():
        return cached

    try:
        with PILImage.open(src) as im:
            im = im.convert("RGB")
            img_w, img_h = im.size
            bbox = _detect_face_bbox_opencv(src)
            if bbox is None:
                bbox = _heuristic_face_bbox(img_w, img_h)
                log.info("face cutout: heuristic crop for %s", src.name)
            else:
                log.info("face cutout: opencv crop for %s", src.name)
            x0, y0, x1, y1 = bbox
            if x1 <= x0 or y1 <= y0:
                return None
            cropped = im.crop((x0, y0, x1, y1))
            dest = Path(out_path) if out_path else cached
            dest.parent.mkdir(parents=True, exist_ok=True)
            # White background (Canva-style face cutout for Replicate [Image2])
            canvas = PILImage.new("RGB", cropped.size, (255, 255, 255))
            canvas.paste(cropped)
            canvas.save(dest, format="PNG", optimize=True)
            return dest
    except Exception as exc:
        log.warning("face cutout failed for %s: %s", src, exc)
        return None
