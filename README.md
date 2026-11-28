# clawhunt-2142-vendor-health

ClawHunt #2142 (S5-GW-020) sample repository: vendor health probe task,
circuit breaker status query, and manual intervention interface
(manual force-open / recover) for the membership-space platform gateway.

All vendor names, URLs and probe outcomes are fictional test data.
No real vendor is called. No real credentials are present.

## What it implements

- `src/probe.py` — scheduled probe task: probes every registered vendor
  model through an injected probe function, records each result in
  `probe_history`, updates model availability, and counts every probe
  call in usage statistics under the `gw.health` function (AC4). A
  probe exception is recorded as a failed probe (result, history,
  usage) and the remaining models are still probed.
- `src/breaker.py` — circuit breaker: `force_open` (reason mandatory),
  `force_close` (manual recover), `route()` consults breaker state
  first and sends calls to a fallback model only when that fallback
  is itself healthy and not open (AC1); when the primary is open and
  no fallback is usable, routing fails closed with
  `NoRoutableModelError` instead of returning an open model.
  Routing is the only path to a vendor model; there is no direct
  vendor call anywhere in `src/`.
- `src/api.py` — interface functions returning `(status, body)` so the
  logic is testable without a server; a FastAPI app in production wraps
  these verbatim:
  - `POST /api/gw/breakers/{model}/force-open` — missing/blank reason
    returns 400 (AC2); with a reason returns 200 with state `open`.
  - `POST /api/gw/breakers/{model}/recover` — manual recovery.
  - `GET /api/gw/breakers/{model}` and `GET /api/gw/breakers` — breaker
    status query.
  - `GET /readyz` — 503 when no model can actually take a call
    (healthy and breaker closed), else 200; a healthy model whose
    breaker is force-opened does not count as routable;
    `GET /healthz` — always 200 (AC3).

## Run

```bash
bash setup.sh   # pytest + mutation check + breaker guard + MANIFEST
```

Expected output ends with `SELFTEST: PASS`.

Individual steps:

```bash
python3 -m pytest -q tests/            # 33 tests
python3 scripts/mutation_check.py      # 8 mutations, all caught
python3 scripts/check_breaker.py       # breaker guard
```

## Production wiring points

The sample interfaces are plain-function simulations plus an injected
probe stub: no real vendor endpoint and no real database are called.
Production wiring needs the core team to confirm four boundaries
before the sample is connected: the HTTP access method, the auth
scheme, where audit records are persisted, and which scheduler runs
the timed probe task. Until then the sample stays a simulation.

- Replace the injected probe function with a real HTTP health client
  (timeout, retry budget, and per-model endpoint configured by the core
  team); the probe function signature `(model_name) -> (ok, latency_ms)`
  stays the same.
- Replace the in-memory `Store` with SQLAlchemy persistence; the
  breaker/probe/api function shapes do not change.
- Wrap `src/api.py` in FastAPI routes; the `(status, body)` contract is
  already the route contract.
- The probe schedule (interval, concurrency, alert threshold) is a
  production setting, not fixed here; see the proposal's open questions.

## Evidence

- `evidence/pytest-20261128.log` — pytest run.
- `evidence/mutation-check-20261128.log` — mutation self-proof (8/8).
- `evidence/breaker-check-20261128.log` — breaker guard run.
