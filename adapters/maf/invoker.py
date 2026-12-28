from __future__ import annotations

from adapters.core import RegistryError
from adapters.core.identity import capability_key


def integrate(invoker_type, registry, *, candidates, rationale, call_tool):
    """Override only MCP dispatch beneath the existing Invoker's policy envelope."""

    class CoreInvoker(invoker_type):
        async def dispatch(self, entry, inputs, approval_id):
            if entry.protocol != "mcp":
                return await super().dispatch(entry, inputs, approval_id)
            selected = registry.lookup(
                entry.id, scope=getattr(entry, "scope", "global"), version=entry.version
            )

            async def invoke(contract, binding):
                if (
                    contract["invocation"] != entry.invocation
                    or contract["inputs"] != entry.input_schema
                    or contract["permissions"] != entry.required_permissions
                    or contract["approval_required"] != entry.approval_required
                    or contract["version"] != entry.version
                    or contract["scope"] != getattr(entry, "scope", "global")
                    or contract["domain"] != entry.domain
                    or contract["operation"]
                    != {"action": "write", "handoff": "handoff"}.get(entry.type, "read")
                ):
                    raise RegistryError("Runtime policy differs from pinned contract")
                return await call_tool(
                    binding=binding,
                    tool=binding.get("tool_name", entry.invocation["tool"]),
                    inputs=inputs,
                    identity=self.user,
                    approval_id=approval_id,
                    trace_id=self.trace_id,
                )

            return await registry.execute(
                candidates, capability_key(selected), self.user["id"], rationale, invoke
            )

    return CoreInvoker
