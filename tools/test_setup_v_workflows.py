"""Tests for SHA-256-verified prebuilt V toolchain setup in shared workflows."""
from __future__ import annotations

import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_FILES = [
    REPO_ROOT / ".github/workflows/v-library-ci.yml",
    REPO_ROOT / ".github/workflows/v-library-release.yml",
    REPO_ROOT / ".github/workflows/clean-room-smoke.yml",
    REPO_ROOT / "actions/setup-v/action.yml",
]


def _extract_python_blocks(text: str) -> list[str]:
    blocks: list[str] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^(\s*)python3?\s+-I\s+-\s+<<'PY'\s*$", lines[i])
        if m:
            indent = len(m.group(1))
            i += 1
            body: list[str] = []
            while i < len(lines) and lines[i].strip() != "PY":
                line = lines[i]
                body.append(line[indent:] if len(line) >= indent else line)
                i += 1
            blocks.append("\n".join(body) + "\n")
        i += 1
    return blocks


class TestPrebuiltVWorkflows(unittest.TestCase):
    def test_no_unpinned_setup_v_action_remains(self) -> None:
        for path in WORKFLOW_FILES:
            txt = path.read_text(encoding="utf-8")
            self.assertNotIn("vlang/setup-v", txt, msg=f"Found legacy vlang/setup-v in {path}")
            self.assertIn("vlang-prebuilt-archive-v2-", txt, msg=f"Missing verified prebuilt V archive cache key in {path}")
            self.assertIn("Cached archive SHA-256 mismatch", txt, msg=f"Missing cache-hit SHA-256 verification in {path}")
            self.assertIn("safe_extract_zip", txt, msg=f"Missing safe_extract_zip guard in {path}")

    def test_embedded_python_blocks_compile_cleanly(self) -> None:
        for path in WORKFLOW_FILES:
            blocks = _extract_python_blocks(path.read_text(encoding="utf-8"))
            self.assertGreater(len(blocks), 0, msg=f"No embedded Python blocks found in {path}")
            for idx, src in enumerate(blocks):
                compile(src, f"{path.name}#py{idx}", "exec")

    def test_resolve_script_handles_crlf_and_rejects_bad_version(self) -> None:
        ci_txt = (REPO_ROOT / ".github/workflows/v-library-ci.yml").read_text(encoding="utf-8")
        blocks = _extract_python_blocks(ci_txt)
        resolve_src = next(b for b in blocks if 'assets = {' in b and '.v-version' in b)

        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            (tdp / ".v-version").write_bytes(b"0.5.3\r\n")
            out_file = tdp / "gh_out.txt"
            env = {
                **os.environ,
                "RUNNER_OS": "Windows",
                "RUNNER_ARCH": "X64",
                "GITHUB_OUTPUT": str(out_file),
            }
            proc = subprocess.run([sys.executable, "-I", "-c", resolve_src], cwd=td, env=env, text=True, capture_output=True)
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            out_txt = out_file.read_text(encoding="utf-8")
            self.assertIn("version=0.5.3\n", out_txt)
            self.assertIn("asset=v_windows.zip\n", out_txt)

            (tdp / ".v-version").write_text("master\n", encoding="utf-8")
            bad = subprocess.run([sys.executable, "-I", "-c", resolve_src], cwd=td, env=env, text=True, capture_output=True)
            self.assertNotEqual(bad.returncode, 0)

    def test_safe_extract_zip_rejects_traversal_and_symlinks(self) -> None:
        action_txt = (REPO_ROOT / "actions/setup-v/action.yml").read_text(encoding="utf-8")
        blocks = _extract_python_blocks(action_txt)
        install_src = next(b for b in blocks if "def safe_extract_zip" in b)

        # Extract safe_extract_zip function cleanly into an isolated namespace.
        m = re.search(r"(def safe_extract_zip\(.*?\n)(?=\ndef resolve_release_asset)", install_src, re.S)
        self.assertIsNotNone(m)
        ns: dict[str, object] = {
            "os": os,
            "Path": Path,
            "shutil": __import__("shutil"),
            "stat": stat,
            "zipfile": zipfile,
            "runner_os": "Linux",
        }
        exec(m.group(1), ns)
        safe_extract = ns["safe_extract_zip"]

        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            # 1. Traversal member rejected
            z_trav = tdp / "trav.zip"
            with zipfile.ZipFile(z_trav, "w") as zf:
                zf.writestr("../escape.txt", "bad")
            with self.assertRaises(SystemExit):
                safe_extract(z_trav, tdp / "out1")

            # 2. Symlink member rejected
            z_sym = tdp / "sym.zip"
            with zipfile.ZipFile(z_sym, "w") as zf:
                zi = zipfile.ZipInfo("v/link")
                zi.external_attr = (stat.S_IFLNK | 0o777) << 16
                zf.writestr(zi, "/etc/passwd")
            with self.assertRaises(SystemExit):
                safe_extract(z_sym, tdp / "out2")

            # 3. Valid executable member preserved
            z_ok = tdp / "ok.zip"
            with zipfile.ZipFile(z_ok, "w") as zf:
                zi = zipfile.ZipInfo("v/v")
                zi.external_attr = (stat.S_IFREG | 0o755) << 16
                zf.writestr(zi, "#!/bin/sh\necho ok\n")
            out3 = tdp / "out3"
            out3.mkdir()
            safe_extract(z_ok, out3)
            self.assertTrue((out3 / "v/v").is_file())
            self.assertEqual(os.stat(out3 / "v/v").st_mode & 0o777, 0o755)

    def test_v_cache_hit_rejects_tampered_archive_against_pin(self) -> None:
        ci_txt = (REPO_ROOT / ".github/workflows/v-library-ci.yml").read_text(encoding="utf-8")
        blocks = _extract_python_blocks(ci_txt)
        install_src = next(b for b in blocks if "def sha256_file" in b and "Cached archive SHA-256 mismatch" in b)

        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            cache_dir = tdp / "vlang-prebuilt-cache" / "0.5.3"
            cache_dir.mkdir(parents=True)
            (cache_dir / "v_linux.zip").write_bytes(b"tampered archive bytes")
            gh_path = tdp / "gh_path.txt"
            env = {
                **os.environ,
                "HOME": str(tdp),
                "V_VERSION": "0.5.3",
                "V_ASSET": "v_linux.zip",
                "V_SHA256": "0" * 64,
                "V_CACHE_HIT": "true",
                "RUNNER_OS": "Linux",
                "GITHUB_PATH": str(gh_path),
            }
            proc = subprocess.run([sys.executable, "-I", "-c", install_src], cwd=td, env=env, text=True, capture_output=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("Cached archive SHA-256 mismatch", proc.stderr)

    def test_vlint_resolution_is_deterministic_by_default_and_honors_pin_file(self) -> None:
        ci_txt = (REPO_ROOT / ".github/workflows/v-library-ci.yml").read_text(encoding="utf-8")
        blocks = _extract_python_blocks(ci_txt)
        vlint_src = next(b for b in blocks if "DEFAULT_VLINT_BY_SCHEMA" in b)

        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            (tdp / "vlint.toml").write_text("version = 2\n", encoding="utf-8")
            out_file = tdp / "gh_out.txt"
            env = {
                **os.environ,
                "VLINT_VER": "",
                "VLINT_SHA": "",
                "GITHUB_OUTPUT": str(out_file),
            }
            proc = subprocess.run([sys.executable, "-I", "-c", vlint_src], cwd=td, env=env, text=True, capture_output=True)
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            out_txt = out_file.read_text(encoding="utf-8")
            self.assertIn("version=0.5.4\n", out_txt)
            self.assertIn("schema=2\n", out_txt)
            self.assertIn("sha256=78d797ff0ac95bdd92301c141ac3b0fab6da3102a29d961db6ed0036ccf9bd96\n", out_txt)

            # Repo-local tools/vlint/cli-version overrides default cleanly.
            pin_dir = tdp / "tools" / "vlint"
            pin_dir.mkdir(parents=True)
            (pin_dir / "cli-version").write_text("0.3.5\n", encoding="utf-8")
            out_file2 = tdp / "gh_out2.txt"
            env2 = {**env, "GITHUB_OUTPUT": str(out_file2)}
            proc2 = subprocess.run([sys.executable, "-I", "-c", vlint_src], cwd=td, env=env2, text=True, capture_output=True)
            self.assertEqual(proc2.returncode, 0, msg=proc2.stderr)
            out_txt2 = out_file2.read_text(encoding="utf-8")
            self.assertIn("version=0.3.5\n", out_txt2)
            self.assertIn("sha256=\n", out_txt2)

            # Mismatched explicit vlint_sha256 against schema default fails closed.
            (pin_dir / "cli-version").unlink()
            env3 = {**env, "VLINT_SHA": "f" * 64, "GITHUB_OUTPUT": str(tdp / "gh_out3.txt")}
            proc3 = subprocess.run([sys.executable, "-I", "-c", vlint_src], cwd=td, env=env3, text=True, capture_output=True)
            self.assertNotEqual(proc3.returncode, 0)
            self.assertIn("disagrees", proc3.stderr)

    def test_ci_caches_verified_archives_for_drift_and_vlint_and_exposes_opt_in_restart(self) -> None:
        ci_txt = (REPO_ROOT / ".github/workflows/v-library-ci.yml").read_text(encoding="utf-8")
        self.assertIn("drift-ci-archive-linux-x64-v2-", ci_txt)
        self.assertIn("vlint-ci-archive-linux-x64-v1-", ci_txt)
        self.assertIn("run_restart_check:", ci_txt)
        self.assertIn("make restart-check", ci_txt)
        self.assertIn("run_coverage_check:", ci_txt)
        self.assertIn("make coverage", ci_txt)
        # vlint must run before sanitizers so lint violations fail fast.
        self.assertLess(ci_txt.index("Static policy check with verified vlint"), ci_txt.index("Leak checks under -gc none"))
        rel_txt = (REPO_ROOT / ".github/workflows/v-library-release.yml").read_text(encoding="utf-8")
        self.assertIn('"v_deps": v_deps_list', rel_txt)

    def test_verify_bom_require_drift_evidence_fails_closed_when_missing(self) -> None:
        sys.path.insert(0, str(REPO_ROOT / "tools"))
        import verify_bom  # noqa: E402

        class FakeClient:
            def resolve_tag_commit_sha(self, repo: str, tag: str) -> str:
                return "a" * 40

            def get_json(self, endpoint: str):
                return (
                    {
                        "draft": False,
                        "assets": [
                            {"name": "demo-0.1.0.tar.gz", "digest": f"sha256:{'1' * 64}", "browser_download_url": "https://github.com/org/demo/releases/download/v0.1.0/demo-0.1.0.tar.gz"},
                            {"name": "SHA256SUMS", "browser_download_url": "https://github.com/org/demo/releases/download/v0.1.0/SHA256SUMS"},
                        ],
                    },
                    {},
                    200,
                )

            def get_bytes_url(self, url: str, host: str) -> bytes:
                return f"{'1' * 64}  demo-0.1.0.tar.gz\n".encode("utf-8")

            def get_repo_file_at_ref(self, repo: str, path: str, ref: str) -> str:
                if path == ".v-version":
                    return "0.5.3\n"
                if path == "tools/v-commit":
                    return "c53fad0\n"
                if path == "v.mod":
                    return "Module {\n\tname: 'demo'\n\tversion: '0.1.0'\n\tdependencies: []\n}\n"
                raise AssertionError(path)

        entry = {
            "repo": "org/demo",
            "module": "demo",
            "tag": "v0.1.0",
            "commit_sha": "a" * 40,
            "tarball": "demo-0.1.0.tar.gz",
            "tarball_sha256": "1" * 64,
            "v_version": "0.5.3",
            "v_commit": "c53fad0",
            "dependencies": [],
            "slsa_attested": True,
        }
        errs = verify_bom.verify_entry_online(
            FakeClient(),
            entry,
            "github.com",
            "org",
            predicate_type="https://slsa.dev/provenance/v1",
            trusted_builder_prefix="https://github.com/org/.github/",
            check_attestations=False,
            check_latest=False,
            verify_tarballs=False,
            require_drift_evidence=True,
        )
        self.assertTrue(any("missing required release asset 'drift-gate-evidence.json'" in e for e in errs), msg=errs)

    def test_all_curl_downloads_enforce_timeouts_and_retries(self) -> None:
        required_curl_flags = (
            "--connect-timeout 15",
            "--max-time 120",
            "--retry 3",
            "--retry-delay 2",
            "--retry-all-errors",
        )
        for path in WORKFLOW_FILES:
            txt = path.read_text(encoding="utf-8")
            curl_lines = [
                line.strip()
                for line in txt.splitlines()
                if re.search(r"(^|[=(]\s*)curl\s", line)
            ]
            if not curl_lines:
                continue
            for flag in required_curl_flags:
                self.assertIn(flag, txt, msg=f"Missing {flag!r} in {path}")
            for line in curl_lines:
                self.assertIn(
                    '"${curl_opts[@]}"',
                    line,
                    msg=f"Unprotected curl invocation in {path}: {line!r}",
                )

    def test_prebuilt_v_and_vlint_downloads_include_retry_loops(self) -> None:
        for path in WORKFLOW_FILES:
            txt = path.read_text(encoding="utf-8")
            self.assertIn(
                "Network error downloading",
                txt,
                msg=f"Missing archive stream retry loop in {path}",
            )
            self.assertIn(
                "SHA-256 mismatch for",
                txt,
                msg=f"Missing fail-closed SHA-256 mismatch guard in {path}",
            )
        ci_txt = (REPO_ROOT / ".github/workflows/v-library-ci.yml").read_text(encoding="utf-8")
        self.assertIn("def fetch_vlint_releases(", ci_txt)
        self.assertIn("Cannot list rad-ox/vlint releases: HTTP", ci_txt)


if __name__ == "__main__":
    unittest.main()
