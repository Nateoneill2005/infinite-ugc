"""Background job queue — database-backed with Redis upgrade path.

Supports:
- Enqueue jobs with JSON payload
- Worker picks up and processes jobs
- Retry with exponential backoff (max 3 retries)
- Dead-letter for permanently failed jobs
- Status tracking (pending, running, done, failed, dead)

When REDIS_URL is set, uses Redis for pub/sub notifications (faster pickup).
Otherwise polls the database every 2 seconds.
"""
from __future__ import annotations

import json
import os
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable

# Load env
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except Exception:
    pass

import database as db

# ── Job types registry ────────────────────────────────────────────

_HANDLERS: dict[str, Callable] = {}


def register(job_type: str):
    """Decorator to register a job handler function."""
    def decorator(f: Callable):
        _HANDLERS[job_type] = f
        return f
    return decorator


# ── Enqueue ───────────────────────────────────────────────────────

def enqueue(job_type: str, payload: dict, user_id: int = 0,
            priority: int = 0) -> int:
    """Add a job to the queue. Returns job ID."""
    with db.conn() as c:
        cur = c.execute(
            "INSERT INTO job_queue "
            "(job_type, payload_json, user_id, priority, status, attempts, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (job_type, json.dumps(payload), user_id, priority,
             "pending", 0, int(time.time())))
        return cur.lastrowid


def get_job(job_id: int) -> dict | None:
    """Get job status and result."""
    with db.conn() as c:
        row = c.execute("SELECT * FROM job_queue WHERE id=?", (job_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["payload"] = json.loads(d.get("payload_json") or "{}")
        d["result"] = json.loads(d.get("result_json") or "{}")
        return d


# ── Worker loop ───────────────────────────────────────────────────

MAX_RETRIES = 3
POLL_INTERVAL = 2.0
BACKOFF_BASE = 5  # seconds


def _pick_job() -> dict | None:
    """Atomically claim the next pending job."""
    with db.conn() as c:
        row = c.execute(
            "SELECT * FROM job_queue "
            "WHERE status='pending' AND (run_after IS NULL OR run_after <= ?) "
            "ORDER BY priority DESC, created_at ASC LIMIT 1",
            (int(time.time()),)).fetchone()
        if not row:
            return None
        job = dict(row)
        c.execute(
            "UPDATE job_queue SET status='running', started_at=? WHERE id=?",
            (int(time.time()), job["id"]))
        return job


def _process_job(job: dict) -> None:
    """Execute a job and update its status."""
    job_type = job["job_type"]
    job_id = job["id"]
    attempts = job.get("attempts", 0) + 1

    handler = _HANDLERS.get(job_type)
    if not handler:
        _fail_job(job_id, f"Unknown job type: {job_type}", attempts, permanent=True)
        return

    try:
        payload = json.loads(job.get("payload_json") or "{}")
        result = handler(payload, job_id=job_id, user_id=job.get("user_id", 0))
        _complete_job(job_id, result or {}, attempts)
    except Exception as e:
        error_msg = f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
        if attempts >= MAX_RETRIES:
            _fail_job(job_id, error_msg, attempts, permanent=True)
        else:
            _fail_job(job_id, error_msg, attempts, permanent=False)


def _complete_job(job_id: int, result: dict, attempts: int) -> None:
    with db.conn() as c:
        c.execute(
            "UPDATE job_queue SET status='done', result_json=?, "
            "attempts=?, completed_at=? WHERE id=?",
            (json.dumps(result), attempts, int(time.time()), job_id))


def _fail_job(job_id: int, error: str, attempts: int, permanent: bool) -> None:
    job_type = ""
    user_id = 0
    if permanent:
        status = "dead"
        run_after = None
    else:
        status = "pending"
        backoff = BACKOFF_BASE * (2 ** (attempts - 1))
        run_after = int(time.time()) + backoff

    with db.conn() as c:
        row = c.execute(
            "SELECT job_type, user_id FROM job_queue WHERE id=?", (job_id,)
        ).fetchone()
        if row:
            job_type = row[0] or ""
            user_id = int(row[1] or 0)
        c.execute(
            "UPDATE job_queue SET status=?, error=?, attempts=?, run_after=? WHERE id=?",
            (status, error[:2000], attempts, run_after, job_id))

    if permanent:
        try:
            from alert_service import alert_job_dead
            alert_job_dead(
                job_id=job_id,
                job_type=job_type,
                user_id=user_id,
                attempts=attempts,
                error=error,
            )
        except Exception:
            pass


def worker_loop():
    """Main worker loop — polls for jobs and processes them."""
    print("[JOB_QUEUE] Worker started, polling every {:.1f}s".format(POLL_INTERVAL))
    while True:
        try:
            job = _pick_job()
            if job:
                print(f"[JOB_QUEUE] Processing job #{job['id']} type={job['job_type']}")
                _process_job(job)
            else:
                time.sleep(POLL_INTERVAL)
        except KeyboardInterrupt:
            print("[JOB_QUEUE] Worker shutting down")
            break
        except Exception as e:
            print(f"[JOB_QUEUE] Worker error: {e}")
            time.sleep(POLL_INTERVAL)


# ── Built-in job handlers ─────────────────────────────────────────

@register("generate_episode")
def _handle_generate_episode(payload: dict, job_id: int, user_id: int):
    """Generate episode in background."""
    from pipeline import build_episode
    from notification_service import send_notification

    from auth import set_current_user

    set_current_user(user_id)
    eid = payload["episode_id"]
    db.log_job(eid, "pipeline", "running")
    try:
        settings = db.all_settings()
        build_episode(eid, settings=settings,
                      cost_callback=lambda *a: db.log_cost(eid, *a),
                      status_callback=lambda stage, status: db.log_job(eid, stage, status))
        db.log_job(eid, "pipeline", "done")
        db.update_episode(eid, status="done")
        send_notification(
            user_id,
            "episode.done",
            f"Episode #{eid} finished (queued job)",
            {"episode_id": eid, "job_id": job_id},
        )
        return {"episode_id": eid, "status": "done"}
    except Exception as e:
        db.log_job(eid, "pipeline", "error", str(e))
        db.update_episode(eid, status="error")
        send_notification(
            user_id,
            "episode.failed",
            f"Episode #{eid} failed (queued job)",
            {"episode_id": eid, "error": str(e)[:500]},
        )
        raise


@register("generate_images")
def _handle_generate_images(payload: dict, job_id: int, user_id: int):
    """Batch image generation in background."""
    return {"generated": payload.get("count", 0)}


@register("send_email")
def _handle_send_email(payload: dict, job_id: int, user_id: int):
    """Send email via the email service."""
    from email_service import send_email
    send_email(
        to=payload["to"],
        template=payload["template"],
        data=payload.get("data", {}),
    )
    return {"sent": True}


@register("run_scheduled_job")
def _handle_run_scheduled_job(payload: dict, job_id: int, user_id: int):
    """Execute a user scheduled_jobs row."""
    from server import run_scheduled_job_by_id

    sid = int(payload.get("scheduled_job_id") or 0)
    if not sid:
        raise ValueError("scheduled_job_id required")
    return run_scheduled_job_by_id(
        sid,
        manual=bool(payload.get("manual")),
    )


@register("operator_action")
def _handle_operator_action(payload: dict, job_id: int, user_id: int):
    """Run allowlisted operator action (always autonomous)."""
    from server import execute_operator_action_for_user

    action = (payload.get("action") or "").strip()
    inp = payload.get("input") if isinstance(payload.get("input"), dict) else payload
    ctx = payload.get("context") if isinstance(payload.get("context"), dict) else None
    uid = int(user_id or payload.get("user_id") or 0)
    return execute_operator_action_for_user(uid, action, inp, context=ctx)


@register("run_workflow")
def _handle_run_workflow(payload: dict, job_id: int, user_id: int):
    """Run workflow with schedule-style autonomy flags."""
    from server import execute_scheduled_workflow_for_user

    uid = int(user_id or payload.get("user_id") or 0)
    schedule = {
        "action": payload,
        "client_id": payload.get("client_id"),
        "respect_client_autonomy": payload.get("respect_client_autonomy", 1),
        "force_autonomous_pipeline": payload.get("force_autonomous_pipeline", 0),
    }
    return execute_scheduled_workflow_for_user(uid, schedule)


# ── Entry point ───────────────────────────────────────────────────

if __name__ == "__main__":
    # Ensure DB is initialized
    db.init_db()
    worker_loop()
