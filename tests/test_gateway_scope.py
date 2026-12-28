import copy
import json

import httpx
import pytest

pytest.importorskip("agent_framework")
pytest.importorskip("rfc8785")

from consumer import app as consumer  # noqa: E402
from gateway import app as gateway  # noqa: E402
from governance.lease import issue  # noqa: E402
from tests.test_governance_gateway import boundary as boundary  # noqa: E402, F401


async def test_provider_view_preserves_exact_call_replay_and_scope_checks(boundary, monkeypatch):
    runtime = boundary.runtime
    runtime.config.update(trusted_upstreams=["ai-gateway"], consumer_url="http://consumer")
    capability = "operations.create-ticket.write"
    for service in (runtime, boundary.mock):
        service.entries[capability]["scope"] = "se"
    inputs = {"title": "Scoped example ticket"}
    with pytest.raises(Exception, match="scope"):
        runtime.call(capability, inputs, "release", "task", "example")
    runtime.config["callers"]["release"]["scopes"] = ["global", "se"]
    call = runtime.call(capability, inputs, "release", "task", "example")
    binding = runtime.bindings[capability]
    lease, _ = await issue(call, binding, boundary.signer)
    consumer.app.state.runtime = runtime
    monkeypatch.setattr(consumer, "KeyVaultSigner", lambda *_: boundary.signer)
    original = runtime.client
    runtime.client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=consumer.app), base_url="http://consumer"
    )
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=gateway.app), base_url="http://gateway"
        ) as client:

            async def invoke(arguments):
                return await client.post(
                    "/provider/mcp/general",
                    headers={"Authorization": "Bearer " + boundary.access("ai-gateway")},
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "params": {
                            "name": binding["tool_name"],
                            "arguments": {**arguments, "_capability_lease": lease},
                        },
                    },
                )

            assert (await invoke({"title": "Changed ticket"})).status_code == 403
            assert not boundary.calls
            assert (await invoke(inputs)).status_code == 200
            assert (await invoke(inputs)).status_code == 403
            assert boundary.calls == [inputs]
            runtime.config["callers"]["release"]["scopes"] = ["global"]
            with pytest.raises(Exception, match="scope"):
                runtime.call(capability, inputs, "release", "task", "example")
    finally:
        await runtime.client.aclose()
        await original.aclose()


def test_reference_runtime_requires_an_unambiguous_scoped_version_view(
    boundary, tmp_path, imported_catalog
):
    from fastapi import HTTPException

    from adapters.core.identity import binding_key, capability_key, reference
    from governance.runtime import Runtime

    base = next(row for row in imported_catalog if row["id"] == "operations.build-status.read")
    rows = [base, {**base, "scope": "se"}, {**base, "version": "2.0.0"}]
    catalog, bindings = tmp_path / "catalog.json", tmp_path / "bindings.json"
    catalog.write_text(json.dumps(rows))
    pin = boundary.runtime.bindings[base["id"]]
    bindings.write_text(json.dumps({binding_key(row): pin for row in rows}))
    config = {
        **copy.deepcopy(boundary.runtime.config),
        "catalog_path": str(catalog),
        "bindings_path": str(bindings),
    }

    def create():
        return Runtime(config, boundary.runtime.credential, boundary.runtime.client)

    with pytest.raises(ValueError, match="Ambiguous"):
        create()
    config["scopes"] = ["se"]
    runtime = create()
    selected = reference(capability_key(rows[1]))
    with pytest.raises(HTTPException, match="scope"):
        runtime.call(selected, {"build_id": "BUILD-1"}, "release", "task", None)
    config["callers"]["release"]["scopes"] = ["se"]
    assert (
        runtime.call(selected, {"build_id": "BUILD-1"}, "release", "task", None).entry["scope"]
        == "se"
    )
    with pytest.raises(HTTPException, match="scope/version"):
        runtime.call(base["id"], {}, "release", "task", None, scope="global")
    config["scopes"] = ["global"]
    config["capability_versions"] = {base["id"]: "2.0.0"}
    assert create().entries[base["id"]]["version"] == "2.0.0"
    catalog.write_text(json.dumps([*rows, rows[1]]))
    with pytest.raises(ValueError, match="Duplicate"):
        create()


async def test_profile_rejects_cross_scope_reuse_even_with_the_same_id_version_and_pin(boundary):
    runtime = boundary.runtime
    runtime.config["trusted_upstreams"] = ["ai-gateway"]
    capability = "operations.build-status.read"
    call = runtime.call(capability, {"build_id": "BUILD-1"}, "release", "task", None)
    pin = runtime.bindings[capability]
    lease, _ = await issue(call, pin, boundary.signer)
    for service in (runtime, boundary.mock):
        service.entries[capability]["scope"] = "se"
        service.config["callers"]["release"]["scopes"] = ["global", "se"]
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=gateway.app), base_url="http://gateway"
    ) as client:
        response = await client.post(
            "/provider/mcp/general",
            headers={"Authorization": "Bearer " + boundary.access("ai-gateway")},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": pin["tool_name"],
                    "arguments": {**call.inputs, "_capability_lease": lease},
                },
            },
        )
    assert response.status_code == 403 and not boundary.calls


@pytest.mark.parametrize("metadata", [False, True])
@pytest.mark.parametrize("selectors", [{"scope": "se"}, {"version": "2.0.0"}])
async def test_consumer_never_discards_explicit_scope_or_version_selectors(
    boundary, monkeypatch, metadata, selectors
):
    consumer.app.state.runtime = boundary.runtime
    monkeypatch.setattr(consumer, "KeyVaultSigner", lambda *_: boundary.signer)
    message = {
        "capability_id": "operations.build-status.read",
        "arguments": {"build_id": "BUILD-1"},
        **selectors,
    }
    if metadata:
        message["arguments"] = json.dumps(message["arguments"])
        message = {"metadata": message}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=consumer.app), base_url="http://consumer"
    ) as client:
        response = await client.post(
            "/provider/leases",
            headers={"Authorization": "Bearer " + boundary.access("release")},
            json=message,
        )
    assert response.status_code == 403 and not boundary.calls
