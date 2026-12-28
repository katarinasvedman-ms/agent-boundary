"""Offline walkthrough of the existing policy, middleware and lease boundary."""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
from dataclasses import replace
from types import SimpleNamespace

import httpx
from agent_framework import FunctionInvocationContext, MiddlewareFailure
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import Prehashed
from fastapi import HTTPException

from governance.lease import LeaseError
from governance.middleware.maf import LeaseMiddleware, lease_headers
from governance.runtime import Runtime, sanitized
from tools.common import ROOT, write_json

CAPABILITY = "operations.create-ticket.write"


class LocalSigner:
    key_id = "offline-demo-key"

    def __init__(self):
        self.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    async def sign(self, digest):
        return self.private_key.sign(digest, padding.PKCS1v15(), Prehashed(hashes.SHA256()))


class LocalCredential:
    async def get_token(self, scope):
        if scope != "https://storage.azure.com/.default":
            raise RuntimeError("The offline demo must not request cloud credentials")
        return SimpleNamespace(token="synthetic-local-token")

    async def close(self):
        pass


async def demonstrate(config=None, *, scenario="suite", approver=None):
    consumed, audit, executions = set(), [], []

    def local_transport(request):
        if request.method != "POST" or str(request.url) != "https://offline.invalid/replay":
            raise RuntimeError("The offline demo must not contact external services")
        row = json.loads(request.content)
        key = (row["PartitionKey"], row["RowKey"])
        if key in consumed:
            return httpx.Response(409)
        consumed.add(key)
        return httpx.Response(201)

    if config is None:
        config = {
            "callers": {
                "demo-agent": {
                    "permissions": ["operations.write"],
                    "scopes": ["global"],
                    "risk_tiers": ["general"],
                }
            }
        }
    config = copy.deepcopy(config)
    config.update(key_id=LocalSigner.key_id, table_url="https://offline.invalid/replay")
    client = httpx.AsyncClient(transport=httpx.MockTransport(local_transport))
    runtime = Runtime(config, LocalCredential(), client)
    signer = LocalSigner()
    runtime.public_key = signer.private_key.public_key()
    middleware = LeaseMiddleware(
        runtime.policy,
        signer,
        runtime.entries,
        runtime.bindings,
        lambda event: audit.append(sanitized({"service": "offline-middleware", **event})),
        require_lease=True,
    )
    results, accepted = [], None

    async def dispatch(token, call):
        record = {
            "service": "offline-verifier",
            "capability_id": call.entry["id"],
            "scope": call.entry["scope"],
            "version": call.entry["version"],
            "identity": call.identity,
            "task_id": call.task_id,
            "accepted": False,
            "request_headers": {
                "Authorization": "Bearer synthetic-local-token",
                "X-Capability-Lease": token,
            },
        }
        try:
            claims = await runtime.verify_lease(token, call, runtime.bindings[CAPABILITY])
            record.update(lease_id=claims["jti"], inputs_hash=claims["inputs_hash"])
            await runtime.consume(claims["jti"], "offline-demo", claims["exp"])
            executions.append({"title": call.inputs["title"], "status": "synthetic-success"})
            record["accepted"] = True
        except LeaseError as error:
            record.update(reason=str(error), status=403)
            raise
        finally:
            audit.append(sanitized(record))

    async def configured(label):
        nonlocal accepted
        try:
            call = runtime.call(
                {"id": CAPABILITY, "scope": "global", "version": "1.0.0"},
                {"title": "Investigate the synthetic build"},
                "demo-agent",
                "demo-task",
                approver,
            )
        except HTTPException as error:
            if error.status_code != 403:
                raise
            audit.append(
                {
                    "service": "offline-runtime",
                    "capability_id": CAPABILITY,
                    "identity": "demo-agent",
                    "decision": "deny",
                    "reason": error.detail,
                }
            )
            results.append(
                {
                    "scenario": label,
                    "decision": "deny",
                    "executed": False,
                    "lease_issued": False,
                }
            )
            return
        context = FunctionInvocationContext(
            function=SimpleNamespace(additional_properties={"capability_id": CAPABILITY}),
            arguments=call.inputs,
            kwargs={"lease_context": call},
        )

        async def invoke():
            nonlocal accepted
            token = lease_headers({})["X-Capability-Lease"]
            await dispatch(token, call)
            accepted = token, call

        try:
            await middleware.process(context, invoke)
            decision = "allow"
        except MiddlewareFailure:
            decision = audit[-1]["decision"]
            if decision not in {"deny", "require_approval"}:
                raise
        results.append(
            {
                "scenario": label,
                "decision": decision,
                "executed": decision == "allow",
                "lease_issued": bool(audit[-1]["lease_id"]),
            }
        )

    try:
        await configured("configured" if scenario == "configured" else "permitted")
        if scenario == "suite":
            if accepted is None:
                raise RuntimeError("The suite requires an initially permitted caller")
            caller = runtime.config["callers"]["demo-agent"]
            permissions, scopes = caller["permissions"], caller.get("scopes", ["global"])
            caller["permissions"] = []
            await configured("permission_denied")
            caller["permissions"], caller["scopes"] = permissions, []
            await configured("scope_denied")
            caller["scopes"] = scopes
            token, call = accepted
            unsigned, signature = token.rsplit(".", 1)
            tampered = unsigned + "." + ("A" if signature[0] != "A" else "B") + signature[1:]
            for label, modified, submitted in (
                (
                    "modified_inputs_denied",
                    replace(call, inputs={"title": "A modified title"}),
                    token,
                ),
                (
                    "wrong_scope_lease_denied",
                    replace(call, entry={**call.entry, "scope": "se"}),
                    token,
                ),
                ("modified_lease_denied", call, tampered),
                ("replay_denied", call, token),
            ):
                try:
                    await dispatch(submitted, modified)
                except LeaseError as error:
                    if (label == "replay_denied") != (str(error) == "Lease already consumed"):
                        raise
                    results.append(
                        {
                            "scenario": label,
                            "decision": "deny",
                            "executed": False,
                            "lease_issued": False,
                        }
                    )
                else:
                    raise RuntimeError(f"Expected denial did not prevent execution: {label}")
            if len(executions) != 1 or len(results) != 7:
                raise RuntimeError("The walkthrough did not enforce all expected boundaries")
        return {
            "scenarios": results,
            "backend_executions": len(executions),
            "offline": True,
            "audit": audit,
        }
    finally:
        await runtime.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=str, help="Trusted local Runtime configuration JSON")
    parser.add_argument("--scenario", choices=("suite", "configured"), default="suite")
    parser.add_argument("--expect", choices=("allow", "deny", "require_approval"))
    parser.add_argument("--approver", help="Synthetic trusted approver for this local example only")
    parser.add_argument("--output", help="Save redacted local evidence as JSON")
    args = parser.parse_args()
    if args.expect and args.scenario != "configured":
        parser.error("--expect requires --scenario configured")
    config = json.loads((ROOT / args.config).read_text()) if args.config else None
    result = asyncio.run(demonstrate(config, scenario=args.scenario, approver=args.approver))
    if args.output:
        write_json(args.output, result)
    print(json.dumps(result, indent=2))
    if args.expect and result["scenarios"][0]["decision"] != args.expect:
        parser.exit(1, "Configured outcome did not match --expect\n")


if __name__ == "__main__":
    main()
