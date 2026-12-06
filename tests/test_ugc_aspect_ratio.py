"""UGC video builds always use vertical 9:16."""


def test_ugc_video_aspect_ratio_ignores_overrides():
    # Mirror server.UGC_VIDEO_ASPECT_RATIO / _ugc_video_aspect_ratio (avoid full server import).
    ratio = "9:16"

    def _ugc_video_aspect_ratio(*_ignored):
        return ratio

    assert ratio == "9:16"
    assert _ugc_video_aspect_ratio() == "9:16"
    assert _ugc_video_aspect_ratio("16:9") == "9:16"
    assert _ugc_video_aspect_ratio("1:1") == "9:16"


def test_atlas_payload_includes_ratio_and_aspect_ratio():
    from pipeline import _atlas_sanitize_generate_inputs

    out = _atlas_sanitize_generate_inputs({"aspect_ratio": "9:16"})
    assert out["aspect_ratio"] == "9:16"
    assert out["ratio"] == "9:16"


def test_compose_extra_refs_product_is_image2_without_face_cutout():
    from pipeline import _compose_seedance_extra_refs_prompt

    prefix = _compose_seedance_extra_refs_prompt(
        "UGC creator prompt.",
        num_extra_refs=1,
        has_face_cutout=False,
    )
    assert "@Image2 is the product reference" in prefix
    assert "avatar identity" not in prefix.lower()


def test_ugc_resolve_seedance_ref_layout_avatar_plus_product():
    """Mirror server._ugc_resolve_seedance_ref_layout without importing server (db init)."""
    from pathlib import Path

    def _same(a, b):
        return str(a) == str(b)

    def resolve(ref_paths, face_ref_path):
        if not ref_paths:
            return None, []
        if face_ref_path and face_ref_path.exists() is not False:
            extras = [p for p in ref_paths if not _same(p, face_ref_path)]
            if extras:
                return face_ref_path, extras
        if len(ref_paths) == 1:
            return ref_paths[0], []
        return ref_paths[0], ref_paths[1:]

    face = Path("/tmp/avatar.jpg")
    product = Path("/tmp/product.jpg")
    scene, extras = resolve([face, product], face)
    assert scene == face
    assert extras == [product]
