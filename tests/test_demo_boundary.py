import json
import subprocess
import sys

import pytest

pytest.importorskip("agent_framework")
pytest.importorskip("rfc8785")

from tools.demo_boundary import demonstrate  # noqa: E402


async def test_walkthrough_executes_only_the_permitted_call():
    result = await demonstrate()
    assert result["backend_executions"] == 1
    assert result["offline"] is True
    assert result["scenarios"] == [
        {"scenario": "permitted", "decision": "allow", "executed": True, "lease_issued": True},
        {
            "scenario": "permission_denied",
            "decision": "deny",
            "executed": False,
            "lease_issued": False,
        },
        {"scenario": "scope_denied", "decision": "deny", "executed": False, "lease_issued": False},
        {
            "scenario": "modified_inputs_denied",
            "decision": "deny",
            "executed": False,
            "lease_issued": False,
        },
        {
            "scenario": "wrong_scope_lease_denied",
            "decision": "deny",
            "executed": False,
            "lease_issued": False,
        },
        {
            "scenario": "modified_lease_denied",
            "decision": "deny",
            "executed": False,
            "lease_issued": False,
        },
        {"scenario": "replay_denied", "decision": "deny", "executed": False, "lease_issued": False},
    ]


def test_documented_command_outputs_results_without_credentials():
    command = subprocess.run(
        [sys.executable, "-m", "tools.demo_boundary"],
        check=True,
        capture_output=True,
        text=True,
    )
    result = json.loads(command.stdout)
    assert result["backend_executions"] == 1
    assert "synthetic-local-token" not in command.stdout
    assert "BEGIN PRIVATE KEY" not in command.stdout
    verifier = next(row for row in result["audit"] if row["service"] == "offline-verifier")
    assert verifier["request_headers"] == {
        "Authorization": "[REDACTED]",
        "X-Capability-Lease": "[REDACTED]",
    }


@pytest.mark.parametrize("scopes,permissions", [([], ["operations.write"]), (["global"], [])])
async def test_configured_caller_revocation_prevents_execution(scopes, permissions):
    result = await demonstrate(
        {
            "callers": {
                "demo-agent": {
                    "permissions": permissions,
                    "scopes": scopes,
                    "risk_tiers": ["general"],
                }
            }
        },
        scenario="configured",
    )
    assert result["backend_executions"] == 0
    assert result["scenarios"][0]["decision"] == "deny"
    assert result["scenarios"][0]["lease_issued"] is False


async def test_configured_approval_requirement_uses_real_policy(tmp_path, imported_catalog):
    for entry in imported_catalog:
        if entry["id"] == "operations.create-ticket.write":
            entry["approval_required"] = True
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps(imported_catalog), encoding="utf-8")
    config = {
        "catalog_path": str(catalog),
        "callers": {
            "demo-agent": {
                "permissions": ["operations.write"],
                "scopes": ["global"],
                "risk_tiers": ["general"],
            }
        },
    }
    pending = await demonstrate(config, scenario="configured")
    assert pending["backend_executions"] == 0
    assert pending["scenarios"][0]["decision"] == "require_approval"
    approved = await demonstrate(config, scenario="configured", approver="synthetic-reviewer")
    assert approved["backend_executions"] == 1
    assert approved["scenarios"][0]["lease_issued"] is True
