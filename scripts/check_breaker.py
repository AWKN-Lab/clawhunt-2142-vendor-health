"""Breaker guard for S5-GW-020: an open breaker must block outbound
calls to that vendor model.

Checks, over src/:
1. breaker.py route() consults breaker state before choosing a model
   (the routing path must contain an is_open / OPEN state check);
2. no function anywhere in src/ bypasses the breaker
   (no call_vendor_direct / bypass_breaker / direct_vendor_call);
3. api.py force-open path requires a reason (the 400 check must be
   present in the endpoint source);
4. probe.py counts probe calls under gw.health (the usage key must be
   the literal "gw.health").
Run: python3 scripts/check_breaker.py
Exit 0 only if all four checks pass.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

FORBIDDEN_NAMES = ("call_vendor_direct", "bypass_breaker",
                   "direct_vendor_call", "send_to_vendor_without_breaker",
                   "call_primary_without_breaker")


def inventory(src_dir):
    functions = []
    problems = []
    for path in sorted(src_dir.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append("%s:%s" % (path.relative_to(src_dir.parent), node.name))
                if node.name in FORBIDDEN_NAMES:
                    problems.append("%s:%s bypasses the breaker"
                                    % (path.name, node.name))
    return functions, problems


def route_checks_breaker_state():
    source = (SRC / "breaker.py").read_text(encoding="utf-8")
    route_src = source.split("def route(")[1]
    return ("is_open(store" in route_src
            and "BreakerState.OPEN" in source)


def reason_check_present():
    source = (SRC / "api.py").read_text(encoding="utf-8")
    return ("_reason_missing" in source
            and 'return 400, {"error": "reason is required"}' in source)


def usage_key_is_gw_health():
    source = (SRC / "probe.py").read_text(encoding="utf-8")
    return 'USAGE_FUNCTION = "gw.health"' in source


def main():
    functions, problems = inventory(SRC)
    print("functions inventoried: %d" % len(functions))
    for fn in functions:
        print("  %s" % fn)
    ok = True
    if problems:
        ok = False
        for p in problems:
            print("FAIL: %s" % p)
    if not route_checks_breaker_state():
        ok = False
        print("FAIL: route() does not consult breaker state")
    if not reason_check_present():
        ok = False
        print("FAIL: force-open endpoint has no reason check")
    if not usage_key_is_gw_health():
        ok = False
        print('FAIL: probe usage key is not "gw.health"')
    print("BREAKER CHECK: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
