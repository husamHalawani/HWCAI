"""Background grading jobs.

The MVP runs jobs on an in-process thread pool. Set JOBS_INLINE=1 to run them synchronously
(used by the tests). A dedicated queue (Redis + RQ) can replace this without touching callers.

Jobs are keyed by submission id: jobs for the same submission run one after another, and the
API can tell whether a submission is really being graded right now or only looks busy because
the server restarted mid-job.
"""
import logging
import os
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger("hwcai.jobs")
_executor = ThreadPoolExecutor(max_workers=int(os.environ.get("JOB_WORKERS", "2")), thread_name_prefix="grader")
_pending: dict[int, int] = defaultdict(int)  # submission id -> queued or running jobs
_locks: dict[int, threading.Lock] = defaultdict(threading.Lock)
_guard = threading.Lock()


def _run(fn, submission_id: int):
    with _guard:
        lock = _locks[submission_id]
    try:
        with lock:
            fn(submission_id)
    except Exception:  # the job itself records errors on the submission; this is a last resort
        log.exception("job %s(%s) failed", fn.__name__, submission_id)
    finally:
        with _guard:
            _pending[submission_id] -= 1
            if _pending[submission_id] <= 0:
                del _pending[submission_id]
                _locks.pop(submission_id, None)


def is_active(submission_id: int) -> bool:
    with _guard:
        return _pending.get(submission_id, 0) > 0


def submit(fn, submission_id: int) -> None:
    with _guard:
        _pending[submission_id] += 1
    if os.environ.get("JOBS_INLINE") == "1":
        _run(fn, submission_id)
    else:
        _executor.submit(_run, fn, submission_id)
