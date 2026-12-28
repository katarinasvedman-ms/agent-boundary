"""Offline, explicit identity migration; never rewrites approvals or deployed pins."""

import argparse
import copy
import json
import re
from collections import defaultdict
from pathlib import Path

from adapters.core.identity import binding_key, reference, reference_key, tool_name
from tools.common import ROOT
from tools.validate_catalog import validate


def source_key(value):
    if isinstance(value, (tuple, list)) and len(value) == 3:
        value = dict(zip(("id", "scope", "version"), value, strict=True))
    if not isinstance(value, dict) or set(value) != {"id", "scope", "version"}:
        raise ValueError("Migration sources require exact id, scope and version")
    key = tuple(value[field] for field in ("id", "scope", "version"))
    if not all(isinstance(item, str) and item for item in key):
        raise ValueError("Invalid migration source reference")
    if (
        not re.fullmatch(r"[a-z][a-z0-9._-]*", key[0])
        or not re.fullmatch(r"[a-z][a-z0-9-]*", key[1])
        or not re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?", key[2])
    ):
        raise ValueError("Invalid legacy identity fields")
    return key


def migration_index(plan):
    if not isinstance(plan, list):
        raise ValueError("Migration plan must be an array of explicit from/to references")
    mapping, targets = {}, set()
    for row in plan:
        if (
            not isinstance(row, dict)
            or not {"from", "to"} <= row.keys()
            or (set(row) - {"from", "to", "protocol"})
        ):
            raise ValueError("Migration records allow only from, to and optional protocol")
        old, new = source_key(row["from"]), reference_key(row["to"])
        if old in mapping or new in targets:
            raise ValueError("Duplicate source or colliding migration target")
        if old[1:] != new[1:]:
            raise ValueError("Identity migration must not change scope or version")
        mapping[old], targets = row, targets | {new}
    return mapping


def migrate_reference(value, plan):
    """Translate a persisted reference only against a complete explicit map."""
    mapping = migration_index(plan)
    if isinstance(value, str):
        matches = [row for key, row in mapping.items() if key[0] == value]
    else:
        row = mapping.get(source_key(value))
        matches = [row] if row is not None else []
    if len(matches) != 1:
        raise ValueError("Unknown or ambiguous legacy reference; supply its exact source key")
    return reference(reference_key(matches[0]["to"]))


def migrate(catalog, bindings, plan, *, project_tiers=None):
    mapping = migration_index(plan)
    if not isinstance(catalog, list) or not isinstance(bindings, dict):
        raise ValueError("Expected a catalog array and a bindings object")
    sources, groups = {}, defaultdict(list)
    for entry in catalog:
        key = source_key({field: entry[field] for field in ("id", "scope", "version")})
        if key in sources:
            raise ValueError("Duplicate legacy catalog key")
        sources[key] = entry
        groups[key[0]].append(key)
    if sources.keys() != mapping.keys():
        raise ValueError("Plan must cover exactly every source catalog key")
    known_bindings = set(groups) | {"|".join(key) for key in sources}
    if set(bindings) - known_bindings:
        raise ValueError("Binding has no corresponding source catalog entry")
    if any(name in bindings and len(keys) != 1 for name, keys in groups.items()):
        raise ValueError("Ambiguous ID-only legacy binding")

    def rewrite_id(name):
        targets = {mapping[key]["to"]["id"] for key in groups.get(name, [])}
        if len(targets) != 1:
            raise ValueError("Unknown or ambiguous legacy dependency/replacement")
        return targets.pop()

    migrated, pins = [], {}
    for key, entry in sources.items():
        if entry.get("approval_scope") == "production":
            raise ValueError("Production approvals require independent re-review, not translation")
        row, target = mapping[key], copy.deepcopy(entry)
        target.update(row["to"])
        target["domain"] = target["id"].split(".")[0]
        if entry["operation"] != target["id"].split(".")[-1]:
            raise ValueError("Migration must preserve the operation")
        if entry["type"] != "skill":
            target["invocation"]["tool"] = tool_name(target["id"])
        if entry["protocol"] == "handoff":
            if row.get("protocol") not in {"deeplink", "human"}:
                raise ValueError("Legacy handoff requires an explicit reviewed protocol choice")
            target["protocol"] = target["invocation"]["adapter"] = row["protocol"]
        elif "protocol" in row:
            raise ValueError("Protocol changes are limited to the ambiguous legacy handoff")
        if "requires" in target:
            target["requires"] = [rewrite_id(name) for name in target["requires"]]
        if "superseded_by" in target:
            target["superseded_by"] = rewrite_id(target["superseded_by"])
        exact, legacy = bindings.get("|".join(key)), bindings.get(key[0])
        if exact is not None and legacy is not None and exact != legacy:
            raise ValueError("Conflicting legacy binding representations")
        pin = exact if exact is not None else legacy
        if pin is not None:
            pins[binding_key(target)] = copy.deepcopy(pin)
        migrated.append(target)
    schema = json.loads((ROOT / "contracts" / "capability.schema.json").read_text())
    errors = validate(migrated, schema, pins, project_tiers=project_tiers)
    if errors:
        raise ValueError("Migrated catalog is invalid:\n" + "\n".join(errors))
    return migrated, pins


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("catalog", "bindings", "mapping", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--project-tiers", type=Path)
    args = parser.parse_args()
    try:
        catalog, bindings, plan = (
            json.loads(path.read_text(encoding="utf-8"))
            for path in (args.catalog, args.bindings, args.mapping)
        )
        tiers = (
            json.loads(args.project_tiers.read_text(encoding="utf-8"))
            if args.project_tiers
            else None
        )
        entries, pins = migrate(catalog, bindings, plan, project_tiers=tiers)
        bundle = {
            "contract_version": 2,
            "requires_review": True,
            "catalog": entries,
            "bindings": pins,
            "reference_map": plan,
        }
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(bundle, stream, indent=2)
            stream.write("\n")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Migration rejected: {error}\n")


if __name__ == "__main__":
    main()
