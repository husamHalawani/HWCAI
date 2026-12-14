"""Background grading jobs.

The MVP runs jobs on an in-process thread pool. Set JOBS_INLINE=1 to run them synchronously
(used by the tests). A dedicated queue (Redis + RQ) can replace this without touching callers.
"""
import logging
import os
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger("hwcai.jobs")
_executor = ThreadPoolExecutor(max_workers=int(os.environ.get("JOB_WORKERS", "2")), thread_name_prefix="grader")


def _run(fn, *args):
    try:
        fn(*args)
    except Exception:  # the job itself records errors on the submission; this is a last resort
        log.exception("job %s%r failed", fn.__name__, args)


def submit(fn, *args) -> None:
    if os.environ.get("JOBS_INLINE") == "1":
        _run(fn, *args)
    else:
        _executor.submit(_run, fn, *args)
