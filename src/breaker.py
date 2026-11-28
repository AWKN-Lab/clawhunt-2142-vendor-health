"""Circuit breaker logic for ClawHunt #2142 (S5-GW-020).

Manual intervention only: an operator force-opens a breaker with a
reason, or manually recovers it. Routing consults the breaker first:
when the primary model is open, calls automatically go to the
fallback model. Nothing in this module calls a vendor directly.
"""
from __future__ import annotations

from src.models import BreakerState, Store


class NoRoutableModelError(RuntimeError):
    """Raised when no model can take a call (fail-closed).

    The primary breaker is open and every fallback is itself open or
    unhealthy. The caller must return an error, never silently fall
    back to an open model.
    """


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


def is_routable(store: Store, model_name: str) -> bool:
    """A model can take a call only when healthy AND its breaker closed."""
    model = store.models.get(model_name)
    if model is None:
        return False
    return bool(model.available) and not is_open(store, model_name)


def routable_fallback(store: Store, model_name: str) -> str | None:
    """First fallback model that is itself healthy and not open.

    A fallback whose own breaker is open, or which is unhealthy, is
    never returned. Returns None when no fallback is usable.
    """
    for model in store.models.values():
        if model.is_fallback and model.name != model_name:
            if is_routable(store, model.name):
                return model.name
    return None


def route(store: Store, model_name: str) -> str:
    """Pick the model a call should actually go to.

    Breaker state is consulted first: an open breaker routes the call
    to a fallback model, but only to a fallback that is itself healthy
    and not open. When the primary is open and no fallback is usable,
    routing fails closed with NoRoutableModelError: the call is
    refused instead of being sent to an open or unhealthy model, and
    the open primary itself is never returned. A closed breaker routes
    to the requested model. This is the only routing path; callers
    must not call a vendor model without going through route().
    """
    if is_open(store, model_name):
        fallback = routable_fallback(store, model_name)
        if fallback is not None:
            return fallback
        raise NoRoutableModelError(
            "no routable model: %s is open and no fallback is "
            "healthy and closed" % model_name)
    return model_name
