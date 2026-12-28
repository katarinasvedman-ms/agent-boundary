from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from adapters.core import Registry, RegistryError
from adapters.core.identity import binding_key, capability_key
from adapters.maf.invoker import integrate


@pytest.mark.parametrize("change", [None, "scope", "version", "unknown", "invocation"])
async def test_maf_adapter_uses_the_selected_composite_key_and_immutable_wire_name(
    imported_catalog, binding, transport, change
):
    base = next(row for row in imported_catalog if row["id"] == "operations.build-status.read")
    scoped = {**base, "scope": "se"}
    rows = [base, scoped]
    pin = {**binding, "tool_name": "server___legacy_build_status"}
    tool = {"name": pin["tool_name"], "inputSchema": scoped["inputs"]}
    transport.list_tools = AsyncMock(return_value={pin["tool_name"]: tool})
    audit, fallback, invoked = [], [], []
    registry = Registry(rows, {binding_key(row): pin for row in rows}, transport, audit.append)

    class Invoker:
        user = {"id": "caller"}
        trace_id = "task"

        async def dispatch(self, *_):
            fallback.append(True)

    async def call_tool(**kwargs):
        invoked.append(kwargs)
        return "completed"

    invoker = integrate(
        Invoker,
        registry,
        candidates=[capability_key(scoped)],
        rationale="selected metadata",
        call_tool=call_tool,
    )()
    entry = SimpleNamespace(
        id=scoped["id"],
        scope="se",
        version=scoped["version"],
        protocol="mcp",
        domain=scoped["domain"],
        type="knowledge",
        invocation=scoped["invocation"],
        input_schema=scoped["inputs"],
        required_permissions=scoped["permissions"],
        approval_required=scoped["approval_required"],
    )
    if change == "scope":
        entry.scope = "global"
    elif change == "version":
        entry.version = "9.0.0"
    elif change == "unknown":
        entry.id = "operations.unknown.read"
    elif change == "invocation":
        entry.invocation = {"adapter": "mcp", "tool": "other"}
    if change:
        with pytest.raises(RegistryError):
            await invoker.dispatch(entry, {"build_id": "BUILD-1"}, None)
        assert not invoked
    else:
        assert await invoker.dispatch(entry, {"build_id": "BUILD-1"}, None) == "completed"
        assert invoked[0]["tool"] == pin["tool_name"]
        assert audit[-1]["scope"] == "se"
    assert not fallback
