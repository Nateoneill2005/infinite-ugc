"""Tests for URL → Ad import-image HTTP status mapping."""

from __future__ import annotations

import server


def _allow_app_access(monkeypatch):
    monkeypatch.setattr(server._billing, "has_app_access", lambda _uid: True)
    monkeypatch.setattr(server._billing, "requires_paid_subscription", lambda _uid: False)


def test_import_image_api_maps_fetch_429(monkeypatch):
    """import-image endpoint must return 429, not opaque 500, when upstream rate-limits."""
    _allow_app_access(monkeypatch)

    def _boom(*args, **kwargs):
        from url_to_ad_scraper import UrlToAdImageFetchError

        raise UrlToAdImageFetchError(
            "Image host rate-limited this server",
            status_code=429,
            upstream_status=429,
        )

    monkeypatch.setattr(server, "_url_to_ad_resolve_import_image_url", lambda url, **kw: url)
    monkeypatch.setattr(server, "_validate_public_http_url", lambda url: url)
    monkeypatch.setattr(server, "_url_host_is_private", lambda host: False)
    monkeypatch.setattr(server, "_url_to_ad_fetch_image_bytes", _boom)

    with server.app.test_client() as client:
        resp = client.post(
            "/api/url-to-ad/import-image",
            json={
                "image_url": "https://cdn.sanity.io/images/prod/can.png",
                "source_page": "https://drinkag1.com/products/ag1",
            },
        )

    assert resp.status_code == 429
    body = resp.get_json()
    assert "rate-limited" in body["error"].lower() or "rate" in body["error"].lower()
    assert body.get("upstream_status") == 429


def test_import_image_api_maps_cms_url_to_422(monkeypatch):
    _allow_app_access(monkeypatch)

    def _resolve(url, source_page="", **kw):
        raise ValueError(
            "This image URL is a protected CMS endpoint, not a direct image link."
        )

    monkeypatch.setattr(server, "_url_to_ad_resolve_import_image_url", _resolve)

    with server.app.test_client() as client:
        resp = client.post(
            "/api/url-to-ad/import-image",
            json={
                "image_url": "https://drinkag1.com/api/library/images/2/file",
                "source_page": "https://drinkag1.com/products/ag1",
            },
        )

    assert resp.status_code == 422
    assert "CMS endpoint" in resp.get_json()["error"]
