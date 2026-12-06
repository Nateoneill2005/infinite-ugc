"""Growth programs: social post refunds and refer-a-friend rewards.

See docs/growth-programs-api.md for HTTP endpoints.
"""
from __future__ import annotations

import os
import re
import secrets
import time
from datetime import datetime, timezone

import database as db

try:
    import billing as _billing
except Exception:
    _billing = None

# Paid conversion bonus (each party) — default ~5 clips
REFERRAL_BONUS_CREDITS = int(os.environ.get("REFERRAL_BONUS_CREDITS", "25"))
PAID_REFERRAL_BONUS_CREDITS = int(
    os.environ.get("PAID_REFERRAL_BONUS_CREDITS", str(REFERRAL_BONUS_CREDITS))
)
# Small welcome grant for referee on signup via ?ref=
REFERRAL_SIGNUP_BONUS_CREDITS = int(os.environ.get("REFERRAL_SIGNUP_BONUS_CREDITS", "5"))
try:
    from billing import PAID_PLANS
except Exception:
    PAID_PLANS = frozenset({"starter", "growth", "scale"})
APP_URL = os.environ.get("APP_URL", "https://infiniteugc.io").rstrip("/")

SOCIAL_REFUND_REJECT_NOT_PROMOTING = "Does not promote Infinite UGC"

_VIEW_TIERS = (
    (100_000, 100),
    (50_000, 50),
)


def current_billing_period() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def refund_percent_for_views(views: int) -> int:
    for threshold, pct in _VIEW_TIERS:
        if views >= threshold:
            return pct
    return 0


def plan_refund_credits(user_id: int, refund_percent: int) -> int:
    """Convert plan bill % into bonus top-up credits (~4 credits per $1 list price)."""
    if refund_percent <= 0:
        return 0
    plan = "free"
    if _billing:
        plan = _billing.get_user_plan(user_id)
    if plan not in PAID_PLANS:
        return 0
    price = 0
    if _billing and plan in _billing.PLANS:
        price = int(_billing.PLANS[plan].get("price_monthly") or 0)
    if price <= 0:
        return 0
    monthly_credits = price * 4
    return max(1, int(monthly_credits * refund_percent / 100))


def _normalize_code(code: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", (code or "").strip()).upper()


def ensure_referral_code(user_id: int) -> str:
    existing = db.get_referral_code(user_id)
    if existing:
        return existing
    for _ in range(8):
        code = secrets.token_urlsafe(6).replace("-", "").replace("_", "")[:8].upper()
        if db.create_referral_code(user_id, code):
            return code
    raise RuntimeError("Could not allocate referral code")


def referral_link(code: str) -> str:
    return f"{APP_URL}/signup?ref={code}"


def attach_referral_on_signup(referee_id: int, code: str) -> bool:
    norm = _normalize_code(code)
    if not norm:
        return False
    row = db.get_referral_code_row(norm)
    if not row:
        return False
    referrer_id = int(row["user_id"])
    if referrer_id == referee_id:
        return False
    if not db.create_referral(referrer_id, referee_id, norm):
        return False
    _grant_referee_signup_bonus(referee_id)
    return True


def _grant_referee_signup_bonus(referee_id: int) -> None:
    if REFERRAL_SIGNUP_BONUS_CREDITS <= 0:
        return
    if db.referral_signup_bonus_granted(referee_id):
        return
    db.grant_top_up_credits(
        referee_id,
        REFERRAL_SIGNUP_BONUS_CREDITS,
        tx_type="admin_adjust",
        notes="Refer-a-friend: signup welcome",
        reference_id=f"referral_signup:{referee_id}",
    )


def qualify_referral_on_paid_plan(
    referee_id: int,
    plan: str,
    stripe_checkout_session_id: str | None = None,
) -> dict | None:
    """When referee completes first paid checkout, reward both parties."""
    if plan not in PAID_PLANS:
        return None
    ref = db.get_referral_for_referee(referee_id)
    if not ref or ref.get("status") != "pending":
        return None
    bonus = PAID_REFERRAL_BONUS_CREDITS
    if db.mark_referral_qualified(ref["id"], stripe_checkout_session_id):
        db.grant_top_up_credits(
            int(ref["referrer_id"]),
            bonus,
            tx_type="admin_adjust",
            notes="Refer-a-friend: friend subscribed",
            reference_id=f"referral:{ref['id']}:referrer",
        )
        db.grant_top_up_credits(
            referee_id,
            bonus,
            tx_type="admin_adjust",
            notes="Refer-a-friend: subscription bonus",
            reference_id=f"referral:{ref['id']}:referee",
        )
        db.mark_referral_rewarded(ref["id"])
        return {
            "referral_id": ref["id"],
            "referrer_id": ref["referrer_id"],
            "credits_each": bonus,
        }
    return None


def approve_social_refund(
    submission_id: int,
    admin_notes: str = "",
    verified_views: int | None = None,
) -> dict:
    sub = db.get_social_refund_submission(submission_id)
    if not sub:
        raise ValueError("Submission not found")
    if sub["status"] in ("rejected", "paid"):
        raise ValueError(f"Cannot approve submission in status {sub['status']}")

    views = verified_views if verified_views is not None else int(sub["claimed_views"])
    pct = refund_percent_for_views(views)
    if pct <= 0:
        raise ValueError("Verified views below 50,000 threshold")

    credits = plan_refund_credits(int(sub["user_id"]), pct)
    if credits <= 0:
        raise ValueError("User has no paid plan for this billing period refund")

    db.grant_top_up_credits(
        int(sub["user_id"]),
        credits,
        tx_type="refund",
        notes=f"Social post refund {pct}% ({views:,} views)",
        reference_id=f"social_refund:{submission_id}",
    )
    db.update_social_refund_submission(
        submission_id,
        status="paid",
        verified_views=views,
        refund_percent=pct,
        refund_credits_granted=credits,
        admin_notes=admin_notes,
        reviewed_at=int(time.time()),
    )
    return db.get_social_refund_submission(submission_id) or {}
