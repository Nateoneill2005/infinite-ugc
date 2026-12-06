"""Unit checks for generic Instagram relevance scoring (no live scrape)."""
from __future__ import annotations

import database as db
from instagram_scraper import ScrapeRelevanceProfile, score_item_relevance


def _generic_profile(*, min_score: int = 2) -> ScrapeRelevanceProfile:
    return ScrapeRelevanceProfile.from_dict(db._DEFAULT_INSTAGRAM_RELEVANCE) or ScrapeRelevanceProfile(
        min_score=min_score,
        strict_word_boundary=True,
    )


def test_generic_brand_keyword_accepted():
    profile = _generic_profile()
    item = {
        "caption": "Best running shoes ever #nike #sneakers",
        "hashtags": "#nike #sneakers",
        "author_username": "fitcreator",
    }
    score = score_item_relevance(item, ["nike"], profile)
    assert score >= profile.min_score, f"expected accept, got score={score}"


def test_generic_negative_term_rejects():
    profile = ScrapeRelevanceProfile(
        min_score=2,
        negative_terms=("spam", "giveaway"),
        strict_word_boundary=True,
    )
    item = {
        "caption": "FREE giveaway click link #promo",
        "hashtags": "#giveaway #spam",
        "author_username": "botacct",
    }
    score = score_item_relevance(item, ["nike"], profile)
    assert score < profile.min_score, f"expected reject, got score={score}"


def test_tag_feed_only_rejected():
    """Posts with no keyword mention in caption/hashtags/username must not pass."""
    profile = _generic_profile()
    item = {
        "caption": "Amazing night at the show!",
        "hashtags": "#music #festival",
        "author_username": "randomfan",
    }
    score = score_item_relevance(item, ["acme"], profile)
    assert score < profile.min_score, f"tag-only feed post should fail, score={score}"


def test_official_handle_boost():
    profile = ScrapeRelevanceProfile(
        min_score=2,
        official_handles=("brandco",),
        strict_word_boundary=True,
    )
    item = {
        "caption": "New drop tomorrow",
        "hashtags": "#launch",
        "author_username": "brandco",
    }
    score = score_item_relevance(item, ["brandco"], profile)
    assert score >= profile.min_score, f"official handle should pass, score={score}"


def test_resolve_generic_no_expansion_without_client():
    plan = db.resolve_instagram_scrape_plan(keywords=["nike", "running"])
    assert plan["keywords"] == ["nike", "running"]
    assert plan["profile_key"] is None
    assert plan["relevance_by_keyword"]
    assert plan["relevance_profile"]["min_score"] == 2


def test_resolve_expands_short_keyword_with_client_config(monkeypatch):
    monkeypatch.setattr(
        db,
        "get_client",
        lambda _cid: {
            "id": 99,
            "slug": "acme",
            "name": "Acme",
            "website": "https://www.acmeapp.com",
            "config": {
                "instagram_scrape": {
                    "keywords": ["acmeapp", "getacme"],
                    "negative_terms": ["competitorx"],
                    "min_score": 3,
                }
            },
        },
    )
    plan = db.resolve_instagram_scrape_plan(keywords=["acme"], client_id=99)
    assert "acmeapp" in plan["keywords"]
    assert plan["profile_key"] == "acme"
    assert plan["relevance_profile"]["min_score"] == 3
    assert "competitorx" in plan["relevance_profile"]["negative_terms"]


def test_resolve_request_overrides_merge(monkeypatch):
    monkeypatch.setattr(db, "get_client", lambda _cid: None)
    plan = db.resolve_instagram_scrape_plan(
        keywords=["widget"],
        handles=["widgetco"],
        negative_keywords=["scam"],
        min_relevance_score=4,
    )
    prof = plan["relevance_profile"]
    assert prof["min_score"] == 4
    assert "widgetco" in prof["official_handles"]
    assert "scam" in prof["negative_terms"]


def test_brand_specific_config_profile_rejects_noise():
    """Example brand override via config (not a static INSTAGRAM_BRAND_SCRAPE_PROFILES dict)."""
    profile = ScrapeRelevanceProfile.from_dict(
        {
            "min_score": 4,
            "negative_terms": ("kpop", "concert", "idol"),
            "required_any": ("cash advance", "instant cash", "fintech app"),
            "strict_word_boundary": True,
        }
    )
    assert profile is not None
    item = {
        "caption": "W24 K-pop concert in Ecuador! Who's going? #kpop #concert",
        "hashtags": "#kpop #concert",
        "author_username": "hallyustore",
    }
    score = score_item_relevance(item, ["klover"], profile)
    assert score < profile.min_score, f"expected reject, got score={score}"

    good = {
        "caption": "Instant cash advance on the app #cashadvance",
        "hashtags": "#cashadvance #fintech",
        "author_username": "creator",
    }
    score2 = score_item_relevance(good, ["klover"], profile)
    assert score2 >= profile.min_score, f"expected accept, got score={score2}"


if __name__ == "__main__":
    test_generic_brand_keyword_accepted()
    test_generic_negative_term_rejects()
    test_tag_feed_only_rejected()
    test_official_handle_boost()
    test_resolve_generic_no_expansion_without_client()
    test_resolve_request_overrides_merge()
    test_brand_specific_config_profile_rejects_noise()
    print("OK: instagram relevance checks passed (run pytest for monkeypatch tests)")
