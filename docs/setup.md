# Agent Boundary setup and deployment

Agent Boundary provides governed capability discovery and execution for AI
agents. The repository and Python distribution are named `agent-boundary`.
Install from a checkout using the commands below; no package-index release
is required.

Use Python 3.13, PowerShell and pip 25.1+ from the repository root.
Use a local checkout with write access for ignored `.artifacts/` evidence.
Installation needs package-feed access; the example execution needs no
network connection, model deployment, Azure identity or external system.
Check prerequisites with `python --version` and `python -m pip --version`.
Upgrade pip in a new environment if it does not support `--group dev`.

## Core and Copilot SDK

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c requirements.lock -e ".[copilot]" --group dev
.\.venv\Scripts\python.exe -m tools.validate_catalog --offline --bindings catalog\bindings.json
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

The offline path uses synthetic examples and injected transports, not live
Azure resources. Tests requiring optional MAF dependencies skip in this
environment.

## Validate your catalog

The [capability contract](contract.md) uses canonical three-segment IDs,
`(id, scope, version)` references and composite binding keys. The example
catalog and deployment pins are synthetic; replace them through real review
before connecting external systems.

Validate all CR001-CR010 findings offline, retaining a report when desired:

```powershell
.\.venv\Scripts\python.exe -m tools.validate_catalog --offline --bindings catalog\bindings.json --report .artifacts\catalog-lint.json
```

Reference-service `scopes` and `capability_versions` choose an unambiguous
catalog view; trusted caller scopes remain a separate access check. Leases
require signed scope. Configure issuer and verifiers consistently, and do not
infer missing claims or widen permissions.

## MAF and governance

Keep the two runtime dependency sets in separate environments:

```powershell
python -m venv .venv-maf
.\.venv-maf\Scripts\python.exe -m pip install -c requirements-maf.lock -e ".[maf,governance]" --group dev
.\.venv-maf\Scripts\python.exe -m tools.demo_boundary
.\.venv-maf\Scripts\python.exe -m pytest -q `
    tests\test_governance_lease.py tests\test_governance_gateway.py `
    tests\test_gateway_profile.py tests\test_gateway_scope.py `
    tests\test_maf_adapter.py tests\test_mock_tools.py tests\test_demo_boundary.py
```

These checks use local signing keys, synthetic identities and mock HTTP
transports. They do not authenticate to Azure or change external systems.
They validate the implementation, not independent conformance or a production
deployment. See [security and verification](security.md).
Start with [your first policy](policies/first-policy.md) to configure an
allowed/denied call and inspect evidence. The default demo prints seven scenarios:
one allowed execution and permission, scope, modified-input, wrong-scope lease,
modified-signature and replay denials. `backend_executions` must be **1** and
`offline` **true**.
The configurable single-request mode is documented in the policy guide.

## Configure your own deployment

The custom gateway/verifier is the reference deployment, not a certified
adapter for another gateway implementation. See [architecture](governance-design.md)
before choosing deployment boundaries or integrating an upstream gateway.

There is no automatic cloud provisioning command. Supply your own Foundry
projects and pinned Toolbox versions, Entra applications/managed identities,
Key Vault signing key, Azure Table replay ledger and application hosting.

1. Replace `catalog/catalog.json`, `catalog/bindings.json` and
   `catalog/project-tiers.json`, or supply explicit paths. Do not deploy the
   placeholder bindings.
2. Assign actual owners and reviewers. Obtain real reviews and set
   `approval_scope` to `production` only when those reviews are complete.
3. Configure the reference services using the shape in
   `examples/runtime.example.json`. Provide the JSON as `GOV_CONFIG`, and
   choose `SERVICE=consumer`, `gateway` or `mock`.
4. Configure each service identity's minimum required resource access,
   gateway audiences, caller permissions and trust tiers. Supply a trusted
   approval integration before allowing real side effects.
5. Prevent direct backend access that bypasses the verifier. Validate the
   deployed trust boundaries independently before exposing external systems.

The service entry point is:

```powershell
$env:GOV_CONFIG = Get-Content C:\config\consumer.json -Raw
$env:SERVICE = "consumer"
.\.venv-maf\Scripts\python.exe -m tools.serve_governance
```

It listens on port 8088. Readiness is available at `/readiness`; readiness
does not validate your deployment's authorization or network boundaries.
This is a deployed-service example, **not an offline quick-start command**.
Use separate configurations/processes for `consumer`, `gateway` and `mock`.
Replace the placeholders before starting services. Telemetry requires both
`InstrumentationKey` and `IngestionEndpoint` in `insights_connection`; the
sample JSON's instrumentation-only value is not a complete connection.
See the [configuration reference](reference/policy-configuration.md) for all
required fields and the fixed startup-loaded policy path.

Validate a configured catalog without contacting Azure:

```powershell
.\.venv\Scripts\python.exe -m tools.validate_catalog --offline --ready --catalog C:\config\catalog.json --bindings C:\config\bindings.json --project-tiers C:\config\project-tiers.json
```

Add `--live` instead of `--offline` only when you explicitly intend to resolve
the configured pins using your Azure CLI identity. Live validation does not
publish versions or execute capabilities. Treat its output as private
operational data; the default output path is ignored.

The optional decision model is configured under `selection` in `GOV_CONFIG`.
Supply `project_endpoint`, `deployment`, `model`, `model_version`,
`minimum_request_interval_seconds`, `max_requests`, `temperature`,
`max_output_tokens` and `timeout_seconds`. Without explicit model settings,
the consumer permits static/BM25 selection but rejects model mode.
Discovery and ranking are not prerequisites for a known exact capability
reference; trusted identity resolution and execution enforcement still apply.

### Optional Responses selector

Optional selection inference uses the trusted Foundry project's Responses API
with strict structured output. Model selection cannot widen the policy-filtered
shortlist. Set `project_endpoint` to the HTTPS project base, for example
`https://example.services.ai.azure.com/api/projects/example` (no trailing slash);
the client appends `/openai/v1/responses`. Configure a deployment that supports
Responses, strict JSON Schema output through `text.format`, `store=false`,
`max_output_tokens` and the configured `temperature`. Keep `model` and
`model_version` aligned with that deployment; its alias, model name or
model-version name must match the returned model identity.

`seed` must be omitted or null; a non-null value is rejected before
authentication or a request. Omitted or null `seed` is not sent. Settings such as
`messages`, `response_format` and `max_tokens` are not selector configuration
fields; use the documented settings above. Unsupported deployment parameters
or HTTP errors fail the request; they are not silently removed or retried.
The response must be completed and identify the configured deployment/model
or model-version alias. Selection JSON must match the strict schema and stay
within the permitted shortlist. Incomplete, refused or malformed output,
including mixed refusal/text output, fails closed. The selector supports only
Responses and does not fall back to another inference protocol. Static/BM25
selection does not require model configuration. Verify deployment support
before enabling model mode; configuring the selector does not provision or
change a deployment.

## Public and private material

Keep public documentation focused on architecture, contracts, integration,
setup and catalog configuration instructions. Store task reports, promotion
assessments, private catalog bundles and operational evidence outside the
checkout or under ignored `.artifacts/`. Do not add them under `docs/changes/`.
The ignore rules are guardrails, not a secret scanner.

The included GitHub workflow runs offline validation on pushes and pull
requests; it does not deploy services. Deployment, real approval integration
and independent verification remain operator-owned work.
