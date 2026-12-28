# Agent Boundary security and verification

Agent Boundary provides governed capability discovery and execution for AI
agents. It is a reference implementation, not an independent security
certification, a sandbox or a complete production deployment.

## Trust and execution boundaries

- Treat agent requests, model output and business arguments as untrusted.
  Caller identity, permissions, scopes, risk ceilings, approval authority
  and deployment bindings must come from trusted configuration and systems.
- Discovery is optional. Exact capability identity and enforcement remain
  mandatory for governed external calls, including a known capability that
  did not pass through search. The reference runtime resolves trusted
  `(id, scope, version)` metadata and pinned bindings through its registry.
- Keep policy decisions separate from approvals and execution. A successful
  selection is not authorization. The sample `approved` flag and fictional
  catalog reviews are not a production approval authority.
- Verify canonical inputs, immutable pins and signed lease claims at the
  appropriate execution boundaries. Preserve short expiry and atomic replay
  rejection. Gateway-profile reads require leases as well as writes.
- Keep signing keys outside application configuration. Use durable replay
  storage and separate identities for issuer, verifier and backend.

An agent's permission to edit files or run commands in a local sandbox grants
no authority over an external business system. Conversely, an exact-call
approval grants no general network or sandbox privilege. Prevent agents from
using direct credentials, alternate routes or unrestricted egress to bypass
the governed path. Agent Boundary does not install those network controls.

The custom gateway/verifier is the current reference implementation.
Alternative gateway adapters remain future integration work; the provider
profile is not certification of an upstream gateway or deployment.

## Independent verification

Unit tests, mock transports, local signing keys and synthetic fixtures check
implementation behavior. They do not independently establish conformance,
production readiness or the security of an operator's deployed environment.

Independent conformance is a separately owned verification responsibility.
The implementation agent's own tests cannot serve as that independent
authority. Verification should assess the applicable requirements and actual
deployment, including bypass resistance, approvals, identity separation,
scope binding, replay rejection and denial behavior.

Runtime checks performed by separate services are defense in depth, not a
substitute for independent assessment. This repository does not bundle an
independent conformance service or claim a passing external assessment.

## Audit and private evidence

Preserve exact scoped references, decision outcomes and useful correlation
metadata. The runtime recursively masks named reserved credential/token
keys; it does **not** redact arbitrary business inputs, identity or approver
data. Operators own additional minimization and private retention. Audit records
are evidence, not execution authority; collecting them does not replace
policy checks, approval verification or the replay ledger.

`Runtime.audit` prints JSON to stdout and keeps the last 2,000 events in
memory. It is not a persistent audit store or query API; the Application
Insights exporter records server spans rather than all policy events.
Some early identity/scope/resolution denials occur before route-specific
audit creation. Use separately collected access/security logs as needed.
See [policy lifecycle](policies/policy-lifecycle.md#audit-and-evidence).

Use synthetic catalog entries and placeholder bindings in public examples.
Keep real approvals, migration bundles, endpoint inventories, logs, customer
data, private telemetry and work reports outside the public tree. Ignored
`.artifacts/` is suitable for local evidence, but is not access-controlled
storage and must not be used to share secrets.

Before adapting to business systems, follow [setup and deployment](setup.md),
review the [architecture](governance-design.md) and configure the
[capability and lease contract](contract.md#call-authorization-and-approvals).
Obtain real approval and independent deployment verification before enabling
side effects.
