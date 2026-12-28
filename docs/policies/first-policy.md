# Configure your first governed capability

**Outcome:** a configured agent creates one synthetic ticket, a denied caller
does not execute the backend, required leases are verified, and evidence
shows why. Then change a grant and require approval using reviewed local
copies. No cloud resources or live model calls are needed.

Complete [setup](../setup.md) first. All commands below are PowerShell from
the repository root, using `.venv` for catalog checks and `.venv-maf` for
governance. `.artifacts/` is ignored and is not a place to share secrets.

## 1. Select a registered capability

The fictional capability already exists in `catalog\catalog.json`:

```powershell
$catalog = Get-Content catalog\catalog.json -Raw | ConvertFrom-Json
$capability = $catalog | Where-Object id -eq "operations.create-ticket.write"
$capability | Select-Object id, scope, version, risk_tier, permissions, approval_required
.\.venv\Scripts\python.exe -m tools.validate_catalog --offline --bindings catalog\bindings.json
```

Expected: ID `operations.create-ticket.write`, scope `global`, version
`1.0.0`, general risk, `operations.write`, and `approval_required=False`.
Validation reports **12 entries, 0 errors, 0 warnings**. Its input is a
`title` string of 5-200 characters; the demo supplies
`"Investigate the synthetic build"`.

`catalog\bindings.json` maps `operations.create-ticket.write|global|1.0.0`
to the placeholder wire name `mock___create_ticket`. Logical capability
identity is not that wire name. This guide selects an exact reference without
search; metadata discovery is optional and never authorizes execution.

## 2. Configure the trusted caller and scope

```powershell
New-Item -ItemType Directory -Force .artifacts\first-policy | Out-Null
Copy-Item examples\first-policy.json .artifacts\first-policy\caller.json
Get-Content .artifacts\first-policy\caller.json
```

The example contains real runtime configuration fields:

```json
{
  "scopes": ["global"],
  "capability_versions": {"operations.create-ticket.write": "1.0.0"},
  "callers": {
    "demo-agent": {
      "permissions": ["operations.write"],
      "risk_tiers": ["general"],
      "scopes": ["global"]
    }
  }
}
```

Top-level scope/version selects the service's catalog view. The caller's
scope and risk tier independently restrict access; the caller permission
must cover the capability permission. In deployment the `callers` key is
an authenticated Entra object ID, not an agent-supplied display name.
`demo-agent` is a synthetic trusted identity only for this local example.

The demo hardwires a local signing key and mock replay endpoint, regardless
of supplied deployment endpoints. It exercises `Runtime.call`,
`LeaseMiddleware`, `Runtime.verify_lease` and `Runtime.consume`; it does not
start the hosted gateway or perform Entra authentication.

## 3. Understand the policy and approval floor

`governance\policy\default.yaml` is the execution policy, loaded once when a
`Runtime` starts. Its version-one evaluator checks approved/active metadata,
risk, permissions and any required approver. Writes and handoffs need leases.
The demo additionally enables the gateway-profile lease floor.

The ticket capability has no approval requirement in the synthetic catalog.
That is a reviewed example choice, not permission to skip required approvals
in another capability. Step 8 demonstrates requiring approval. There is no
UI, approval workflow, arbitrary rule language or `GOV_CONFIG.policy_path`.
See [the actual policy fields](../reference/policy-configuration.md).

## 4. Run the allowed request

```powershell
.\.venv-maf\Scripts\python.exe -m tools.demo_boundary `
    --config .artifacts\first-policy\caller.json --scenario configured `
    --expect allow --output .artifacts\first-policy\allow.json
$allowed = Get-Content .artifacts\first-policy\allow.json -Raw | ConvertFrom-Json
$allowed.scenarios | Format-Table scenario, decision, executed, lease_issued
$allowed.backend_executions
```

Expected row: `configured / allow / True / True`; backend count **1**.
`--expect` makes an unexpected decision exit nonzero. The middleware signs
the exact ID, scope, version, caller, task, inputs hash and binding hash.
The verifier checks the signature/context and atomically consumes the lease
ID in the mock transport before the synthetic backend executes.

Tokens and keys are not printed or persisted. The mock ledger is in memory
for this process only; a deployed verifier needs durable atomic storage.

## 5. Deny a caller and prove no backend execution

Remove only the local caller grant, not the capability's required permission:

```powershell
$caller = Get-Content .artifacts\first-policy\caller.json -Raw | ConvertFrom-Json
$caller.callers.'demo-agent'.permissions = @()
$caller | ConvertTo-Json -Depth 20 | Set-Content .artifacts\first-policy\denied.json
.\.venv-maf\Scripts\python.exe -m tools.demo_boundary `
    --config .artifacts\first-policy\denied.json --scenario configured `
    --expect deny --output .artifacts\first-policy\deny.json
$denied = Get-Content .artifacts\first-policy\deny.json -Raw | ConvertFrom-Json
$denied.scenarios | Format-Table scenario, decision, executed, lease_issued
$denied.backend_executions
```

Expected row: `configured / deny / False / False`; backend count **0**.
The middleware denies before signing or dispatch. This is a real evaluator
decision using the supplied configuration, not a mocked decision result.

## 6. Reject changed, wrong-scope and replayed leases

```powershell
.\.venv-maf\Scripts\python.exe -m tools.demo_boundary `
    --output .artifacts\first-policy\lease-checks.json
$checks = Get-Content .artifacts\first-policy\lease-checks.json -Raw | ConvertFrom-Json
$checks.scenarios | Format-Table scenario, decision, executed, lease_issued
$checks.backend_executions
```

| Scenario | Decision | Executed | New lease issued |
| --- | --- | --- | --- |
| `permitted` | allow | True | True |
| `permission_denied` | deny | False | False |
| `scope_denied` | deny | False | False |
| `modified_inputs_denied` | deny | False | False |
| `wrong_scope_lease_denied` | deny | False | False |
| `modified_lease_denied` | deny | False | False |
| `replay_denied` | deny | False | False |

Backend count is **1**. The final four checks present changed inputs, another
scope, a token with a modified signature, or a consumed nonce. Wrong-scope
verification is distinct from denying a caller whose configured scopes
exclude the capability. This walkthrough does not print a raw token.

## 7. Inspect redacted evidence

```powershell
$allowed.audit | Select-Object service, decision, accepted, capability_id, scope, lease_id
$allowed.audit | Where-Object service -eq "offline-verifier" | ConvertTo-Json -Depth 10
$denied.audit | ConvertTo-Json -Depth 10
```

The allowed verifier record has `accepted=True`, the exact reference,
`lease_id`, `inputs_hash` and request headers containing
`Authorization="[REDACTED]"` and `X-Capability-Lease="[REDACTED]"`.
The middleware record has `decision="allow"` and the same lease ID.
IDs and timing values vary by run; no fixed receipt is required.

The denied middleware record has `decision="deny"`, `lease_id=null` and
`gateway_result="terminated"`. It has no accepted verifier record.
`dispatch_returned_unverified` on a successful middleware record means only
that its callback returned; use the verifier's accepted record and backend
count to establish execution.

The demo exports records through the runtime's actual `sanitized` function.
Production `Runtime.audit` prints JSON to stdout and retains only the last
2,000 records in memory; there is no audit query API. Early authentication
or runtime-resolution denials are not universally audited by the hosted
routes. The example adds clearly labeled `offline-runtime` evidence for
those local checks. Named tokens are masked; arbitrary capability inputs are
**not** comprehensively redacted. Use only synthetic inputs here.

## 8. Require approval without changing policy semantics

Create a local reviewed-catalog variant and point the local runtime at it:

```powershell
$catalog = Get-Content catalog\catalog.json -Raw | ConvertFrom-Json
($catalog | Where-Object id -eq "operations.create-ticket.write").approval_required = $true
$catalog | ConvertTo-Json -Depth 30 | Set-Content .artifacts\first-policy\approval-catalog.json
$caller = Get-Content .artifacts\first-policy\caller.json -Raw | ConvertFrom-Json
$caller | Add-Member -NotePropertyName catalog_path `
    -NotePropertyValue (Resolve-Path .artifacts\first-policy\approval-catalog.json).Path
$caller | ConvertTo-Json -Depth 20 | Set-Content .artifacts\first-policy\approval-caller.json
.\.venv\Scripts\python.exe -m tools.validate_catalog --offline `
    --catalog .artifacts\first-policy\approval-catalog.json --bindings catalog\bindings.json
.\.venv-maf\Scripts\python.exe -m tools.demo_boundary `
    --config .artifacts\first-policy\approval-caller.json --scenario configured `
    --expect require_approval --output .artifacts\first-policy\pending.json
.\.venv-maf\Scripts\python.exe -m tools.demo_boundary `
    --config .artifacts\first-policy\approval-caller.json --scenario configured `
    --approver synthetic-reviewer --expect allow --output .artifacts\first-policy\approved.json
```

Pending: `require_approval`, no lease, backend **0**. Approved: `allow`,
lease issued, backend **1**. `--approver` is a synthetic trusted-context
handoff in this example, **not an approval workflow**. Hosted consumer
`approved`/`synthetic_approval` fields are also fixtures, not secure
production approval authority. Integrate a trusted approval system before
real side effects; do not grant users authority by copying this flag.

## 9. Change or revoke the grant and verify it

```powershell
$caller = Get-Content .artifacts\first-policy\caller.json -Raw | ConvertFrom-Json
$caller.callers.'demo-agent'.scopes = @()
$caller | ConvertTo-Json -Depth 20 | Set-Content .artifacts\first-policy\revoked.json
.\.venv-maf\Scripts\python.exe -m tools.demo_boundary `
    --config .artifacts\first-policy\revoked.json --scenario configured `
    --expect deny --output .artifacts\first-policy\revoked-result.json
```

Expected: deny, no lease, backend **0**, reason `Organisational scope denied`.
To restore the original grant, rerun step 4 using `caller.json`.
Each command starts a fresh runtime; file edits do not hot-reload a running
service. In deployment distribute the reviewed change and restart issuer,
gateway/verifier and backend consistently. Do not reset replay storage.

See [policy lifecycle](policy-lifecycle.md) for ownership, change/revocation
limits and audit retention, and [troubleshooting](../troubleshooting.md) for
unexpected results. This is implementation evidence, not independent
conformance or production readiness.
