"""
Independent Background Worker Service for RawihGrading (`python -m backend.workers.worker_service`).

Separates heavy classical Arabic PDF OCR (Tesseract 'ara' / PaddleOCR) and multi-page
statement/citation indexing from the FastAPI web server process:
- Polls PostgreSQL `index_jobs` table for durable `pending` jobs.
- Recovers interrupted `processing` jobs on startup via `recover_incomplete_jobs`.
- Streams staged PDFs from Google Cloud Storage or persistent shared storage via `StorageService`.
- Supports continuous daemon execution (`run_worker_daemon`) and deterministic queue draining (`drain_pending_jobs`).
"""
import argparse
import logging
import os
import signal
import sys
import time
from datetime import datetime, timezone
from typing import Any, List, Optional

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

try:
    from sqlalchemy.orm import Session
    from backend.database import SessionLocal
except ImportError:
    Session = Any  # type: ignore
    SessionLocal = None

from backend.models.index_job import IndexJob
from backend.workers.tasks import execute_pdf_indexing_job, recover_incomplete_jobs

logger = logging.getLogger("rawihgrading.worker_service")

_SHUTDOWN_REQUESTED = False


def _handle_shutdown_signal(signum: int, _frame: Any) -> None:
    global _SHUTDOWN_REQUESTED
    logger.info("Worker service received signal %s; initiating graceful shutdown after current job.", signum)
    _SHUTDOWN_REQUESTED = True


def poll_and_process_next_job(
    db: Optional[Session] = None,
    enable_ocr: bool = True,
    retain_unreadable_pages_for_review: bool = True,
) -> Optional[IndexJob]:
    """
    Fetches the oldest 'pending' IndexJob from the database queue, claims it atomically,
    and executes full PDF OCR and indexing via `execute_pdf_indexing_job`.
    Returns the updated IndexJob, or None if the queue is empty.
    """
    owns_session = False
    if db is None:
        if SessionLocal is None:
            raise RuntimeError("Database SessionLocal is not configured for worker_service.")
        db = SessionLocal()
        owns_session = True

    try:
        pending_job = (
            db.query(IndexJob)
            .filter(IndexJob.status == "pending")
            .order_by(IndexJob.created_at.asc())
            .first()
        )
        if pending_job is None:
            return None

        pending_job.status = "processing"
        if getattr(pending_job, "started_at", None) is None:
            pending_job.started_at = datetime.now(timezone.utc)
        db.commit()

        logger.info(
            "Worker claimed IndexJob id=%s (book_id=%s, volume_id=%s)",
            pending_job.id,
            pending_job.book_id,
            pending_job.volume_id,
        )
        return execute_pdf_indexing_job(
            job_id=pending_job.id,
            db=db,
            enable_ocr=enable_ocr,
            retain_unreadable_pages_for_review=retain_unreadable_pages_for_review,
        )
    finally:
        if owns_session:
            db.close()


def drain_pending_jobs(
    db: Optional[Session] = None,
    max_jobs: int = 100,
    enable_ocr: bool = True,
    retain_unreadable_pages_for_review: bool = True,
) -> List[IndexJob]:
    """
    Processes all currently queued 'pending' jobs up to `max_jobs`.
    """
    processed: List[IndexJob] = []
    for _ in range(max_jobs):
        job = poll_and_process_next_job(
            db=db,
            enable_ocr=enable_ocr,
            retain_unreadable_pages_for_review=retain_unreadable_pages_for_review,
        )
        if job is None:
            break
        processed.append(job)
    return processed


def run_worker_daemon(
    poll_interval_seconds: float = 2.0,
    max_cycles: Optional[int] = None,
    recover_on_startup: bool = True,
    enable_ocr: bool = True,
    retain_unreadable_pages_for_review: bool = True,
    db: Optional[Session] = None,
) -> int:
    """
    Runs the standalone background worker loop.
    - First recovers any incomplete jobs interrupted by a prior restart.
    - Then polls PostgreSQL for newly queued 'pending' jobs.
    Returns total number of jobs processed.
    """
    global _SHUTDOWN_REQUESTED
    _SHUTDOWN_REQUESTED = False

    try:
        signal.signal(signal.SIGINT, _handle_shutdown_signal)
        signal.signal(signal.SIGTERM, _handle_shutdown_signal)
    except ValueError:
        # Signal handlers can only be registered on the main thread
        pass

    total_processed = 0
    if recover_on_startup:
        try:
            recovered = recover_incomplete_jobs(
                db=db,
                enable_ocr=enable_ocr,
                retain_unreadable_pages_for_review=retain_unreadable_pages_for_review,
            )
            total_processed += len(recovered)
            if recovered:
                logger.info("Worker startup recovery completed %d interrupted job(s): %s", len(recovered), recovered)
        except Exception as exc:
            logger.error("Worker startup recovery encountered an error: %s", exc)

    cycles = 0
    while not _SHUTDOWN_REQUESTED:
        cycles += 1
        try:
            job = poll_and_process_next_job(
                db=db,
                enable_ocr=enable_ocr,
                retain_unreadable_pages_for_review=retain_unreadable_pages_for_review,
            )
            if job is not None:
                total_processed += 1
                continue
        except Exception as exc:
            logger.error("Worker polling cycle error: %s", exc, exc_info=True)

        if max_cycles is not None and cycles >= max_cycles:
            break

        time.sleep(max(0.05, poll_interval_seconds))

    logger.info("Worker daemon exiting cleanly (total_jobs_processed=%d).", total_processed)
    return total_processed


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="RawihGrading Independent PDF OCR & Indexing Worker Service")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Drain all pending jobs once and exit (instead of continuous polling).",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=float(os.getenv("RAWIH_WORKER_POLL_SECONDS", "2.0")),
        help="Polling interval in seconds when queue is idle (default: 2.0).",
    )
    args = parser.parse_args()

    if args.once:
        recovered = recover_incomplete_jobs(enable_ocr=True, retain_unreadable_pages_for_review=True)
        drained = drain_pending_jobs(enable_ocr=True, retain_unreadable_pages_for_review=True)
        logger.info("Single-pass worker finished (recovered=%d, drained=%d).", len(recovered), len(drained))
        return

    run_worker_daemon(poll_interval_seconds=args.poll_interval)


if __name__ == "__main__":
    main()
