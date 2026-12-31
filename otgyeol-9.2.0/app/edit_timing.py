"""Per-photo inference durations, including lazy initialization on first use."""
from contextvars import ContextVar
from functools import wraps
from time import perf_counter

active = ContextVar('edit_inference', default=None)

def timed(name):
    def decorate(fn):
        @wraps(fn)
        def run(*args, **kwargs):
            calls = active.get()
            if calls is None:
                return fn(*args, **kwargs)
            start = perf_counter()
            try:
                result = fn(*args, **kwargs)
            except Exception as exc:
                calls.append((name, round(perf_counter()-start, 4), type(exc).__name__))
                raise
            calls.append((name, round(perf_counter()-start, 4), 'ok'))
            return result
        return run
    return decorate
