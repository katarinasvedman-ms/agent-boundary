# Own and maintain the policy

Policy is reviewed configuration plus enforced runtime checks, not an agent
instruction. Use [first policy](first-policy.md) for a runnable example and
[configuration reference](../reference/policy-configuration.md) for actual
storage/loading behavior.

## Responsibility map

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "Arial, sans-serif", "fontSize": "16px"}, "flowchart": {"wrappingWidth": 260, "nodeSpacing": 30, "rankSpacing": 35}}}%%
flowchart LR
    accTitle: Agent Boundary governance responsibilities
    accDescr: Developers use exact references, owners review capabilities, policy owners approve grants, approvers authorize required calls, and operators deploy and preserve evidence.
    AD["Agent developer<br/>Exact references and correct inputs"] --> EV["Governed capability<br/>Reviewed configuration and evidence"]
    CO["Capability owner<br/>Schema, pins, risk and lifecycle"] --> EV
    PO["Policy owner<br/>Caller grants and policy review"] --> EV
    AP["Approver<br/>Required exact-call approval"] --> EV
    OP["Platform operator<br/>Trusted rollout, replay and private audit"] --> EV
    classDef author fill:#CFE4FA,stroke:#0078D4,color:#000;
    classDef review fill:#E8DAEF,stroke:#5C2D91,color:#000;
    classDef operate fill:#DFF6DD,stroke:#107C10,color:#000;
    class AD author;
    class CO,PO,AP review;
    class OP,EV operate;
```

These are recommended responsibilities, not implemented user roles or UI
screens. A trusted approver integration and separately owned verification
remain operator responsibilities.

| Owner | Maintain / prove |
| --- | --- |
| Agent developer | Use the governed route and exact reference; never derive grants from model output |
| Capability owner | Business intent, input schema, permission, risk, review and immutable binding pins |
| Policy owner | Least-privilege caller identity/scope/risk grants and reviewed execution YAML |
| Approver | Required approval for the exact tuple/inputs; no blanket agent autonomy grant |
| Platform operator | Identity separation, no bypass, durable replay store, synchronized config rollout and evidence retention |

## Change a policy safely

1. Identify the relevant layer: caller grant, catalog approval/risk, YAML rule
   or binding. Do not confuse a discovery allowlist with execution authority.
2. Review the proposed metadata/grant with the capability and policy owners.
   Keep ID/scope/version and backend pins explicit. A reviewer string alone
   is not evidence of a real review.
3. Validate the catalog/bindings offline, then run the permitted and denied
   scenarios using the local example. For a catalog copy, point the demo at
   it via `catalog_path`; it still uses the fixed execution YAML.
4. For deployments, distribute reviewed configuration to issuer, verifier,
   gateway and backend, and restart consistently. No file watcher or policy
   reload API exists. YAML changes require repackaging/deploying the reviewed
   file, not an environment `policy_path` override.
5. Test actual enforcement boundaries under separately authorized deployment
   verification. Local examples do not verify Entra, network controls or
   business integrations.
6. Retain the change decision and redacted execution evidence privately.

Changing YAML in a checkout does not update a previously installed wheel.
Changing `GOV_CONFIG` in a shell does not update an already-running process.
The implementation holds loaded entries/configuration in process memory.

## Revoke access

For a caller, remove the required permission, remove its allowed scope/risk,
or remove the caller identity. For a capability, a reviewed change to
`status=draft` or `lifecycle=retired` denies new execution; deprecated entries
are also not active for the execution evaluator.

The first-policy guide proves a local scope revocation results in **deny,
no lease and zero backend executions**. Hosted services re-evaluate policy
at the verifier/backend using their loaded configuration, but revocation
does not propagate automatically. Restart each enforcing service with the
new config; do not assume changing only the issuer invalidates existing
leases on stale verifiers.

There is no centralized token revocation list or instant cross-service
revocation. Short expiry bounds token lifetime only; it does not replace
consistent permission/policy rollout. Do not reset or delete replay records
to revoke access. In-flight calls may already have executed and cannot be
undone by a later config change.

## Lease lifecycle and replay prevention

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "Arial, sans-serif", "fontSize": "16px"}, "flowchart": {"wrappingWidth": 260, "nodeSpacing": 30, "rankSpacing": 35}}}%%
flowchart TD
    accTitle: Scope-bound lease lifecycle and per-boundary replay prevention
    accDescr: Policy and approval precede signing; each enforcing boundary verifies the same short-lived lease and consumes its nonce once in its own replay partition before execution.
    P["Policy and approval allow"] --> S["Issuer signs exact-call lease<br/>60 s default / 120 s maximum"]
    S --> V{"Signature, expiry, tuple,<br/>caller, task, inputs and pins match?"}
    V -- No --> D["Deny before execution"]
    V -- Yes --> G{"Gateway nonce insert"}
    G -- Duplicate --> D
    G -- New --> A["Provider profile:<br/>Separate execution assertion"]
    G -- Direct path --> B["Backend verifies<br/>Lease and required proof"]
    A --> B
    B --> R{"Backend nonce insert<br/>Same ID, separate partition"}
    R -- Duplicate --> D
    R -- New --> E["Execute / record outcome"]
    S -. Expired or changed context .-> D
    classDef input fill:#CFE4FA,stroke:#0078D4,color:#000;
    classDef check fill:#FFF4CE,stroke:#F7630C,color:#000;
    classDef success fill:#DFF6DD,stroke:#107C10,color:#000;
    classDef denied fill:#FDE7E9,stroke:#D13438,color:#000;
    class P,S input;
    class V,G,A,B,R check;
    class E success;
    class D denied;
```

Gateway and backend use separate partitions so one lease can be consumed
once at each required hop, not globally only once before the backend.
Provider assertions are at most 30 seconds and bound to the lease digest.
Signature verification alone does not consume a nonce. A failed call after
consumption is not automatically retried with the same token. Atomic inserts
must remain durable; replay rejection does not guarantee transactional
exactly-once business effects if the business system has its own failures.

## Audit and evidence

Hosted `Runtime.audit` writes sanitized JSON to stdout and keeps only the
last 2,000 events in memory. Capture stdout through operator-managed logging;
there is no built-in audit query endpoint, complete persistent governance
store or policy-change audit service. The Application Insights exporter
sends server spans, not the complete audit-event list.

Use exact ID/scope/version, caller/task, lease ID, decision/outcome and
correlation metadata to join issuer and verifier records. Middleware
`dispatch_returned_unverified` is not a backend acceptance assertion.
Correlate gateway route outcomes with backend `accepted=true` and business
result evidence; a returned gateway response alone does not prove side-effect
completion. Early authentication, scope or runtime-resolution
failures may occur before hosted routes create an audit record.

Reserved token keys are redacted recursively. Ordinary input fields,
including a ticket title, are not generally masked. Do not log private
business content without your own minimization/redaction policy. Do not
commit captured logs, approval records or operational configuration.
The first-policy export contains synthetic data only.

## Diagnose and verify

Compare the exact reference and the configuration versions loaded at each
boundary. Restore only a reviewed grant; never bypass a denial by disabling
leases, dropping input validation or broadening scope.
See [troubleshooting](../troubleshooting.md). Independent verification is
separate from implementation tests and runtime defense in depth.
