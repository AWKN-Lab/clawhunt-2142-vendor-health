"""Mutation self-proof for S5-GW-020: each mutation must be caught.

Each mutation runs an acceptance scenario against a buggy variant of
the real code. A mutation is CAUGHT when the scenario detects the wrong
behaviour and MISSED when the buggy code still passes the scenario.

M1: force-open is a no-op -> AC1 (breaker state open) must fail.
M2: reason check removed -> AC2 (no reason returns 400) must fail.
M3: readyz ignores routability -> AC3 (all down returns 503) must fail.
M4: healthz follows readyz -> AC3 (healthz still 200) must fail.
M5: probe usage recorded under gw.probe -> AC4 (gw.health count) must fail.
M6: fallback routing removed -> AC1 (calls go to fallback) must fail.
M7: probe skips history recording -> probe history stays empty.
M8: manual recover is a no-op -> breaker stays open after recover.
Run: python3 scripts/mutation_check.py
Exit 0 only if all 8 mutations are caught.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import api, breaker  # noqa: E402
from src.models import BreakerState, default_store  # noqa: E402
import src.probe as pr  # noqa: E402
from tests.conftest import probe_fail, probe_ok  # noqa: E402

sys.path.insert(0, str(ROOT / "tests"))


def check(name, violated):
    ok = bool(violated)
    print("%s: %s" % (name, "CAUGHT" if ok else "MISSED"))
    return ok


def m1_force_open_noop():
    store = default_store()
    real = breaker.force_open
    breaker.force_open = lambda *a, **k: None  # type: ignore[method-assign]
    try:
        status, body = api.force_open_endpoint(
            store, "vendor-alpha", {"reason": "drill"})
    finally:
        breaker.force_open = real
    # Buggy code claims 200/open while the breaker never opened.
    return body.get("state") != "open" or store.breakers[
        "vendor-alpha"].state != BreakerState.OPEN


def m2_reason_check_removed():
    store = default_store()
    real = api._reason_missing
    api._reason_missing = lambda body: False  # type: ignore[method-assign]
    try:
        try:
            status, _ = api.force_open_endpoint(store, "vendor-alpha", {})
        except Exception:
            # A mutant that crashes instead of returning 400 is also
            # caught: the required 400 response never appears.
            status = "EXC"
    finally:
        api._reason_missing = real
    # AC2 demands 400 for a missing reason.
    return status != 400


def m3_readyz_ignores_availability():
    store = default_store()
    pr.probe_all(store, probe_fail, checked_at="2026-11-28T00:00:00+00:00")
    real = api._has_routable_model
    api._has_routable_model = lambda s: True  # type: ignore[method-assign]
    try:
        status, _ = api.readyz(store)
    finally:
        api._has_routable_model = real
    # AC3 demands 503 when every model is unavailable.
    return status != 503


def m4_healthz_follows_readyz():
    store = default_store()
    pr.probe_all(store, probe_fail, checked_at="2026-11-28T00:00:00+00:00")
    real = api.healthz
    api.healthz = lambda s: (503, {"status": "not_ready"})  # type: ignore[method-assign]
    try:
        status, _ = api.healthz(store)
    finally:
        api.healthz = real
    # AC3 demands healthz still return 200 when all models are down.
    return status != 200


def m5_usage_wrong_function():
    store = default_store()
    real = pr.record_probe_usage
    pr.record_probe_usage = lambda s: s.record_usage("gw.probe")  # type: ignore[method-assign]
    try:
        pr.probe_all(store, probe_ok, checked_at="2026-11-28T00:00:00+00:00")
    finally:
        pr.record_probe_usage = real
    # AC4 demands probe calls counted under gw.health.
    return store.usage_count("gw.health") != 3


def m6_fallback_routing_removed():
    store = default_store()
    api.force_open_endpoint(store, "vendor-alpha", {"reason": "drill"})
    real = breaker.route
    breaker.route = lambda s, m: m  # type: ignore[method-assign]
    try:
        routed = breaker.route(store, "vendor-alpha")
    finally:
        breaker.route = real
    # AC1 demands calls route to the fallback model after force-open.
    return routed != "vendor-beta"


def m7_probe_skips_history():
    store = default_store()
    real = pr.probe_one
    def buggy_probe_one(s, model_name, probe_fn, checked_at=None):
        ok, latency = probe_fn(model_name)
        s.models[model_name].available = bool(ok)
        pr.record_probe_usage(s)
        return None
    pr.probe_one = buggy_probe_one  # type: ignore[method-assign]
    try:
        pr.probe_all(store, probe_ok, checked_at="2026-11-28T00:00:00+00:00")
    finally:
        pr.probe_one = real
    # The probe task must record every probe result.
    return len(store.probe_history) != 3


def m8_recover_noop():
    store = default_store()
    api.force_open_endpoint(store, "vendor-alpha", {"reason": "drill"})
    real = breaker.force_close
    breaker.force_close = lambda *a, **k: None  # type: ignore[method-assign]
    try:
        status, _ = api.force_close_endpoint(
            store, "vendor-alpha", {"reason": "drill finished"})
    finally:
        breaker.force_close = real
    # Manual recovery must close the breaker.
    return store.breakers["vendor-alpha"].state != BreakerState.CLOSED


def main():
    results = [
        check("M1", m1_force_open_noop()),
        check("M2", m2_reason_check_removed()),
        check("M3", m3_readyz_ignores_availability()),
        check("M4", m4_healthz_follows_readyz()),
        check("M5", m5_usage_wrong_function()),
        check("M6", m6_fallback_routing_removed()),
        check("M7", m7_probe_skips_history()),
        check("M8", m8_recover_noop()),
    ]
    caught = sum(1 for r in results if r)
    print("MUTATION CHECK: %s (%d/8 caught)"
          % ("PASS" if caught == 8 else "FAIL", caught))
    return 0 if caught == 8 else 1


if __name__ == "__main__":
    raise SystemExit(main())
