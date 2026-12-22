"""
OpenTofu / Terraform v4 state extractor for the Observed Infrastructure Graph.

Architecture:
  - Accepts ONLY raw v4 `.tfstate` JSON (`version == 4` and list `resources`, as returned by
    `tofu state pull`). Raises `ValueError` on empty or unrecognized payloads so callers never
    silently wipe stored graph data.
  - Identity extraction is delegated to explicit, independent `IdentityAdapter` instances
    (e.g., `ProviderIdentityAdapter`, `AwsArnIdentityAdapter`). Each emitted object records its
    `identity_source`, and `identity_hash` includes `identity_source` so different schemes never
    collide. Managed instances matched by zero adapters are counted honestly in `unidentified_count`.
  - Computes an approximate Weisfeiler-Lehman compiled managed DAG hash over `(provider, type)` +
    transitively reduced intra-state `dependencies[]`, invariant to module nesting, resource names,
    and `count`/`for_each`.
"""

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from .base import ExtractedObject, ExtractedUnitSnapshot, ObjectMode
from .identities import DEFAULT_IDENTITY_ADAPTERS, IdentityAdapter

_PROVIDER_SRC_RE = re.compile(r'^(?:module\.[^.]+\.)*provider\["([^"]+)"\]')
_REGISTRY_PREFIX_RE = re.compile(r"^registry\.(opentofu|terraform)\.(org|io)/")


def _normalize_provider(raw: str) -> str:
    prefix, sep, rest = raw.partition("provider[")
    cleaned = f"{_strip_module_indices(prefix)}{sep}{rest}" if sep else raw
    match = _PROVIDER_SRC_RE.match(cleaned)
    if not match:
        raise ValueError(f"Unrecognized Terraform/OpenTofu provider address: {raw!r}")
    return _REGISTRY_PREFIX_RE.sub("", match.group(1))


def _strip_module_indices(module_path: str) -> str:
    """Strip `[...]` index keys from a module path, respecting quoted strings containing `]`."""
    out: list[str] = []
    depth = 0
    in_quotes = False
    escaped = False
    for ch in module_path:
        if depth > 0:
            if in_quotes:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_quotes = False
            else:
                if ch == '"':
                    in_quotes = True
                elif ch == "[":
                    depth += 1
                elif ch == "]":
                    depth -= 1
            continue
        if ch == "[":
            depth = 1
            continue
        out.append(ch)
    return "".join(out)


def _config_addr(resource: dict[str, Any]) -> str:
    mod = resource.get("module")
    if isinstance(mod, str) and mod:
        mod = _strip_module_indices(mod)
    else:
        mod = ""
    prefix = "data." if resource.get("mode") == "data" else ""
    base = f"{prefix}{resource.get('type', '')}.{resource.get('name', '')}"
    return f"{mod}.{base}" if mod else base


def _instance_addr(resource: dict[str, Any], index_key: Any, deposed: Any) -> str:
    mod = resource.get("module")
    prefix = "data." if resource.get("mode") == "data" else ""
    base = f"{prefix}{resource.get('type', '')}.{resource.get('name', '')}"
    addr = f"{mod}.{base}" if isinstance(mod, str) and mod else base
    if index_key is not None:
        if isinstance(index_key, int):
            addr = f"{addr}[{index_key}]"
        else:
            addr = f"{addr}[{json.dumps(str(index_key))}]"
    if isinstance(deposed, str) and deposed:
        addr = f"{addr} (deposed {deposed})"
    return addr


def _identity_hash(
    identity_source: str,
    provider: str,
    object_type: str,
    schema_version: int | None,
    identity_key: str,
) -> str:
    ver = "" if schema_version is None else str(schema_version)
    raw = f"{identity_source}\0{provider}\0{object_type}\0{ver}\0{identity_key}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _ref_key_hash(identity_source: str, identity_key: str) -> str:
    """Hash for globally unique, self-scoping cloud identifiers used in cross-type `ref -> managed` joins."""
    return hashlib.sha256(f"{identity_source}\0{identity_key}".encode()).hexdigest()


MAX_REDUCTION_NODES = 500
MAX_REDUCTION_EDGES = 5000


def _transitive_reduction(nodes: set[str], edges: set[tuple[str, str]]) -> set[tuple[str, str]]:
    """Cycle-safe transitive reduction of a directed graph, bounded for very large states."""
    adj: dict[str, set[str]] = defaultdict(set)
    filtered: set[tuple[str, str]] = set()
    for u, v in edges:
        if u != v and u in nodes and v in nodes:
            adj[u].add(v)
            filtered.add((u, v))

    if len(nodes) > MAX_REDUCTION_NODES or len(filtered) > MAX_REDUCTION_EDGES:
        return filtered

    reach: dict[str, set[str]] = {}
    for u in nodes:
        seen: set[str] = set()
        stack = list(adj[u])
        while stack:
            cur = stack.pop()
            if cur not in seen:
                seen.add(cur)
                stack.extend(adj[cur])
        reach[u] = seen

    reduced: set[tuple[str, str]] = set()
    for u in nodes:
        for v in adj[u]:
            if not any(v in reach[w] for w in adj[u] if w != v):
                reduced.add((u, v))
    return reduced


def _partition_signature(colors: dict[str, str]) -> tuple[frozenset[str], ...]:
    groups: dict[str, list[str]] = defaultdict(list)
    for u, c in colors.items():
        groups[c].append(u)
    return tuple(sorted((frozenset(vs) for vs in groups.values()), key=sorted))


def _canonical_dag_hash(node_labels: dict[str, str], edges: set[tuple[str, str]]) -> str:
    """Weisfeiler-Lehman structural hash over labeled blocks & reduced dependencies (approximate)."""
    if not node_labels:
        return "EMPTY"
    out_adj: dict[str, list[str]] = defaultdict(list)
    in_adj: dict[str, list[str]] = defaultdict(list)
    for u, v in edges:
        out_adj[u].append(v)
        in_adj[v].append(u)

    colors: dict[str, str] = {u: lbl for u, lbl in node_labels.items()}
    prev_part: tuple[frozenset[str], ...] | None = None
    max_rounds = min(len(node_labels), 6)

    for _ in range(max_rounds):
        part = _partition_signature(colors)
        if prev_part is not None and part == prev_part:
            break
        prev_part = part

        new_colors: dict[str, str] = {}
        for u in node_labels:
            out_sig = ",".join(sorted(colors[v] for v in out_adj[u]))
            in_sig = ",".join(sorted(colors[v] for v in in_adj[u]))
            new_colors[u] = hashlib.sha256(f"{colors[u]}|O:{out_sig}|I:{in_sig}".encode()).hexdigest()[:16]
        colors = new_colors

    v_part = sorted(colors.values())
    e_part = sorted(f"{colors[u]}->{colors[v]}" for u, v in edges)
    return hashlib.sha256(json.dumps([v_part, e_part]).encode()).hexdigest()[:16]


class OpenTofuExtractor:
    """OpenTofu/Terraform v4 state extractor backed by explicit IdentityAdapters."""

    iac_tool: str = "opentofu"

    def __init__(self, identity_adapters: Sequence[IdentityAdapter] = DEFAULT_IDENTITY_ADAPTERS):
        self.identity_adapters: tuple[IdentityAdapter, ...] = tuple(identity_adapters)

    def extract(self, raw_state: dict[str, Any]) -> ExtractedUnitSnapshot:
        if (
            not isinstance(raw_state, dict)
            or raw_state.get("version") != 4
            or not isinstance(raw_state.get("resources"), list)
        ):
            raise ValueError("Expected Terraform/OpenTofu v4 state JSON with 'version' == 4 and list 'resources'")

        iac_version = raw_state.get("terraform_version")
        if not isinstance(iac_version, str):
            iac_version = None

        state_lineage = raw_state.get("lineage")
        if not isinstance(state_lineage, str):
            state_lineage = None

        raw_serial = raw_state.get("serial")
        state_serial = raw_serial if isinstance(raw_serial, int) and not isinstance(raw_serial, bool) else None

        resources = raw_state["resources"]
        node_labels: dict[str, str] = {}
        raw_edges: set[tuple[str, str]] = set()
        objects: list[ExtractedObject] = []

        managed_count = 0
        identified_count = 0
        unidentified_count = 0
        data_count = 0

        for res in resources:
            if not isinstance(res, dict):
                continue
            mode = res.get("mode")
            if mode not in ("managed", "data"):
                continue
            mode_typed: ObjectMode = mode
            instances = res.get("instances") or []
            prov = _normalize_provider(str(res.get("provider") or ""))
            rtype = str(res.get("type") or "")
            caddr = _config_addr(res)

            if mode_typed == "managed":
                node_labels[caddr] = f"{prov}:{rtype}"

            for inst in instances:
                if not isinstance(inst, dict):
                    continue
                if mode_typed == "managed":
                    managed_count += 1
                    for dep in inst.get("dependencies") or []:
                        if isinstance(dep, str):
                            raw_edges.add((caddr, dep))
                else:
                    data_count += 1

                addr = _instance_addr(res, inst.get("index_key"), inst.get("deposed"))
                matched_any = False
                seen_refs: set[tuple[str, str]] = set()
                for adapter in self.identity_adapters:
                    ident = adapter.extract(
                        provider=prov,
                        mode=mode_typed,
                        object_type=rtype,
                        instance=inst,
                    )
                    if ident is not None:
                        matched_any = True
                        rhash = _ref_key_hash(ident.source, ident.identity_key) if adapter.globally_unique_key else None
                        ihash = (
                            rhash
                            if rhash is not None
                            else _identity_hash(
                                ident.source,
                                prov,
                                rtype,
                                ident.schema_version,
                                ident.identity_key,
                            )
                        )
                        objects.append(
                            ExtractedObject(
                                mode=mode_typed,
                                address=addr,
                                provider=prov,
                                object_type=rtype,
                                identity_source=ident.source,
                                identity_schema_version=ident.schema_version,
                                identity_key=ident.identity_key,
                                identity_hash=ihash,
                                ref_key_hash=rhash,
                            )
                        )

                    if mode_typed == "managed" and adapter.globally_unique_key:
                        for ref in adapter.extract_references(
                            provider=prov,
                            object_type=rtype,
                            instance=inst,
                        ):
                            ref_pair = (ref.source, ref.identity_key)
                            if ref_pair in seen_refs:
                                continue
                            seen_refs.add(ref_pair)
                            objects.append(
                                ExtractedObject(
                                    mode="ref",
                                    address=addr,
                                    provider=prov,
                                    object_type=rtype,
                                    identity_source=ref.source,
                                    identity_schema_version=ref.schema_version,
                                    identity_key=ref.identity_key,
                                    identity_hash=_identity_hash(
                                        ref.source,
                                        prov,
                                        rtype,
                                        ref.schema_version,
                                        ref.identity_key,
                                    ),
                                    ref_key_hash=_ref_key_hash(ref.source, ref.identity_key),
                                )
                            )

                if mode_typed == "managed":
                    if matched_any:
                        identified_count += 1
                    else:
                        unidentified_count += 1

        managed_edges = {(u, v) for (u, v) in raw_edges if u in node_labels and v in node_labels and u != v}
        reduced_edges = _transitive_reduction(set(node_labels.keys()), managed_edges)
        dag_hash = _canonical_dag_hash(node_labels, reduced_edges)

        return ExtractedUnitSnapshot(
            iac_tool=self.iac_tool,
            iac_version=iac_version,
            state_lineage=state_lineage,
            state_serial=state_serial,
            compiled_dag_hash=dag_hash,
            block_count=len(node_labels),
            edge_count=len(reduced_edges),
            managed_count=managed_count,
            identified_count=identified_count,
            unidentified_count=unidentified_count,
            data_count=data_count,
            objects=objects,
            internal_edges=sorted((u, v) for (u, v) in raw_edges if u != v),
        )
