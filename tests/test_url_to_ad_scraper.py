"""Tests for URL → Ad image URL normalization."""

from __future__ import annotations

from url_to_ad_scraper import (
    UrlToAdImageFetchError,
    decode_html_entities_in_url,
    fetch_image_bytes,
    is_merchant_internal_api_url,
    is_optimizer_proxy_url,
    normalize_scraped_image_url,
    resolve_import_image_url,
    score_image_candidate,
    unwrap_optimizer_image_url,
)


def test_decode_html_entities_amp_in_query():
    raw = (
        "https://drinkag1.com/_next/image?url=https%3A%2F%2Fcdn.sanity.io%2Fimages%2Fx"
        "&amp;w=1920&amp;q=75"
    )
    decoded = decode_html_entities_in_url(raw)
    assert "&amp;" not in decoded
    assert decoded.endswith("&w=1920&q=75")


def test_unwrap_nextjs_image_to_sanity_cdn():
    wrapped = (
        "https://drinkag1.com/_next/image?url="
        "https%3A%2F%2Fcdn.sanity.io%2Fimages%2Fprod%2Fhero.webp&w=1920&q=75"
    )
    inner = unwrap_optimizer_image_url(decode_html_entities_in_url(wrapped))
    assert inner == "https://cdn.sanity.io/images/prod/hero.webp"
    assert not is_optimizer_proxy_url(inner)


def test_normalize_full_pipeline_with_entities():
    wrapped = (
        "https://drinkag1.com/_next/image?url="
        "https%3A%2F%2Fcdn.sanity.io%2Fimages%2Fprod%2Fcan.png&amp;w=1200&amp;q=75"
    )
    out = normalize_scraped_image_url(wrapped, "https://drinkag1.com/products/ag1")
    assert out == "https://cdn.sanity.io/images/prod/can.png"


def test_normalize_relative_src():
    out = normalize_scraped_image_url(
        "/_next/image?url=https%3A%2F%2Fcdn.sanity.io%2Fimg.jpg&w=800",
        "https://drinkag1.com",
    )
    assert out == "https://cdn.sanity.io/img.jpg"


def test_optimizer_proxy_detection():
    assert is_optimizer_proxy_url("https://shop.com/_next/image?url=x")
    assert not is_optimizer_proxy_url("https://cdn.sanity.io/images/x.jpg")


def test_merchant_internal_api_url_detection():
    assert is_merchant_internal_api_url("https://drinkag1.com/api/library/images/2/file")
    assert is_merchant_internal_api_url("https://brand.com/api/assets/hero/download")
    assert not is_merchant_internal_api_url("https://cdn.sanity.io/images/prod/can.png")


def test_normalize_rejects_merchant_api_urls():
    out = normalize_scraped_image_url(
        "https://drinkag1.com/api/library/images/2/file",
        "https://drinkag1.com/products/ag1",
    )
    assert out is None


def test_score_deprioritizes_merchant_api_urls():
    cms = score_image_candidate(
        {
            "url": "https://drinkag1.com/api/library/images/2/file",
            "source": "og",
        },
        "https://drinkag1.com/products/ag1",
        "AG1",
    )
    cdn = score_image_candidate(
        {
            "url": "https://cdn.sanity.io/images/prod/can.png",
            "source": "og",
        },
        "https://drinkag1.com/products/ag1",
        "AG1",
    )
    assert cdn > cms


def test_resolve_import_image_url_rejects_cms_without_page(monkeypatch):
    monkeypatch.setattr(
        "url_to_ad_scraper.scrape_product_images",
        lambda *a, **k: {"product_image_url": None, "product_images": []},
    )
    try:
        resolve_import_image_url(
            "https://drinkag1.com/api/library/images/2/file",
            source_page="",
        )
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "CMS endpoint" in str(exc)


def test_fetch_image_bytes_raises_429_not_generic(monkeypatch):
    class FakeResp:
        status_code = 429
        headers = {}

        def raise_for_status(self):
            raise AssertionError("should not call raise_for_status on 429")

        def iter_content(self, chunk_size=65536):
            return iter(())

    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr("requests.get", lambda *a, **k: FakeResp())
    try:
        fetch_image_bytes("https://cdn.example.com/product.png")
        assert False, "expected UrlToAdImageFetchError"
    except UrlToAdImageFetchError as exc:
        assert exc.status_code == 429
        assert exc.upstream_status == 429
