"""Compute next run timestamps for scheduled_jobs (no DB imports)."""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def _safe_tz(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo((name or "UTC").strip() or "UTC")
    except Exception:
        return ZoneInfo("UTC")


def compute_next_run_at(job: dict, after_ts: int | None = None) -> int:
    """Return unix timestamp for the next run strictly after after_ts (default: now)."""
    after = int(after_ts or time.time())
    tz = _safe_tz(job.get("timezone"))
    base = datetime.fromtimestamp(after, tz=tz)
    kind = (job.get("schedule_kind") or "daily").strip().lower()
    hour = int(job.get("run_at_hour") if job.get("run_at_hour") is not None else 9)
    minute = int(job.get("run_at_minute") if job.get("run_at_minute") is not None else 0)
    hour = max(0, min(23, hour))
    minute = max(0, min(59, minute))

    if kind == "cron":
        expr = (job.get("cron_expr") or "").strip()
        if expr:
            try:
                from croniter import croniter

                itr = croniter(expr, base)
                nxt = itr.get_next(datetime)
                if nxt.tzinfo is None:
                    nxt = nxt.replace(tzinfo=tz)
                return int(nxt.timestamp())
            except Exception:
                pass
        kind = "daily"

    if kind == "daily":
        candidate = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate.timestamp() <= after:
            candidate += timedelta(days=1)
        return int(candidate.timestamp())

    if kind == "weekly":
        target_wd = int(job.get("weekday") if job.get("weekday") is not None else 0)
        target_wd = max(0, min(6, target_wd))
        days_ahead = (target_wd - base.weekday()) % 7
        candidate = (base + timedelta(days=days_ahead)).replace(
            hour=hour, minute=minute, second=0, microsecond=0,
        )
        if candidate.timestamp() <= after:
            candidate += timedelta(days=7)
        return int(candidate.timestamp())

    if kind == "monthly":
        day = int(job.get("month_day") if job.get("month_day") is not None else 1)
        day = max(1, min(28, day))
        year, month = base.year, base.month
        try:
            candidate = base.replace(
                year=year, month=month, day=day,
                hour=hour, minute=minute, second=0, microsecond=0,
            )
        except ValueError:
            candidate = base.replace(
                day=min(day, 28), hour=hour, minute=minute, second=0, microsecond=0,
            )
        if candidate.timestamp() <= after:
            if month == 12:
                year, month = year + 1, 1
            else:
                month += 1
            candidate = candidate.replace(year=year, month=month, day=day)
        return int(candidate.timestamp())

    candidate = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate.timestamp() <= after:
        candidate += timedelta(days=1)
    return int(candidate.timestamp())
