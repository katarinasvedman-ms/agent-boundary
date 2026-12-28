# Agent Boundary capability contract

`contracts/capability.schema.json` describes skills, tools, agents and workflows
without requiring a particular consumer runtime. The Capability Registry
component uses this contract for governed capability discovery and execution
for AI agents within Agent Boundary.

| Group | Fields |
| --- | --- |
| Identity and routing | `id`, `scope`, `version`, `type`, `protocol`, `invocation` |
| Discovery | `name`, `description`, `examples`, `additional_search_text`, `tags`, `domain`, `kind`, `scope` |
| Applicability | `roles`, `technologies`, `tasks`, `requires` |
| Governance | `owner`, `status`, `lifecycle`, `superseded_by`, `operation`, `risk_tier`, `permissions` |
| Review and execution | `approval_required`, `reviewer`, `approved_at`, `approval_scope`, `inputs` |

`type` is skill/tool/agent/workflow. `kind` distinguishes knowledge, action and
handoff independently of whether the operation is read, write or handoff.
Approval status is independent of lifecycle: deprecated entries are hidden
by default, while retired entries are never eligible for new execution.
Pinned metadata may still be resolved for audit without authorizing execution.
Supported handoff protocols are `deeplink` and `human`.

Toolbox exposes native names, descriptions, input schemas and resource URIs.
The contract holds organizational scope, ownership, approval and applicability
metadata; it does not depend on custom Toolbox-version metadata.

## Scoped identity (contract v2)

The schema identifier is `urn:capability-registry:capability:2`.
Business IDs have exactly three segments: `domain.capability.operation`,
for example `operations.build-status.read`. The domain is lowercase and
matches the first segment; the final segment matches the declared operation
(`read`, `write`, or `handoff`). Capability words may contain hyphens.
Do not embed type, version, scope or country in the ID, or scope in the
display name. Country-specific applicability belongs in `scope`.

The catalog key is **`(id, scope, version)`**, not ID alone. Multiple scoped
and versioned variants are valid; duplicate tuples are errors. Core lookup,
filtering and execution accept tuples, JSON three-element arrays or exact
`{"id": "...", "scope": "...", "version": "..."}` objects. ID-only lookup is
compatible only when it resolves uniquely; it never chooses a default variant.
Returned metadata is copied from the registry snapshot.

Binding keys are `id|scope|version`. An ID-only binding remains acceptable for
one unique variant, but is rejected when variants exist; conflicting composite
and ID-only pins are errors. Logical `invocation.tool` is the ID with dots
replaced by underscores. Immutable backend `tool_name`, skill URI and optional
`skill_name` aliases remain separate pins; a logical rename must not silently
rename a deployed member or Toolbox.

Use one project per trust tier, a domain-owned Toolbox within that project,
and AI Gateway ToolServers per role. One metadata catalog spans those
projects, domains, scopes and roles. Do not create a Toolbox per country.
The synthetic `skills` and `tools` Toolbox pins represent engineering-owned
and operations-owned collections respectively; their placeholder names are
not additional identity segments.

Configure reference services with one unambiguous variant per ID using trusted
`scopes` (default `["global"]`) and optional `capability_versions`
(`{canonical_id: "1.0.0"}`). Multiple visible variants for one ID fail at
startup. Caller scopes are independently enforced and are not granted by
the configured service view.

## Applicability and dependencies

Discovery requires exact membership in a caller's trusted `scopes`; no
hierarchy or wildcard is implied. Omitted scopes mean `["global"]` for
compatibility. An explicit empty list sees nothing. Selection never grants
execution access.

`technologies` accepts string alternatives and constrained objects. A string
`"*"` applies to any stack; an object such as
`{"name":"dotnet","constraint":">=8,<10"}` requires both technology presence
and a matching version in trusted `technology_versions`. Object constraint
`"*"` requires presence without asserting a numeric version. Supported
operators are `==`, `!=`, `>=`, `<=`, `>` and `<`, joined by commas.

`requires` contains capability IDs, not technology names. Every reference
must resolve; cycles and missing dependencies are rejected.

Static selection resolves equal scores among already permitted entries by
scope specificity (other explicit scopes, then `nordics`, then `global`),
active lifecycle, descending numeric semantic version, then ascending ID.
This is the reference selector's explicit ordering policy, not authorization
inheritance or a universal geographic hierarchy. Same-priority variants
remain ambiguous and fail closed. Structured `tie_broken_by` events record
the exact winner, other tuple and decisive field.

BM25/model modes require a unique visible variant per ID before ranking or
inference; provide trusted `scopes` and `capability_versions` to disambiguate.
Malformed scope collections, invalid version selectors and duplicate tuples
fail closed. Scope defaults to global only when omitted, never when denied.

`select` returns `candidate_keys` alongside the compatibility `candidate_ids`;
its rationale is structured metadata. `choose` returns `keys` and JSON-ready
`references` in every mode; scored shortlists also contain exact references.
Direct `frontdoor.rank`/`search` return full reference objects, not bare IDs.
Model shortlists include scope/version metadata but only one variant per ID.
Persist and execute complete references, not the convenience ID lists.
All ranking remains metadata-only.

## Approval and readiness

Draft entries may have unknown controls. Approved entries require explicit
risk, permissions, approval policy, reviewer, timestamp and approval scope.
`example` approvals are only for synthetic examples. `production` records
must reflect real organizational review; changing the string is not a review.

`tools.validate_catalog --offline` checks schema and cross-entry consistency.
`--ready` additionally rejects draft entries, unassigned owners, example
approvals and missing bindings for approved Toolbox skills/tools. Privileged
bindings must resolve to a project explicitly listed in the configured
privileged project set, never a general project.

Bindings pin Toolbox versions separately from capability semantic versions.
Skill bindings additionally pin member versions. Tool bindings preserve
the exact service-advertised name and input schema. The core rejects changed
pins, schema mismatches and attempts to weaken the backend's approval floor.

## Catalog diagnostics

Every finding identifies the ID, scope, version, severity and a fix hint.

| Code | Rule | Severity |
| --- | --- | --- |
| CR001 | Domain equals the ID prefix | Error |
| CR002 | Scope excluded from ID/name; type and version markers excluded from ID | Error |
| CR003 | Unique `(id, scope, version)` | Error |
| CR004 | Logical tool name derived from ID; wire aliases remain in pins | Error |
| CR005 | Matching, verified trust-tier project; privileged never general/unverified | Error |
| CR006 | Existing dependencies and an acyclic graph across possible variants | Error |
| CR007 | Scoped sibling descriptions at least 20% token-distinct | Warning |
| CR008 | At least three useful, normalized-distinct examples, unique across entries | Warning |
| CR009 | Additional search text does not copy the normalized description | Warning |
| CR010 | Deprecated entries name an actual replacement through `superseded_by` | Warning |

Schema, binding and readiness diagnostics are additional errors. Supplying
bindings validates their references, explicit skill member pins and all
approved MCP/resource bindings. Without bindings, offline structural lint
does not claim deployment validation. `testbed`, like `example`, is never
production approval.

CR007-CR010 are nonfatal warnings. Owners must still address them; a
warning-free lint is not a production approval. CR002 checks declared scope
tokens and explicit markers; catalog owners must review semantic country/type
references that cannot be inferred reliably from arbitrary business words.

Use `--report PATH` for all errors and warnings in JSON. `--quiet` requires a
report, so diagnostics are not discarded. No live pin resolution is performed
with `--offline`.

## Call authorization and approvals

Execution authority is bound to the complete capability reference and
canonical inputs. A lease requires signed `scope`, ID, version, caller,
task and immutable binding claims. Issuer, middleware and verifiers must
agree on those claims; a token without scope is rejected, not defaulted.
Preserve short expiry and replay protection when changing configuration.

Approvals must come from a trusted authority and match the exact capability
and call. Do not translate a historical approval into new execution authority,
infer scope, reuse signatures or reset replay storage. Retain historical audit
records as immutable evidence.

Native tool and skill names are independent of logical IDs. Provider manifests
use `capability_references` for an exact member-to-reference mapping when
variants share a native member. MAF dispatch verifies the selected tuple and
uses its pinned wire name; ambiguous member mappings fail closed.

The offline `tools.migrate_catalog` utility can transform a catalog using a
complete, reviewed mapping such as `catalog/example-id-migration.json`.
It preserves scope, version, operation and backend pins; collisions,
incomplete mappings, ambiguous references and overwrites fail. Its output
is review-required metadata, not production approval. It does not contact
services or modify deployed resources.
