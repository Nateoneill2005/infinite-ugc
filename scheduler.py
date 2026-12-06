"""Background scheduler — enqueues due scheduled_jobs every 60s."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except Exception:
    pass

import database as db
import job_queue
from schedule_calc import compute_next_run_at

TICK_INTERVAL = 60
_LOCK_FD = None


def _env_enabled() -> bool:
    raw = (os.environ.get("SCHEDULER_ENABLED") or "1").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _this_process_owns_scheduler() -> bool:
    """Only one process runs the scheduler (multi-worker safe on Unix)."""
    global _LOCK_FD
    try:
        import fcntl
    except ImportError:
        return True
    lock_path = Path(__file__).parent / ".scheduler.lock"
    fd = None
    try:
        fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
        fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _LOCK_FD = fd
        return True
    except (OSError, BlockingIOError):
        if fd is not None:
            try:
                os.close(fd)
            except Exception:
                pass
        return False
    except Exception:
        if fd is not None:
            try:
                os.close(fd)
            except Exception:
                pass
        return False


def tick() -> int:
    """Find due jobs, advance next_run_at, enqueue workers. Returns count enqueued."""
    now = int(time.time())
    due = db.get_due_scheduled_jobs(now)
    enqueued = 0
    for job in due:
        jid = int(job["id"])
        next_at = compute_next_run_at(job, after_ts=now)
        db.update_scheduled_job_next_run(jid, next_at)
        job_queue.enqueue(
            "run_scheduled_job",
            {"scheduled_job_id": jid},
            user_id=int(job.get("user_id") or 0),
            priority=1,
        )
        enqueued += 1
    return enqueued


def main() -> None:
    if not _env_enabled():
        print("[SCHEDULER] SCHEDULER_ENABLED=0 — exiting")
        return
    if not _this_process_owns_scheduler():
        print("[SCHEDULER] Another process holds the lock — exiting")
        return
    db.init_db()
    db.ensure_scheduled_jobs_table()
    print(f"[SCHEDULER] Started (tick every {TICK_INTERVAL}s)")
    while True:
        try:
            n = tick()
            if n:
                print(f"[SCHEDULER] Enqueued {n} scheduled job(s)")
        except Exception as exc:
            print(f"[SCHEDULER] Tick error: {exc}")
        time.sleep(TICK_INTERVAL)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("[SCHEDULER] Shutting down")
        sys.exit(0)
