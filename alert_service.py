"""Admin Telegram alerts for production errors (max debug context)."""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import traceback
from datetime import datetime, timezone
from typing import Any

import requests

TELEGRAM_BOT_TOKEN = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
TELEGRAM_ALERT_CHAT_ID = (
    (os.environ.get("TELEGRAM_ALERT_CHAT_ID") or os.environ.get("TELEGRAM_CHAT_ID") or "")
    .strip()
)
_ALERTS_ENABLED = (os.environ.get("TELEGRAM_ALERTS_ENABLED") or "1").strip().lower() not in (
    "0", "false", "no", "off",
)
_SCRAPER_ALERTS_ENABLED = (os.environ.get("TELEGRAM_SCRAPER_ALERTS_ENABLED") or "1").strip().lower() not in (
    "0", "false", "no", "off",
)
_DEDUP_MINUTES = max(1, int(os.environ.get("TELEGRAM_ALERT_DEDUP_MINUTES", "15") or "15"))
_SCRAPER_DEDUP_MINUTES = max(
    _DEDUP_MINUTES,
    int(os.environ.get("TELEGRAM_SCRAPER_ALERT_DEDUP_MINUTES", "30") or "30"),
)
_MAX_LEN = 4090

_dedup_cache: dict[str, float] = {}
_dedup_lock = threading.Lock()


def alerts_configured() -> bool:
    return bool(_ALERTS_ENABLED and TELEGRAM_BOT_TOKEN and TELEGRAM_ALERT_CHAT_ID)


def scraper_alerts_enabled() -> bool:
    return alerts_configured() and _SCRAPER_ALERTS_ENABLED


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _make_fingerprint(title: str, context: dict[str, Any] | None = None, explicit: str | None = None) -> str:
    if explicit:
        return explicit
    parts = [title.strip()]
    if context:
        for key in (
            "event", "path", "endpoint", "method", "job_type", "job_id",
            "provider", "platform", "status", "error_type",
        ):
            val = context.get(key)
            if val is not None and str(val).strip():
                parts.append(f"{key}={val}")
    digest = hashlib.sha256("|".join(parts).encode("utf-8", errors="replace")).hexdigest()
    return digest[:20]


def _is_deduped(fingerprint: str, *, window_minutes: int | None = None) -> bool:
    window_s = (window_minutes or _DEDUP_MINUTES) * 60
    now = time.time()
    with _dedup_lock:
        last = _dedup_cache.get(fingerprint)
        if last is not None and (now - last) < window_s:
            return True
        _dedup_cache[fingerprint] = now
        # prune stale entries occasionally
        if len(_dedup_cache) > 500:
            cutoff = now - window_s
            stale = [k for k, ts in _dedup_cache.items() if ts < cutoff]
            for k in stale:
                _dedup_cache.pop(k, None)
    return False


def _format_alert(
    title: str,
    message: str,
    *,
    level: str = "error",
    context: dict[str, Any] | None = None,
    exc: BaseException | None = None,
) -> str:
    lines = [
        f"🚨 Infinite UGC [{level.upper()}]",
        _utc_now(),
        title.strip(),
    ]
    if message.strip():
        lines.append(message.strip())
    if context:
        try:
            blob = json.dumps(context, indent=2, default=str)
        except (TypeError, ValueError):
            blob = str(context)
        lines.append(f"Context:\n{blob[:2800]}")
    if exc is not None:
        lines.append(f"Exception: {type(exc).__name__}: {exc}")
        tb = traceback.format_exc()
        if tb and tb.strip() != "NoneType: None":
            lines.append(f"Traceback:\n{tb[-1800:]}")
    text = "\n\n".join(lines)
    return text[:_MAX_LEN]


def send_admin_alert(
    title: str,
    message: str = "",
    *,
    level: str = "error",
    context: dict[str, Any] | None = None,
    exc: BaseException | None = None,
    async_send: bool = True,
    fingerprint: str | None = None,
    skip_dedup: bool = False,
    dedup_minutes: int | None = None,
) -> bool:
    """Send a debug-rich alert to TELEGRAM_ALERT_CHAT_ID (deduped by fingerprint)."""
    if not alerts_configured():
        return False

    fp = fingerprint or _make_fingerprint(title, context)
    if not skip_dedup and _is_deduped(fp, window_minutes=dedup_minutes):
        return False

    text = _format_alert(title, message, level=level, context=context, exc=exc)

    def _post() -> None:
        try:
            requests.post(
                f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
                json={
                    "chat_id": TELEGRAM_ALERT_CHAT_ID,
                    "text": text,
                    "disable_web_page_preview": True,
                },
                timeout=15,
            )
        except Exception:
            pass

    if async_send:
        threading.Thread(target=_post, daemon=True).start()
        return True
    _post()
    return True


def alert_http_error(
    *,
    status: int,
    method: str,
    path: str,
    user_id: int = 0,
    duration_ms: int | None = None,
    detail: str | None = None,
    exc: BaseException | None = None,
) -> bool:
    if status < 500:
        return False
    ctx: dict[str, Any] = {
        "status": status,
        "method": method,
        "path": path,
        "endpoint": path,
        "user_id": user_id,
    }
    if duration_ms is not None:
        ctx["duration_ms"] = duration_ms
    if detail:
        ctx["detail"] = detail[:500]
    return send_admin_alert(
        f"HTTP {status} {method} {path}",
        fingerprint=f"http_{status}:{method}:{path}",
        context=ctx,
        exc=exc,
    )


def alert_unhandled_exception(
    *,
    path: str,
    method: str = "GET",
    user_id: int = 0,
    exc: BaseException | None = None,
) -> bool:
    ctx: dict[str, Any] = {
        "path": path,
        "endpoint": path,
        "method": method,
        "user_id": user_id,
        "error_type": type(exc).__name__ if exc else "Exception",
    }
    fp = f"unhandled:{method}:{path}:{ctx['error_type']}"
    return send_admin_alert(
        f"Unhandled exception on {method} {path}",
        fingerprint=fp,
        context=ctx,
        exc=exc,
    )


def alert_job_dead(
    *,
    job_id: int,
    job_type: str,
    user_id: int = 0,
    attempts: int = 0,
    error: str = "",
) -> bool:
    ctx: dict[str, Any] = {
        "event": "job_queue.dead",
        "job_id": job_id,
        "job_type": job_type,
        "user_id": user_id,
        "attempts": attempts,
        "error": (error or "")[:800],
    }
    return send_admin_alert(
        f"Job dead-letter #{job_id} ({job_type})",
        message="Background job failed after max retries.",
        fingerprint=f"job_dead:{job_type}:{job_id}",
        context=ctx,
    )


def alert_stripe_webhook_failure(
    *,
    error: str,
    event_type: str | None = None,
    exc: BaseException | None = None,
) -> bool:
    ctx: dict[str, Any] = {
        "event": "stripe.webhook",
        "error": (error or "")[:500],
    }
    if event_type:
        ctx["event_type"] = event_type
    fp = f"stripe_webhook:{event_type or 'unknown'}:{type(exc).__name__ if exc else 'error'}"
    return send_admin_alert(
        "Stripe webhook processing failed",
        fingerprint=fp,
        context=ctx,
        exc=exc,
    )


def alert_scraper_failure(
    *,
    provider: str,
    message: str,
    user_id: int = 0,
    status: int | None = None,
    extra: dict[str, Any] | None = None,
) -> bool:
    """Rate-limited alerts for Instagram/Meta/TikTok scraper outages blocking users."""
    if not scraper_alerts_enabled():
        return False
    ctx: dict[str, Any] = {
        "event": "scraper.failure",
        "provider": provider,
        "platform": provider,
        "user_id": user_id,
        "message": (message or "")[:500],
    }
    if status is not None:
        ctx["status"] = status
    if extra:
        ctx.update(extra)
    return send_admin_alert(
        f"Scraper failure ({provider})",
        message=message,
        fingerprint=f"scraper:{provider}:{status or 'err'}",
        context=ctx,
        dedup_minutes=_SCRAPER_DEDUP_MINUTES,
    )
