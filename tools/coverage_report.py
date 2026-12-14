#!/usr/bin/env python3
"""Analyze ecosystem BOM dependency graph, provenance flags, and clean-room smoke coverage.

Pure Python 3 standard library, fail-closed, with strict mechanism/policy separation:
all BOM inputs, workflow paths, and historical attestation exceptions are supplied
explicitly via CLI arguments and external config files.
"""

from __future__ import annotations

import argparse
from collections import deque
import json
from pathlib import Path
import re
import sys

BOM_SCHEMA_VERSION = 1
POLICY_SCHEMA_VERSION = 1
POLICY_REQUIRED_KEYS = frozenset(
    {
        "schema_version",
        "require_full_installed_coverage",
        "require_full_exercised_coverage",
        "historical_attestation_exceptions",
    }
)
POLICY_EXCEPTION_REQUIRED_KEYS = frozenset({"module", "tag", "provenance"})
POLICY_EXCEPTION_ALLOWED_KEYS = frozenset({"module", "tag", "provenance", "reason"})
MODULE_RE = re.compile(r"^[a-z][a-z0-9_]*$")
TAG_RE = re.compile(r"^v([0-9]+)\.([0-9]+)\.([0-9]+)$")
BLOCK_SCALAR_RE = re.compile(r"^[|>][+-]?(?:[1-9][+-]?)?$")


class InputError(RuntimeError):
    """Raised when required CLI inputs or config files are missing or malformed."""


def _reject_duplicate_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    out: dict[str, object] = {}
    for key, value in pairs:
        if key in out:
            raise InputError(f"Duplicate JSON object key: {key!r}")
        out[key] = value
    return out


def _reject_json_constant(token: str) -> object:
    raise InputError(f"Non-standard JSON numeric constant is forbidden: {token!r}")


def _read_json_file(path: Path, label: str) -> object:
    if not path.is_file():
        raise InputError(f"{label} file does not exist: {path}")
    try:
        return json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_reject_duplicate_json_keys,
            parse_constant=_reject_json_constant,
        )
    except InputError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as err:
        raise InputError(f"Cannot parse {label} JSON {path}: {err}") from err


def load_bom(path: Path) -> dict:
    """Load and validate BOM structural schema (deferring cycle/missing-dep checks to graph analysis)."""
    data = _read_json_file(path, "BOM")
    if not isinstance(data, dict):
        raise InputError("BOM root must be a JSON object")
    if type(data.get("schema_version")) is not int or data["schema_version"] != BOM_SCHEMA_VERSION:
        raise InputError(
            f"Unsupported BOM schema_version: {data.get('schema_version')!r} (expected {BOM_SCHEMA_VERSION})"
        )

    attested_cat: str | None = None
    categories: dict[str, str] | None = None
    if "provenance_notes" in data:
        prov_notes = data["provenance_notes"]
        if not isinstance(prov_notes, dict):
            raise InputError("BOM provenance_notes must be a JSON object")
        ac = prov_notes.get("attested_category")
        cats = prov_notes.get("categories")
        if not isinstance(ac, str) or not ac.strip():
            raise InputError("BOM provenance_notes.attested_category must be a non-empty string")
        if not isinstance(cats, dict) or ac not in cats:
            raise InputError(f"BOM provenance_notes.categories must contain {ac!r}")
        for k, v in cats.items():
            if not isinstance(k, str) or not k or not isinstance(v, str) or not v.strip():
                raise InputError(f"Invalid BOM provenance_notes.categories entry: {k!r}")
        attested_cat = ac
        categories = cats

    libraries = data.get("libraries")
    if not isinstance(libraries, list) or not libraries:
        raise InputError("BOM libraries must be a non-empty JSON array")

    by_module: dict[str, dict] = {}
    for idx, entry in enumerate(libraries):
        if not isinstance(entry, dict):
            raise InputError(f"BOM libraries[{idx}] must be a JSON object")
        mod = entry.get("module")
        tag = entry.get("tag")
        deps = entry.get("dependencies")
        slsa = entry.get("slsa_attested")
        prov = entry.get("provenance")

        if not isinstance(mod, str) or not MODULE_RE.fullmatch(mod):
            raise InputError(f"BOM libraries[{idx}].module is invalid: {mod!r}")
        if mod in by_module:
            raise InputError(f"Duplicate module in BOM: {mod!r}")
        if not isinstance(tag, str) or not TAG_RE.fullmatch(tag):
            raise InputError(f"BOM module {mod!r} has invalid tag: {tag!r}")
        if type(slsa) is not bool:
            raise InputError(f"BOM module {mod!r} slsa_attested must be a boolean")
        if not isinstance(prov, str) or not prov.strip():
            raise InputError(f"BOM module {mod!r} provenance must be a non-empty string")
        if categories is not None and attested_cat is not None:
            if prov not in categories:
                raise InputError(f"BOM module {mod!r} has unknown provenance category: {prov!r}")
            if slsa and prov != attested_cat:
                raise InputError(
                    f"BOM module {mod!r} has slsa_attested=true but provenance={prov!r} != {attested_cat!r}"
                )
            if not slsa and prov == attested_cat:
                raise InputError(
                    f"BOM module {mod!r} has slsa_attested=false but provenance={attested_cat!r}"
                )
        if not isinstance(deps, list) or not all(isinstance(d, str) and MODULE_RE.fullmatch(d) for d in deps):
            raise InputError(f"BOM module {mod!r} dependencies must be a list of valid module names")
        if len(deps) != len(set(deps)):
            raise InputError(f"BOM module {mod!r} contains duplicate dependencies: {deps!r}")

        by_module[mod] = {
            "module": mod,
            "repo": entry.get("repo", ""),
            "tag": tag,
            "dependencies": sorted(deps),
            "slsa_attested": slsa,
            "provenance": prov,
        }

    return {
        "organization": data.get("organization") if isinstance(data.get("organization"), str) else None,
        "attested_category": attested_cat,
        "libraries": by_module,
    }


def load_policy(path: Path) -> dict:
    """Load and strictly validate a coverage policy JSON file (fail-closed on missing/unknown keys)."""
    data = _read_json_file(path, "policy")
    if not isinstance(data, dict):
        raise InputError("Policy root must be a JSON object")

    unknown_top = sorted(set(data) - POLICY_REQUIRED_KEYS)
    if unknown_top:
        raise InputError(f"Policy contains unsupported top-level key(s): {unknown_top}")
    missing_top = sorted(POLICY_REQUIRED_KEYS - set(data))
    if missing_top:
        raise InputError(f"Policy missing required top-level key(s): {missing_top}")

    if type(data["schema_version"]) is not int or data["schema_version"] != POLICY_SCHEMA_VERSION:
        raise InputError(
            f"Unsupported policy schema_version: {data['schema_version']!r} (expected {POLICY_SCHEMA_VERSION})"
        )

    req_inst = data["require_full_installed_coverage"]
    req_ex = data["require_full_exercised_coverage"]
    if type(req_inst) is not bool:
        raise InputError("Policy require_full_installed_coverage must be a boolean")
    if type(req_ex) is not bool:
        raise InputError("Policy require_full_exercised_coverage must be a boolean")

    raw_exc = data["historical_attestation_exceptions"]
    if not isinstance(raw_exc, list):
        raise InputError("Policy historical_attestation_exceptions must be a JSON array")

    exceptions: dict[str, dict] = {}
    for idx, item in enumerate(raw_exc):
        if not isinstance(item, dict):
            raise InputError(f"Policy historical_attestation_exceptions[{idx}] must be a JSON object")
        unknown_exc = sorted(set(item) - POLICY_EXCEPTION_ALLOWED_KEYS)
        if unknown_exc:
            raise InputError(
                f"Policy historical_attestation_exceptions[{idx}] has unsupported key(s): {unknown_exc}"
            )
        missing_exc = sorted(POLICY_EXCEPTION_REQUIRED_KEYS - set(item))
        if missing_exc:
            raise InputError(
                f"Policy historical_attestation_exceptions[{idx}] missing required key(s): {missing_exc}"
            )
        mod = item["module"]
        tag = item["tag"]
        prov = item["provenance"]
        reason = item.get("reason", "")
        if not isinstance(mod, str) or not MODULE_RE.fullmatch(mod):
            raise InputError(f"Policy exception[{idx}] has invalid module: {mod!r}")
        if mod in exceptions:
            raise InputError(f"Duplicate policy exception for module {mod!r}")
        if not isinstance(tag, str) or not TAG_RE.fullmatch(tag):
            raise InputError(f"Policy exception for {mod!r} has invalid tag: {tag!r}")
        if not isinstance(prov, str) or not prov.strip():
            raise InputError(f"Policy exception for {mod!r} has invalid provenance: {prov!r}")
        if not isinstance(reason, str):
            raise InputError(f"Policy exception for {mod!r} reason must be a string")
        exceptions[mod] = {
            "module": mod,
            "tag": tag,
            "provenance": prov,
            "reason": reason,
        }

    return {
        "require_full_installed_coverage": req_inst,
        "require_full_exercised_coverage": req_ex,
        "historical_attestation_exceptions": exceptions,
    }


def _strip_yaml_comment(raw: str) -> str:
    """Strip an unquoted trailing YAML comment (# ...)."""
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(raw):
        if escaped:
            escaped = False
            continue
        if in_double and ch == "\\":
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or raw[idx - 1].isspace():
                return raw[:idx].rstrip()
    return raw.rstrip()


def _unquote_yaml_scalar(raw: str, *, context: str = "YAML scalar") -> str:
    val = _strip_yaml_comment(raw).strip()
    if not val:
        return ""
    if BLOCK_SCALAR_RE.fullmatch(val):
        raise InputError(f"Unsupported block scalar in {context}: {val!r}")
    if val[0] in ("&", "*", "!", "{"):
        raise InputError(f"Unsupported YAML syntax (anchor/alias/tag/flow mapping) in {context}: {val!r}")
    if val[0] == "'":
        if len(val) < 2 or val[-1] != "'":
            raise InputError(f"Malformed single-quoted scalar in {context}: {val!r}")
        return val[1:-1].replace("''", "'")
    if val[0] == '"':
        if len(val) < 2 or val[-1] != '"':
            raise InputError(f"Malformed double-quoted scalar in {context}: {val!r}")
        try:
            parsed = json.loads(val)
        except json.JSONDecodeError as err:
            raise InputError(f"Malformed double-quoted scalar in {context}: {val!r}") from err
        if not isinstance(parsed, str):
            raise InputError(f"Expected string scalar in {context}: {val!r}")
        return parsed
    return val


def _parse_module_tokens(val: str | list[str], field: str, scenario: str) -> list[str]:
    ctx = f"scenario {scenario!r} field {field!r}"
    tokens: list[str] = []
    if isinstance(val, list):
        raw_items = val
    else:
        s = _strip_yaml_comment(val).strip()
        if BLOCK_SCALAR_RE.fullmatch(s):
            raise InputError(f"Unsupported block scalar in {ctx}: {s!r}")
        if s.startswith(("{", "&", "*", "!")):
            raise InputError(f"Unsupported YAML syntax in {ctx}: {s!r}")
        if s.startswith("["):
            if not s.endswith("]"):
                raise InputError(f"Malformed flow sequence in {ctx}: {s!r}")
            inner = s[1:-1].strip()
            raw_items = (
                [_unquote_yaml_scalar(part, context=ctx) for part in inner.split(",") if part.strip()]
                if inner
                else []
            )
        else:
            unq = _unquote_yaml_scalar(s, context=ctx)
            raw_items = unq.split() if unq else []

    for tok in raw_items:
        if not isinstance(tok, str) or not MODULE_RE.fullmatch(tok):
            raise InputError(f"Scenario {scenario!r} has invalid module token in {field!r}: {tok!r}")
        tokens.append(tok)
    if len(tokens) != len(set(tokens)):
        raise InputError(f"Scenario {scenario!r} has duplicate module tokens in {field!r}: {tokens!r}")
    return tokens


def _parse_kv(text: str) -> tuple[str, str] | None:
    """Split a YAML mapping line 'key: value' respecting quoted keys."""
    if not text or text.startswith("#"):
        return None
    if text[0] in ("'", '"'):
        q = text[0]
        end = text.find(q, 1)
        if end == -1:
            return None
        rest = text[end + 1 :].lstrip()
        if not rest.startswith(":"):
            return None
        key = text[1:end]
        after = rest[1:]
        if after and not after[0].isspace():
            return None
        return key, after.strip()
    match = re.match(r"^([A-Za-z0-9_.-]+|<<):(?:\s+(.*)|\s*)$", text)
    if not match:
        return None
    return match.group(1), (match.group(2) or "").strip()


def parse_workflow_smoke_scenarios(path: Path, smoke_job: str | None = None) -> tuple[str, list[dict]]:
    """Parse jobs.<job>.strategy.matrix.include smoke scenarios from a GitHub Actions workflow YAML.

    Uses a strict pure-stdlib indentation-aware scanner that skips YAML block scalars (| / >)
    and fails closed on duplicate keys, nested sub-mappings, anchors/aliases, or extra matrix axes.
    """
    if not path.is_file():
        raise InputError(f"Workflow file does not exist: {path}")
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as err:
        raise InputError(f"Cannot read workflow file {path}: {err}") from err

    # Preprocess into (lineno, indent, stripped) skipping blank lines, comment-only lines,
    # and block scalar bodies (run: |, etc.).
    logical: list[tuple[int, int, str]] = []
    block_indent: int | None = None
    for lineno, raw_line in enumerate(lines, 1):
        line = raw_line.rstrip("\r")
        stripped = line.lstrip(" ")
        indent = len(line) - len(stripped)

        if block_indent is not None:
            if not stripped.strip() or indent > block_indent:
                continue
            block_indent = None

        if stripped.startswith("\t"):
            raise InputError(f"Workflow {path}:{lineno}: tab indentation is invalid in YAML")

        if not stripped or stripped.startswith("#"):
            continue

        logical.append((lineno, indent, stripped))

        # Detect start of a YAML block scalar using the effective key column so sibling
        # properties of a compact sequence mapping ('- key: |') are never swallowed.
        if stripped.startswith("- "):
            after_dash = stripped[1:].lstrip(" ")
            key_col = indent + (len(stripped) - len(after_dash))
            check_part = after_dash
        else:
            key_col = indent
            check_part = stripped
        kv = _parse_kv(check_part)
        if kv is not None:
            val_clean = _strip_yaml_comment(kv[1]).strip()
            if BLOCK_SCALAR_RE.fullmatch(val_clean):
                block_indent = key_col

    # Find top-level 'jobs:' section (reject duplicates).
    jobs_indices: list[int] = []
    for idx, (_, indent, stripped) in enumerate(logical):
        if indent == 0:
            kv = _parse_kv(stripped)
            if kv is not None and kv[0] == "jobs":
                if _strip_yaml_comment(kv[1]):
                    raise InputError(f"Workflow {path}: unsupported inline 'jobs:' value")
                jobs_indices.append(idx)
    if not jobs_indices:
        raise InputError(f"Workflow {path}: missing top-level 'jobs:' mapping")
    if len(jobs_indices) > 1:
        raise InputError(f"Workflow {path}: duplicate top-level 'jobs:' mapping")
    jobs_idx = jobs_indices[0]

    jobs_end = len(logical)
    for idx in range(jobs_idx + 1, len(logical)):
        if logical[idx][1] == 0:
            jobs_end = idx
            break
    jobs_slice = logical[jobs_idx + 1 : jobs_end]
    if not jobs_slice:
        raise InputError(f"Workflow {path}: 'jobs:' mapping is empty")

    job_indent = jobs_slice[0][1]
    job_blocks: list[tuple[str, list[tuple[int, int, str]]]] = []
    seen_jobs: set[str] = set()
    cur_job: str | None = None
    cur_lines: list[tuple[int, int, str]] = []
    for entry in jobs_slice:
        lineno, indent, stripped = entry
        if indent == job_indent:
            kv = _parse_kv(stripped)
            if kv is None:
                raise InputError(f"Workflow {path}:{lineno}: malformed job declaration {stripped!r}")
            if kv[0] in seen_jobs:
                raise InputError(f"Workflow {path}:{lineno}: duplicate job {kv[0]!r}")
            seen_jobs.add(kv[0])
            if cur_job is not None:
                job_blocks.append((cur_job, cur_lines))
            cur_job = kv[0]
            cur_lines = []
        elif cur_job is not None and indent > job_indent:
            cur_lines.append(entry)
        else:
            raise InputError(f"Workflow {path}:{lineno}: unexpected indentation under 'jobs:'")
    if cur_job is not None:
        job_blocks.append((cur_job, cur_lines))

    def extract_job_include(
        job_name: str, job_lines: list[tuple[int, int, str]]
    ) -> list[dict[str, str | list[str]]] | None:
        def find_unique_subblock(
            block: list[tuple[int, int, str]], key: str, *, allow_only_keys: set[str] | None = None
        ) -> list[tuple[int, int, str]] | None:
            if not block:
                return None
            base_indent = min(item[1] for item in block)
            matches: list[list[tuple[int, int, str]]] = []
            seen_keys: set[str] = set()
            for i, (lineno, ind, text) in enumerate(block):
                if ind == base_indent:
                    kv = _parse_kv(text)
                    if kv is None:
                        continue
                    k, v = kv
                    if k == "<<":
                        raise InputError(f"Workflow {path}:{lineno}: YAML merge key '<<' is unsupported in job {job_name!r}")
                    if k in seen_keys:
                        raise InputError(f"Workflow {path}:{lineno}: duplicate key {k!r} in job {job_name!r}")
                    seen_keys.add(k)
                    if allow_only_keys is not None and k not in allow_only_keys:
                        raise InputError(
                            f"Workflow {path}:{lineno}: unsupported matrix key {k!r} alongside 'include' in job {job_name!r}"
                        )
                    if k == key:
                        if _strip_yaml_comment(v):
                            raise InputError(
                                f"Workflow {path}:{lineno}: inline value for {key!r} is unsupported in job {job_name!r}"
                            )
                        sub: list[tuple[int, int, str]] = []
                        for j in range(i + 1, len(block)):
                            if block[j][1] <= ind:
                                break
                            sub.append(block[j])
                        matches.append(sub)
            return matches[0] if matches else None

        strat = find_unique_subblock(job_lines, "strategy")
        if not strat:
            return None
        matrix = find_unique_subblock(strat, "matrix")
        if not matrix:
            return None
        # Only inspect matrix.include; if 'include' exists alongside other matrix axes, fail closed
        # because GitHub Actions merges include entries into cartesian matrix axes.
        matrix_base = min(item[1] for item in matrix)
        matrix_keys = [
            kv[0]
            for _, ind, text in matrix
            if ind == matrix_base and (kv := _parse_kv(text)) is not None
        ]
        if "include" not in matrix_keys:
            return None
        inc = find_unique_subblock(matrix, "include", allow_only_keys={"include"})
        if not inc:
            raise InputError(f"Workflow {path}: empty strategy.matrix.include in job {job_name!r}")

        item_indent = inc[0][1]
        items: list[dict[str, str | list[str]]] = []
        cur_item: dict[str, str | list[str]] | None = None
        prop_indent: int | None = None
        cur_list_key: str | None = None
        cur_list_indent: int | None = None
        list_elem_indent: int | None = None

        def set_prop(item: dict[str, str | list[str]], k: str, v: str, lineno: int, key_ind: int) -> None:
            nonlocal cur_list_key, cur_list_indent, list_elem_indent
            if k == "<<":
                raise InputError(f"Workflow {path}:{lineno}: YAML merge key '<<' is unsupported in matrix.include")
            if k in item:
                raise InputError(f"Workflow {path}:{lineno}: duplicate key {k!r} in matrix.include item")
            clean_v = _strip_yaml_comment(v).strip()
            if BLOCK_SCALAR_RE.fullmatch(clean_v):
                raise InputError(f"Workflow {path}:{lineno}: block scalar unsupported for matrix property {k!r}")
            if clean_v and clean_v[0] in ("&", "*", "!", "{"):
                raise InputError(
                    f"Workflow {path}:{lineno}: unsupported YAML syntax in matrix property {k!r}: {clean_v!r}"
                )
            if clean_v == "":
                item[k] = []
                cur_list_key = k
                cur_list_indent = key_ind
                list_elem_indent = None
            else:
                item[k] = v
                cur_list_key = None
                cur_list_indent = None
                list_elem_indent = None

        for lineno, ind, text in inc:
            if ind == item_indent and (text == "-" or text.startswith("- ")):
                if cur_item is not None:
                    items.append(cur_item)
                cur_item = {}
                prop_indent = None
                cur_list_key = None
                cur_list_indent = None
                list_elem_indent = None
                rest = text[1:].lstrip(" ")
                if rest:
                    prop_indent = item_indent + (len(text) - len(rest))
                    kv = _parse_kv(rest)
                    if kv is None:
                        raise InputError(f"Workflow {path}:{lineno}: malformed matrix include item {text!r}")
                    set_prop(cur_item, kv[0], kv[1], lineno, prop_indent)
                continue

            if cur_item is None or ind <= item_indent:
                raise InputError(f"Workflow {path}:{lineno}: unexpected indentation inside matrix.include")

            if (
                cur_list_key is not None
                and cur_list_indent is not None
                and text.startswith("- ")
                and ind >= cur_list_indent
            ):
                if list_elem_indent is None:
                    list_elem_indent = ind
                elif ind != list_elem_indent:
                    raise InputError(
                        f"Workflow {path}:{lineno}: inconsistent block sequence indentation under {cur_list_key!r}"
                    )
                elem = _unquote_yaml_scalar(text[2:], context=f"workflow {path}:{lineno} list {cur_list_key!r}")
                lst = cur_item[cur_list_key]
                assert isinstance(lst, list)
                lst.append(elem)
                continue

            if prop_indent is None:
                prop_indent = ind
            elif ind != prop_indent:
                raise InputError(
                    f"Workflow {path}:{lineno}: unexpected nested or misaligned property indentation "
                    f"(got {ind}, expected {prop_indent}) in matrix.include"
                )

            kv = _parse_kv(text)
            if kv is None:
                raise InputError(f"Workflow {path}:{lineno}: malformed matrix property {text!r}")
            set_prop(cur_item, kv[0], kv[1], lineno, ind)

        if cur_item is not None:
            items.append(cur_item)
        return items

    candidates: list[tuple[str, list[dict[str, str | list[str]]]]] = []
    for job_name, jlines in job_blocks:
        if smoke_job is not None and job_name != smoke_job:
            continue
        inc = extract_job_include(job_name, jlines)
        if inc is not None and any("modules" in item for item in inc):
            candidates.append((job_name, inc))
        elif smoke_job is not None and job_name == smoke_job:
            raise InputError(f"Workflow {path}: job {smoke_job!r} has no strategy.matrix.include with 'modules'")

    if not candidates:
        if smoke_job is not None:
            raise InputError(f"Workflow {path}: job {smoke_job!r} not found")
        raise InputError(f"Workflow {path}: no job defines strategy.matrix.include entries with 'modules'")
    if len(candidates) > 1:
        names = [c[0] for c in candidates]
        raise InputError(
            f"Workflow {path}: multiple jobs define matrix.include 'modules' ({names}); pass --smoke-job to select one"
        )

    selected_job, raw_items = candidates[0]
    scenarios: list[dict] = []
    seen_names: set[str] = set()
    for idx, item in enumerate(raw_items):
        raw_name = item.get("name")
        if not isinstance(raw_name, str) or not _unquote_yaml_scalar(raw_name, context="scenario name"):
            raise InputError(f"Workflow {path}: matrix.include[{idx}] in job {selected_job!r} missing 'name'")
        name = _unquote_yaml_scalar(raw_name, context="scenario name")
        if name in seen_names:
            raise InputError(f"Workflow {path}: duplicate smoke scenario name {name!r}")
        seen_names.add(name)

        if "modules" not in item:
            raise InputError(f"Workflow {path}: scenario {name!r} missing 'modules'")
        roots = _parse_module_tokens(item["modules"], "modules", name)
        if not roots:
            raise InputError(f"Workflow {path}: scenario {name!r} has empty 'modules'")

        if "exercised" not in item:
            raise InputError(f"Workflow {path}: scenario {name!r} missing 'exercised' module declaration")
        exercised = _parse_module_tokens(item["exercised"], "exercised", name)
        if not exercised:
            raise InputError(f"Workflow {path}: scenario {name!r} has empty 'exercised' module declaration")

        scenarios.append(
            {
                "name": name,
                "root_modules": roots,
                "exercised_modules": sorted(exercised),
            }
        )

    return selected_job, scenarios


def find_missing_dependencies(dep_graph: dict[str, list[str]]) -> list[dict]:
    """Return sorted minimal paths [module, missing_dependency] for every unresolved BOM edge."""
    all_nodes = set(dep_graph)
    missing: list[dict] = []
    for mod in sorted(dep_graph):
        for dep in sorted(dep_graph[mod]):
            if dep not in all_nodes:
                missing.append(
                    {
                        "module": mod,
                        "missing_dependency": dep,
                        "path": [mod, dep],
                        "path_text": f"{mod} -> {dep}",
                    }
                )
    return missing


def _canonicalize_cycle(cycle_nodes: list[str]) -> list[str]:
    """Rotate a simple cycle [v0, ..., vk-1] so its lexicographically smallest node is first, then close it."""
    min_pos = min(range(len(cycle_nodes)), key=lambda i: cycle_nodes[i])
    rotated = cycle_nodes[min_pos:] + cycle_nodes[:min_pos]
    return rotated + [rotated[0]]


def find_shortest_cycle(dep_graph: dict[str, list[str]]) -> list[str] | None:
    """Return the lexicographically smallest shortest directed cycle [v0, ..., v0], or None if acyclic."""
    all_nodes = sorted(dep_graph)
    node_set = set(all_nodes)
    adj = {mod: sorted(dep_graph[mod]) for mod in all_nodes}

    # Length-1 self-loops are strictly shortest.
    for mod in all_nodes:
        if mod in adj[mod]:
            return [mod, mod]

    best_cycle: list[str] | None = None
    best_edges = len(all_nodes) + 1

    for start in all_nodes:
        dist: dict[str, int] = {start: 0}
        parent: dict[str, str] = {}
        queue: deque[str] = deque([start])

        while queue:
            curr = queue.popleft()
            d = dist[curr]
            if d + 1 > best_edges:
                break
            for nxt in adj[curr]:
                if nxt not in node_set:
                    continue
                if nxt == start:
                    # Reconstruct simple cycle start -> ... -> curr -> start.
                    chain = [curr]
                    node = curr
                    while node != start:
                        node = parent[node]
                        chain.append(node)
                    chain.reverse()
                    cand = _canonicalize_cycle(chain)
                    cand_edges = len(cand) - 1
                    if best_cycle is None or (cand_edges, cand) < (best_edges, best_cycle):
                        best_cycle = cand
                        best_edges = cand_edges
                    continue
                if nxt not in dist and d + 1 < best_edges:
                    dist[nxt] = d + 1
                    parent[nxt] = curr
                    queue.append(nxt)

    return best_cycle


def compute_transitive_closures(dep_graph: dict[str, list[str]]) -> tuple[dict[str, set[str]], int]:
    """Compute transitive dependency set per node and max DAG depth iteratively (no recursion limit)."""
    all_nodes = sorted(dep_graph)
    rev_adj: dict[str, list[str]] = {mod: [] for mod in all_nodes}
    out_deg: dict[str, int] = {}
    for mod in all_nodes:
        deps = dep_graph[mod]
        out_deg[mod] = len(deps)
        for dep in deps:
            rev_adj[dep].append(mod)

    queue: deque[str] = deque(mod for mod in all_nodes if out_deg[mod] == 0)
    closures: dict[str, set[str]] = {}
    depths: dict[str, int] = {}
    max_depth = 0

    while queue:
        mod = queue.popleft()
        acc: set[str] = set()
        max_child_depth = -1
        for dep in dep_graph[mod]:
            acc.add(dep)
            acc.update(closures[dep])
            if depths[dep] > max_child_depth:
                max_child_depth = depths[dep]
        closures[mod] = acc
        depth = max_child_depth + 1
        depths[mod] = depth
        if depth > max_depth:
            max_depth = depth
        for parent in rev_adj[mod]:
            out_deg[parent] -= 1
            if out_deg[parent] == 0:
                queue.append(parent)

    return closures, max_depth


def evaluate_report(
    *,
    bom_path: Path,
    workflow_path: Path,
    policy_path: Path | None,
    smoke_job: str | None,
    strict_attestations: bool,
    require_full_smoke_coverage: bool,
    require_full_exercised_coverage: bool,
) -> tuple[dict, list[str]]:
    """Build the complete coverage report and list of fail-closed gate errors."""
    bom = load_bom(bom_path)
    policy = load_policy(policy_path) if policy_path is not None else None
    selected_job, raw_scenarios = parse_workflow_smoke_scenarios(workflow_path, smoke_job=smoke_job)

    libraries: dict[str, dict] = bom["libraries"]
    all_modules = sorted(libraries)
    all_set = set(all_modules)
    dep_graph = {mod: list(libraries[mod]["dependencies"]) for mod in all_modules}
    direct_edges = sum(len(deps) for deps in dep_graph.values())

    errors: list[str] = []

    # 1. Always fail closed on missing dependencies and cycles.
    missing_deps = find_missing_dependencies(dep_graph)
    shortest_cycle = find_shortest_cycle(dep_graph)
    for item in missing_deps:
        errors.append(f"Missing BOM dependency: {item['path_text']}")
    if shortest_cycle is not None:
        cycle_text = " -> ".join(shortest_cycle)
        errors.append(f"Dependency cycle detected (minimal path): {cycle_text}")

    graph_valid = not missing_deps and shortest_cycle is None

    if graph_valid:
        closures, max_depth = compute_transitive_closures(dep_graph)
        transitive_pairs = sum(len(closures[m]) for m in all_modules)
    else:
        closures = {}
        max_depth = None
        transitive_pairs = None

    # 2. Attestation metadata analysis (kept strictly separate from cryptographic signature checks).
    declared_attested = sorted(m for m in all_modules if libraries[m]["slsa_attested"])
    declared_unattested = sorted(m for m in all_modules if not libraries[m]["slsa_attested"])

    if graph_valid:
        all_positive_chains = sorted(
            m
            for m in all_modules
            if libraries[m]["slsa_attested"] and all(libraries[d]["slsa_attested"] for d in closures[m])
        )
        chains_with_unattested_count = len(all_modules) - len(all_positive_chains)
    else:
        all_positive_chains = None
        chains_with_unattested_count = None

    accepted_historical: list[dict] = []
    unexpected_unattested: list[dict] = []
    stale_exceptions: list[dict] = []

    if policy is not None:
        policy_exc: dict[str, dict] = policy["historical_attestation_exceptions"]
        for mod in declared_unattested:
            entry = libraries[mod]
            exc = policy_exc.get(mod)
            if exc is not None and exc["tag"] == entry["tag"] and exc["provenance"] == entry["provenance"]:
                accepted_historical.append(
                    {
                        "module": mod,
                        "tag": entry["tag"],
                        "provenance": entry["provenance"],
                        "reason": exc["reason"],
                    }
                )
            else:
                detail = (
                    "not listed in policy historical_attestation_exceptions"
                    if exc is None
                    else f"policy pins {exc['tag']} ({exc['provenance']}), BOM has {entry['tag']} ({entry['provenance']})"
                )
                unexpected_unattested.append(
                    {
                        "module": mod,
                        "tag": entry["tag"],
                        "provenance": entry["provenance"],
                        "detail": detail,
                    }
                )
                errors.append(
                    f"Unexpected unattested BOM module {mod}@{entry['tag']} ({entry['provenance']}): {detail}"
                )
        for mod in sorted(policy_exc):
            exc = policy_exc[mod]
            if mod not in libraries:
                stale_exceptions.append(
                    {
                        "module": mod,
                        "tag": exc["tag"],
                        "provenance": exc["provenance"],
                        "status": "removed_from_bom",
                    }
                )
                errors.append(
                    f"Policy historical_attestation_exceptions references module {mod!r} not present in BOM"
                )
            elif libraries[mod]["slsa_attested"]:
                stale_exceptions.append(
                    {
                        "module": mod,
                        "tag": exc["tag"],
                        "provenance": exc["provenance"],
                        "status": "now_attested",
                        "current_tag": libraries[mod]["tag"],
                    }
                )
                if strict_attestations:
                    errors.append(
                        f"Strict attestation gate: stale policy exception for {mod!r} "
                        f"(now attested at {libraries[mod]['tag']})"
                    )

    if strict_attestations and declared_unattested:
        errors.append(
            f"Strict attestation gate failed: {len(declared_unattested)} BOM module(s) have "
            f"slsa_attested=false: {', '.join(declared_unattested)}"
        )

    # 3. Smoke workflow coverage analysis.
    scenario_reports: list[dict] = []
    installed_union_set: set[str] = set()
    exercised_union_set: set[str] = set()

    for sc in raw_scenarios:
        name = sc["name"]
        roots = sc["root_modules"]
        exercised = sc["exercised_modules"]

        unknown_roots = sorted(m for m in roots if m not in all_set)
        unknown_exercised = sorted(m for m in exercised if m not in all_set)
        if unknown_roots:
            errors.append(f"Smoke scenario {name!r} references unknown BOM root module(s): {unknown_roots}")
        if unknown_exercised:
            errors.append(f"Smoke scenario {name!r} references unknown BOM exercised module(s): {unknown_exercised}")

        if graph_valid and not unknown_roots:
            installed_set: set[str] = set()
            for r in roots:
                installed_set.add(r)
                installed_set.update(closures[r])
            installed = sorted(installed_set)
            not_installed_exercised = sorted(m for m in exercised if m in all_set and m not in installed_set)
            if not_installed_exercised:
                errors.append(
                    f"Smoke scenario {name!r} declares exercised module(s) outside its installed BOM closure: "
                    f"{not_installed_exercised}"
                )
            installed_only = sorted(installed_set - set(exercised))
            installed_union_set.update(installed_set)
        else:
            installed = None
            installed_only = None

        exercised_union_set.update(m for m in exercised if m in all_set)
        scenario_reports.append(
            {
                "name": name,
                "root_modules": roots,
                "installed_count": len(installed) if installed is not None else None,
                "installed_modules": installed,
                "exercised_count": len(exercised),
                "exercised_modules": exercised,
                "installed_only_count": len(installed_only) if installed_only is not None else None,
                "installed_only_modules": installed_only,
            }
        )

    eff_req_installed = require_full_smoke_coverage or bool(
        policy is not None and policy["require_full_installed_coverage"]
    )
    eff_req_exercised = require_full_exercised_coverage or bool(
        policy is not None and policy["require_full_exercised_coverage"]
    )

    if graph_valid:
        installed_union = sorted(installed_union_set)
        missing_installed = sorted(all_set - installed_union_set)
        installed_only_union = sorted(installed_union_set - exercised_union_set)
        if eff_req_installed and missing_installed:
            errors.append(
                f"Smoke installed coverage incomplete ({len(installed_union)}/{len(all_modules)}): "
                f"missing {', '.join(missing_installed)}"
            )
    else:
        installed_union = None
        missing_installed = None
        installed_only_union = None

    exercised_union = sorted(exercised_union_set)
    missing_exercised = sorted(all_set - exercised_union_set)
    if eff_req_exercised and missing_exercised:
        errors.append(
            f"Smoke exercised coverage incomplete ({len(exercised_union)}/{len(all_modules)}): "
            f"missing {', '.join(missing_exercised)}"
        )

    report = {
        "schema_version": 1,
        "ok": len(errors) == 0,
        "inputs": {
            "bom": str(bom_path),
            "workflow": str(workflow_path),
            "policy": str(policy_path) if policy_path is not None else None,
            "smoke_job": selected_job,
        },
        "graph": {
            "acyclic": shortest_cycle is None,
            "complete": len(missing_deps) == 0,
            "nodes_count": len(all_modules),
            "direct_edges_count": direct_edges,
            "transitive_pairs_count": transitive_pairs,
            "max_depth": max_depth,
            "missing_dependencies": missing_deps,
            "shortest_cycle": shortest_cycle,
            "shortest_cycle_text": " -> ".join(shortest_cycle) if shortest_cycle is not None else None,
        },
        "attestations": {
            "source": "bom_metadata_flags",
            "signature_check": "not_run",
            "mode": "strict" if strict_attestations else "informative",
            "declared_attested_count": len(declared_attested),
            "declared_unattested_count": len(declared_unattested),
            "declared_attested_modules": declared_attested,
            "declared_unattested_modules": declared_unattested,
            "all_positive_chains_count": len(all_positive_chains) if all_positive_chains is not None else None,
            "all_positive_chains": all_positive_chains,
            "chains_with_unattested_ancestors_count": chains_with_unattested_count,
            "policy_loaded": policy is not None,
            "accepted_historical_exceptions": accepted_historical,
            "unexpected_unattested": unexpected_unattested,
            "stale_policy_exceptions": stale_exceptions,
        },
        "smoke_coverage": {
            "scenario_count": len(scenario_reports),
            "require_full_installed_coverage": eff_req_installed,
            "require_full_exercised_coverage": eff_req_exercised,
            "total_modules": len(all_modules),
            "installed_union_count": len(installed_union) if installed_union is not None else None,
            "installed_union": installed_union,
            "missing_installed": missing_installed,
            "installed_only_union": installed_only_union,
            "exercised_union_count": len(exercised_union),
            "exercised_union": exercised_union,
            "missing_exercised": missing_exercised,
            "scenarios": scenario_reports,
        },
        "errors": errors,
    }
    return report, errors


def format_human_summary(report: dict) -> str:
    """Format a concise, readable summary of the coverage report."""
    g = report["graph"]
    a = report["attestations"]
    s = report["smoke_coverage"]
    lines: list[str] = []

    status = "PASS" if report["ok"] else "FAIL"
    lines.append(f"BOM & Clean-Room Smoke Coverage Report [{status}]")
    lines.append(f"  BOM:      {report['inputs']['bom']}")
    lines.append(f"  Workflow: {report['inputs']['workflow']} (job: {report['inputs']['smoke_job']})")
    if report["inputs"]["policy"] is not None:
        lines.append(f"  Policy:   {report['inputs']['policy']}")

    lines.append("Graph:")
    lines.append(f"  nodes:            {g['nodes_count']}")
    lines.append(f"  direct edges:     {g['direct_edges_count']}")
    tp = g["transitive_pairs_count"]
    lines.append(f"  transitive pairs: {tp if tp is not None else 'n/a (invalid graph)'}")
    if g["max_depth"] is not None:
        lines.append(f"  max DAG depth:    {g['max_depth']}")
    if g["shortest_cycle_text"] is not None:
        lines.append(f"  cycle (minimal):  {g['shortest_cycle_text']}")
    if g["missing_dependencies"]:
        lines.append("  missing deps:")
        for item in g["missing_dependencies"]:
            lines.append(f"    - {item['path_text']}")

    lines.append(f"BOM Attestation Metadata (mode={a['mode']}, signature_check={a['signature_check']}):")
    lines.append(
        f"  declared attested:   {a['declared_attested_count']}/{g['nodes_count']} "
        f"(unattested: {a['declared_unattested_count']})"
    )
    if a["all_positive_chains"] is not None:
        chains_str = ", ".join(a["all_positive_chains"]) if a["all_positive_chains"] else "(none)"
        lines.append(f"  all-positive chains: {a['all_positive_chains_count']} ({chains_str})")
    if a["declared_unattested_modules"]:
        lines.append(f"  unattested modules:  {', '.join(a['declared_unattested_modules'])}")
    if a["policy_loaded"]:
        lines.append(f"  policy historical:   {len(a['accepted_historical_exceptions'])} accepted")
        if a["unexpected_unattested"]:
            u_mods = ", ".join(item["module"] for item in a["unexpected_unattested"])
            lines.append(f"  unexpected unatt.:   {u_mods}")
        if a["stale_policy_exceptions"]:
            st_mods = ", ".join(
                f"{item['module']}({item['status']})" for item in a["stale_policy_exceptions"]
            )
            lines.append(f"  stale exceptions:    {st_mods}")

    lines.append(f"Clean-Room Smoke Coverage ({s['scenario_count']} scenarios):")
    inst_cnt = s["installed_union_count"]
    lines.append(
        f"  installed union:  {inst_cnt if inst_cnt is not None else 'n/a'}/{s['total_modules']}"
    )
    if s["missing_installed"]:
        lines.append(f"  missing installed: {', '.join(s['missing_installed'])}")
    lines.append(f"  exercised union:  {s['exercised_union_count']}/{s['total_modules']}")
    if s["installed_only_union"]:
        lines.append(f"  installed-only:   {', '.join(s['installed_only_union'])}")
    if s["missing_exercised"] and s["missing_exercised"] != s["installed_only_union"]:
        lines.append(f"  not exercised:    {', '.join(s['missing_exercised'])}")
    for sc in s["scenarios"]:
        ic = sc["installed_count"] if sc["installed_count"] is not None else "n/a"
        lines.append(
            f"  - {sc['name']}: roots=[{', '.join(sc['root_modules'])}] "
            f"installed={ic} exercised={sc['exercised_count']} "
            f"[{', '.join(sc['exercised_modules'])}]"
        )

    if report["errors"]:
        lines.append("Errors:")
        for err in report["errors"]:
            lines.append(f"  - {err}")

    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Compute BOM dependency graph metrics, declarative attestation chain counts, "
            "and clean-room smoke installed/exercised coverage."
        )
    )
    parser.add_argument("--bom", required=True, help="Path to BOM JSON file.")
    parser.add_argument("--workflow", required=True, help="Path to clean-room smoke workflow YAML file.")
    parser.add_argument(
        "--policy",
        default=None,
        help="Optional path to coverage policy JSON listing pinned historical attestation exceptions.",
    )
    parser.add_argument(
        "--smoke-job",
        default=None,
        help="Optional workflow job ID when multiple jobs declare strategy.matrix.include modules.",
    )
    parser.add_argument(
        "--strict-attestations",
        action="store_true",
        help="Fail closed if any BOM module declares slsa_attested=false (overrides informative mode).",
    )
    parser.add_argument(
        "--require-full-smoke-coverage",
        action="store_true",
        help="Fail closed if the installed smoke module union does not cover every BOM module.",
    )
    parser.add_argument(
        "--require-full-exercised-coverage",
        action="store_true",
        help="Fail closed if the directly exercised smoke module union does not cover every BOM module.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the full machine-readable report as JSON on stdout.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        report, errors = evaluate_report(
            bom_path=Path(args.bom),
            workflow_path=Path(args.workflow),
            policy_path=Path(args.policy) if args.policy is not None else None,
            smoke_job=args.smoke_job,
            strict_attestations=args.strict_attestations,
            require_full_smoke_coverage=args.require_full_smoke_coverage,
            require_full_exercised_coverage=args.require_full_exercised_coverage,
        )
    except InputError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=True))
    else:
        print(format_human_summary(report))

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
