"""Runtime-independent, explicit capability references."""

import re
from collections.abc import Mapping

CapabilityKey = tuple[str, str, str]
ID_PATTERN = r"[a-z][a-z0-9]*\.[a-z][a-z0-9-]*\.(?:read|write|handoff)"


def capability_key(entry: Mapping) -> CapabilityKey:
    key = entry["id"], entry["scope"], entry["version"]
    if (
        not all(isinstance(value, str) for value in key)
        or not re.fullmatch(ID_PATTERN, key[0])
        or not re.fullmatch(r"[a-z][a-z0-9-]*", key[1])
        or not re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?", key[2])
    ):
        raise ValueError("Invalid capability (id, scope, version); migrate legacy references")
    return key


def reference(key: CapabilityKey) -> dict:
    row = dict(zip(("id", "scope", "version"), key, strict=True))
    capability_key(row)
    return row


def reference_key(value) -> CapabilityKey:
    if isinstance(value, Mapping) and set(value) == {"id", "scope", "version"}:
        return capability_key(value)
    if isinstance(value, (list, tuple)) and len(value) == 3:
        return capability_key(dict(zip(("id", "scope", "version"), value, strict=True)))
    raise ValueError("Use a complete capability reference with id, scope and version")


def binding_key(entry: Mapping) -> str:
    return "|".join(capability_key(entry))


def tool_name(capability_id: str) -> str:
    return capability_id.replace(".", "_")


def binding_for(bindings: Mapping, entry: Mapping) -> dict | None:
    exact, legacy = bindings.get(binding_key(entry)), bindings.get(entry["id"])
    if exact is not None and legacy is not None and exact != legacy:
        raise ValueError("Conflicting composite and ID-only bindings")
    return exact if exact is not None else legacy


def scopes_for(context: Mapping) -> frozenset[str]:
    scopes = context.get("scopes", ["global"])
    if not isinstance(scopes, (list, tuple, set, frozenset)) or any(
        not isinstance(scope, str) or not re.fullmatch(r"[a-z][a-z0-9-]*", scope)
        for scope in scopes
    ):
        raise ValueError("Trusted scopes must be an explicit collection of scope tokens")
    return frozenset(scopes)


def view_filters(catalog: list[dict], context: Mapping):
    scopes, versions = scopes_for(context), context.get("capability_versions", {})
    if not isinstance(versions, dict) or any(
        not isinstance(name, str)
        or not re.fullmatch(ID_PATTERN, name)
        or not isinstance(version, str)
        or not re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?", version)
        for name, version in versions.items()
    ):
        raise ValueError("Use canonical IDs and explicit versions in capability_versions")
    keys, names = set(), set()
    for entry in catalog:
        key = capability_key(entry)
        if key in keys:
            raise ValueError(f"Duplicate catalog key: {key}")
        keys.add(key)
        names.add(entry["id"])
    if not versions.keys() <= names:
        raise ValueError("Unknown capability_versions reference; migrate the selector explicitly")
    return scopes, versions


def visible_index(catalog: list[dict], context: dict) -> dict[str, dict]:
    """A reference runtime view must select one explicit variant per ID."""
    scopes, versions = view_filters(catalog, context)
    entries = {}
    for entry in catalog:
        if entry["scope"] not in scopes:
            continue
        if entry["id"] in versions and entry["version"] != versions[entry["id"]]:
            continue
        if entry["id"] in entries:
            raise ValueError(f"Ambiguous capability scope/version: {entry['id']}")
        entries[entry["id"]] = entry
    return entries
