# Agent Boundary Toolbox integration

Toolbox integration connects the Capability Registry component to pinned
capability members. Agent Boundary provides governed capability discovery
and execution for AI agents; a Toolbox catalog alone is not enforcement.

## Explicit pins

Bindings contain a Foundry project endpoint, Toolbox name, numeric version
and trust tier. Skill bindings also contain a member version; tool bindings
contain the exact service-advertised tool name. Changing a Toolbox default
must not silently update a pinned consumer.

Key catalog bindings by `id|scope|version`. Logical capability names and
derived `invocation.tool` names are not deployed member names: preserve
explicit `tool_name`, `skill_name` and resource URI pins when re-keying.
Organize projects by trust tier, Toolboxes by domain and AI Gateway
ToolServers by role, with one searchable metadata catalog and scope filters;
never create a Toolbox per country.

The shared transport validates discovery and input schemas, bounds response
sizes and rejects repeated pagination cursors. It retries safe metadata reads
for transient failures, but never automatically retries tool execution.
Keep authentication credentials outside catalog and binding files.

## Skills

Skills are MCP resources, not tool definitions. Discovery reads
`skill://index.json`; final loading uses `resources/read`.
The index is not an approval, role or organizational-scope authority.
Multi-file skills are archives that the SDK adapter materializes only when
selected. Temporary directories are removed when the provider closes.

## Search and policy

Search relevance is not authorization. Apply lifecycle, scope, trust-tier,
permissions and review filters before ranking. A metadata index cannot replace
the independent exact-call checks performed by the execution boundary.

The core MCP transport explicitly negotiates the legacy protocol supported by
its parser. Do not advertise a newer protocol merely by changing a header;
use a conforming client/server pair for your deployed protocol version.

## Trust tiers and gateway integration

Use separate projects and explicit deployment grants for different trust
tiers. The placeholder `project-tiers.json` is validation configuration,
not an Azure role assignment or network boundary.

For the gateway/verifier path, distinguish upstream identity from the
original caller whose lease is being verified. Carry reserved lease data
separately from capability inputs and remove it before input validation.
See [architecture](governance-design.md) for the execution-assertion flow.
The current gateway/verifier is a custom reference implementation. A verifier
profile does not supply or certify an alternative gateway adapter.
