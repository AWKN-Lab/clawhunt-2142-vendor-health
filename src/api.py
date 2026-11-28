"""HTTP-facing interface functions for ClawHunt #2142 (S5-GW-020).

Plain functions returning (status_code, body) so the logic is testable
without a server; a FastAPI app in production wraps these verbatim.
"""
from __future__ import annotations

from src import breaker
from src.models import Store


def _reason_missing(body: dict | None) -> bool:
    if not isinstance(body, dict):
        return True
    reason = body.get("reason")
    return not isinstance(reason, str) or not reason.strip()


def _has_routable_model(store: Store) -> bool:
    """True when at least one model is healthy AND its breaker closed.

    Readiness is judged by actual routability: a model that is healthy
    but manually force-opened cannot take calls, so it does not count.
    """
    if not store.models:
        return False
    return any(
        breaker.is_routable(store, name) for name in store.models)


def force_open_endpoint(store: Store, model_name: str,
                        body: dict | None) -> tuple[int, dict]:
    """POST /api/gw/breakers/{model}/force-open.

    A missing or blank reason returns 400 (AC2). A known model with a
    reason returns 200 with the breaker state open (AC1).
    """
    if _reason_missing(body):
        return 400, {"error": "reason is required"}
    if model_name not in store.models:
        return 404, {"error": "unknown model: %s" % model_name}
    breaker.force_open(store, model_name, body["reason"].strip())
    return 200, {"model": model_name, "state": "open",
                 "reason": body["reason"].strip()}


def force_close_endpoint(store: Store, model_name: str,
                         body: dict | None) -> tuple[int, dict]:
    """POST /api/gw/breakers/{model}/recover (manual recovery)."""
    if _reason_missing(body):
        return 400, {"error": "reason is required"}
    if model_name not in store.models:
        return 404, {"error": "unknown model: %s" % model_name}
    breaker.force_close(store, model_name, body["reason"].strip())
    return 200, {"model": model_name, "state": "closed",
                 "reason": body["reason"].strip()}


def get_breaker_status_endpoint(store: Store,
                                model_name: str) -> tuple[int, dict]:
    """GET /api/gw/breakers/{model} —熔断状态查询."""
    current = breaker.get_breaker(store, model_name)
    if current is None:
        return 404, {"error": "unknown model: %s" % model_name}
    return 200, {"model": model_name, "state": current.state.value,
                 "reason": current.reason, "opened_by": current.opened_by}


def list_breakers_endpoint(store: Store) -> tuple[int, dict]:
    """GET /api/gw/breakers — all breaker states."""
    return 200, {"breakers": [
        {"model": name, "state": b.state.value, "reason": b.reason}
        for name, b in sorted(store.breakers.items())
    ]}


def readyz(store: Store) -> tuple[int, dict]:
    """GET /readyz: 503 when no model can actually take a call, else 200.

    A model counts only when healthy and its breaker closed (AC3).
    """
    if not _has_routable_model(store):
        return 503, {"status": "not_ready",
                     "reason": "no routable model available"}
    return 200, {"status": "ready"}


def healthz(store: Store) -> tuple[int, dict]:
    """GET /healthz: the process itself is alive, always 200 (AC3)."""
    return 200, {"status": "ok"}
