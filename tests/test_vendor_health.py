"""Tests for ClawHunt #2142 (S5-GW-020): vendor health probe task,
circuit breaker status query, and manual intervention interface.

AC1: manual force-open -> breaker state open, calls route to fallback.
AC2: force-open without a reason -> 400.
AC3: all models unavailable -> /readyz 503, /healthz still 200.
AC4: probe calls are counted in usage under the gw.health function.
"""
from __future__ import annotations

from src import api, breaker
try:
    from src.breaker import NoRoutableModelError
except ImportError:  # old code: no fail-closed error type yet (control run)
    class NoRoutableModelError(RuntimeError):
        pass
from src.models import BreakerState
from src.probe import probe_all, probe_one
from tests.conftest import (probe_fail, probe_mixed, probe_ok,
                            probe_raise_all, probe_raise_mid)


# AC1: force-open -> state open, calls route to the fallback model.

def test_ac1_force_open_state_is_open(store):
    status, body = api.force_open_endpoint(
        store, "vendor-alpha", {"reason": "fictional outage drill"})
    assert status == 200
    assert body["state"] == "open"
    assert breaker.get_breaker(store, "vendor-alpha").state == BreakerState.OPEN


def test_ac1_calls_route_to_fallback_after_force_open(store):
    api.force_open_endpoint(
        store, "vendor-alpha", {"reason": "fictional outage drill"})
    assert breaker.route(store, "vendor-alpha") == "vendor-beta"


def test_ac1_primary_used_when_breaker_closed(store):
    assert breaker.route(store, "vendor-alpha") == "vendor-alpha"


def test_ac1_status_endpoint_reports_open(store):
    api.force_open_endpoint(
        store, "vendor-alpha", {"reason": "fictional outage drill"})
    status, body = api.get_breaker_status_endpoint(store, "vendor-alpha")
    assert status == 200
    assert body["state"] == "open"
    assert body["reason"] == "fictional outage drill"


# AC2: force-open without a reason -> 400.

def test_ac2_force_open_without_reason_returns_400(store):
    status, body = api.force_open_endpoint(store, "vendor-alpha", {})
    assert status == 400
    assert body["error"] == "reason is required"
    assert breaker.get_breaker(store, "vendor-alpha").state == BreakerState.CLOSED


def test_ac2_force_open_empty_reason_returns_400(store):
    status, _ = api.force_open_endpoint(
        store, "vendor-alpha", {"reason": "   "})
    assert status == 400


def test_ac2_force_open_missing_body_returns_400(store):
    status, _ = api.force_open_endpoint(store, "vendor-alpha", None)
    assert status == 400


def test_ac2_reason_present_returns_200(store):
    status, body = api.force_open_endpoint(
        store, "vendor-alpha", {"reason": "drill"})
    assert status == 200
    assert body["state"] == "open"


# AC3: all models unavailable -> /readyz 503, /healthz still 200.

def test_ac3_all_unavailable_readyz_503(store):
    probe_all(store, probe_fail, checked_at="2026-11-28T00:00:00+00:00")
    status, body = api.readyz(store)
    assert status == 503
    assert body["status"] == "not_ready"


def test_ac3_healthz_still_200_when_all_down(store):
    probe_all(store, probe_fail, checked_at="2026-11-28T00:00:00+00:00")
    status, body = api.healthz(store)
    assert status == 200
    assert body["status"] == "ok"


def test_ac3_readyz_200_when_one_model_available(store):
    probe_all(store, probe_mixed, checked_at="2026-11-28T00:00:00+00:00")
    status, _ = api.readyz(store)
    assert status == 200


def test_ac3_healthz_200_when_all_available(store):
    probe_all(store, probe_ok, checked_at="2026-11-28T00:00:00+00:00")
    status, _ = api.healthz(store)
    assert status == 200


# AC4: probe calls counted in usage under gw.health.

def test_ac4_probe_calls_counted_under_gw_health(store):
    probe_all(store, probe_ok, checked_at="2026-11-28T00:00:00+00:00")
    assert store.usage_count("gw.health") == 3


def test_ac4_single_probe_counts_once(store):
    probe_one(store, "vendor-alpha", probe_ok,
              checked_at="2026-11-28T00:00:00+00:00")
    assert store.usage_count("gw.health") == 1


def test_ac4_probe_not_counted_under_other_function(store):
    probe_all(store, probe_ok, checked_at="2026-11-28T00:00:00+00:00")
    assert store.usage_count("gw.probe") == 0
    assert store.usage_count("gw.health.check") == 0


# Probe task behaviour.

def test_probe_records_history_for_every_model(store):
    results = probe_all(store, probe_ok,
                        checked_at="2026-11-28T00:00:00+00:00")
    assert len(results) == 3
    assert len(store.probe_history) == 3
    assert {r.model_name for r in results} == {
        "vendor-alpha", "vendor-beta", "vendor-gamma"}


def test_probe_failure_marks_model_unavailable(store):
    probe_one(store, "vendor-alpha", probe_fail,
              checked_at="2026-11-28T00:00:00+00:00")
    assert store.models["vendor-alpha"].available is False
    assert store.models["vendor-beta"].available is True


def test_probe_success_marks_model_available(store):
    store.models["vendor-gamma"].available = False
    probe_one(store, "vendor-gamma", probe_ok,
              checked_at="2026-11-28T00:00:00+00:00")
    assert store.models["vendor-gamma"].available is True


def test_probe_unknown_model_raises(store):
    import pytest as _pytest
    with _pytest.raises(KeyError):
        probe_one(store, "vendor-nope", probe_ok)


# Manual recovery and status query.

def test_manual_recover_closes_breaker(store):
    api.force_open_endpoint(
        store, "vendor-alpha", {"reason": "fictional outage drill"})
    status, body = api.force_close_endpoint(
        store, "vendor-alpha", {"reason": "drill finished"})
    assert status == 200
    assert body["state"] == "closed"
    assert breaker.route(store, "vendor-alpha") == "vendor-alpha"


def test_manual_recover_without_reason_returns_400(store):
    api.force_open_endpoint(
        store, "vendor-alpha", {"reason": "fictional outage drill"})
    status, _ = api.force_close_endpoint(store, "vendor-alpha", {})
    assert status == 400
    assert breaker.get_breaker(store, "vendor-alpha").state == BreakerState.OPEN


def test_breaker_status_unknown_model_returns_404(store):
    status, _ = api.get_breaker_status_endpoint(store, "vendor-nope")
    assert status == 404


def test_list_breakers_reports_all_models(store):
    status, body = api.list_breakers_endpoint(store)
    assert status == 200
    assert len(body["breakers"]) == 3
    assert all(b["state"] == "closed" for b in body["breakers"])


def test_force_open_unknown_model_returns_404(store):
    status, _ = api.force_open_endpoint(
        store, "vendor-nope", {"reason": "drill"})
    assert status == 404


# M1 (GPT rework): fallback selection must check the fallback's own
# breaker and health, and fail closed when no fallback is usable.

def test_m1_fallback_breaker_open_raises(store):
    api.force_open_endpoint(
        store, "vendor-alpha", {"reason": "fictional outage drill"})
    api.force_open_endpoint(
        store, "vendor-beta", {"reason": "fictional outage drill"})
    import pytest as _pytest
    with _pytest.raises(NoRoutableModelError):
        breaker.route(store, "vendor-alpha")


def test_m1_fallback_unhealthy_raises(store):
    api.force_open_endpoint(
        store, "vendor-alpha", {"reason": "fictional outage drill"})
    store.models["vendor-beta"].available = False
    import pytest as _pytest
    with _pytest.raises(NoRoutableModelError):
        breaker.route(store, "vendor-alpha")


def test_m1_all_breakers_open_raises(store):
    for name in ("vendor-alpha", "vendor-beta", "vendor-gamma"):
        api.force_open_endpoint(
            store, name, {"reason": "fictional outage drill"})
    import pytest as _pytest
    with _pytest.raises(NoRoutableModelError):
        breaker.route(store, "vendor-alpha")


def test_m1_route_never_returns_open_fallback(store):
    api.force_open_endpoint(
        store, "vendor-alpha", {"reason": "fictional outage drill"})
    api.force_open_endpoint(
        store, "vendor-beta", {"reason": "fictional outage drill"})
    import pytest as _pytest
    with _pytest.raises(NoRoutableModelError):
        breaker.route(store, "vendor-alpha")
    # Fail-closed: the open primary itself must never be returned either.
    assert store.breakers["vendor-alpha"].state == BreakerState.OPEN


# M2 (GPT rework): /readyz must judge actual routability, not health alone.

def test_m2_all_breakers_open_readyz_503(store):
    for name in ("vendor-alpha", "vendor-beta", "vendor-gamma"):
        api.force_open_endpoint(
            store, name, {"reason": "fictional outage drill"})
    status, body = api.readyz(store)
    assert status == 503
    assert body["status"] == "not_ready"
    status, body = api.healthz(store)
    assert status == 200


def test_m2_only_routable_models_open_readyz_503(store):
    probe_all(store, probe_mixed, checked_at="2026-11-28T00:00:00+00:00")
    api.force_open_endpoint(
        store, "vendor-beta", {"reason": "fictional outage drill"})
    api.force_open_endpoint(
        store, "vendor-gamma", {"reason": "fictional outage drill"})
    status, _ = api.readyz(store)
    assert status == 503


def test_m2_one_routable_model_readyz_200(store):
    probe_all(store, probe_mixed, checked_at="2026-11-28T00:00:00+00:00")
    api.force_open_endpoint(
        store, "vendor-beta", {"reason": "fictional outage drill"})
    # vendor-gamma is still healthy and its breaker closed: routable.
    status, _ = api.readyz(store)
    assert status == 200


# M3 (GPT rework): a probe exception must not abort the probe run;
# the failure record and usage count must still be written.

def test_m3_probe_exception_records_failure_and_continues(store):
    results = probe_all(store, probe_raise_mid,
                        checked_at="2026-11-28T00:00:00+00:00")
    assert len(results) == 3
    assert len(store.probe_history) == 3
    by_name = {r.model_name: r for r in results}
    assert by_name["vendor-beta"].ok is False
    assert by_name["vendor-alpha"].ok is True
    assert by_name["vendor-gamma"].ok is True
    assert store.models["vendor-beta"].available is False
    assert store.models["vendor-gamma"].available is True
    assert store.usage_count("gw.health") == 3


def test_m3_probe_one_exception_records_failure_and_usage(store):
    result = probe_one(store, "vendor-alpha", probe_raise_all,
                       checked_at="2026-11-28T00:00:00+00:00")
    assert result.ok is False
    assert len(store.probe_history) == 1
    assert store.models["vendor-alpha"].available is False
    assert store.usage_count("gw.health") == 1
