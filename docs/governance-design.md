# Agent Boundary architecture and governance

Agent Boundary provides governed capability discovery and execution for AI
agents. The Capability Registry is its metadata and binding component, not
the whole pattern.

## One-page architecture

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "Arial, sans-serif", "fontSize": "16px"}, "flowchart": {"wrappingWidth": 260, "nodeSpacing": 30, "rankSpacing": 35}}}%%
flowchart TD
    accTitle: Agent Boundary architecture and trust boundaries
    accDescr: Host-controlled agent work sends external capability calls through trusted identity resolution, policy, leases and a custom gateway to the backend. Discovery is optional and independent conformance is separate.
    subgraph HOST["Agent host: local autonomy"]
        A["Agent planning<br/>Local sandbox tools"]
    end
    subgraph BOUNDARY["Agent Boundary: governed external calls"]
        S["Optional discovery<br/>Filtered metadata"]
        C["Capability Registry<br/>Exact identity and immutable pins"]
        P["Consumer / MAF middleware<br/>Policy and required approval"]
        G["Custom reference gateway<br/>Policy, proof and replay"]
        E["Evidence<br/>Token redaction / stdout audit"]
        C --> P --> G
        S --> C
        P -. Route audit .-> E
        G -. Route audit .-> E
    end
    CFG["Reviewed configuration<br/>Catalog, pins, callers and YAML"] --> C
    CFG --> P
    A -- Optional search --> S
    A -- Known exact reference --> C
    K["Signing and replay resources<br/>Key Vault / atomic Table store"] -. Lease / nonce .-> P
    K -. Nonce .-> G
    G --> B["Separate backend boundary<br/>Verify, consume and execute"]
    B -. Execution evidence .-> E
    E -. Evidence for separate assessment .-> V["Independent verification<br/>Separately owned responsibility"]
    classDef source fill:#CFE4FA,stroke:#0078D4,color:#000;
    classDef enforce fill:#DFF6DD,stroke:#107C10,color:#000;
    classDef separate fill:#E8DAEF,stroke:#5C2D91,color:#000;
    class A,CFG,K source;
    class S,C,P,G,B enforce;
    class E,V separate;
```

The host controls local tools. Agent Boundary controls only the external
capabilities routed through it. Solid arrows show request/configuration
paths; dashed arrows show supporting evidence/resources or separate
assessment. Alternative gateway adapters remain future work. Each enforcing service loads its own
trusted configuration. Operators must prevent direct backend bypass.
Use [setup](setup.md) and [your first policy](policies/first-policy.md) for the
offline configuration path.

## Separate responsibilities

| Responsibility | Boundary |
| --- | --- |
| Agent autonomy | The agent plans and operates within the host's sandbox and local tool policy |
| Capability Registry | Trusted capability metadata, exact identity and immutable binding resolution |
| Optional discovery/selection | Policy-filtered metadata search or ranking; never execution authority |
| Policy decision | Deterministic caller, scope, permission, risk and exact-call checks |
| Approval | A trusted decision for the selected capability and call; never self-granted by a model |
| Lease and execution | Short-lived call authorization and independent checks before a pinned backend executes |
| Audit and independent verification | Redacted execution evidence and separately owned verification of the system |

Callers can supply a known `(id, scope, version)` without searching or using a
decision model. The implementation resolves that identity and
its pins through the registry. Skipping discovery does not skip policy,
approval, schema validation or the lease requirements of the execution path.

Selectors consume metadata, never skill or tool bodies. A model can choose
only from the policy-filtered shortlist and cannot create approval or access.

The Copilot SDK adapter materializes selected skills in temporary directories.
The MAF adapter handles final tool invocation. Application policy and caller
context belong outside the shared registry core.

## Local operations and external capabilities

Editing a workspace, running a local test or manipulating sandbox files is
governed by the agent host, not automatically by Agent Boundary. External
capability reads, writes and handoffs must use the governed execution route
when included in the deployment's protected capability set. A local command
that calls an external system directly is not exempt merely because it began
inside a sandbox.

The reference implementation does not discover or intercept every network path.
Operators must restrict direct credentials, egress and backend access so an
agent cannot bypass enforcement. Local sandbox permission is not
external-system authorization.
Conversely, approval of one capability call does not grant general sandbox or
network privileges.

## Exact-call leases

### Policy decision and execution flow

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "Arial, sans-serif", "fontSize": "16px"}, "flowchart": {"wrappingWidth": 260, "nodeSpacing": 30, "rankSpacing": 35}}}%%
flowchart TD
    accTitle: Policy decision and execution flow
    accDescr: Authentication and exact reference resolution precede caller and policy checks. Approval and a lease are required where applicable, and gateway and backend verify before execution.
    R["External capability action<br/>Exact reference"] --> I["Authenticate trusted caller<br/>Resolve tuple and pins"]
    I --> C{"Caller scope/risk<br/>and policy allow?"}
    C -- No --> D["Deny: do not dispatch"]
    C -- Yes --> A{"Required trusted<br/>approver present?"}
    A -- No --> Q["Require approval<br/>No signing or dispatch"]
    A -- Yes / not required --> L{"Lease required<br/>by policy or profile?"}
    L -- Yes --> S["Validate inputs<br/>Sign exact-call lease"]
    L -- No: eligible ordinary read --> G
    S --> G["Gateway checks<br/>Current policy / lease / replay"]
    G --> B["Backend checks<br/>Current call / proof / replay"]
    B --> E["Execute pinned capability"]
    G -- Rejected --> D
    B -- Rejected --> D
    E --> EV["Execution evidence"]
    D -. Where route emits .-> EV
    Q -. Where route emits .-> EV
    classDef control fill:#CFE4FA,stroke:#0078D4,color:#000;
    classDef check fill:#FFF4CE,stroke:#F7630C,color:#000;
    classDef success fill:#DFF6DD,stroke:#107C10,color:#000;
    classDef stop fill:#FDE7E9,stroke:#D13438,color:#000;
    class R,I,S control;
    class C,A,L,G,B check;
    class E,EV success;
    class D,Q stop;
```

This is a conceptual execution trace, not an automated approval service.
Selection filtering is not the execution decision. Early authentication or
resolution failures can precede route-specific audit emission. Local skill
loading is a separate, selection-controlled path, not a backend capability call.

MAF middleware evaluates deterministic policy before signing a short-lived
lease. A lease binds capability `(id, scope, version)`, registry pin, canonical
inputs, caller, task and approver. Mutating any bound field invalidates it.
Key Vault performs signing; private signing keys do not belong in application
configuration.

Gateway and backend independently validate the lease. Atomic inserts into
separate Azure Table partitions consume the nonce at each boundary; a
duplicate insert rejects replay. Use durable storage rather than an in-memory
nonce set in deployed services.

Scope is a required signed claim. Trusted middleware context and approval
cannot move between scoped tuples. Issuer, middleware and verifiers must
use the same [capability contract](contract.md#call-authorization-and-approvals).
Scope-less leases are rejected; never add inferred claims to signed tokens.

Read-only general capabilities need not require a lease. Privileged reads and
side-effecting operations follow the policy in `governance/policy/default.yaml`.
Missing approval fails closed where the policy requires it.

The middleware's `require_lease` option defaults to false. The gateway profile
sets an additional trusted floor: **all profile calls, including general
reads, require a valid lease**. Ordinary reference reads remain lease-free
only when policy permits. Do not disable the profile floor to accommodate an
unsigned call.

## Custom reference gateway

The custom gateway/verifier in `gateway` is the current implementation.
Its direct and provider-facing paths demonstrate the enforcement architecture;
they are not separate certified gateway implementations.

The reference `/mcp` gateway validates the caller, evaluates the exact call,
verifies/consumes required leases and forwards through a pinned Toolbox
binding. It passes a gateway-identity assertion for backend enforcement.

The provider-facing verifier exposes `/provider/mcp/general` and
`/provider/mcp/privileged`. Only configured trusted upstream identities may
call these endpoints. The original caller is recovered from the signed lease,
not from the upstream transport identity.

The verifier strips `_capability_lease` from capability arguments and validates
the exact lease. The consumer's `/execution-assertions` endpoint independently
verifies it before signing a distinct, at-most-30-second execution assertion.
The backend requires that assertion and its matching lease; a transport
identity or lease alone is insufficient on this path.

Use `/provider/leases` and `/provider/responses` for the provider profile;
`/leases` and `/responses` demonstrate the reference path. These consumer
endpoints use a deterministic sample client. Their synthetic `approved` flag
must be replaced with a trusted approval decision for production use.

An operator could integrate an upstream gateway, including Azure AI Gateway,
with this verifier contract. Such an integration must establish its own
authentication, routing and bypass prevention. Alternative gateway adapters
are future architecture: none is supplied or certified as an interchangeable
implementation of this pattern.

The A2A example follows the same contract and lease checks through `/handoff`
and `/a2a`. Existing external handoff implementations can use the adapter
boundary without adopting these sample HTTP endpoints.

## Verification and audit

Signature, policy and replay checks at separate runtime boundaries are
independent enforcement checks. They do not establish independent conformance
of the implementation itself.

Unit tests, injected transports and mock backends are implementation evidence.
An implementation agent cannot certify its own work by treating those tests
as independent conformance. Separately owned verification must assess the
applicable requirements, deployment and actual enforcement boundaries.
No independent conformance result or gateway certification is claimed here.

Audit records preserve the exact scoped identity and decision outcome while
redacting named reserved credential/token fields, **not arbitrary capability
inputs**. `Runtime.audit` prints JSON to stdout and retains only 2,000 records
in memory; it is not a persistent audit/query service. Not every early denial
has a route audit record. An audit event is evidence, not an approval or a
replacement for replay protection. See [security and verification](security.md)
and [policy lifecycle](policies/policy-lifecycle.md#audit-and-evidence).

## Deployment boundaries

Keep consumer, verifier and backend as separate applications and identities.
Configure callers, permissions, scopes, upstream identities and trust tiers
from trusted deployment configuration. Do not accept those grants from model
output or request text.

Application checks are not network isolation. Configure your own ingress,
private networking, identity grants, secret handling and monitoring.
The repository does not provision infrastructure or establish production
readiness for a deployment.
See [configuration reference](reference/policy-configuration.md) for fixed
startup loading and [troubleshooting](troubleshooting.md) for denial paths.
