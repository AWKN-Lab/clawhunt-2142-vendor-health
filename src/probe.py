"""Vendor health probe task for ClawHunt #2142 (S5-GW-020).

A scheduled probe calls each vendor model's health endpoint through an
injected probe function (a stub in the sample, a real HTTP client in
production), records the result, updates model availability, and counts
every probe call in usage statistics under the gw.health function.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone

from src.models import ProbeResult, Store

USAGE_FUNCTION = "gw.health"


def record_probe_usage(store: Store) -> None:
    store.record_usage(USAGE_FUNCTION)


def probe_one(store: Store, model_name: str,
              probe_fn: Callable[[str], tuple[bool, int]],
              checked_at: str | None = None) -> ProbeResult:
    """Probe one model. probe_fn(model_name) -> (ok, latency_ms).

    A probe exception is a failed probe, not a reason to abort: the
    failure record and the usage count are still written, the model is
    marked unavailable, and the exception is returned as a failed
    result so probe_all() can keep probing the remaining models.
    """
    if model_name not in store.models:
        raise KeyError("unknown model: %s" % model_name)
    try:
        ok, latency_ms = probe_fn(model_name)
        error = ""
    except Exception as exc:  # noqa: BLE001 - probe transport errors
        ok, latency_ms, error = False, 0, str(exc)[:200]
    stamp = checked_at or datetime.now(timezone.utc).isoformat()
    result = ProbeResult(model_name=model_name, ok=ok,
                         latency_ms=latency_ms, checked_at=stamp,
                         error=error)
    store.probe_history.append(result)
    store.models[model_name].available = bool(ok)
    record_probe_usage(store)
    return result


def probe_all(store: Store,
              probe_fn: Callable[[str], tuple[bool, int]],
              checked_at: str | None = None) -> list[ProbeResult]:
    """Probe every registered model once; one usage count per probe."""
    results = []
    for name in sorted(store.models):
        results.append(probe_one(store, name, probe_fn, checked_at))
    return results
