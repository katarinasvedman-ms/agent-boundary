# Troubleshoot policy and execution

Start with [first policy](policies/first-policy.md) and preserve its local
JSON evidence. Verify the expected backend count, not just a successful
selection or middleware callback. Hosted endpoints often return a generic
403; inspect private server evidence and trusted configuration at each hop.

| Symptom / evidence | Check | Supported correction |
| --- | --- | --- |
| `deny`, no lease, backend 0 | Caller permission covers every capability permission; identity/task nonempty; catalog approved/active; policy risk ceiling | Review the grant or metadata and reload consistently. Do not change a required permission to hide the denial |
| `Unknown capability or caller` | Exact ID/scope/version exists in service view; authenticated `oid` has a `callers` entry | Correct trusted registration/config; demo `demo-agent` is not a production identity |
| `Organisational scope denied` | Caller `scopes` includes the exact capability scope; explicit `[]` denies all | Restore a reviewed scope. Service `scopes` does not grant caller access |
| `Trust tier denied` | Caller risk list includes capability risk; binding uses the right verified project tier | Correct reviewed risk/configuration, not the capability's risk label |
| `require_approval`, no lease | Capability or privileged-side-effect policy requires approver | Supply a trusted exact-call approval integration. Demo `--approver` and hosted synthetic flags are not production workflows |
| Invalid inputs / canonicalization | Input matches the pinned JSON Schema; no NaN, extra fields or changed arguments | Correct business input and obtain a new approval/lease for the corrected call |
| `Lease rejected`, `Provider lease rejected` | Lease present, RS256 and expected key, unexpired, scope/version/pin/caller/task/input match | Obtain a valid new lease for the exact call. Never infer scope or reuse a changed token |
| Missing lease on a read | Provider profile requires leases for **all** calls; direct ordinary reads follow policy | Use the matching profile issuer; do not weaken its lease floor |
| Wrong signature/key | Immutable key-version URL and public key match at issuer/verifiers; token unmodified | Coordinate trusted key configuration. Do not accept unsigned or alternate-algorithm tokens |
| `Lease already consumed` / replay insert 409 | Nonce already exists in this boundary's partition | Investigate first execution. Do not delete replay rows or automatically retry the old lease |
| Backend denies provider call | Matching execution assertion, lease digest and expiry; assertion cannot outlive lease | Restore correct profile hops/trusted identities; transport identity alone is insufficient |
| Selection succeeds, execution fails | Selection does not check all runtime approval/pin/lease conditions | Diagnose authorization independently of ranking |
| Tool missing despite catalog row | Reference allowlist and wire/member pin; provider risk view | Use a supported reference capability or implement a separately reviewed integration; catalog addition alone is insufficient |
| `Ambiguous capability scope/version` | Multiple visible variants of one ID at startup | Configure one exact service view with `scopes`/`capability_versions`; no implicit newest/global choice |
| Config edits have no effect | Loaded process config and installed policy file | Restart affected services with reviewed config; there is no hot reload |
| Key Vault URL rejected | HTTPS vault host, immutable key name/version; version is 32 lowercase hex characters | Replace placeholder with your independently configured key version; this task provides no provisioning |
| Service fails before readiness | `GOV_CONFIG`, `SERVICE`, JSON paths, telemetry fields | Use correct process config. `insights_connection` needs `InstrumentationKey` **and** `IngestionEndpoint` |
| `--ready` rejects examples | Fictional reviews, draft/unassigned entries and placeholder bindings | Expected for examples. Perform real review and configure real deployment inputs; do not merely relabel approval scope |
| Missing audit for an early denial | Hosted authentication/runtime checks can precede route audit creation | Capture operator-owned request/security logs. No universal denial-audit guarantee or audit API exists |
| Model selection unavailable | Explicit Responses-capable project settings; no fallback | Keep static/local mode or verify the authorized deployment separately; do not make live calls for this guide |

## Local example checks

```powershell
.\.venv-maf\Scripts\python.exe -m tools.demo_boundary --help
.\.venv-maf\Scripts\python.exe -m tools.demo_boundary `
    --config examples\first-policy.json --scenario configured --expect allow
.\.venv-maf\Scripts\python.exe -m pytest -q tests\test_demo_boundary.py
```

`--expect` checks the configured decision and exits nonzero on mismatch.
The suite requires an initially permitted caller; use `--scenario configured`
when intentionally testing revoked or approval-required configuration.
Do not feed production configuration or private business data to the example.

## Escalation information

Keep the reference tuple, intended permission/scope, error category, policy
and config revision, relevant lease ID and redacted audit outcome. Do not
include tokens, signing material, credentials or customer data in repository
issues. A local passing test does not establish deployment conformance.
