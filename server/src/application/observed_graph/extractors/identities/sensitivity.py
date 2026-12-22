"""Terraform / OpenTofu v4 `sensitive_attributes` path matching and safe attribute walking."""

import json
from collections.abc import Iterator
from typing import Any


def _decode_index_value(raw: Any) -> tuple[bool, Any]:
    """Decode Terraform v4 `index` step values (raw scalars or typed `{"type": ..., "value": ...}` dicts)."""
    if isinstance(raw, str):
        return True, raw
    if isinstance(raw, int) and not isinstance(raw, bool):
        return True, raw
    if isinstance(raw, dict):
        vtype = raw.get("type")
        val = raw.get("value")
        if vtype == "string" and isinstance(val, str):
            return True, val
        if vtype == "number":
            if isinstance(val, int) and not isinstance(val, bool):
                return True, val
            if isinstance(val, str):
                try:
                    return True, int(val)
                except ValueError:
                    return False, None
    return False, None


def _parse_sensitive_paths(instance: dict[str, Any]) -> tuple[bool, list[tuple[Any, ...]]]:
    """Parse Terraform v4 `sensitive_attributes` into (whole_instance_sensitive, path_tuples).

    Each path step is `{"type": "get_attr", "value": "<name>"}` or `{"type": "index", "value": <k>}`.
    An empty path `[]` marks the entire instance as sensitive. Malformed or unknown steps fail closed
    by marking the decoded prefix (or the entire instance if no prefix was decoded) as sensitive.
    """
    raw_paths = instance.get("sensitive_attributes") or []
    paths: list[tuple[Any, ...]] = []
    for path in raw_paths:
        if not isinstance(path, list):
            return True, []
        if len(path) == 0:
            return True, []
        steps: list[Any] = []
        for step in path:
            if not isinstance(step, dict):
                break
            stype = step.get("type")
            if stype == "get_attr":
                val = step.get("value")
                if not isinstance(val, str):
                    break
                steps.append(val)
            elif stype == "index":
                ok, key = _decode_index_value(step.get("value"))
                if not ok:
                    break
                steps.append(key)
            else:
                # Unknown step shape: conservatively treat decoded prefix up to here as sensitive
                break
        if steps:
            paths.append(tuple(steps))
        else:
            # No usable prefix could be decoded from a sensitive path: fail closed on the whole instance
            return True, []
    return False, paths


def _is_path_sensitive(current: tuple[Any, ...], sensitive_paths: list[tuple[Any, ...]]) -> bool:
    for sp in sensitive_paths:
        if len(sp) <= len(current) and current[: len(sp)] == sp:
            return True
    return False


def is_top_level_attr_sensitive(instance: dict[str, Any], attr_name: str) -> bool:
    """Return True if the whole instance or top-level attribute `attr_name` is marked sensitive."""
    whole, paths = _parse_sensitive_paths(instance)
    if whole:
        return True
    return _is_path_sensitive((attr_name,), paths)


def _iter_json_strings(val: Any) -> Iterator[str]:
    if isinstance(val, str):
        yield val
    elif isinstance(val, dict):
        for v in val.values():
            yield from _iter_json_strings(v)
    elif isinstance(val, list):
        for item in val:
            yield from _iter_json_strings(item)


def iter_non_sensitive_strings(
    instance: dict[str, Any],
    *,
    exclude_top_level: frozenset[str] = frozenset(),
    parse_json_strings: bool = True,
) -> Iterator[str]:
    """Yield every non-sensitive string leaf from `instance['attributes']`.

    Respects Terraform v4 `sensitive_attributes` (both whole-instance and nested attribute/index
    paths). When `parse_json_strings=True`, JSON-encoded objects/arrays (e.g. IAM policy documents)
    are parsed structurally so exact string leaves inside them are yielded without regex scraping.
    """
    whole, sensitive_paths = _parse_sensitive_paths(instance)
    if whole:
        return
    attrs = instance.get("attributes")
    if not isinstance(attrs, dict):
        return

    def _walk(val: Any, path: tuple[Any, ...]) -> Iterator[str]:
        if _is_path_sensitive(path, sensitive_paths):
            return
        if isinstance(val, str):
            yield val
            if parse_json_strings and len(val) >= 2 and val[0] in "{[" and val[-1] in "}]":
                try:
                    parsed = json.loads(val)
                except (ValueError, TypeError):
                    return
                if isinstance(parsed, (dict, list)):
                    yield from _iter_json_strings(parsed)
        elif isinstance(val, dict):
            for k, v in val.items():
                yield from _walk(v, (*path, k))
        elif isinstance(val, list):
            for idx, item in enumerate(val):
                yield from _walk(item, (*path, idx))

    for key, val in attrs.items():
        if key in exclude_top_level:
            continue
        yield from _walk(val, (key,))
