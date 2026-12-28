# Policy configuration reference

There is no single policy management service. Enforcement combines catalog
metadata, trusted caller profiles, a fixed execution YAML policy and an
execution-path lease floor. The following are actual implemented fields;
they are not a proposed declarative policy engine.

## Sources and loading

| Source | Stored/loaded by | Change method |
| --- | --- | --- |
| `catalog\catalog.json` | `Runtime` loads `catalog_path` JSON at startup; default is package-root catalog | Review a catalog copy, validate, distribute and restart services |
| `catalog\bindings.json` | `Runtime` loads `bindings_path`, resolves composite tuple pins | Review immutable pins, validate, distribute and restart |
| `GOV_CONFIG` JSON | `Runtime` parses environment JSON, or accepts an injected configuration for local examples | Update trusted service configuration and restart; not user request input |
| `governance\policy\default.yaml` | `Runtime` always loads this path relative to installed package root into `DeterministicEvaluator` | Review file change, package/deploy and restart all enforcing services |
| Selection policy | `/selection` builds a fixed reference allowlist plus authenticated caller risk/permission/scope constraints | No `GOV_CONFIG` allowlist override for that endpoint |
| Lease floor | `LeaseMiddleware(require_lease=...)`; provider issuer/profile sets it true | Implemented profile behavior, not a caller-controlled weakening flag |

There is **no `policy_path` configuration field**, file watcher, management UI,
policy simulator, policy administration API, approval workflow or central
revocation API. Catalog validation checks schema, CR rules and bindings;
it does not validate all of `GOV_CONFIG` or the YAML policy.

## Trusted runtime configuration

`examples\runtime.example.json` is a deployment shape with placeholders.
`examples\first-policy.json` supplies only local caller/view fields for the
[offline walkthrough](../policies/first-policy.md).

| Field | Meaning / actual behavior |
| --- | --- |
| `catalog_path`, `bindings_path` | Optional filesystem paths; default package-root sample files. Relative paths are relative to process working directory |
| `scopes` | Service catalog view; omitted means `["global"]`, explicit `[]` means no entries. Must be a collection of lowercase scope tokens |
| `capability_versions` | Optional canonical ID to version map. Unknown IDs, malformed values, duplicate tuples or multiple visible variants per ID fail startup |
| `callers` | Object keyed by trusted authenticated Entra `oid`; entry contains `permissions`, `risk_tiers`, `scopes` |
| `callers.<oid>.permissions` | Explicit grants; capability's permission set must be a subset. Missing permissions resolve to an empty set during execution |
| `callers.<oid>.risk_tiers` | Capability risk must belong to this list; missing list denies execution. Reference `/selection` expects the field |
| `callers.<oid>.scopes` | Independent caller restriction; omitted means global, `[]` denies all. No hierarchy, wildcard or country inference |
| `tenant` | Expected Entra tenant ID; used for JWKS retrieval and issuer/tenant checks |
| `gateway_oid` | Sole permitted principal for gateway-only authenticated requests |
| `trusted_upstreams` | List allowed for provider-profile authentication, distinct from the original lease caller |
| `key_id` | Immutable Azure Key Vault key-version URL; signer requires HTTPS, valid vault host and `/keys/<name>/<32 lowercase hex characters>` |
| `table_url` | Azure Table replay endpoint. Atomic insert of `(PartitionKey, RowKey)` consumes a nonce; HTTP 409 rejects replay |
| `gateway_url` | Direct gateway base for reference `/responses` and handoff paths |
| `consumer_url` | Consumer base used by provider verifier to obtain a distinct execution assertion |
| `provider_gateway_urls` | Map of risk tier to upstream MCP URL for provider `/responses`; operator supplies integration |
| `insights_connection` | Server-span exporter needs `InstrumentationKey` and `IngestionEndpoint`. The sample's key-only value is incomplete |
| `selection` | Optional explicit Responses settings; see [setup](../setup.md#optional-responses-selector). No model needed for local policy walkthrough |
| `SERVICE` environment variable | `consumer`, `gateway` or `mock`; selects service module in `tools.serve_governance`, port 8088 |

Hosted authentication accepts RS256 Entra tokens. Regular/upstream caller
audience must be `https://ai.azure.com`; gateway-only checks require a
management audience. Principal and tenant must match the trusted config.
The local demo does not perform Entra authentication; it uses `demo-agent`.

## Catalog controls

| Fields | Execution effect |
| --- | --- |
| `id`, `scope`, `version` | Exact capability identity; runtime view and lease must agree |
| `status`, `lifecycle` | Evaluator requires policy's approved status and active lifecycle |
| `risk_tier`, `permissions` | Must pass caller view and evaluator ceilings |
| `approval_required` | If true and no approver in trusted call context, return `require_approval` before signing |
| `operation` | Controls side-effect/lease classification; not inferred from wire name |
| `inputs` | JSON Schema validation and RFC 8785 canonicalization bind the call |
| `owner`, `reviewer`, `approved_at`, `approval_scope` | Review/readiness metadata. Runtime evaluator does not independently validate a real review or production approval scope |
| `invocation`, binding key and pins | Logical route and immutable deployed member identity; a logical rename does not change a backend pin |

An approved example is not production-approved. Run `--offline --ready`
against reviewed deployment inputs before exposure; the bundled catalog
intentionally fails readiness for fictional/draft records.

## Execution YAML fields

The current policy file contains:

```yaml
version: 1
approved_status: approved
active_lifecycle: active
permitted_risk_tiers: [general, privileged]
side_effecting_operations: [write, handoff]
approval_required_for_privileged_side_effects: true
lease_privileged_reads: true
```

`version` must equal 1. There is no schema-driven policy validator; missing
fields or bad values can fail loading/evaluation. The evaluator:

1. Denies empty caller/task identity, mismatched status/lifecycle, risk outside
   the policy ceiling, null capability permissions or insufficient grants.
2. Allows eligible skill loading without a lease; selection still controls
   eligible skills.
3. Requires a lease for listed side-effect operations, or privileged reads
   when `lease_privileged_reads` is true.
4. Requires an approver if catalog `approval_required` is true, or for
   privileged side effects when the YAML flag is true.
5. Returns `allow` only after those checks. Missing approval returns
   `require_approval`, not implicit approval.

The reference evaluator checks only whether `Call.approver` is nonempty;
it does not validate an approval record or the approver's authority.
The consumer's synthetic approval flags are fixtures. A trusted production
approval integration is a missing operator-supplied component, not a feature
provided by this evaluator.

This is fixed Python evaluation, not arbitrary YAML expressions or an
ordering of customer-supplied rules. Do not weaken the default security floors
to make a failing example pass.

## Selection versus execution

Selection filters approved metadata by caller permissions, exact scope,
lifecycle, risk and the reference allowlist before ranking. Model mode cannot
widen the shortlist. Selection does not issue approval or a lease.
Execution independently resolves the tuple, checks caller scope/risk, evaluates
policy, enforces approval, canonical schema and required leases.

The ordinary reference `/mcp` advertises only ticket creation, release
deployment and build status; `/selection` additionally permits its fixed A2A
and skill examples. Adding a catalog row alone does not expand those
reference ceilings. Provider-profile discovery is a separate risk-tier view
of approved active MCP tools with bindings.

| Path | Lease rule |
| --- | --- |
| Ordinary `/leases` / `/responses` / direct `/mcp` | Policy-required for writes/handoffs and privileged reads; permitted general reads may be lease-free |
| `/provider/leases`, `/provider/responses`, `/provider/mcp/{view}` | All executable profile calls require a lease, including general reads |
| Provider backend profile | Matching lease and distinct short-lived execution assertion |
| Selected ordinary skills | No execution lease; selection, caller and pin checks still apply |

Lease issuance defaults to 60 seconds and the contract caps TTL at 120.
The hosted issuer does not expose a TTL configuration/request parameter.
Execution assertions are at most 30 seconds and cannot outlive their lease.

## Supported validation and evidence

Use the exact commands in [setup](../setup.md) and
[first policy](../policies/first-policy.md). Bad config can fail startup or
request handling rather than produce a polished field-level diagnostic.
`/readiness` reports process readiness, not policy correctness.

`Runtime.audit` masks a fixed list of reserved token keys, prints JSON to
stdout and retains at most 2,000 events. It does **not** redact arbitrary
business inputs or provide a durable audit store/query API. The server
telemetry exporter sends request spans, not a complete governance audit
stream. Some early denials have no route-specific audit record.
See [lifecycle](../policies/policy-lifecycle.md#audit-and-evidence).
