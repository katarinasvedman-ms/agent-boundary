# Agent Boundary

**Governed capability discovery and execution for AI agents.**

Agent Boundary is a customer-neutral Python solution accelerator for governing
access to external tools, skills, agents and workflows. It separates an agent's
local autonomy from the authority to invoke an external business capability.

## Three-minute overview

Agents can invoke business tools, but enterprises need precise control over
which action a particular identity may perform, in which scope, with which
inputs and approval. Agent Boundary places those checks at the execution
boundary rather than asking a model to police itself.

The central configuration experience has three parts: reviewed capability
metadata, trusted caller grants, and deterministic execution policy.
Where required, an allowed action receives a scope-bound, single-use lease; a denied
action must not reach the backend. Separate runtime verifiers and redacted
evidence support investigation without claiming independent certification.

The solution answers three separate questions:

- **What is available?** Contract metadata describes capabilities, ownership,
  applicability, lifecycle and approval.
- **What may this caller select?** Deterministic policy filters precede static
  selection, BM25 ranking or an explicitly configured decision model.
- **May this exact call execute?** Signed, short-lived, single-use leases bind
  governed calls to a capability ID, scope, version, caller, task and inputs,
  wherever the policy or gateway profile requires a lease.

## Architecture

The **Capability Registry is one component**, providing contract metadata,
identity resolution, pinned bindings and optional discovery/selection.
An agent or application can start with a known exact capability reference
without running a search or decision model. The reference services use the
registry to resolve trusted metadata and bindings.

Discovery is optional; trusted capability identity and enforcement are not
optional for governed external calls. Policy, required approval, scope,
canonical inputs, immutable bindings and required leases are checked at the
execution boundary, not delegated to the agent's judgment.

Agent planning, workspace edits and local sandbox commands remain subject to
the host's own controls. Agent Boundary is not a sandbox or an automatic
interceptor for every network request. Deployments must prevent direct
business-system access that would bypass the governed route.

The **custom gateway/verifier is the current reference implementation**.
Its provider-facing profile demonstrates upstream/original-caller separation
and distinct execution assertions. Alternative gateway adapters are future
integration work, not implemented or certified alternatives.
See [architecture and governance](docs/governance-design.md) for the one-page
trust-boundary and policy-flow diagrams.

| Illustrative use case | Governance outcome |
| --- | --- |
| Read-only investigation | Restrict caller scope and risk; ordinary permitted reference reads can be lease-free |
| Governed exception creation | Require a permission and exact-call lease before recording an exception |
| Approval-required financial action | Require a trusted approver plus exact scope/input binding before execution |

These are illustrative patterns, not supplied customer integrations. The
offline guide uses synthetic support-ticket creation; no financial connector
or automated approval workflow is included.

## Components

| Directory | Responsibility |
| --- | --- |
| `contracts` | JSON Schema for the common capability contract |
| `catalog` | Synthetic sample capabilities and placeholder pinned bindings |
| `selection` | Policy-first static selection, BM25 and optional model selection |
| `adapters` | Capability Registry/transport, Copilot SDK skill provider and MAF invocation |
| `governance` | Approval policy, signed leases, execution assertions and replay protection |
| `consumer` | Reference MAF consumer and deterministic demonstration endpoints |
| `gateway` | Custom reference gateway and profile-specific lease verifier |
| `mocks` | Deterministic tools and an A2A handoff without business side effects |
| `tests` | Offline unit and in-process integration tests |

## Quick start

Use Python 3.13 and PowerShell from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c requirements.lock -e ".[copilot]" --group dev
.\.venv\Scripts\python.exe -m tools.validate_catalog --offline --bindings catalog\bindings.json
.\.venv\Scripts\python.exe -m pytest -q
```

These commands require no Azure credentials and provision nothing. MAF and
governance use a separate environment; see [setup and deployment](docs/setup.md).
The repository and Python distribution are named `agent-boundary`.
The commands above install the local checkout; no package-index publication
is required. Next, follow [your first policy](docs/policies/first-policy.md):
configure a caller, allow one action, deny another, inspect evidence and revoke
the grant without Azure credentials.

Select a capability using only its contract metadata:

```python
import json
from pathlib import Path

from selection import select

catalog = json.loads((Path("catalog") / "catalog.json").read_text())
result = select(
    {"goal": "Order a new laptop", "permissions": ["operations.write"], "scopes": ["global"]},
    catalog,
    {"risk_tiers": ["general"]},
)
print(result.candidate_ids)
print(result.candidate_keys)  # Persist these exact (id, scope, version) references.
```

Selection does not authorize or execute a tool call.

## Adapting the accelerator

Replace the sample catalog and bindings with your own capabilities, explicit
owners, reviews, deployment endpoints and immutable version pins. Configure
trusted caller identities and their permissions separately from user input.
Use separate Foundry projects for different trust tiers.
Business IDs are `domain.capability.operation`; scope and semantic version
are separate identity fields. Organize Toolboxes by domain and AI Gateway
ToolServers by role, with one searchable catalog across them, not a Toolbox
per country. Use complete `(id, scope, version)` references in callers and
bind them to explicitly reviewed catalog records.

The sample records, reviewer names and approvals are fictional. An
`approval_scope` of `example` is **not production approval**; readiness validation
rejects it. The reference consumer's `approved` flag demonstrates an approval
handoff, not a production approval authority. Integrate your own trusted
approval system before exposing it to callers.

The custom reference gateway supports direct forwarding and a provider-facing
verifier profile using the same scoped capability identity. A gateway product
integration must separately establish the trusted upstream hop; the profile
alone is not a complete alternative adapter or a certification.

## Public documentation

| Guide | Purpose |
| --- | --- |
| [Architecture and governance](docs/governance-design.md) | Autonomy, external capability enforcement, policy, approvals and gateway paths |
| [Getting started and deployment](docs/setup.md) | Prerequisites, separate environments and first successful local run |
| [Your first policy](docs/policies/first-policy.md) | Runnable caller configuration, allowed/denied actions, leases and evidence |
| [Policy lifecycle](docs/policies/policy-lifecycle.md) | Ownership, review, change, revocation and audit |
| [Policy configuration reference](docs/reference/policy-configuration.md) | Actual fields, defaults, loading paths and limitations |
| [Troubleshooting](docs/troubleshooting.md) | Permission, scope, approval, signature, replay and configuration failures |
| [Capability contract](docs/contract.md) | Scoped identity, bindings, selection and CR001-CR010 |
| [Toolbox integration](docs/toolbox-conventions.md) | Immutable pins, trust tiers and transport boundaries |
| [Security and verification](docs/security.md) | Deployment assumptions, independent verification and audit |
| [Synthetic examples](mocks/README.md) | Local fixtures, not production business systems |

`examples/runtime.example.json` documents the reference applications'
configuration shape using placeholders. Internal work reports and operational
evidence do not belong in the public documentation.

## What you get and what you supply

| Included today | Operator responsibility |
| --- | --- |
| Capability schema, synthetic catalog and metadata selection | Reviewed business capabilities and immutable deployment bindings |
| Deterministic policy, signed leases and replay-aware verification | Trusted caller permissions, real approval authority and durable replay storage |
| Custom gateway/verifier, SDK skill and MAF invocation adapters | Hosting, credentials, network controls and backend integration |
| Offline implementation tests and synthetic walkthrough | Independent verification of the deployed trust boundaries |

Alternative gateway adapters are future work. No production approval service,
automated infrastructure deployment or independent conformance certification
is included. Policy changes are reviewed file/configuration changes followed
by coordinated service restart, not a management UI or hot-reload feature.

## Scope and limitations

This is an accelerator, not a packaged production service. It has no
one-command Azure deployment, production approval UI, tenant onboarding or
network-isolation configuration. The runtime examples use Azure Container
Apps-compatible HTTP services, Key Vault signing and Azure Table replay
protection; provision and secure those resources through your own infrastructure.

Static selection is the consumer default. Model mode is opt-in and cannot
widen the policy-filtered shortlist. Skills are materialized in temporary
session directories because multi-file SDK skills require files.

Offline tests validate the implementation; they are not independent
conformance or production certification. Independent verification remains a
separate responsibility from the implementation agent and its test results.

Never commit credentials, private telemetry or customer data. No licence file
is included; do not assume open-source reuse terms.
