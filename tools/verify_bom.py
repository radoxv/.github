#!/usr/bin/env python3
"""Verify or generate a reproducible V ecosystem Bill of Materials (BOM).

Pure Python standard library, fail-closed, with strict mechanism/policy separation:
all organization identifiers, hosts, repository lists, and provenance policies
live in the user-supplied BOM/policy JSON file rather than in code.
"""

from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

SCHEMA_VERSION = 1
ORG_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
REPO_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
MODULE_RE = re.compile(r"^[a-z][a-z0-9_]*$")
SEMVER_RE = re.compile(r"^([0-9]+)\.([0-9]+)\.([0-9]+)$")
TAG_RE = re.compile(r"^v([0-9]+)\.([0-9]+)\.([0-9]+)$")
SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
VMOD_NAME_RE = re.compile(r"^[ \t]*name:[ \t]*'([a-z][a-z0-9_]*)'[ \t]*,?[ \t]*$", re.M)
VMOD_VER_RE = re.compile(r"^[ \t]*version:[ \t]*'([^'\n]*)'[ \t]*,?[ \t]*$", re.M)
MANIFEST_TOKEN_RE = re.compile(
    r"""//[^\n]*|/\*[\s\S]*?\*/|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|dependencies\s*:\s*\[|\]"""
)
MAX_PAGES = 20


class BomError(RuntimeError):
    """Raised when BOM validation or generation fails."""


def semver_tuple(tag: str) -> tuple[int, int, int] | None:
    match = TAG_RE.fullmatch(tag)
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def parse_vmod_metadata(text: str, host: str, org: str) -> tuple[str, str, list[str]]:
    """Return (module_name, version, sorted_direct_org_deps) from v.mod."""
    names = VMOD_NAME_RE.findall(text)
    if len(names) != 1:
        raise BomError(f"v.mod must declare exactly one valid module name, found {names!r}")
    versions = VMOD_VER_RE.findall(text)
    if len(versions) != 1 or not SEMVER_RE.fullmatch(versions[0]):
        raise BomError(f"v.mod must declare one semver version, found {versions!r}")

    dep_prefix = re.escape(f"{host.rstrip('/')}/{org}/")
    dep_url_re = re.compile(rf"^{dep_prefix}([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
    deps: set[str] = set()
    in_deps = False
    found_deps_block = False
    for match in MANIFEST_TOKEN_RE.finditer(text):
        tok = match.group(0)
        if tok.startswith("//") or tok.startswith("/*"):
            continue
        if not in_deps:
            if tok.startswith("dependencies") and tok.endswith("["):
                in_deps = True
                found_deps_block = True
            continue
        if tok == "]":
            in_deps = False
            continue
        if len(tok) >= 2 and tok[0] in ("'", '"') and tok[-1] == tok[0]:
            url = tok[1:-1].strip()
            dep_match = dep_url_re.fullmatch(url)
            if dep_match is None:
                raise BomError(f"Unsupported external dependency URL in v.mod: {url!r}")
            deps.add(dep_match.group(1))
    if not found_deps_block or in_deps:
        raise BomError("v.mod must contain a well-formed dependencies: [...] block")
    return names[0], versions[0], sorted(deps)


def resolve_token(token_env: str | None) -> str:
    if token_env:
        val = os.environ.get(token_env, "").strip()
        if not val:
            raise BomError(f"Requested token environment variable {token_env!r} is empty or unset")
        return val
    for candidate in ("GH_TOKEN", "GITHUB_TOKEN"):
        val = os.environ.get(candidate, "").strip()
        if val:
            return val
    return ""


def _next_link(link_header: str | None) -> str | None:
    if not link_header:
        return None
    for part in link_header.split(","):
        match = re.match(r'\s*<([^>]+)>\s*;\s*rel="next"\s*$', part)
        if match:
            return match.group(1)
    return None


def _is_rate_limited(code: int, headers: object, body: str) -> bool:
    if code == 429:
        return True
    if code == 403:
        rem = getattr(headers, "get", lambda *_: "")("x-ratelimit-remaining", "")
        if rem == "0" or "rate limit" in body.lower():
            return True
    return False


def validate_provenance_policy(prov_notes: object) -> tuple[str, str, str, dict[str, str]]:
    """Validate provenance_notes policy object and return (attested_cat, predicate_type, builder_prefix, categories)."""
    if not isinstance(prov_notes, dict):
        raise BomError("provenance_notes must be a JSON object")
    if not isinstance(prov_notes.get("summary"), str) or not prov_notes["summary"].strip():
        raise BomError("provenance_notes.summary must be a non-empty string")
    attested_cat = prov_notes.get("attested_category")
    if not isinstance(attested_cat, str) or not attested_cat.strip():
        raise BomError("provenance_notes.attested_category must be a non-empty string")
    predicate_type = prov_notes.get("slsa_predicate_type")
    if not isinstance(predicate_type, str) or not predicate_type.startswith("https://"):
        raise BomError("provenance_notes.slsa_predicate_type must be an https:// URI string")
    builder_prefix = prov_notes.get("trusted_builder_prefix", "")
    if builder_prefix != "" and (not isinstance(builder_prefix, str) or not builder_prefix.startswith("https://")):
        raise BomError("provenance_notes.trusted_builder_prefix must be an https:// URI prefix or empty string")
    categories = prov_notes.get("categories")
    if not isinstance(categories, dict) or attested_cat not in categories:
        raise BomError(f"provenance_notes.categories must be an object containing {attested_cat!r}")
    for key, desc in categories.items():
        if not isinstance(key, str) or not key or not isinstance(desc, str) or not desc.strip():
            raise BomError(f"Invalid provenance_notes.categories entry: {key!r}")
    return attested_cat, predicate_type, builder_prefix, categories


def verify_slsa_statement_payload(
    att_record: object,
    *,
    repo: str,
    tag: str,
    commit_sha: str,
    tarball: str,
    tarball_sha256: str,
    host: str,
    predicate_type: str,
    trusted_builder_prefix: str,
) -> bool:
    """Inspect a GitHub attestation DSSE payload and confirm SLSA provenance metadata matches the BOM entry.

    Raises BomError if the attestation record structure or DSSE payload is malformed; returns False
    only for well-formed statements whose predicate, subject, workflow, commit, or builder do not match.
    """
    if not isinstance(att_record, dict):
        raise BomError(f"Malformed attestation record for {repo}@{tag}: expected JSON object")
    bundle = att_record.get("bundle")
    if not isinstance(bundle, dict):
        raise BomError(f"Malformed attestation record for {repo}@{tag}: missing 'bundle' object")
    envelope = bundle.get("dsseEnvelope")
    if not isinstance(envelope, dict):
        raise BomError(f"Malformed attestation record for {repo}@{tag}: missing 'dsseEnvelope' object")
    raw_payload = envelope.get("payload")
    if not isinstance(raw_payload, str) or not raw_payload:
        raise BomError(f"Malformed attestation record for {repo}@{tag}: missing base64 DSSE payload")
    try:
        stmt = json.loads(base64.b64decode(raw_payload).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as err:
        raise BomError(f"Malformed DSSE payload in attestation for {repo}@{tag}: {err}") from err
    if not isinstance(stmt, dict) or not isinstance(stmt.get("predicateType"), str):
        raise BomError(f"Malformed in-toto statement in attestation for {repo}@{tag}")
    if stmt.get("predicateType") != predicate_type:
        return False

    subjects = stmt.get("subject")
    if not isinstance(subjects, list):
        return False
    subject_ok = any(
        isinstance(subj, dict)
        and subj.get("name") == tarball
        and isinstance(subj.get("digest"), dict)
        and subj["digest"].get("sha256") == tarball_sha256
        for subj in subjects
    )
    if not subject_ok:
        return False

    predicate = stmt.get("predicate")
    if not isinstance(predicate, dict):
        return False
    build_def = predicate.get("buildDefinition")
    if not isinstance(build_def, dict):
        return False
    ext_params = build_def.get("externalParameters")
    workflow = ext_params.get("workflow") if isinstance(ext_params, dict) else None
    if not isinstance(workflow, dict):
        return False
    if workflow.get("repository") != f"{host}/{repo}":
        return False
    if workflow.get("ref") != f"refs/tags/{tag}":
        return False

    resolved_deps = build_def.get("resolvedDependencies")
    if not isinstance(resolved_deps, list):
        return False
    commit_ok = any(
        isinstance(dep, dict)
        and isinstance(dep.get("digest"), dict)
        and dep["digest"].get("gitCommit") == commit_sha
        for dep in resolved_deps
    )
    if not commit_ok:
        return False

    if trusted_builder_prefix:
        run_details = predicate.get("runDetails")
        builder = run_details.get("builder") if isinstance(run_details, dict) else None
        builder_id = builder.get("id") if isinstance(builder, dict) else None
        if not isinstance(builder_id, str) or not builder_id.startswith(trusted_builder_prefix):
            return False

    return True


class _SafeHttpsRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Restrict HTTP redirects during asset downloads to HTTPS on trusted origins."""

    def __init__(self, allowed_hosts: set[str]) -> None:
        super().__init__()
        self.allowed_hosts = allowed_hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        parsed = urllib.parse.urlparse(newurl)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or not host:
            raise BomError(f"Refusing non-HTTPS or malformed redirect URL: {newurl!r}")
        if not (
            host in self.allowed_hosts
            or host.endswith(".githubusercontent.com")
            or host.endswith(".github.com")
        ):
            raise BomError(f"Refusing redirect to untrusted host {host!r}: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def validate_api_digest_field(digest_val: object, *, label: str) -> str | None:
    """Validate optional GitHub release asset digest field; return 64-hex sha256 or None if absent/null."""
    if digest_val is None:
        return None
    if not isinstance(digest_val, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest_val):
        raise BomError(f"Invalid or unsupported API digest for {label}: {digest_val!r}")
    return digest_val.split(":", 1)[1]


def validate_drift_evidence(
    doc: object,
    *,
    repo: str,
    tag: str,
    commit_sha: str,
    tarball: str,
    tarball_sha256: str,
) -> None:
    """Strictly validate a drift-gate-evidence.json schema v1 receipt."""
    if not isinstance(doc, dict):
        raise BomError("drift-gate-evidence.json must be a JSON object")
    if type(doc.get("schema_version")) is not int or doc["schema_version"] != 1:
        raise BomError(f"drift-gate-evidence.json has unsupported schema_version: {doc.get('schema_version')!r}")
    for key, expected in (
        ("repo", repo),
        ("tag", tag),
        ("commit_sha", commit_sha),
        ("tarball", tarball),
        ("tarball_sha256", tarball_sha256),
    ):
        if doc.get(key) != expected:
            raise BomError(f"drift-gate-evidence.json {key!r} mismatch ({doc.get(key)!r} != {expected!r})")
    if type(doc.get("gate_passed")) is not bool or doc["gate_passed"] is not True:
        raise BomError(f"drift-gate-evidence.json gate_passed must be true, got {doc.get('gate_passed')!r}")
    mode = doc.get("gate_mode")
    if mode not in ("oss-contract-gate", "enterprise-mutation-gate"):
        raise BomError(f"drift-gate-evidence.json unsupported gate_mode: {mode!r}")
    mut_incl = doc.get("mutation_proofs_included")
    if type(mut_incl) is not bool or mut_incl != (mode == "enterprise-mutation-gate"):
        raise BomError(
            f"drift-gate-evidence.json contradictory mutation_proofs_included={mut_incl!r} for gate_mode={mode!r}"
        )
    cli_ver = doc.get("drift_cli_version")
    cli_rep = doc.get("drift_cli_reported")
    if not isinstance(cli_ver, str) or not SEMVER_RE.fullmatch(cli_ver):
        raise BomError(f"drift-gate-evidence.json invalid drift_cli_version: {cli_ver!r}")
    rep_tokens = cli_rep.split() if isinstance(cli_rep, str) else []
    if len(rep_tokens) < 2 or rep_tokens[0] != "drift" or rep_tokens[1] != cli_ver:
        raise BomError(f"drift-gate-evidence.json invalid drift_cli_reported: {cli_rep!r}")
    if not isinstance(doc.get("config_sha256"), str) or not SHA256_RE.fullmatch(doc["config_sha256"]):
        raise BomError("drift-gate-evidence.json invalid config_sha256")
    bp_sha = doc.get("bridge_provenance_sha256")
    if bp_sha is not None and (not isinstance(bp_sha, str) or not SHA256_RE.fullmatch(bp_sha)):
        raise BomError("drift-gate-evidence.json invalid bridge_provenance_sha256")
    cfiles = doc.get("contract_files")
    contracts = doc.get("contracts")
    if not isinstance(cfiles, list) or not cfiles or not isinstance(contracts, list) or len(contracts) != len(cfiles):
        raise BomError("drift-gate-evidence.json missing or mismatched contract_files/contracts")
    for cf in cfiles:
        if (
            not isinstance(cf, dict)
            or not isinstance(cf.get("path"), str)
            or not cf["path"]
            or not isinstance(cf.get("sha256"), str)
            or not SHA256_RE.fullmatch(cf["sha256"])
        ):
            raise BomError(f"drift-gate-evidence.json malformed contract_files entry: {cf!r}")
    seen_cids: set[str] = set()
    for c in contracts:
        cid = c.get("contract") if isinstance(c, dict) else None
        if (
            not isinstance(c, dict)
            or not isinstance(cid, str)
            or not cid
            or cid in seen_cids
            or not isinstance(c.get("digest"), str)
            or not c["digest"]
            or not isinstance(c.get("ref"), str)
            or not c["ref"]
            or type(c.get("ok")) is not bool
            or c["ok"] is not True
            or c.get("approval") != "current"
            or c.get("config") != "current"
            or type(c.get("findings_count")) is not int
            or c["findings_count"] != 0
            or type(c.get("events")) is not int
            or c["events"] <= 0
            or type(c.get("cases_total")) is not int
            or c["cases_total"] <= 0
            or type(c.get("cases_verified")) is not int
            or c["cases_verified"] != c["cases_total"]
        ):
            raise BomError(f"drift-gate-evidence.json invalid contract verdict: {c!r}")
        seen_cids.add(cid)
        muts = c.get("mutations")
        if mut_incl:
            if (
                not isinstance(muts, dict)
                or type(muts.get("ok")) is not bool
                or muts["ok"] is not True
                or not isinstance(muts.get("manifest"), str)
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", muts["manifest"])
                or type(muts.get("killed")) is not int
                or muts["killed"] <= 0
                or type(muts.get("survived")) is not int
                or muts["survived"] != 0
                or type(muts.get("missing")) is not int
                or muts["missing"] != 0
                or type(muts.get("inconclusive")) is not int
                or muts["inconclusive"] != 0
            ):
                raise BomError(f"drift-gate-evidence.json invalid Enterprise mutation summary: {muts!r}")
        elif muts is not None:
            raise BomError(f"drift-gate-evidence.json unexpected mutations payload in OSS mode: {muts!r}")


class GitHubClient:
    """Minimal stdlib GitHub REST client with retries, rate-limit diagnostics, and public-read fallback."""

    def __init__(self, api_url: str, token: str) -> None:
        self.api_url = api_url.rstrip("/")
        if not self.api_url.startswith("https://"):
            raise BomError(f"api_url must use https://, got {api_url!r}")
        self.token = token

    def get_json(
        self,
        path_or_url: str,
        *,
        allow_404: bool = False,
        allow_public_fallback: bool = True,
        use_token: bool = True,
    ) -> tuple[object | None, str | None, int]:
        url = path_or_url if path_or_url.startswith("https://") else f"{self.api_url}/{path_or_url.lstrip('/')}"
        if not url.startswith(self.api_url + "/"):
            raise BomError(f"Refusing cross-origin API request: {url}")
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "v-ecosystem-bom-verifier",
        }
        if use_token and self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        for attempt in range(3):
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    try:
                        data = json.loads(resp.read().decode("utf-8"))
                    except (ValueError, UnicodeDecodeError) as err:
                        raise BomError(f"Malformed JSON from {url}: {err}")
                    return data, resp.headers.get("Link"), resp.status
            except urllib.error.HTTPError as err:
                try:
                    body = err.read().decode("utf-8", errors="replace").strip()
                except (OSError, http.client.HTTPException) as read_err:
                    if attempt < 2:
                        time.sleep(2 * (attempt + 1))
                        continue
                    raise BomError(
                        f"GitHub API error ({err.code}) with interrupted body for {url}: {read_err}"
                    ) from read_err
                if allow_404 and err.code == 404:
                    try:
                        err_json = json.loads(body) if body else None
                    except ValueError:
                        err_json = None
                    return err_json, None, 404
                if _is_rate_limited(err.code, err.headers, body):
                    retry_after_raw = err.headers.get("retry-after", "")
                    wait_s = int(retry_after_raw) if retry_after_raw.isdigit() else 0
                    if attempt < 2 and 0 < wait_s <= 15:
                        time.sleep(wait_s)
                        continue
                    reset = err.headers.get("x-ratelimit-reset", "unknown")
                    mode = "authenticated" if (use_token and self.token) else "unauthenticated"
                    raise BomError(
                        f"GitHub API rate limit exceeded ({mode}, HTTP {err.code}, reset={reset}) for {url}"
                    )
                if err.code == 403 and allow_public_fallback and use_token and self.token:
                    # Token may lack optional scopes (e.g. attestations: read) on public repos;
                    # retry once without Authorization header so public endpoints remain accessible.
                    return self.get_json(
                        url,
                        allow_404=allow_404,
                        allow_public_fallback=False,
                        use_token=False,
                    )
                if err.code in (500, 502, 503, 504) and attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise BomError(f"GitHub API error ({err.code}) for {url}: {body or err.reason}")
            except (OSError, http.client.HTTPException) as err:
                if attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise BomError(f"GitHub API network error for {url}: {err}")
        raise BomError(f"GitHub API request exhausted retries: {url}")

    def _download_opener(self, allowed_host: str) -> urllib.request.OpenerDirector:
        hosts = {
            (urllib.parse.urlparse(allowed_host).hostname or "").lower(),
            (urllib.parse.urlparse(self.api_url).hostname or "").lower(),
        }
        hosts.discard("")
        return urllib.request.build_opener(_SafeHttpsRedirectHandler(hosts))

    def get_paginated_list(self, path: str) -> list[dict]:
        items: list[dict] = []
        url: str | None = f"{self.api_url}/{path.lstrip('/')}"
        pages = 0
        while url is not None:
            pages += 1
            if pages > MAX_PAGES:
                raise BomError(f"Exceeded pagination cap ({MAX_PAGES}) for {path}")
            payload, link, _ = self.get_json(url)
            if not isinstance(payload, list):
                raise BomError(f"Expected JSON list from {url}")
            items.extend(payload)
            nxt = _next_link(link)
            if nxt is not None and not nxt.startswith(self.api_url + "/"):
                raise BomError(f"Refusing cross-origin pagination link: {nxt}")
            url = nxt
        return items

    def _validate_download_url(self, url: object, allowed_host: str) -> str:
        if not isinstance(url, str) or not url.startswith("https://"):
            raise BomError(f"Refusing invalid or non-HTTPS download URL: {url!r}")
        allowed_prefix = allowed_host.rstrip("/") + "/"
        if not (url.startswith(allowed_prefix) or url.startswith(self.api_url + "/")):
            raise BomError(f"Refusing unexpected download origin: {url}")
        return url

    def get_bytes_url(self, url: object, allowed_host: str) -> bytes:
        checked_url = self._validate_download_url(url, allowed_host)
        headers = {"User-Agent": "v-ecosystem-bom-verifier"}
        opener = self._download_opener(allowed_host)
        for attempt in range(3):
            req = urllib.request.Request(checked_url, headers=headers)
            try:
                with opener.open(req, timeout=30) as resp:
                    return resp.read()
            except urllib.error.HTTPError as err:
                if err.code in (500, 502, 503, 504) and attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise BomError(f"Download failed ({err.code}) for {checked_url}: {err.reason}")
            except (OSError, http.client.HTTPException) as err:
                if attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise BomError(f"Download network error for {checked_url}: {err}")
        raise BomError(f"Download exhausted retries: {checked_url}")

    def get_text_url(self, url: object, allowed_host: str) -> str:
        raw = self.get_bytes_url(url, allowed_host)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError as err:
            raise BomError(f"Non-UTF-8 response downloading {url}: {err}") from err

    def stream_sha256_url(self, url: object, allowed_host: str) -> str:
        checked_url = self._validate_download_url(url, allowed_host)
        headers = {"User-Agent": "v-ecosystem-bom-verifier"}
        opener = self._download_opener(allowed_host)
        for attempt in range(3):
            req = urllib.request.Request(checked_url, headers=headers)
            try:
                hasher = hashlib.sha256()
                with opener.open(req, timeout=60) as resp:
                    for chunk in iter(lambda: resp.read(65536), b""):
                        hasher.update(chunk)
                return hasher.hexdigest()
            except urllib.error.HTTPError as err:
                if err.code in (500, 502, 503, 504) and attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise BomError(f"Tarball download failed ({err.code}) for {checked_url}: {err.reason}")
            except (OSError, http.client.HTTPException) as err:
                if attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise BomError(f"Tarball download network error for {checked_url}: {err}")
        raise BomError(f"Tarball download exhausted retries: {checked_url}")

    def get_repo_file_at_ref(self, repo: str, path: str, ref: str) -> str:
        encoded_path = urllib.parse.quote(path, safe="/")
        encoded_ref = urllib.parse.quote(ref, safe="")
        payload, _, _ = self.get_json(f"repos/{repo}/contents/{encoded_path}?ref={encoded_ref}")
        if not isinstance(payload, dict) or payload.get("encoding") != "base64" or not isinstance(payload.get("content"), str):
            raise BomError(f"Could not read base64 file {path!r} from {repo}@{ref}")
        return base64.b64decode(payload["content"]).decode("utf-8")

    def resolve_tag_commit_sha(self, repo: str, tag: str) -> str:
        encoded_tag = urllib.parse.quote(tag, safe="")
        payload, _, _ = self.get_json(f"repos/{repo}/git/ref/tags/{encoded_tag}")
        if not isinstance(payload, dict) or not isinstance(payload.get("object"), dict):
            raise BomError(f"Invalid tag ref response for {repo}@{tag}")
        obj = payload["object"]
        sha = obj.get("sha", "")
        obj_type = obj.get("type", "")
        if obj_type == "tag":
            tag_obj, _, _ = self.get_json(f"repos/{repo}/git/tags/{sha}")
            if not isinstance(tag_obj, dict) or not isinstance(tag_obj.get("object"), dict):
                raise BomError(f"Invalid annotated tag object for {repo}@{tag}")
            sha = tag_obj["object"].get("sha", "")
            obj_type = tag_obj["object"].get("type", "")
        if obj_type != "commit" or not SHA1_RE.fullmatch(sha):
            raise BomError(f"Tag {repo}@{tag} did not resolve to a commit SHA (type={obj_type!r}, sha={sha!r})")
        return sha

    def check_slsa_provenance(
        self,
        *,
        repo: str,
        tag: str,
        commit_sha: str,
        tarball: str,
        tarball_sha256: str,
        host: str,
        predicate_type: str,
        trusted_builder_prefix: str,
    ) -> bool:
        """Return True iff a matching SLSA provenance attestation payload exists; raise BomError on API failure."""
        encoded_pred = urllib.parse.quote(predicate_type, safe="")
        payload, _, status = self.get_json(
            f"repos/{repo}/attestations/sha256:{tarball_sha256}?predicate_type={encoded_pred}",
            allow_404=True,
            allow_public_fallback=True,
        )
        if status == 404:
            # GitHub returns HTTP 404 Not Found with attestations documentation_url when no record exists
            # for a digest on an existing repository.
            if (
                isinstance(payload, dict)
                and payload.get("message") == "Not Found"
                and "attestations" in str(payload.get("documentation_url", ""))
            ):
                return False
            raise BomError(
                f"Ambiguous HTTP 404 querying attestations for {repo}@{tag} (payload={payload!r})"
            )
        if not isinstance(payload, dict) or not isinstance(payload.get("attestations"), list):
            raise BomError(f"Unexpected attestation API response shape for {repo}@{tag}")
        return any(
            verify_slsa_statement_payload(
                rec,
                repo=repo,
                tag=tag,
                commit_sha=commit_sha,
                tarball=tarball,
                tarball_sha256=tarball_sha256,
                host=host,
                predicate_type=predicate_type,
                trusted_builder_prefix=trusted_builder_prefix,
            )
            for rec in payload["attestations"]
        )


def parse_external_sha256sums(text: str, expected_filename: str) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) != 1:
        raise BomError(f"SHA256SUMS for {expected_filename} must have 1 entry, got {len(lines)}")
    match = re.fullmatch(r"([0-9a-f]{64}) [ *](.+)", lines[0])
    if not match or match.group(2) != expected_filename:
        raise BomError(f"SHA256SUMS entry does not match {expected_filename!r}: {lines[0]!r}")
    return match.group(1)


def validate_bom_offline(data: object) -> dict:
    """Validate BOM schema, field formats, provenance policy invariants, and DAG acyclicity."""
    if not isinstance(data, dict):
        raise BomError("BOM root must be a JSON object")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise BomError(f"Unsupported BOM schema_version: {data.get('schema_version')!r} (expected {SCHEMA_VERSION})")

    org = data.get("organization")
    if not isinstance(org, str) or not ORG_RE.fullmatch(org):
        raise BomError(f"Invalid organization: {org!r}")

    host = data.get("host")
    if not isinstance(host, str) or not host.startswith("https://") or host.endswith("/"):
        raise BomError(f"host must be an https:// origin without trailing slash, got {host!r}")

    api_url = data.get("api_url")
    if not isinstance(api_url, str) or not api_url.startswith("https://") or api_url.endswith("/"):
        raise BomError(f"api_url must be an https:// origin without trailing slash, got {api_url!r}")

    toolchain = data.get("toolchain")
    if not isinstance(toolchain, dict):
        raise BomError("toolchain must be a JSON object")
    tc_ver = toolchain.get("v_version")
    tc_commit = toolchain.get("v_commit")
    if not isinstance(tc_ver, str) or not SEMVER_RE.fullmatch(tc_ver):
        raise BomError(f"Invalid toolchain.v_version: {tc_ver!r}")
    if not isinstance(tc_commit, str) or not SHA1_RE.fullmatch(tc_commit):
        raise BomError(f"Invalid toolchain.v_commit: {tc_commit!r}")

    attested_cat, _, _, categories = validate_provenance_policy(data.get("provenance_notes"))

    libraries = data.get("libraries")
    if not isinstance(libraries, list) or not libraries:
        raise BomError("libraries must be a non-empty JSON array")

    seen_modules: set[str] = set()
    seen_repos: set[str] = set()
    module_order: list[str] = []
    dep_graph: dict[str, list[str]] = {}

    for idx, entry in enumerate(libraries):
        if not isinstance(entry, dict):
            raise BomError(f"libraries[{idx}] must be a JSON object")
        repo = entry.get("repo")
        module = entry.get("module")
        tag = entry.get("tag")
        commit_sha = entry.get("commit_sha")
        v_version = entry.get("v_version")
        v_commit = entry.get("v_commit")
        tarball = entry.get("tarball")
        tarball_sha256 = entry.get("tarball_sha256")
        slsa_attested = entry.get("slsa_attested")
        provenance = entry.get("provenance")
        deps = entry.get("dependencies")

        if not isinstance(module, str) or not MODULE_RE.fullmatch(module):
            raise BomError(f"libraries[{idx}].module is invalid: {module!r}")
        if module.lower() in seen_modules:
            raise BomError(f"Duplicate module in BOM: {module!r}")
        seen_modules.add(module.lower())
        module_order.append(module)

        if not isinstance(repo, str) or "/" not in repo:
            raise BomError(f"{module}: invalid repo {repo!r}")
        repo_org, repo_name = repo.split("/", 1)
        if repo_org != org or not REPO_NAME_RE.fullmatch(repo_name):
            raise BomError(f"{module}: repo {repo!r} does not belong to organization {org!r}")
        if repo.lower() in seen_repos:
            raise BomError(f"Duplicate repo in BOM: {repo!r}")
        seen_repos.add(repo.lower())

        tag_match = TAG_RE.fullmatch(tag) if isinstance(tag, str) else None
        if not tag_match:
            raise BomError(f"{module}: tag must match vX.Y.Z, got {tag!r}")
        ver_str = tag[1:]

        if not isinstance(commit_sha, str) or not SHA1_RE.fullmatch(commit_sha):
            raise BomError(f"{module}: commit_sha must be 40 lowercase hex chars, got {commit_sha!r}")
        if not isinstance(v_version, str) or not SEMVER_RE.fullmatch(v_version):
            raise BomError(f"{module}: invalid v_version {v_version!r}")
        if not isinstance(v_commit, str) or not SHA1_RE.fullmatch(v_commit):
            raise BomError(f"{module}: invalid v_commit {v_commit!r}")
        expected_tarball = f"{module}-{ver_str}.tar.gz"
        if tarball != expected_tarball:
            raise BomError(f"{module}: tarball {tarball!r} must equal {expected_tarball!r}")
        if not isinstance(tarball_sha256, str) or not SHA256_RE.fullmatch(tarball_sha256):
            raise BomError(f"{module}: tarball_sha256 must be 64 lowercase hex chars, got {tarball_sha256!r}")
        if type(slsa_attested) is not bool:
            raise BomError(f"{module}: slsa_attested must be a boolean")
        if not isinstance(provenance, str) or provenance not in categories:
            raise BomError(f"{module}: unknown provenance category {provenance!r}")
        if slsa_attested and provenance != attested_cat:
            raise BomError(f"{module}: slsa_attested=true requires provenance={attested_cat!r}")
        if not slsa_attested and provenance == attested_cat:
            raise BomError(f"{module}: slsa_attested=false cannot use provenance={attested_cat!r}")
        if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
            raise BomError(f"{module}: dependencies must be a list of strings")
        if deps != sorted(set(deps)):
            raise BomError(f"{module}: dependencies must be sorted and deduplicated: {deps!r}")
        if module in deps:
            raise BomError(f"{module}: self-dependency is forbidden")
        dep_graph[module] = deps

    if module_order != sorted(module_order):
        raise BomError("libraries must be sorted canonically by module name")

    # Validate dependency closure and DAG acyclicity (DFS three-color check).
    all_mods = set(dep_graph)
    for mod, deps in dep_graph.items():
        unknown = [d for d in deps if d not in all_mods]
        if unknown:
            raise BomError(f"{mod}: dependencies not present in BOM: {unknown}")

    color: dict[str, int] = {}

    def dfs(node: str, trail: list[str]) -> None:
        color[node] = 1
        for dep in dep_graph[node]:
            state = color.get(dep, 0)
            if state == 1:
                cycle = " -> ".join(trail[trail.index(dep):] + [dep])
                raise BomError(f"Dependency cycle detected in BOM: {cycle}")
            if state == 0:
                dfs(dep, trail + [dep])
        color[node] = 2

    for mod in module_order:
        if color.get(mod, 0) == 0:
            dfs(mod, [mod])

    return data


def verify_entry_online(
    client: GitHubClient,
    entry: dict,
    host: str,
    org: str,
    *,
    predicate_type: str,
    trusted_builder_prefix: str,
    check_attestations: bool,
    check_latest: bool,
    verify_tarballs: bool,
    require_drift_evidence: bool = False,
) -> list[str]:
    errors: list[str] = []
    repo = entry["repo"]
    module = entry["module"]
    tag = entry["tag"]
    commit_sha = entry["commit_sha"]
    tarball = entry["tarball"]
    tarball_sha256 = entry["tarball_sha256"]

    try:
        resolved_sha = client.resolve_tag_commit_sha(repo, tag)
        if resolved_sha != commit_sha:
            errors.append(f"{repo}@{tag}: commit_sha mismatch (BOM={commit_sha}, live={resolved_sha})")

        encoded_tag = urllib.parse.quote(tag, safe="")
        rel, _, _ = client.get_json(f"repos/{repo}/releases/tags/{encoded_tag}")
        if not isinstance(rel, dict):
            errors.append(f"{repo}@{tag}: GitHub Release not found")
            return errors
        if rel.get("draft"):
            errors.append(f"{repo}@{tag}: GitHub Release is a draft")

        assets = {
            a["name"]: a for a in rel.get("assets", []) if isinstance(a, dict) and "name" in a
        }
        tar_asset = assets.get(tarball)
        sums_asset = assets.get("SHA256SUMS")
        if tar_asset is None:
            errors.append(f"{repo}@{tag}: missing release asset {tarball!r}")
        if sums_asset is None:
            errors.append(f"{repo}@{tag}: missing release asset 'SHA256SUMS'")
        if tar_asset is not None and sums_asset is not None:
            declared = validate_api_digest_field(tar_asset.get("digest"), label=f"{repo}@{tag} {tarball}")
            if declared is not None and declared != tarball_sha256:
                errors.append(
                    f"{repo}@{tag}: GitHub API digest mismatch (BOM={tarball_sha256}, live={declared})"
                )
            sums_raw = client.get_bytes_url(sums_asset.get("browser_download_url"), host)
            sums_actual_sha = hashlib.sha256(sums_raw).hexdigest()
            declared_sums = validate_api_digest_field(sums_asset.get("digest"), label=f"{repo}@{tag} SHA256SUMS")
            if declared_sums is not None and declared_sums != sums_actual_sha:
                errors.append(
                    f"{repo}@{tag}: SHA256SUMS API digest mismatch (api={declared_sums}, actual={sums_actual_sha})"
                )
            try:
                sums_txt = sums_raw.decode("utf-8")
            except UnicodeDecodeError as err:
                raise BomError(f"{repo}@{tag}: non-UTF-8 SHA256SUMS: {err}") from err
            sums_digest = parse_external_sha256sums(sums_txt, tarball)
            if sums_digest != tarball_sha256:
                errors.append(
                    f"{repo}@{tag}: SHA256SUMS mismatch (BOM={tarball_sha256}, live={sums_digest})"
                )
            if verify_tarballs:
                actual_tar_sha = client.stream_sha256_url(tar_asset.get("browser_download_url"), host)
                if actual_tar_sha != tarball_sha256:
                    errors.append(
                        f"{repo}@{tag}: downloaded tarball SHA-256 mismatch "
                        f"(BOM={tarball_sha256}, actual={actual_tar_sha})"
                    )

        drift_asset = assets.get("drift-gate-evidence.json")
        drift_sha: str | None = None
        if drift_asset is None and require_drift_evidence and entry["slsa_attested"]:
            errors.append(
                f"{repo}@{tag}: missing required release asset 'drift-gate-evidence.json' "
                "(required by --require-drift-evidence for SLSA-attested releases)"
            )
        if drift_asset is not None:
            drift_raw = client.get_bytes_url(drift_asset.get("browser_download_url"), host)
            drift_sha = hashlib.sha256(drift_raw).hexdigest()
            declared_drift = validate_api_digest_field(
                drift_asset.get("digest"), label=f"{repo}@{tag} drift-gate-evidence.json"
            )
            if declared_drift is not None and declared_drift != drift_sha:
                errors.append(
                    f"{repo}@{tag}: drift-gate-evidence.json API digest mismatch "
                    f"(api={declared_drift}, actual={drift_sha})"
                )
            try:
                drift_doc = json.loads(drift_raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as err:
                errors.append(f"{repo}@{tag}: malformed drift-gate-evidence.json: {err}")
            else:
                validate_drift_evidence(
                    drift_doc,
                    repo=repo,
                    tag=tag,
                    commit_sha=commit_sha,
                    tarball=tarball,
                    tarball_sha256=tarball_sha256,
                )

        live_vver = client.get_repo_file_at_ref(repo, ".v-version", commit_sha).strip()
        if live_vver != entry["v_version"]:
            errors.append(f"{repo}@{tag}: .v-version mismatch (BOM={entry['v_version']}, live={live_vver})")
        live_vcom = client.get_repo_file_at_ref(repo, "tools/v-commit", commit_sha).strip()
        if live_vcom != entry["v_commit"]:
            errors.append(f"{repo}@{tag}: tools/v-commit mismatch (BOM={entry['v_commit']}, live={live_vcom})")

        vmod_txt = client.get_repo_file_at_ref(repo, "v.mod", commit_sha)
        mod_name, mod_ver, mod_deps = parse_vmod_metadata(vmod_txt, host, org)
        if mod_name != module:
            errors.append(f"{repo}@{tag}: v.mod name mismatch (BOM={module}, live={mod_name})")
        if f"v{mod_ver}" != tag:
            errors.append(f"{repo}@{tag}: v.mod version {mod_ver!r} does not match tag {tag!r}")
        if mod_deps != entry["dependencies"]:
            errors.append(f"{repo}@{tag}: dependencies mismatch (BOM={entry['dependencies']}, live={mod_deps})")

        if check_attestations:
            live_att = client.check_slsa_provenance(
                repo=repo,
                tag=tag,
                commit_sha=commit_sha,
                tarball=tarball,
                tarball_sha256=tarball_sha256,
                host=host,
                predicate_type=predicate_type,
                trusted_builder_prefix=trusted_builder_prefix,
            )
            if live_att != entry["slsa_attested"]:
                errors.append(
                    f"{repo}@{tag}: SLSA provenance payload mismatch "
                    f"(BOM={entry['slsa_attested']}, live={live_att})"
                )
            if drift_sha is not None:
                drift_att = client.check_slsa_provenance(
                    repo=repo,
                    tag=tag,
                    commit_sha=commit_sha,
                    tarball="drift-gate-evidence.json",
                    tarball_sha256=drift_sha,
                    host=host,
                    predicate_type=predicate_type,
                    trusted_builder_prefix=trusted_builder_prefix,
                )
                if not drift_att:
                    errors.append(
                        f"{repo}@{tag}: drift-gate-evidence.json lacks matching SLSA provenance attestation"
                    )

        if check_latest:
            releases = client.get_paginated_list(f"repos/{repo}/releases?per_page=100")
            semvers = [
                (sv, r["tag_name"])
                for r in releases
                if isinstance(r, dict)
                and not r.get("draft")
                and not r.get("prerelease")
                and isinstance(r.get("tag_name"), str)
                and (sv := semver_tuple(r["tag_name"])) is not None
            ]
            if semvers:
                _, newest_tag = max(semvers)
                if newest_tag != tag:
                    errors.append(f"{repo}: BOM pins {tag}, but newer stable release {newest_tag} exists")
    except BomError as err:
        errors.append(f"{repo}@{tag}: {err}")
    return errors


def cmd_verify(args: argparse.Namespace) -> int:
    bom_path = Path(args.bom)
    if not bom_path.is_file():
        raise BomError(f"BOM file does not exist: {bom_path}")
    try:
        raw = json.loads(bom_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        raise BomError(f"Cannot parse BOM JSON {bom_path}: {err}")
    bom = validate_bom_offline(raw)
    libs = bom["libraries"]
    attested_count = sum(1 for item in libs if item["slsa_attested"])
    unattested_count = len(libs) - attested_count
    print(
        f"Offline BOM check passed: {len(libs)} libraries "
        f"({attested_count} declared SLSA-attested, {unattested_count} historical unattested), acyclic DAG verified."
    )

    if not args.online:
        if args.check_attestations or args.check_latest or args.verify_tarballs or args.require_drift_evidence:
            raise BomError(
                "--check-attestations, --check-latest, --verify-tarballs, "
                "and --require-drift-evidence require --online"
            )
        return 0

    token = resolve_token(args.token_env)
    if not token:
        print(
            "WARNING: No GitHub API token set (GH_TOKEN/GITHUB_TOKEN); anonymous rate limits may be exceeded.",
            file=sys.stderr,
        )
    _, predicate_type, trusted_builder_prefix, _ = validate_provenance_policy(bom["provenance_notes"])
    client = GitHubClient(bom["api_url"], token)
    failures: list[str] = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [
            pool.submit(
                verify_entry_online,
                client,
                entry,
                bom["host"],
                bom["organization"],
                predicate_type=predicate_type,
                trusted_builder_prefix=trusted_builder_prefix,
                check_attestations=args.check_attestations,
                check_latest=args.check_latest,
                verify_tarballs=args.verify_tarballs,
                require_drift_evidence=args.require_drift_evidence,
            )
            for entry in libs
        ]
        for fut in futures:
            failures.extend(fut.result())

    if failures:
        for line in sorted(failures):
            print(f"ERROR: {line}", file=sys.stderr)
        raise BomError(f"Online BOM verification failed with {len(failures)} error(s)")

    extras = []
    if args.verify_tarballs:
        extras.append("tarball byte SHA-256")
    if args.check_attestations:
        extras.append("SLSA provenance metadata")
    if args.require_drift_evidence:
        extras.append("required drift-gate-evidence.json")
    if args.check_latest:
        extras.append("latest tags")
    extra_str = f" (+ {', '.join(extras)})" if extras else " (metadata and published checksums)"
    print(f"Online BOM verification passed for all {len(libs)} libraries{extra_str}.")
    return 0


def fetch_library_entry(
    client: GitHubClient,
    repo: str,
    host: str,
    org: str,
    *,
    attested_cat: str,
    predicate_type: str,
    trusted_builder_prefix: str,
    prior_provenance: dict[tuple[str, str], str],
    allow_unreleased: bool,
) -> dict | None:
    releases = client.get_paginated_list(f"repos/{repo}/releases?per_page=100")
    stable = [
        (sv, r)
        for r in releases
        if isinstance(r, dict)
        and not r.get("draft")
        and not r.get("prerelease")
        and isinstance(r.get("tag_name"), str)
        and (sv := semver_tuple(r["tag_name"])) is not None
    ]
    if not stable:
        if allow_unreleased:
            return None
        raise BomError(f"{repo}: no published stable semver GitHub Release found")
    _, rel = max(stable, key=lambda item: item[0])
    tag = rel["tag_name"]
    commit_sha = client.resolve_tag_commit_sha(repo, tag)
    v_version = client.get_repo_file_at_ref(repo, ".v-version", commit_sha).strip()
    v_commit = client.get_repo_file_at_ref(repo, "tools/v-commit", commit_sha).strip()
    vmod_txt = client.get_repo_file_at_ref(repo, "v.mod", commit_sha)
    mod_name, mod_ver, mod_deps = parse_vmod_metadata(vmod_txt, host, org)
    if f"v{mod_ver}" != tag:
        raise BomError(f"{repo}@{tag}: v.mod version {mod_ver!r} does not match tag {tag!r}")
    tarball = f"{mod_name}-{mod_ver}.tar.gz"

    assets = {a["name"]: a for a in rel.get("assets", []) if isinstance(a, dict) and "name" in a}
    tar_asset = assets.get(tarball)
    sums_asset = assets.get("SHA256SUMS")
    if tar_asset is None or sums_asset is None:
        raise BomError(f"{repo}@{tag}: release must contain both {tarball!r} and 'SHA256SUMS'")
    sums_raw = client.get_bytes_url(sums_asset.get("browser_download_url"), host)
    sums_actual_sha = hashlib.sha256(sums_raw).hexdigest()
    declared_sums = validate_api_digest_field(sums_asset.get("digest"), label=f"{repo}@{tag} SHA256SUMS")
    if declared_sums is not None and declared_sums != sums_actual_sha:
        raise BomError(f"{repo}@{tag}: SHA256SUMS API digest disagrees with downloaded bytes")
    try:
        sums_txt = sums_raw.decode("utf-8")
    except UnicodeDecodeError as err:
        raise BomError(f"{repo}@{tag}: non-UTF-8 SHA256SUMS: {err}") from err
    tarball_sha256 = parse_external_sha256sums(sums_txt, tarball)
    declared_api = validate_api_digest_field(tar_asset.get("digest"), label=f"{repo}@{tag} {tarball}")
    if declared_api is not None and declared_api != tarball_sha256:
        raise BomError(f"{repo}@{tag}: API digest disagrees with SHA256SUMS")
    # Independently stream and hash the actual release tarball bytes during generation.
    actual_tar_sha = client.stream_sha256_url(tar_asset.get("browser_download_url"), host)
    if actual_tar_sha != tarball_sha256:
        raise BomError(
            f"{repo}@{tag}: downloaded tarball SHA-256 ({actual_tar_sha}) disagrees with SHA256SUMS ({tarball_sha256})"
        )

    attested = client.check_slsa_provenance(
        repo=repo,
        tag=tag,
        commit_sha=commit_sha,
        tarball=tarball,
        tarball_sha256=tarball_sha256,
        host=host,
        predicate_type=predicate_type,
        trusted_builder_prefix=trusted_builder_prefix,
    )
    if attested:
        provenance = attested_cat
    else:
        provenance = prior_provenance.get((repo, tag), "")
        if not provenance or provenance == attested_cat:
            raise BomError(
                f"{repo}@{tag}: release has no matching SLSA provenance attestation and no explicit provenance "
                "classification in --policy. Refusing to silently accept a new unattested release."
            )

    return {
        "repo": repo,
        "module": mod_name,
        "tag": tag,
        "commit_sha": commit_sha,
        "v_version": v_version,
        "v_commit": v_commit,
        "tarball": tarball,
        "tarball_sha256": tarball_sha256,
        "dependencies": mod_deps,
        "slsa_attested": attested,
        "provenance": provenance,
    }


def cmd_generate(args: argparse.Namespace) -> int:
    policy_path = Path(args.policy)
    if not policy_path.is_file():
        raise BomError(f"Policy file does not exist: {policy_path}")
    try:
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        raise BomError(f"Cannot parse policy JSON {policy_path}: {err}")
    if not isinstance(policy, dict):
        raise BomError("Policy root must be a JSON object")

    org = policy.get("organization")
    host = policy.get("host")
    api_url = policy.get("api_url")
    prov_notes = policy.get("provenance_notes")
    if not isinstance(org, str) or not ORG_RE.fullmatch(org):
        raise BomError(f"Policy has invalid organization: {org!r}")
    if not isinstance(host, str) or not host.startswith("https://") or host.endswith("/"):
        raise BomError(f"Policy has invalid host: {host!r}")
    if not isinstance(api_url, str) or not api_url.startswith("https://") or api_url.endswith("/"):
        raise BomError(f"Policy has invalid api_url: {api_url!r}")
    attested_cat, predicate_type, trusted_builder_prefix, _ = validate_provenance_policy(prov_notes)

    prior_provenance: dict[tuple[str, str], str] = {}
    prior_tags: dict[str, str] = {}
    for item in policy.get("libraries", []):
        if isinstance(item, dict) and isinstance(item.get("repo"), str) and isinstance(item.get("tag"), str):
            prior_tags[item["repo"]] = item["tag"]
            if isinstance(item.get("provenance"), str):
                prior_provenance[(item["repo"], item["tag"])] = item["provenance"]
    for key, val in policy.get("provenance_overrides", {}).items():
        if isinstance(key, str) and "@" in key and isinstance(val, str):
            r_name, r_tag = key.split("@", 1)
            prior_provenance[(r_name, r_tag)] = val

    token = resolve_token(args.token_env)
    if not token:
        print(
            "WARNING: No GitHub API token set (GH_TOKEN/GITHUB_TOKEN); anonymous rate limits may be exceeded.",
            file=sys.stderr,
        )
    client = GitHubClient(api_url, token)

    excludes = set(args.exclude or [])
    if args.discover_org:
        org_repos = client.get_paginated_list(f"orgs/{org}/repos?type=public&per_page=100")
        target_repos = sorted(
            f"{org}/{r['name']}"
            for r in org_repos
            if isinstance(r, dict)
            and isinstance(r.get("name"), str)
            and not r.get("archived")
            and r["name"] not in excludes
            and f"{org}/{r['name']}" not in excludes
        )
        allow_unreleased = True
    elif args.repos:
        target_repos = sorted(set(args.repos))
        allow_unreleased = False
    else:
        existing_libs = policy.get("libraries")
        if not isinstance(existing_libs, list) or not existing_libs:
            raise BomError("Provide --discover-org, --repos, or a policy file with libraries")
        target_repos = sorted(
            item["repo"]
            for item in existing_libs
            if isinstance(item, dict) and isinstance(item.get("repo"), str)
        )
        allow_unreleased = False

    entries: list[dict] = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [
            pool.submit(
                fetch_library_entry,
                client,
                repo,
                host,
                org,
                attested_cat=attested_cat,
                predicate_type=predicate_type,
                trusted_builder_prefix=trusted_builder_prefix,
                prior_provenance=prior_provenance,
                allow_unreleased=allow_unreleased,
            )
            for repo in target_repos
        ]
        for fut in futures:
            res = fut.result()
            if res is not None:
                entries.append(res)

    if not entries:
        raise BomError("No published libraries discovered for BOM generation")
    entries.sort(key=lambda item: item["module"])

    # Report inventory deltas and fail closed on unintended removals.
    new_tags = {e["repo"]: e["tag"] for e in entries}
    if prior_tags:
        added = sorted(set(new_tags) - set(prior_tags))
        removed = sorted(set(prior_tags) - set(new_tags))
        updated = sorted(r for r in (set(new_tags) & set(prior_tags)) if new_tags[r] != prior_tags[r])
        if removed and not args.allow_removals:
            raise BomError(
                f"BOM regeneration would drop previously tracked repositories: {removed}. "
                "Pass --allow-removals if this inventory reduction is intentional."
            )
        print(
            f"Inventory delta: added={len(added)} ({added}), "
            f"removed={len(removed)} ({removed}), updated={len(updated)} ({updated})."
        )

    v_versions = {e["v_version"] for e in entries}
    v_commits = {e["v_commit"] for e in entries}
    if len(v_versions) != 1 or len(v_commits) != 1:
        toolchain = policy.get("toolchain")
        if not isinstance(toolchain, dict):
            raise BomError(
                f"Libraries use heterogeneous V toolchains ({sorted(v_versions)}); "
                "specify an explicit toolchain object in --policy."
            )
    else:
        toolchain = {
            "v_version": next(iter(v_versions)),
            "v_commit": next(iter(v_commits)),
        }

    bom = {
        "schema_version": SCHEMA_VERSION,
        "organization": org,
        "host": host,
        "api_url": api_url,
        "toolchain": toolchain,
        "provenance_notes": prov_notes,
        "libraries": entries,
    }
    validate_bom_offline(bom)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(bom, indent=2, ensure_ascii=True) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".bom-", suffix=".tmp", dir=str(out_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(rendered)
        os.replace(tmp_name, out_path)
    except BaseException:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    attested_n = sum(1 for e in entries if e["slsa_attested"])
    print(
        f"Generated verified BOM at {out_path} ({len(entries)} libraries: "
        f"{attested_n} SLSA-attested, {len(entries) - attested_n} historical unattested)."
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify or generate a reproducible V ecosystem Bill of Materials (BOM)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_verify = sub.add_parser("verify", help="Validate a BOM file offline and optionally against live GitHub releases.")
    p_verify.add_argument("--bom", required=True, help="Path to BOM JSON file.")
    p_verify.add_argument("--online", action="store_true", help="Verify tags, releases, published checksums, and manifests against GitHub API.")
    p_verify.add_argument("--verify-tarballs", action="store_true", help="Stream and independently SHA-256-hash every release tarball (requires --online).")
    p_verify.add_argument("--check-attestations", action="store_true", help="Inspect SLSA provenance metadata payloads via GitHub Attestations API (requires --online).")
    p_verify.add_argument("--require-drift-evidence", action="store_true", help="Fail closed if any SLSA-attested release lacks drift-gate-evidence.json (requires --online).")
    p_verify.add_argument("--check-latest", action="store_true", help="Fail if any repository has a newer stable semver release than the BOM pin (requires --online).")
    p_verify.add_argument("--jobs", type=int, default=8, help="Max concurrent API requests (1..16, default 8).")
    p_verify.add_argument("--token-env", default=None, help="Optional environment variable name holding a GitHub API token.")

    p_gen = sub.add_parser("generate", help="Generate or refresh a BOM JSON file from live GitHub releases using a policy file.")
    p_gen.add_argument("--policy", required=True, help="Path to policy JSON (or existing BOM JSON) defining org, host, api_url, and provenance policy.")
    p_gen.add_argument("--out", required=True, help="Output path for generated BOM JSON.")
    mode = p_gen.add_mutually_exclusive_group()
    mode.add_argument("--discover-org", action="store_true", help="Discover all public non-archived repositories in the policy organization with published releases.")
    mode.add_argument("--repos", nargs="+", help="Explicit owner/repo list to include.")
    p_gen.add_argument("--exclude", nargs="*", default=[], help="Repository names to exclude when using --discover-org.")
    p_gen.add_argument("--allow-removals", action="store_true", help="Explicitly allow dropping repositories that were present in --policy.")
    p_gen.add_argument("--jobs", type=int, default=8, help="Max concurrent API requests (1..16, default 8).")
    p_gen.add_argument("--token-env", default=None, help="Optional environment variable name holding a GitHub API token.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not (1 <= args.jobs <= 16):
        parser.error("--jobs must be between 1 and 16")
    try:
        if args.command == "verify":
            return cmd_verify(args)
        if args.command == "generate":
            return cmd_generate(args)
        parser.error(f"Unknown command: {args.command}")
    except (BomError, OSError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
