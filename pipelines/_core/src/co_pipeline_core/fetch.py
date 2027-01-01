"""Shared HTTP + progress plumbing for the fetch step.

The per-pipeline ``fetch.py`` keeps its own ``fetch_artifact`` (no-data
conventions; reservoir's JSON:API ``links.next`` pagination), its ``fetch_all``
orchestration (the ``discover()`` signature and progress wording differ), and its
``_progress_message`` (per-domain noun + label) — those details are load-bearing
and per-pipeline. The identical machinery lives here: the cached session, the
transient-retry wrapper, the daily-limit circuit breaker (``is_throttle``,
``ThrottleBreaker``), and the throttled progress emitter.
"""
from __future__ import annotations

import datetime as _dt
import time
from pathlib import Path
from typing import Callable


PROGRESS_INTERVAL = 2.0  # seconds between throttled progress lines


class RateLimited(Exception):
    """A transient response (per the caller's ``retry_codes``) worth retrying with backoff."""


CDSS_HOST = "dwr.state.co.us"

# Request params and headers that carry a credential. requests-cache leaves them out
# of cache keys and redacts them from the cached request; its own defaults include
# "apikey" in lower case only, so the CDSS spellings are added here.
_SECRET_PARAMS = ("Token", "ApiKey", "apiKey")


def _cdss_token_auth(api_key: str):
    """A requests auth hook that sends the CDSS key in the documented ``Token``
    header, and only to the CDSS host. A key in the URL (``?apiKey=``) would be
    copied into every recorded ``source_url``, error log, and cache entry."""
    from urllib.parse import urlparse

    from requests.auth import AuthBase

    class _CdssToken(AuthBase):
        def __call__(self, r):
            if urlparse(r.url).hostname == CDSS_HOST:
                r.headers["Token"] = api_key
            else:
                r.headers.pop("Token", None)
            return r

    return _CdssToken()


def make_session(project_dir: Path, user_agent: str, *, allowable_codes=None,
                 cdss_api_key: str = ""):
    """A ``requests-cache`` session writing to ``<project_dir>/.requests-cache``.

    ``allowable_codes=(200,)`` (the CDSS/AWDB pipelines) caches only successes so a
    re-run re-hits a throttled/failed request; ``None`` keeps requests-cache's default.

    ``cdss_api_key``, when set, is sent as the ``Token`` header on requests to
    ``dwr.state.co.us`` only (never to USGS, RISE, or AWDB), and is dropped if a
    redirect leaves that host. Build URLs without ``apiKey=``.
    """
    import requests_cache
    from requests_cache.policy.settings import DEFAULT_IGNORED_PARAMS

    kw = {"cache_name": str(Path(project_dir) / ".requests-cache"), "expire_after": 3600,
          "ignored_parameters": tuple(DEFAULT_IGNORED_PARAMS) + _SECRET_PARAMS}
    if allowable_codes is not None:
        kw["allowable_codes"] = allowable_codes
    sess = requests_cache.CachedSession(**kw)
    sess.headers.update({"User-Agent": user_agent})
    if cdss_api_key:
        sess.auth = _cdss_token_auth(cdss_api_key)
        _rebuild = sess.rebuild_auth

        def _rebuild_auth(prepared, response):   # redirects keep headers; strip off-host
            _rebuild(prepared, response)
            from urllib.parse import urlparse
            if urlparse(prepared.url).hostname != CDSS_HOST:
                prepared.headers.pop("Token", None)

        sess.rebuild_auth = _rebuild_auth
    return sess


def get_with_retry(sess, url: str, *, max_retries: int, timeout: int, retry_codes=()):
    """GET with retries on transient errors only — connection/timeout always, plus
    any status in ``retry_codes`` (e.g. the CDSS 403 throttle, or 5xx). Returns the
    Response as-is (incl. 404, which several of these APIs use to mean 'zero records')."""
    import requests
    from tenacity import (retry, retry_if_exception_type, stop_after_attempt,
                          wait_exponential)

    @retry(stop=stop_after_attempt(max_retries),
           wait=wait_exponential(multiplier=1, min=2, max=30), reraise=True,
           retry=retry_if_exception_type(
               (requests.ConnectionError, requests.Timeout, RateLimited)))
    def _do():
        resp = sess.get(url, timeout=timeout)
        if retry_codes and resp.status_code in retry_codes:
            raise RateLimited(f"HTTP {resp.status_code}")
        return resp

    return _do()


# ── circuit breaker for daily limits (#239) ───────────────────────────────────
# DWR's daily limits (HTTP 403, "Error: Exceeded Daily Data Limit" / "Error:
# Exceeded Call Limit") do not reset within a run, so once a run hits one every
# later request is wasted: get_with_retry tries each one again with back-off and
# fails anyway. A fetch loop records each request's outcome on a ThrottleBreaker
# and, once it trips, logs the rest as one ``skipped_after_throttle`` error entry
# instead of asking for them.

SKIP_PREFIX = "skipped_after_throttle"
DEFAULT_MAX_THROTTLED = 3


def is_throttle(err: BaseException) -> bool:
    """A throttle that outlasted the retries: ``RateLimited`` (raised by
    ``get_with_retry`` for a status in its ``retry_codes``, such as DWR's 403 or a
    429), or an HTTP error whose response carries 403 or 429."""
    if isinstance(err, RateLimited):
        return True
    code = getattr(getattr(err, "response", None), "status_code", None)
    return code in (403, 429)


def is_skip_entry(entry: dict) -> bool:
    """Whether a ``fetch_errors.json`` entry is a breaker's skip list."""
    return str(entry.get("error", "")).startswith(SKIP_PREFIX)


class ThrottleBreaker:
    """Counts throttled requests in a row and says when to stop asking.

    ``record(err)`` after each request (``None`` for a success or a no-data 404,
    the exception for a failure): a throttle adds one, anything else resets the
    count. ``tripped`` is true once ``count`` reaches ``limit``; the caller then
    stops requesting and logs ``skip_entry(...)`` for the requests it did not make.
    One breaker per scope: streamflow keeps one per source, groundwater and
    climate-stations one per run.
    """

    def __init__(self, limit: int = DEFAULT_MAX_THROTTLED):
        self.limit = limit
        self.count = 0

    def record(self, err: BaseException | None = None) -> bool:
        """Record one request's outcome. Returns True if it was a throttle."""
        throttled = err is not None and is_throttle(err)
        self.count = self.count + 1 if throttled else 0
        return throttled

    @property
    def tripped(self) -> bool:
        return self.count >= self.limit

    def skip_entry(self, source: str, skipped: list, *, advice: str,
                   what: str = "request(s) not made", at: str | None = None) -> dict:
        """The one ``fetch_errors.json`` entry for the requests not made.

        ``error`` reads ``"skipped_after_throttle: <n> <what> after <count>
        consecutive throttled requests (<advice>)"``; ``skipped`` lists the
        caller's keys for them (site ids, ``table/key`` ...); ``at`` defaults to
        the current UTC time in ISO 8601."""
        if at is None:
            at = _dt.datetime.now(_dt.UTC).isoformat()
        return {"source": source, "url": None,
                "error": (f"{SKIP_PREFIX}: {len(skipped)} {what} after {self.count} "
                          f"consecutive throttled requests ({advice})"),
                "skipped": list(skipped), "at": at}


# ── second pass after a pause ─────────────────────────────────────────────────
# A source can refuse or drop requests for a few minutes and then answer normally
# (NRCS AWDB's 403 and RISE's connection resets in the 2027-01-01 monthly run).
# get_with_retry's back-off is too short for that, so failed requests get another
# pass later in the same run.

RETRY_PAUSES = (120.0, 600.0)  # seconds before the second and third pass


def retry_after_pause(failed: list, attempt: Callable, *, pauses=RETRY_PAUSES,
                      scope: Callable = lambda item: None,
                      limit: int = DEFAULT_MAX_THROTTLED,
                      sleep: Callable[[float], None] | None = None) -> list:
    """Ask again, after each pause, for the requests that failed.

    ``failed`` is ``[(item, error)]`` and ``attempt(item)`` raises on failure. Returns
    the pairs still failing. Within a pass, ``limit`` throttles in a row in one
    ``scope(item)`` (a host or source) stop the asking for that scope until the next
    pass; those items keep their earlier error."""
    sleep = sleep or time.sleep
    for pause in pauses:
        if not failed:
            break
        sleep(pause)
        breakers: dict = {}
        still = []
        for item, old in failed:
            breaker = breakers.setdefault(scope(item), ThrottleBreaker(limit))
            if breaker.tripped:
                still.append((item, old))
                continue
            try:
                attempt(item)
            except Exception as err:  # noqa: BLE001  (reported by the caller)
                breaker.record(err)
                still.append((item, err))
            else:
                breaker.record()
        failed = still
    return failed


def make_emitter(progress, render: Callable[[dict], str]):
    """Resolve the ``progress`` argument into an ``emit(event)`` callable.

    ``True`` → throttled printer (notebook- and terminal-safe), formatting each event
    with the per-pipeline ``render``; ``False``/``None`` → silent; a callable →
    receives each raw event dict (for tqdm/structlog/tests).
    """
    if not progress:
        return lambda ev: None
    if callable(progress):
        return progress
    state = {"last": 0.0}

    def emit(ev):
        ph = ev.get("phase")
        if ph in ("start", "source", "done"):
            print(render(ev))
            state["last"] = time.monotonic()
        elif ph == "tick":
            now = time.monotonic()
            if now - state["last"] >= PROGRESS_INTERVAL:   # throttle: not every object
                state["last"] = now
                print(render(ev))

    return emit
