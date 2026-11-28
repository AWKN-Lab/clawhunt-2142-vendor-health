"""Circuit breaker logic for ClawHunt #2142 (S5-GW-020).

Manual intervention only: an operator force-opens a breaker with a
reason, or manually recovers it. Routing consults the breaker first:
when the primary model is open, calls automatically go to the
fallback model. Nothing in this module calls a vendor directly.
"""
from __future__ import annotations

from src.models import BreakerState, Store


def get_breaker(store: Store, model_name: str):
    return store.breakers.get(model_name)


def is_open(store: Store, model_name: str) -> bool:
    breaker = store.breakers.get(model_name)
    return breaker is not None and breaker.state == BreakerState.OPEN


def force_open(store: Store, model_name: str, reason: str,
               opened_by: str = "operator") -> None:
    """Manually open the breaker for one model. Reason is mandatory."""
    if not reason or not reason.strip():
        raise ValueError("reason is required to force-open a breaker")
    breaker = store.breakers.get(model_name)
    if breaker is None:
        raise KeyError("unknown model: %s" % model_name)
    breaker.state = BreakerState.OPEN
    breaker.reason = reason.strip()
    breaker.opened_by = opened_by


def force_close(store: Store, model_name: str, reason: str) -> None:
    """Manually recover (close) the breaker for one model."""
    if not reason or not reason.strip():
        raise ValueError("reason is required to recover a breaker")
    breaker = store.breakers.get(model_name)
    if breaker is None:
        raise KeyError("unknown model: %s" % model_name)
    breaker.state = BreakerState.CLOSED
    breaker.reason = reason.strip()
    breaker.opened_by = "operator"


def fallback_name(store: Store) -> str | None:
    for model in store.models.values():
        if model.is_fallback:
            return model.name
    return None


def route(store: Store, model_name: str) -> str:
    """Pick the model a call should actually go to.

    Breaker state is consulted first: an open breaker routes the call
    to the fallback model. A closed breaker routes to the requested
    model. This is the only routing path; callers must not call a
    vendor model without going through route().
    """
    if is_open(store, model_name):
        fallback = fallback_name(store)
        if fallback is not None and fallback != model_name:
            return fallback
    return model_name
