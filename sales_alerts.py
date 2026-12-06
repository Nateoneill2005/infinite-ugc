"""Telegram alerts for sales when users cross spend thresholds or subscribe."""
from __future__ import annotations

import json
import logging
import os
import threading
from typing import Any

import requests

import database as db

logger = logging.getLogger(__name__)

TELEGRAM_BOT_TOKEN = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
TELEGRAM_SALES_CHAT_ID = (os.environ.get("TELEGRAM_SALES_CHAT_ID") or "").strip()
APP_URL = os.environ.get("APP_URL", "https://infiniteugc.io").rstrip("/")
_MAX_LEN = 4090


def _parse_thresholds() -> list[float]:
    raw = (os.environ.get("TELEGRAM_SALES_THRESHOLDS") or "1000,5000,15000").strip()
    if raw.startswith("["):
        try:
            vals = json.loads(raw)
            return sorted({float(v) for v in vals if float(v) > 0})
        except (TypeError, ValueError, json.JSONDecodeError):
            pass
    out: list[float] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            out.append(float(part))
        except ValueError:
            continue
    return sorted(set(out)) or [1000.0, 5000.0, 15000.0]


SALES_THRESHOLDS_USD = _parse_thresholds()


def sales_alerts_configured() -> bool:
    return bool(TELEGRAM_BOT_TOKEN and TELEGRAM_SALES_CHAT_ID)


def _admin_user_url(user_id: int) -> str:
    return f"{APP_URL}/admin?user={user_id}"


def _send_telegram(text: str) -> None:
    if not sales_alerts_configured():
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={
                "chat_id": TELEGRAM_SALES_CHAT_ID,
                "text": text[:_MAX_LEN],
                "disable_web_page_preview": True,
            },
            timeout=15,
        )
    except Exception as exc:
        logger.warning("Telegram sales alert failed: %s", exc)


def _send_async(text: str) -> None:
    threading.Thread(target=_send_telegram, args=(text,), daemon=True).start()


def _user_alert_context(user_id: int) -> dict[str, Any] | None:
    if user_id <= 0:
        return None
    row = db.get_user_brief(user_id)
    if not row:
        return None
    spend = db.user_spend_totals(user_id)
    return {**row, **spend}


def format_spend_threshold_message(
    user_id: int,
    threshold_usd: float,
    *,
    email: str = "",
    plan: str = "",
    lifetime_usd: float = 0,
    month_usd: float = 0,
) -> str:
    lines = [
        "💰 Infinite UGC — spend threshold",
        f"User #{user_id} crossed ${threshold_usd:,.0f} lifetime AI spend",
        f"Email: {email or '—'}",
        f"Plan: {plan or '—'}",
        f"Lifetime: ${lifetime_usd:,.2f}",
        f"This month: ${month_usd:,.2f}",
        f"Admin: {_admin_user_url(user_id)}",
    ]
    return "\n".join(lines)


def format_paid_subscription_message(
    user_id: int,
    plan: str,
    *,
    email: str = "",
    lifetime_usd: float = 0,
    month_usd: float = 0,
) -> str:
    lines = [
        "✅ Infinite UGC — new paid subscription",
        f"User #{user_id} subscribed to {plan}",
        f"Email: {email or '—'}",
        f"Lifetime spend: ${lifetime_usd:,.2f}",
        f"This month: ${month_usd:,.2f}",
        f"Admin: {_admin_user_url(user_id)}",
    ]
    return "\n".join(lines)


def check_spend_thresholds_after_cost(user_id: int) -> None:
    """Fire Telegram alerts when lifetime spend crosses configured thresholds (once each)."""
    if user_id <= 0 or not sales_alerts_configured():
        return
    try:
        totals = db.user_spend_totals(user_id)
        lifetime = float(totals.get("lifetime_usd") or 0)
        ctx = _user_alert_context(user_id)
        if not ctx:
            return
        for threshold in SALES_THRESHOLDS_USD:
            if lifetime < threshold:
                continue
            if db.sales_alert_already_sent(user_id, threshold, alert_type="spend"):
                continue
            text = format_spend_threshold_message(
                user_id,
                threshold,
                email=ctx.get("email") or "",
                plan=ctx.get("plan") or "",
                lifetime_usd=lifetime,
                month_usd=float(totals.get("month_usd") or 0),
            )
            _send_async(text)
            db.record_sales_alert_sent(
                user_id,
                threshold,
                alert_type="spend",
                lifetime_usd=lifetime,
                month_usd=float(totals.get("month_usd") or 0),
                message_preview=text[:500],
            )
    except Exception as exc:
        logger.warning("Sales spend threshold check failed for user %s: %s", user_id, exc)


def notify_paid_subscription(user_id: int, plan: str) -> None:
    """Optional alert when a user completes first paid checkout."""
    if user_id <= 0 or not sales_alerts_configured():
        return
    try:
        if db.sales_alert_already_sent(user_id, 0, alert_type=f"paid:{plan}"):
            return
        ctx = _user_alert_context(user_id)
        if not ctx:
            return
        totals = db.user_spend_totals(user_id)
        text = format_paid_subscription_message(
            user_id,
            plan,
            email=ctx.get("email") or "",
            lifetime_usd=float(totals.get("lifetime_usd") or 0),
            month_usd=float(totals.get("month_usd") or 0),
        )
        _send_async(text)
        db.record_sales_alert_sent(
            user_id,
            0,
            alert_type=f"paid:{plan}",
            lifetime_usd=float(totals.get("lifetime_usd") or 0),
            month_usd=float(totals.get("month_usd") or 0),
            message_preview=text[:500],
        )
    except Exception as exc:
        logger.warning("Paid subscription sales alert failed for user %s: %s", user_id, exc)
