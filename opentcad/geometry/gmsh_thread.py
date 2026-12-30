"""Run Gmsh from threads that come and go.

Gmsh crashes the whole process (a segmentation fault) when it is used from one
short-lived thread after another, even with a clean initialize/finalize each
time. The GUI does that: Streamlit runs each click in a new thread. The main
thread and a single long-lived thread can take turns safely.
"""
from __future__ import annotations

import contextvars
import functools
import os
import threading
from concurrent.futures import ThreadPoolExecutor

_NAME = "opentcad-gmsh"
_lock = threading.Lock()
_worker: ThreadPoolExecutor | None = None


def _forget_worker() -> None:
    """A forked child has no worker thread, only the parent's record of one."""
    global _worker, _lock
    _worker, _lock = None, threading.Lock()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_forget_worker)


def on_gmsh_thread(fn):
    """Decorator: run ``fn`` directly on the main thread, and from any other
    thread on one permanent worker, with the caller's context variables."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        here = threading.current_thread()
        if here is threading.main_thread() or here.name.startswith(_NAME):
            return fn(*args, **kwargs)
        global _worker
        with _lock:
            if _worker is None:
                _worker = ThreadPoolExecutor(1, thread_name_prefix=_NAME)
            job = _worker.submit(contextvars.copy_context().run, fn, *args, **kwargs)
        return job.result()
    return run
