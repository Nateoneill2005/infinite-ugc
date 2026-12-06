"""Structured logging + Sentry integration.

Setup:
- Set SENTRY_DSN env var to enable error tracking
- Logs are JSON-formatted in production, human-readable in dev
"""
from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except Exception:
    pass

# ── Sentry ────────────────────────────────────────────────────────

SENTRY_DSN = os.environ.get("SENTRY_DSN", "")
_IS_PROD = bool(os.environ.get("RAILWAY_ENVIRONMENT") or
                os.environ.get("FLY_APP_NAME") or
                os.environ.get("RENDER"))


def init_sentry() -> None:
    """Initialize Sentry SDK if DSN is configured."""
    if not SENTRY_DSN:
        return
    try:
        import sentry_sdk
        from sentry_sdk.integrations.flask import FlaskIntegration
        sentry_sdk.init(
            dsn=SENTRY_DSN,
            integrations=[FlaskIntegration()],
            traces_sample_rate=0.1 if _IS_PROD else 1.0,
            profiles_sample_rate=0.1 if _IS_PROD else 0.0,
            environment="production" if _IS_PROD else "development",
            send_default_pii=False,
        )
    except ImportError:
        print("[WARN] sentry_sdk not installed, error tracking disabled")


# ── Structured JSON logger ────────────────────────────────────────

class JSONFormatter(logging.Formatter):
    """Output logs as JSON lines for production log aggregation."""

    def format(self, record: logging.LogRecord) -> str:
        import json
        log_entry = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
            "level": record.levelname.lower(),
            "msg": record.getMessage(),
            "module": record.module,
            "func": record.funcName,
        }
        if record.exc_info:
            log_entry["error"] = self.formatException(record.exc_info)
        for key in (
            "user_id", "trace_id", "duration_ms", "episode_id", "stage", "status",
            "force_generate", "autonomy_mode", "video_mode", "video_model", "scene_count",
            "event", "hitl", "gate", "error", "atlas_model", "atlas_prediction_id", "detail",
            "provider", "image_model", "section_idx", "has_reference", "model",
            "atlas_configured", "poyo_configured", "replicate_configured", "dual_face_ref",
        ):
            if hasattr(record, key):
                val = getattr(record, key)
                if val is not None:
                    log_entry[key] = val
        return json.dumps(log_entry)


def _log_level() -> int:
    raw = (os.environ.get("LOG_LEVEL") or os.environ.get("DEBUG_LOGGING") or "").strip().lower()
    if raw in ("debug", "1", "true", "yes", "on"):
        return logging.DEBUG
    if raw in ("warning", "warn"):
        return logging.WARNING
    if raw == "error":
        return logging.ERROR
    if raw == "info":
        return logging.INFO
    return logging.DEBUG


class TelegramAdminHandler(logging.Handler):
    """Fire Telegram admin alerts on ERROR+ with structured debug context."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            from alert_service import send_admin_alert

            ctx: dict = {
                "module": record.module,
                "func": record.funcName,
                "lineno": record.lineno,
            }
            for key in (
                "user_id", "path", "method", "status", "event", "action",
                "error", "detail", "provider", "episode_id", "section_idx",
            ):
                if hasattr(record, key):
                    val = getattr(record, key)
                    if val is not None:
                        ctx[key] = val
            fp = f"log:{record.module}:{record.funcName}:{record.getMessage()[:120]}"
            send_admin_alert(
                record.getMessage()[:500],
                level=record.levelname.lower(),
                context=ctx,
                exc=record.exc_info[1] if record.exc_info else None,
                fingerprint=fp,
            )
        except Exception:
            pass


def setup_logging(app_name: str = "drama_studio") -> logging.Logger:
    """Configure root logger with appropriate formatter."""
    logger = logging.getLogger(app_name)
    level = _log_level()
    logger.setLevel(level)

    handler = logging.StreamHandler(sys.stdout)
    if _IS_PROD:
        handler.setFormatter(JSONFormatter())
    else:
        handler.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)s] %(module)s.%(funcName)s: %(message)s",
            datefmt="%H:%M:%S",
        ))

    logger.addHandler(handler)

    if level <= logging.DEBUG:
        logging.getLogger("werkzeug").setLevel(logging.INFO)

    try:
        from alert_service import alerts_configured
        if alerts_configured():
            tg = TelegramAdminHandler()
            tg.setLevel(logging.ERROR)
            logger.addHandler(tg)
    except Exception:
        pass

    return logger


# ── Request logging middleware ────────────────────────────────────

def init_request_logging(app) -> None:
    """Add request/response logging to Flask app."""
    from flask import g, request

    @app.before_request
    def _log_request_start():
        g._request_start = time.time()

    @app.after_request
    def _log_request_end(response):
        if not request.path.startswith("/api/"):
            return response
        duration_ms = int((time.time() - getattr(g, "_request_start", time.time())) * 1000)
        logger = logging.getLogger("drama_studio")
        extra = {
            "method": request.method,
            "path": request.path,
            "status": response.status_code,
            "duration_ms": duration_ms,
            "user_id": getattr(g, "user_id", 0),
        }
        if response.status_code >= 500:
            logger.error(
                "%(method)s %(path)s -> %(status)s (%(duration_ms)dms)",
                extra,
                extra={**extra, "method": request.method, "path": request.path},
            )
            if getattr(g, "_telegram_alerted_500", False):
                return response
            try:
                from alert_service import alert_http_error
                alert_http_error(
                    status=response.status_code,
                    method=request.method,
                    path=request.path,
                    user_id=getattr(g, "user_id", 0),
                    duration_ms=duration_ms,
                )
            except Exception:
                pass
        elif response.status_code >= 400:
            logger.warning(
                "%(method)s %(path)s -> %(status)s (%(duration_ms)dms)",
                extra,
                extra={**extra, "method": request.method, "path": request.path},
            )
        elif duration_ms > 5000:
            logger.warning("SLOW %(method)s %(path)s -> %(status)s (%(duration_ms)dms)",
                           extra, extra=extra)
        return response
