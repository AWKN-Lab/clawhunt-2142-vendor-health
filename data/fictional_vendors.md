# Fictional vendor models (test data only)

All names, URLs and probe outcomes below are fictional. No real vendor
is called by this sample.

| model | role | base URL (fictional) |
|---|---|---|
| vendor-alpha | primary | https://vendor-alpha.example.invalid |
| vendor-beta | fallback | https://vendor-beta.example.invalid |
| vendor-gamma | extra | https://vendor-gamma.example.invalid |

Probe drill used by the tests: vendor-alpha down, vendor-beta and
vendor-gamma up. Expected results: `/readyz` returns 200 (one model
still available); forcing vendor-alpha open routes calls to vendor-beta.
