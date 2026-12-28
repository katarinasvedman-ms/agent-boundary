import copy
import json

import pytest

from adapters.core import Registry, RegistryError
from adapters.core.identity import binding_key, capability_key, reference
from selection import SelectionError
from selection.retrieval import choose
from tools.common import ROOT
from tools.migrate_catalog import migrate, migrate_reference
from tools.validate_catalog import inspect_catalog

SCHEMA = json.loads((ROOT / "contracts" / "capability.schema.json").read_text())


@pytest.fixture
def legacy(imported_catalog):
    plan = json.loads((ROOT / "catalog" / "example-id-migration.json").read_text())
    current = {row["id"]: row for row in imported_catalog}
    pins = json.loads((ROOT / "catalog" / "bindings.json").read_text())
    catalog, bindings = [], {}
    for row in plan:
        entry = copy.deepcopy(current[row["to"]["id"]])
        pin = pins.get(binding_key(entry))
        entry.update(row["from"])
        if "protocol" in row:
            entry["protocol"] = entry["invocation"]["adapter"] = "handoff"
        catalog.append(entry)
        if pin is not None:
            bindings[entry["id"]] = pin
    return catalog, bindings, plan


def test_explicit_migration_preserves_backend_pins_and_does_not_invent_approvals(legacy):
    catalog, bindings, plan = legacy
    before = copy.deepcopy((catalog, bindings, plan))
    migrated, pins = migrate(catalog, bindings, plan)
    for source, target in zip(catalog, migrated, strict=True):
        for field in (
            "scope",
            "version",
            "permissions",
            "risk_tier",
            "approval_required",
            "status",
            "reviewer",
            "approved_at",
            "approval_scope",
            "inputs",
        ):
            assert source[field] == target[field]
        if source["id"] in bindings:
            assert pins[binding_key(target)] == bindings[source["id"]]
        if source["type"] == "skill":
            assert target["invocation"] == source["invocation"]
        assert migrate_reference(source["id"], plan) == {
            field: target[field] for field in ("id", "scope", "version")
        }
    assert (catalog, bindings, plan) == before


@pytest.mark.parametrize(
    "change,reason",
    [
        ("incomplete", "exactly every"),
        ("duplicate", "Duplicate source"),
        ("collision", "colliding"),
        ("scope", "must not change"),
        ("version", "must not change"),
        ("operation", "preserve the operation"),
        ("handoff", "explicit reviewed protocol"),
        ("approval", "Production approvals"),
        ("binding", "Conflicting legacy binding"),
        ("stale_binding", "no corresponding"),
    ],
)
def test_migration_fails_closed_instead_of_guessing(legacy, change, reason):
    catalog, bindings, plan = legacy
    if change == "incomplete":
        plan.pop()
    elif change == "duplicate":
        plan.append(copy.deepcopy(plan[0]))
    elif change == "collision":
        plan[1]["to"] = copy.deepcopy(plan[0]["to"])
    elif change in {"scope", "version"}:
        plan[0]["to"][change] = "se" if change == "scope" else "2.0.0"
    elif change == "operation":
        plan[0]["to"]["id"] = "engineering.dotnet-development.write"
    elif change == "handoff":
        next(row for row in plan if "protocol" in row).pop("protocol")
    elif change == "approval":
        catalog[0]["approval_scope"] = "production"
    elif change == "binding":
        key = "|".join(catalog[0][field] for field in ("id", "scope", "version"))
        bindings[key] = {**bindings[catalog[0]["id"]], "version": "2"}
    else:
        bindings["unknown"] = {}
    with pytest.raises(ValueError, match=reason):
        migrate(catalog, bindings, plan)


def test_legacy_references_and_bindings_require_disambiguation(legacy):
    catalog, bindings, plan = legacy
    other, mapping = copy.deepcopy(catalog[0]), copy.deepcopy(plan[0])
    other["scope"] = mapping["from"]["scope"] = mapping["to"]["scope"] = "se"
    catalog.append(other)
    plan.append(mapping)
    with pytest.raises(ValueError, match="ambiguous legacy reference"):
        migrate_reference(catalog[0]["id"], plan)
    assert migrate_reference(mapping["from"], plan) == mapping["to"]
    with pytest.raises(ValueError, match="Ambiguous ID-only"):
        migrate(catalog, bindings, plan)
    pin = bindings.pop(catalog[0]["id"])
    for entry in (catalog[0], other):
        bindings["|".join(entry[field] for field in ("id", "scope", "version"))] = pin
    assert len(migrate(catalog, bindings, plan)[0]) == len(catalog)


async def test_registry_round_trips_complete_references_and_never_uses_another_variant(
    imported_catalog, binding, transport
):
    base = imported_catalog[0]
    scoped = {**base, "scope": "se"}
    newer = {**base, "version": "2.0.0"}
    entries = [base, scoped, newer]
    audit, invoked = [], []
    registry = Registry(
        entries, {binding_key(entry): binding for entry in entries}, transport, audit.append
    )
    with pytest.raises(RegistryError, match="Ambiguous"):
        registry.lookup(base["id"])
    with pytest.raises(RegistryError, match="Ambiguous ID-only"):
        Registry(entries, {base["id"]: binding}, transport, audit.append)
    for entry in entries:
        key = capability_key(entry)
        for value in (key, json.loads(json.dumps(key)), reference(key)):
            assert registry.lookup(value) == entry
    with pytest.raises(RegistryError, match="Conflicting"):
        registry.lookup(reference(capability_key(scoped)), scope="global")
    with pytest.raises(RegistryError, match="not selected"):
        await registry.execute(
            [reference(capability_key(base))],
            reference(capability_key(scoped)),
            "caller",
            "metadata",
            lambda *_: invoked.append(True),
        )
    assert not invoked and not transport.calls
    assert audit[-1]["capability"] == reference(capability_key(scoped))
    assert registry.lookup(base["id"], scope="global", version="2.0.0") == newer
    with pytest.raises(RegistryError, match="Unknown"):
        registry.lookup("dotnet-development")
    snapshot = registry.list()
    snapshot[0]["description"] = "Mutated external copy"
    assert registry.list()[0]["description"] != snapshot[0]["description"]


@pytest.mark.parametrize("mode", ["static", "bm25", "model"])
async def test_all_selection_modes_emit_resolvable_scoped_references(
    imported_catalog, transport, mode
):
    base = next(row for row in imported_catalog if row["id"] == "operations.build-status.read")
    scoped = {**base, "scope": "se", "version": "2.0.0"}
    rows = [base, scoped]
    context = {"goal": "Get build status", "permissions": [], "scopes": ["se"]}

    async def model(_context, candidates, **_kwargs):
        assert candidates[0]["scope"] == "se" and candidates[0]["version"] == "2.0.0"
        return {"ids": [base["id"]], "reason": "Exact authorized metadata"}

    result = await choose(context, rows, {}, mode=mode, model=model)
    serialized = json.loads(json.dumps(result))
    expected = reference(capability_key(scoped))
    assert serialized["references"] == [expected]
    assert serialized["keys"] == [list(capability_key(scoped))]
    assert Registry(rows, {}, transport, lambda _: None).filter(serialized["references"]) == [
        scoped
    ]
    if mode != "static":
        assert result["shortlist"][0]["reference"] == expected


@pytest.mark.parametrize("mode", ["bm25", "model"])
async def test_ambiguous_model_shortlists_fail_before_a_model_call(imported_catalog, mode):
    entry = imported_catalog[0]
    calls = []

    async def model(*_args, **_kwargs):
        calls.append(True)
        return {}

    with pytest.raises(SelectionError, match="Ambiguous"):
        await choose(
            {"goal": "dotnet", "permissions": [], "scopes": ["global", "se"]},
            [entry, {**entry, "scope": "se"}],
            {},
            mode=mode,
            model=model,
        )
    assert not calls


@pytest.mark.parametrize("mode", ["static", "bm25", "model"])
@pytest.mark.parametrize(
    "filters",
    [
        {"scopes": "global"},
        {"capability_versions": {"dotnet-development": "1.0.0"}},
        {"capability_versions": {"engineering.unknown.read": "1.0.0"}},
    ],
)
async def test_malformed_or_legacy_scope_version_context_never_reaches_a_model(
    imported_catalog, filters, mode
):
    calls = []

    async def model(*_args, **_kwargs):
        calls.append(True)
        return {}

    with pytest.raises(SelectionError):
        await choose(
            {"goal": "dotnet", "permissions": [], **filters},
            imported_catalog,
            {},
            mode=mode,
            model=model,
        )
    assert not calls


@pytest.mark.parametrize(
    "changes,code",
    [
        ({"id": "mock.create_ticket"}, "SCHEMA"),
        ({"id": "engineering.dotnet-development.write"}, "SCHEMA"),
        ({"id": "engineering.skill.read"}, "CR002"),
        ({"id": "engineering.build-v2.read"}, "CR002"),
        ({"scope": "se", "name": "SE development guidance"}, "CR002"),
        ({"examples": ["Use C#", " use c# ", "USE C#"]}, "CR008"),
        ({"examples": [" ", "x", "y"]}, "CR008"),
        ({"lifecycle": "deprecated", "superseded_by": "engineering.missing.read"}, "CR010"),
    ],
)
def test_migration_contract_rejects_legacy_and_misleading_metadata(imported_catalog, changes, code):
    entry = {**imported_catalog[0], **changes}
    assert code in {issue["code"] for issue in inspect_catalog([entry], SCHEMA)}


@pytest.mark.parametrize("change", ["unknown", "conflict", "member"])
def test_binding_lint_does_not_ignore_stale_conflicting_or_unpinned_members(
    imported_catalog, binding, change
):
    entry = imported_catalog[0]
    pins = {binding_key(entry): dict(binding)}
    if change == "unknown":
        pins["engineering.missing.read|global|1.0.0"] = binding
    elif change == "conflict":
        pins[entry["id"]] = {**binding, "version": "2"}
    else:
        del pins[binding_key(entry)]["member_version"]
    assert "BINDING" in {issue["code"] for issue in inspect_catalog([entry], SCHEMA, pins)}


def test_deprecated_version_can_reference_a_different_version_of_the_same_business_id(
    imported_catalog,
):
    base = imported_catalog[0]
    deprecated = {**base, "lifecycle": "deprecated", "superseded_by": base["id"]}
    assert "CR010" in {issue["code"] for issue in inspect_catalog([deprecated], SCHEMA)}
    newer = {**base, "version": "2.0.0"}
    assert "CR010" not in {issue["code"] for issue in inspect_catalog([deprecated, newer], SCHEMA)}


def test_migration_cli_never_overwrites_its_inputs(legacy, tmp_path):
    import subprocess
    import sys

    catalog, bindings, plan = legacy
    paths = [tmp_path / name for name in ("catalog.json", "bindings.json", "mapping.json")]
    for path, data in zip(paths, (catalog, bindings, plan), strict=True):
        path.write_text(json.dumps(data))
    before = paths[0].read_bytes()
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "tools.migrate_catalog",
            "--catalog",
            str(paths[0]),
            "--bindings",
            str(paths[1]),
            "--mapping",
            str(paths[2]),
            "--output",
            str(paths[0]),
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert result.returncode == 1 and "Migration rejected" in result.stderr
    assert paths[0].read_bytes() == before
    output = tmp_path / "bundle.json"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "tools.migrate_catalog",
            "--catalog",
            str(paths[0]),
            "--bindings",
            str(paths[1]),
            "--mapping",
            str(paths[2]),
            "--output",
            str(output),
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert result.returncode == 0, result.stderr
    bundle = json.loads(output.read_text())
    assert bundle["requires_review"] is True and bundle["contract_version"] == 2
    assert len(bundle["catalog"]) == 12 and len(bundle["bindings"]) == 10
    assert bundle["reference_map"] == plan
