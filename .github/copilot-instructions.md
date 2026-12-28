# Contributor instructions

Agent Boundary is an architectural pattern with a Python reference
implementation for governed capability discovery and execution for AI agents.
Capability Registry is one component.
Read README.md and docs/contract.md before changing the contract, selection
policy or adapters.

- Use Python 3.13. Keep the Copilot SDK and MAF dependency sets in separate
  environments; use their existing lock files.
- Keep catalog examples synthetic and deployment bindings as placeholders.
  Never commit credentials, sensitive data or private operational artifacts.
- Selection reads metadata, never capability bodies, and must not widen
  trusted caller permissions, scope or risk tiers.
- Preserve immutable version checks, input-schema validation, exact-call lease
  verification, replay rejection and audit redaction.
- Run the offline checks documented in docs/setup.md. Cloud mutation or
  deployment requires explicit authorization.
- Keep internal task reports, promotion assessments and operational evidence
  outside public documentation; use ignored .artifacts or a private workspace.
- Describe the custom gateway as the reference implementation. Do not present
  future gateway adapters as implemented or certified.
- Use audience-neutral language in public documentation. Describe Agent Boundary
  as an architectural pattern with a reference implementation.
- Implementation tests are not independent conformance. Do not claim that an
  implementation agent can certify its own work.
