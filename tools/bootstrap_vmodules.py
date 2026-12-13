#!/usr/bin/env python3
"""Bootstrap an isolated VMODULES directory from a verified ecosystem BOM.

Pure Python standard library, fail-closed, with strict mechanism/policy separation:
all repository locations, pins, digests, and dependency edges come exclusively from
the user-supplied --bom JSON file.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX platforms
    fcntl = None  # type: ignore[assignment]

SCHEMA_VERSION = 1
MODULE_RE = re.compile(r"^[a-z][a-z0-9_]*$")
REPO_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9_.-]+$")
TAG_RE = re.compile(r"^v([0-9]+)\.([0-9]+)\.([0-9]+)$")
SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
SHORT_COMMIT_RE = re.compile(r"^[0-9a-f]{7,40}$")


class BootstrapError(RuntimeError):
    """Raised when BOM validation or module bootstrap fails."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


@contextmanager
def acquire_dest_lock(dest_root: Path):
    """Coordinate concurrent bootstrap processes targeting the same destination directory."""
    if fcntl is None:
        yield
        return
    key = hashlib.sha256(str(dest_root).encode("utf-8")).hexdigest()[:24]
    lock_path = Path(tempfile.gettempdir()) / f"v-bom-bootstrap-{key}.lock"
    with lock_path.open("a+", encoding="utf-8") as lock_fh:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as err:
            raise BootstrapError(
                f"Another bootstrap process is currently modifying destination {dest_root}; "
                "wait for it to finish and retry."
            ) from err
        try:
            yield
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)


def atomic_replace_module(staged_dir: Path, target: Path, stage_dir: Path, publish_lock: threading.Lock) -> None:
    """Replace target with staged_dir, restoring the previous installation on failure."""
    backup = stage_dir / "previous-backup"
    moved_existing = False
    with publish_lock:
        if target.exists() or target.is_symlink():
            os.replace(target, backup)
            moved_existing = True
        try:
            os.replace(staged_dir, target)
        except BaseException:
            if moved_existing and (backup.exists() or backup.is_symlink()):
                try:
                    os.replace(backup, target)
                except OSError:
                    pass
            raise


def load_bom(path: Path) -> tuple[dict, dict[str, dict]]:
    if not path.is_file():
        raise BootstrapError(f"BOM file does not exist: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        raise BootstrapError(f"Cannot parse BOM JSON {path}: {err}")

    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise BootstrapError(f"Unsupported BOM schema_version (expected {SCHEMA_VERSION})")
    host = data.get("host")
    if not isinstance(host, str) or not host.startswith("https://") or host.endswith("/"):
        raise BootstrapError(f"Invalid BOM host: {host!r}")
    toolchain = data.get("toolchain")
    if not isinstance(toolchain, dict):
        raise BootstrapError("BOM missing toolchain object")
    if not isinstance(toolchain.get("v_version"), str) or not SEMVER_RE.fullmatch(toolchain["v_version"]):
        raise BootstrapError(f"Invalid BOM toolchain.v_version: {toolchain.get('v_version')!r}")
    if not isinstance(toolchain.get("v_commit"), str) or not SHA1_RE.fullmatch(toolchain["v_commit"]):
        raise BootstrapError(f"Invalid BOM toolchain.v_commit: {toolchain.get('v_commit')!r}")

    libraries = data.get("libraries")
    if not isinstance(libraries, list) or not libraries:
        raise BootstrapError("BOM libraries list is missing or empty")

    by_module: dict[str, dict] = {}
    for entry in libraries:
        if not isinstance(entry, dict):
            raise BootstrapError("BOM library entry must be an object")
        mod = entry.get("module")
        repo = entry.get("repo")
        tag = entry.get("tag")
        sha = entry.get("commit_sha")
        tarball = entry.get("tarball")
        tar_sha = entry.get("tarball_sha256")
        deps = entry.get("dependencies")
        if not isinstance(mod, str) or not MODULE_RE.fullmatch(mod):
            raise BootstrapError(f"Invalid module name in BOM: {mod!r}")
        if mod in by_module:
            raise BootstrapError(f"Duplicate module in BOM: {mod!r}")
        if not isinstance(repo, str) or not REPO_RE.fullmatch(repo):
            raise BootstrapError(f"{mod}: invalid repo {repo!r}")
        if not isinstance(tag, str) or not TAG_RE.fullmatch(tag):
            raise BootstrapError(f"{mod}: invalid tag {tag!r}")
        expected_tarball = f"{mod}-{tag[1:]}.tar.gz"
        if tarball != expected_tarball:
            raise BootstrapError(f"{mod}: tarball {tarball!r} must equal {expected_tarball!r}")
        if not isinstance(sha, str) or not SHA1_RE.fullmatch(sha):
            raise BootstrapError(f"{mod}: invalid commit_sha {sha!r}")
        if not isinstance(tar_sha, str) or not SHA256_RE.fullmatch(tar_sha):
            raise BootstrapError(f"{mod}: invalid tarball_sha256 {tar_sha!r}")
        if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
            raise BootstrapError(f"{mod}: invalid dependencies list")
        by_module[mod] = entry

    for mod, entry in by_module.items():
        for dep in entry["dependencies"]:
            if dep == mod or dep not in by_module:
                raise BootstrapError(f"{mod}: invalid dependency {dep!r}")
    return data, by_module


def resolve_closure(by_module: dict[str, dict], requested: list[str]) -> list[dict]:
    """Return requested modules and their transitive dependencies in topological order."""
    for mod in requested:
        if mod not in by_module:
            raise BootstrapError(f"Requested module {mod!r} is not defined in BOM")

    color: dict[str, int] = {}
    ordered: list[dict] = []

    def visit(mod: str, stack: list[str]) -> None:
        state = color.get(mod, 0)
        if state == 2:
            return
        if state == 1:
            cycle = " -> ".join(stack[stack.index(mod):] + [mod])
            raise BootstrapError(f"Dependency cycle in BOM: {cycle}")
        color[mod] = 1
        for dep in by_module[mod]["dependencies"]:
            visit(dep, stack + [dep])
        color[mod] = 2
        ordered.append(by_module[mod])

    for mod in requested:
        visit(mod, [mod])
    return ordered


def verify_v_toolchain(bom: dict) -> None:
    v_bin = shutil.which("v")
    if not v_bin:
        raise BootstrapError("--verify-v requested, but 'v' was not found on PATH")
    proc = subprocess.run([v_bin, "version"], text=True, capture_output=True, check=False)
    if proc.returncode != 0:
        raise BootstrapError(f"'v version' failed ({proc.returncode}): {proc.stderr.strip()}")
    out = proc.stdout.strip()
    tokens = out.split()
    expected_ver = bom["toolchain"]["v_version"]
    expected_commit = bom["toolchain"]["v_commit"]
    if len(tokens) < 2 or tokens[0] != "V" or tokens[1] != expected_ver:
        raise BootstrapError(f"Installed V toolchain {out!r} does not match BOM version {expected_ver!r}")
    if len(tokens) >= 3:
        reported_commit = tokens[2]
        if not SHORT_COMMIT_RE.fullmatch(reported_commit):
            raise BootstrapError(f"Malformed commit hash in 'v version' output: {out!r}")
        if not expected_commit.startswith(reported_commit):
            raise BootstrapError(
                f"Installed V commit {reported_commit!r} does not match BOM toolchain commit {expected_commit!r}"
            )
        print(f"Verified V toolchain version and commit: {out}")
    else:
        print(f"Verified V toolchain version: {out} (compiler binary did not report a git commit hash)")


def download_verified_tarball(url: str, expected_sha256: str, dest_file: Path) -> None:
    if not url.startswith("https://"):
        raise BootstrapError(f"Refusing non-HTTPS download URL: {url}")
    headers = {"User-Agent": "v-ecosystem-bom-bootstrap"}
    for attempt in range(3):
        req = urllib.request.Request(url, headers=headers)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{dest_file.name}.",
            suffix=".part",
            dir=str(dest_file.parent),
        )
        tmp_path = Path(tmp_name)
        try:
            hasher = hashlib.sha256()
            with urllib.request.urlopen(req, timeout=60) as resp, os.fdopen(fd, "wb") as out:
                fd = -1
                for chunk in iter(lambda: resp.read(65536), b""):
                    hasher.update(chunk)
                    out.write(chunk)
            actual = hasher.hexdigest()
            if actual != expected_sha256:
                tmp_path.unlink(missing_ok=True)
                raise BootstrapError(
                    f"SHA-256 mismatch downloading {url}: got {actual}, expected {expected_sha256}"
                )
            os.replace(tmp_path, dest_file)
            return
        except urllib.error.HTTPError as err:
            if fd != -1:
                os.close(fd)
            tmp_path.unlink(missing_ok=True)
            if err.code in (500, 502, 503, 504) and attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            raise BootstrapError(f"Failed to download {url} (HTTP {err.code}): {err.reason}")
        except OSError as err:
            if fd != -1:
                os.close(fd)
            tmp_path.unlink(missing_ok=True)
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            raise BootstrapError(f"Network error downloading {url}: {err}")


def extract_and_verify_tarball(tarball_path: Path, expected_root: str, extract_dir: Path) -> Path:
    with tarfile.open(tarball_path, mode="r:gz") as tf:
        members = tf.getmembers()
        if not members:
            raise BootstrapError(f"Archive {tarball_path.name} is empty")
        for member in members:
            if not (member.isfile() or member.isdir()):
                raise BootstrapError(
                    f"Unsupported tar member in {tarball_path.name}: {member.name!r} (type={member.type!r})"
                )
            raw_name = member.name.rstrip("/")
            if not raw_name or raw_name.startswith("/"):
                raise BootstrapError(f"Unsafe absolute or empty tar member path: {member.name!r}")
            posix_path = PurePosixPath(raw_name)
            if ".." in posix_path.parts or any(p == "" for p in posix_path.parts):
                raise BootstrapError(f"Path traversal in tar member: {member.name!r}")
            if posix_path.parts[0] != expected_root:
                raise BootstrapError(
                    f"Tar member {member.name!r} outside expected root directory {expected_root!r}"
                )
            target = (extract_dir / Path(*posix_path.parts)).resolve()
            if target != extract_dir and extract_dir not in target.parents:
                raise BootstrapError(f"Tar member resolves outside extract dir: {target}")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                src = tf.extractfile(member)
                if src is None:
                    raise BootstrapError(f"Could not read tar member: {member.name!r}")
                with src, target.open("wb") as out:
                    shutil.copyfileobj(src, out)

    payload_root = extract_dir / expected_root
    if not payload_root.is_dir():
        raise BootstrapError(f"Expected root directory {expected_root!r} missing after extraction")

    sums_path = payload_root / "SHA256SUMS"
    if not sums_path.is_file():
        raise BootstrapError(f"{tarball_path.name}: missing internal SHA256SUMS")
    lines = [l for l in sums_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    if not lines:
        raise BootstrapError(f"{tarball_path.name}: internal SHA256SUMS is empty")

    listed: dict[str, str] = {}
    for line in lines:
        match = re.fullmatch(r"([0-9a-f]{64}) [ *](.+)", line)
        if not match:
            raise BootstrapError(f"{tarball_path.name}: malformed internal SHA256SUMS line: {line!r}")
        digest, rel_raw = match.groups()
        rel_norm = rel_raw[2:] if rel_raw.startswith("./") else rel_raw
        rel_posix = PurePosixPath(rel_norm)
        if rel_posix.is_absolute() or ".." in rel_posix.parts or rel_norm in ("", ".", "SHA256SUMS"):
            raise BootstrapError(f"{tarball_path.name}: invalid path in internal SHA256SUMS: {rel_raw!r}")
        key = rel_posix.as_posix()
        if key in listed:
            raise BootstrapError(f"{tarball_path.name}: duplicate path in internal SHA256SUMS: {key!r}")
        listed[key] = digest
        file_path = (payload_root / Path(*rel_posix.parts)).resolve()
        if payload_root not in file_path.parents or not file_path.is_file():
            raise BootstrapError(f"{tarball_path.name}: file listed in internal SHA256SUMS missing: {key!r}")
        actual = sha256_file(file_path)
        if actual != digest:
            raise BootstrapError(
                f"{tarball_path.name}: internal SHA256SUMS mismatch for {key!r}: {actual} != {digest}"
            )

    extracted_files = {
        p.relative_to(payload_root).as_posix()
        for p in payload_root.rglob("*")
        if p.is_file() and p != sums_path
    }
    unlisted = sorted(extracted_files - set(listed))
    if unlisted:
        raise BootstrapError(f"{tarball_path.name}: files missing from internal SHA256SUMS: {unlisted}")
    return payload_root


def install_from_tarball(
    entry: dict,
    host: str,
    dest_root: Path,
    cache_dir: Path | None,
    publish_lock: threading.Lock,
) -> str:
    mod = entry["module"]
    repo = entry["repo"]
    tag = entry["tag"]
    tarball = entry["tarball"]
    expected_sha = entry["tarball_sha256"]
    expected_root = f"{mod}-{tag[1:]}"
    url = f"{host}/{repo}/releases/download/{tag}/{tarball}"

    with tempfile.TemporaryDirectory(prefix=f".bom-stage-{mod}-", dir=str(dest_root)) as stage_str:
        stage_dir = Path(stage_str)
        if cache_dir is not None:
            cache_dir.mkdir(parents=True, exist_ok=True)
            cached = cache_dir / f"{expected_sha}-{tarball}"
            if cached.is_file() and sha256_file(cached) == expected_sha:
                tarball_path = cached
            else:
                download_verified_tarball(url, expected_sha, cached)
                tarball_path = cached
        else:
            tarball_path = stage_dir / tarball
            download_verified_tarball(url, expected_sha, tarball_path)

        extract_dir = stage_dir / "extract"
        extract_dir.mkdir(mode=0o700)
        payload_root = extract_and_verify_tarball(tarball_path, expected_root, extract_dir)
        atomic_replace_module(payload_root, dest_root / mod, stage_dir, publish_lock)
    return f"{mod}@{tag} (tarball sha256:{expected_sha[:12]})"


def install_from_git(
    entry: dict,
    host: str,
    dest_root: Path,
    publish_lock: threading.Lock,
) -> str:
    mod = entry["module"]
    repo = entry["repo"]
    tag = entry["tag"]
    commit_sha = entry["commit_sha"]
    url = f"{host}/{repo}.git"

    with tempfile.TemporaryDirectory(prefix=f".bom-git-{mod}-", dir=str(dest_root)) as stage_str:
        stage_dir = Path(stage_str)
        checkout_dir = stage_dir / mod
        subprocess.run(["git", "init", "--quiet", str(checkout_dir)], check=True)
        git = ["git", "-C", str(checkout_dir)]
        subprocess.run([*git, "remote", "add", "origin", url], check=True)
        ls_out = subprocess.run(
            [*git, "ls-remote", "--tags", "origin", f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}"],
            text=True,
            capture_output=True,
            check=True,
        ).stdout.splitlines()
        tag_refs = {}
        for line in ls_out:
            parts = line.split("\t", 1)
            if len(parts) == 2:
                tag_refs[parts[1]] = parts[0]
        resolved = tag_refs.get(f"refs/tags/{tag}^{{}}") or tag_refs.get(f"refs/tags/{tag}")
        if resolved != commit_sha:
            raise BootstrapError(
                f"{repo}@{tag}: remote tag resolves to {resolved!r}, expected BOM commit_sha {commit_sha!r}"
            )
        subprocess.run([*git, "fetch", "--quiet", "--depth", "1", "origin", commit_sha], check=True)
        subprocess.run([*git, "checkout", "--quiet", "--detach", "FETCH_HEAD"], check=True)
        head = subprocess.run(
            [*git, "rev-parse", "--verify", "HEAD^{commit}"],
            text=True,
            capture_output=True,
            check=True,
        ).stdout.strip()
        if head != commit_sha:
            raise BootstrapError(f"{repo}@{tag}: checked out {head}, expected {commit_sha}")
        atomic_replace_module(checkout_dir, dest_root / mod, stage_dir, publish_lock)
    return f"{mod}@{tag} (git {commit_sha[:12]})"


def safe_clean_directory(dest: Path) -> None:
    resolved = dest.resolve()
    home = Path.home().resolve()
    if resolved == resolved.parent or resolved == home:
        raise BootstrapError(f"Refusing to --clean dangerous destination path: {resolved}")
    if dest.is_symlink():
        raise BootstrapError(f"Refusing to --clean symlink destination: {dest}")
    if dest.exists():
        for child in dest.iterdir():
            if child.is_symlink() or child.is_file():
                child.unlink()
            else:
                shutil.rmtree(child)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Install verified V modules from a BOM JSON file into an isolated VMODULES directory."
    )
    parser.add_argument("--bom", required=True, help="Path to BOM JSON file.")
    parser.add_argument("--dest", required=True, help="Target VMODULES directory for verified modules.")
    select = parser.add_mutually_exclusive_group(required=True)
    select.add_argument("--all", action="store_true", help="Install all libraries listed in the BOM.")
    select.add_argument("--modules", nargs="+", help="Install these modules and their transitive BOM dependencies.")
    parser.add_argument(
        "--source",
        choices=("tarball", "git"),
        default="tarball",
        help="Install verified release tarballs (default) or exact pinned git commits.",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Remove all existing contents of --dest before installing (use only on disposable directories).",
    )
    parser.add_argument("--verify-v", action="store_true", help="Verify installed 'v' matches BOM toolchain version/commit.")
    parser.add_argument("--cache-dir", default=None, help="Optional local cache directory for SHA-256-verified tarballs.")
    parser.add_argument("--jobs", type=int, default=4, help="Max concurrent module installs (1..16, default 4).")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not (1 <= args.jobs <= 16):
        parser.error("--jobs must be between 1 and 16")
    try:
        bom, by_module = load_bom(Path(args.bom))
        if args.verify_v:
            verify_v_toolchain(bom)

        requested = sorted(by_module) if args.all else args.modules
        plan = resolve_closure(by_module, requested)

        dest_path = Path(args.dest).expanduser()
        if dest_path.is_symlink():
            raise BootstrapError(f"Refusing to bootstrap into symlink destination: {dest_path}")
        dest_root = dest_path.resolve()

        with acquire_dest_lock(dest_root):
            if args.clean:
                safe_clean_directory(dest_root)
            dest_root.mkdir(parents=True, exist_ok=True)

            cache_dir = Path(args.cache_dir).expanduser().resolve() if args.cache_dir else None
            host = bom["host"]
            publish_lock = threading.Lock()

            def install_one(entry: dict) -> str:
                if args.source == "tarball":
                    return install_from_tarball(entry, host, dest_root, cache_dir, publish_lock)
                return install_from_git(entry, host, dest_root, publish_lock)

            installed: list[str] = []
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                futures = [pool.submit(install_one, entry) for entry in plan]
                for fut in futures:
                    installed.append(fut.result())

        print(f"Bootstrapped {len(installed)} verified module(s) into {dest_root}:")
        for item in installed:
            print(f"  - {item}")
        return 0
    except (BootstrapError, subprocess.CalledProcessError, OSError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
