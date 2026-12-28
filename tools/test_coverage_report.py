#!/usr/bin/env python3
"""Unit tests for tools/coverage_report.py and live BOM/workflow snapshot invariants."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = REPO_ROOT / "tools" / "coverage_report.py"
BOM_PATH = REPO_ROOT / "ecosystem" / "versions.json"
POLICY_PATH = REPO_ROOT / "ecosystem" / "coverage-policy.json"
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "clean-room-smoke.yml"

sys.path.insert(0, str(REPO_ROOT / "tools"))
import coverage_report  # noqa: E402


def _make_bom(libraries: list[dict], *, include_prov_notes: bool = True) -> dict:
    doc: dict = {
        "schema_version": 1,
        "organization": "example-org",
        "libraries": libraries,
    }
    if include_prov_notes:
        doc["provenance_notes"] = {
            "attested_category": "slsa-ci",
            "categories": {
                "slsa-ci": "Automated attested build.",
                "legacy-release": "Historical unattested release.",
            },
        }
    return doc


def _lib(
    module: str,
    deps: list[str],
    *,
    tag: str = "v0.1.0",
    attested: bool = True,
    provenance: str | None = None,
) -> dict:
    prov = provenance if provenance is not None else ("slsa-ci" if attested else "legacy-release")
    return {
        "repo": f"example-org/{module}",
        "module": module,
        "tag": tag,
        "dependencies": deps,
        "slsa_attested": attested,
        "provenance": prov,
    }


def _make_workflow(scenarios: list[dict[str, str]], *, job_name: str = "smoke", extra_run: str = "") -> str:
    lines = [
        "name: Test smoke",
        "'on':",
        "  workflow_dispatch:",
        "jobs:",
        f"  {job_name}:",
        "    strategy:",
        "      matrix:",
        "        include:",
    ]
    for sc in scenarios:
        lines.append(f"          - name: {sc['name']}")
        if "modules" in sc:
            lines.append(f"            modules: {sc['modules']}")
        if "exercised" in sc:
            lines.append(f"            exercised: {sc['exercised']}")
    lines.extend(
        [
            "    runs-on: ubuntu-latest",
            "    steps:",
            "      - name: Run",
            "        run: |",
            "          echo ok",
        ]
    )
    if extra_run:
        lines.extend(f"          {ln}" for ln in extra_run.splitlines())
    return "\n".join(lines) + "\n"


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(TOOL_PATH), *args],
        text=True,
        capture_output=True,
        check=False,
    )


class TestLiveSnapshot(unittest.TestCase):
    def test_mechanism_has_no_hardcoded_org_name(self) -> None:
        source = TOOL_PATH.read_text(encoding="utf-8")
        self.assertNotIn("radoxv", source.lower())

    def test_live_snapshot_metrics_and_smoke_union(self) -> None:
        proc = _run_cli(
            "--bom",
            str(BOM_PATH),
            "--workflow",
            str(WORKFLOW_PATH),
            "--policy",
            str(POLICY_PATH),
            "--json",
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(report["errors"], [])

        # Exact snapshot oracle: 39 / 239 / 339 / 39 / 39 (all SLSA-attested)
        g = report["graph"]
        self.assertTrue(g["acyclic"])
        self.assertTrue(g["complete"])
        self.assertEqual(g["nodes_count"], 39)
        self.assertEqual(g["direct_edges_count"], 239)
        self.assertEqual(g["transitive_pairs_count"], 339)
        self.assertEqual(g["missing_dependencies"], [])
        self.assertIsNone(g["shortest_cycle"])

        a = report["attestations"]
        self.assertEqual(a["source"], "bom_metadata_flags")
        self.assertEqual(a["signature_check"], "not_run")
        self.assertEqual(a["mode"], "informative")
        self.assertEqual(a["declared_attested_count"], 39)
        self.assertEqual(a["declared_unattested_count"], 0)
        self.assertEqual(a["declared_unattested_modules"], [])
        self.assertEqual(a["all_positive_chains_count"], 39)
        self.assertEqual(len(a["all_positive_chains"]), 39)
        self.assertEqual(a["accepted_historical_exceptions"], [])
        self.assertEqual(a["unexpected_unattested"], [])
        self.assertEqual(a["stale_policy_exceptions"], [])

        # Clean-room smoke union: 39/39 installed and 39/39 directly exercised across 9 scenarios.
        s = report["smoke_coverage"]
        self.assertEqual(s["scenario_count"], 9)
        self.assertEqual(s["total_modules"], 39)
        self.assertEqual(s["installed_union_count"], 39)
        self.assertEqual(s["missing_installed"], [])
        for mod in ("ai", "app", "compute", "memory", "regexp", "search", "state", "energy", "quantum", "calendar", "currency", "otlphttp", "schemabridge", "mcpbridge", "edge_demo"):
            self.assertIn(mod, s["exercised_union"])
        self.assertEqual(s["exercised_union_count"], 39)
        self.assertEqual(s["missing_exercised"], [])
        for sc in s["scenarios"]:
            self.assertTrue(set(sc["exercised_modules"]).issubset(set(sc["installed_modules"])))

    def test_live_snapshot_informative_without_policy(self) -> None:
        proc = _run_cli("--bom", str(BOM_PATH), "--workflow", str(WORKFLOW_PATH))
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("signature_check=not_run", proc.stdout)
        self.assertIn("installed union:  39/39", proc.stdout)

    def test_live_snapshot_strict_attestations_passes(self) -> None:
        proc = _run_cli(
            "--bom",
            str(BOM_PATH),
            "--workflow",
            str(WORKFLOW_PATH),
            "--policy",
            str(POLICY_PATH),
            "--strict-attestations",
            "--json",
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["attestations"]["mode"], "strict")
        self.assertEqual(report["attestations"]["signature_check"], "not_run")
        self.assertEqual(report["attestations"]["declared_attested_count"], 39)
        self.assertEqual(report["attestations"]["all_positive_chains_count"], 39)

    def test_readme_smoke_counts_match_live_coverage_report(self) -> None:
        proc = _run_cli(
            "--bom",
            str(BOM_PATH),
            "--workflow",
            str(WORKFLOW_PATH),
            "--policy",
            str(POLICY_PATH),
            "--json",
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        report = json.loads(proc.stdout)
        s = report["smoke_coverage"]
        readme_txt = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"**{s['scenario_count']}** clean-room consumer verticals", readme_txt)
        self.assertIn(
            f"installing all **{s['installed_union_count']}/{s['total_modules']}** BOM",
            readme_txt,
        )
        self.assertIn(
            f"with **{s['exercised_union_count']}/{s['total_modules']}** directly imported",
            readme_txt,
        )


class TestNegativeFixtures(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="coverage-report-test-")
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write(self, name: str, content: str) -> Path:
        p = self.tmp / name
        p.write_text(content, encoding="utf-8")
        return p

    def test_strict_attestations_fails_closed_on_unattested_fixture(self) -> None:
        bom = _make_bom(
            [
                _lib("root", [], attested=True),
                _lib("legacy", ["root"], attested=False, provenance="legacy-release"),
            ]
        )
        wf = _make_workflow([{"name": "s1", "modules": "root legacy", "exercised": "root legacy"}])
        policy = {
            "schema_version": 1,
            "require_full_installed_coverage": True,
            "require_full_exercised_coverage": False,
            "historical_attestation_exceptions": [
                {
                    "module": "legacy",
                    "tag": "v0.1.0",
                    "provenance": "legacy-release",
                    "reason": "Historical release fixture.",
                }
            ],
        }
        bom_p = self._write("bom.json", json.dumps(bom))
        wf_p = self._write("smoke.yml", wf)
        pol_p = self._write("policy.json", json.dumps(policy))
        proc = _run_cli(
            "--bom", str(bom_p), "--workflow", str(wf_p), "--policy", str(pol_p),
            "--strict-attestations", "--json",
        )
        self.assertNotEqual(proc.returncode, 0)
        report = json.loads(proc.stdout)
        self.assertFalse(report["ok"])
        self.assertEqual(report["attestations"]["mode"], "strict")
        self.assertEqual(report["attestations"]["signature_check"], "not_run")
        self.assertTrue(any("Strict attestation gate failed" in e for e in report["errors"]))
        self.assertIn("legacy", proc.stderr)

    def test_shortest_cycle_detected_and_fails_closed(self) -> None:
        # Graph has BOTH a 4-node cycle (a->b->c->d->a) AND a shorter 2-node cycle (b->c->b).
        bom = _make_bom(
            [
                _lib("a", ["b"]),
                _lib("b", ["c"]),
                _lib("c", ["b", "d"]),
                _lib("d", ["a"]),
            ]
        )
        bom_p = self._write("bom.json", json.dumps(bom))
        wf_p = self._write(
            "smoke.yml",
            _make_workflow([{"name": "all", "modules": "a", "exercised": "a"}]),
        )
        proc = _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--json")
        self.assertNotEqual(proc.returncode, 0)
        report = json.loads(proc.stdout)
        self.assertFalse(report["ok"])
        self.assertFalse(report["graph"]["acyclic"])
        self.assertEqual(report["graph"]["shortest_cycle"], ["b", "c", "b"])
        self.assertEqual(report["graph"]["shortest_cycle_text"], "b -> c -> b")
        self.assertIn("b -> c -> b", proc.stderr)

    def test_self_loop_cycle_detected(self) -> None:
        bom = _make_bom([_lib("alpha", ["alpha"])])
        bom_p = self._write("bom.json", json.dumps(bom))
        wf_p = self._write(
            "smoke.yml",
            _make_workflow([{"name": "s1", "modules": "alpha", "exercised": "alpha"}]),
        )
        proc = _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--json")
        self.assertNotEqual(proc.returncode, 0)
        report = json.loads(proc.stdout)
        self.assertEqual(report["graph"]["shortest_cycle"], ["alpha", "alpha"])
        self.assertIn("alpha -> alpha", proc.stderr)

    def test_missing_dependency_fails_closed_with_path(self) -> None:
        bom = _make_bom([_lib("alpha", ["beta", "ghost"]), _lib("beta", [])])
        bom_p = self._write("bom.json", json.dumps(bom))
        wf_p = self._write(
            "smoke.yml",
            _make_workflow([{"name": "s1", "modules": "alpha", "exercised": "alpha"}]),
        )
        proc = _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--json")
        self.assertNotEqual(proc.returncode, 0)
        report = json.loads(proc.stdout)
        self.assertFalse(report["ok"])
        self.assertFalse(report["graph"]["complete"])
        self.assertEqual(
            report["graph"]["missing_dependencies"],
            [{"module": "alpha", "missing_dependency": "ghost", "path": ["alpha", "ghost"], "path_text": "alpha -> ghost"}],
        )
        self.assertIn("alpha -> ghost", proc.stderr)

    def test_missing_cli_args_and_files_fail_closed(self) -> None:
        self.assertNotEqual(_run_cli().returncode, 0)
        self.assertNotEqual(_run_cli("--bom", str(BOM_PATH)).returncode, 0)
        self.assertNotEqual(_run_cli("--workflow", str(WORKFLOW_PATH)).returncode, 0)

        p_missing_bom = _run_cli("--bom", str(self.tmp / "nope.json"), "--workflow", str(WORKFLOW_PATH))
        self.assertNotEqual(p_missing_bom.returncode, 0)

        p_missing_wf = _run_cli("--bom", str(BOM_PATH), "--workflow", str(self.tmp / "nope.yml"))
        self.assertNotEqual(p_missing_wf.returncode, 0)

        p_missing_pol = _run_cli(
            "--bom",
            str(BOM_PATH),
            "--workflow",
            str(WORKFLOW_PATH),
            "--policy",
            str(self.tmp / "nope-policy.json"),
        )
        self.assertNotEqual(p_missing_pol.returncode, 0)

    def test_unexpected_unattested_module_fails_with_policy(self) -> None:
        bom = _make_bom(
            [
                _lib("root", [], attested=True),
                _lib("legacy", ["root"], attested=False, tag="v0.1.0"),
                _lib("regress", ["root"], attested=False, tag="v0.2.0"),
            ]
        )
        policy = {
            "schema_version": 1,
            "require_full_installed_coverage": True,
            "require_full_exercised_coverage": False,
            "historical_attestation_exceptions": [
                {"module": "legacy", "tag": "v0.1.0", "provenance": "legacy-release", "reason": "pre-ci"},
            ],
        }
        bom_p = self._write("bom.json", json.dumps(bom))
        pol_p = self._write("policy.json", json.dumps(policy))
        wf_p = self._write(
            "smoke.yml",
            _make_workflow(
                [{"name": "all", "modules": "legacy regress", "exercised": "legacy regress root"}]
            ),
        )
        proc = _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--policy", str(pol_p), "--json")
        self.assertNotEqual(proc.returncode, 0)
        report = json.loads(proc.stdout)
        self.assertEqual(len(report["attestations"]["accepted_historical_exceptions"]), 1)
        self.assertEqual([u["module"] for u in report["attestations"]["unexpected_unattested"]], ["regress"])

    def test_stale_policy_exception_is_reported_informatively(self) -> None:
        bom = _make_bom([_lib("root", [], attested=True), _lib("upgraded", ["root"], attested=True, tag="v0.2.0")])
        policy = {
            "schema_version": 1,
            "require_full_installed_coverage": True,
            "require_full_exercised_coverage": False,
            "historical_attestation_exceptions": [
                {"module": "upgraded", "tag": "v0.1.0", "provenance": "legacy-release", "reason": "old"},
            ],
        }
        bom_p = self._write("bom.json", json.dumps(bom))
        pol_p = self._write("policy.json", json.dumps(policy))
        wf_p = self._write(
            "smoke.yml",
            _make_workflow([{"name": "s1", "modules": "upgraded", "exercised": "root upgraded"}]),
        )
        proc = _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--policy", str(pol_p), "--json")
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["attestations"]["all_positive_chains"], ["root", "upgraded"])
        self.assertEqual(len(report["attestations"]["stale_policy_exceptions"]), 1)
        self.assertEqual(report["attestations"]["stale_policy_exceptions"][0]["status"], "now_attested")

    def test_exercised_outside_installed_closure_fails_closed(self) -> None:
        bom = _make_bom([_lib("a", []), _lib("b", [])])
        bom_p = self._write("bom.json", json.dumps(bom))
        wf_p = self._write(
            "smoke.yml",
            _make_workflow([{"name": "only_a", "modules": "a", "exercised": "a b"}]),
        )
        proc = _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--json")
        self.assertNotEqual(proc.returncode, 0)
        report = json.loads(proc.stdout)
        self.assertTrue(any("outside its installed BOM closure" in e for e in report["errors"]))

    def test_incomplete_smoke_coverage_gate(self) -> None:
        bom = _make_bom([_lib("a", []), _lib("b", [])])
        bom_p = self._write("bom.json", json.dumps(bom))
        wf_p = self._write(
            "smoke.yml",
            _make_workflow([{"name": "only_a", "modules": "a", "exercised": "a"}]),
        )
        proc_info = _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--json")
        self.assertEqual(proc_info.returncode, 0, msg=proc_info.stderr)
        rep_info = json.loads(proc_info.stdout)
        self.assertEqual(rep_info["smoke_coverage"]["missing_installed"], ["b"])

        proc_req = _run_cli(
            "--bom", str(bom_p), "--workflow", str(wf_p), "--require-full-smoke-coverage", "--json"
        )
        self.assertNotEqual(proc_req.returncode, 0)
        rep_req = json.loads(proc_req.stdout)
        self.assertTrue(any("installed coverage incomplete" in e for e in rep_req["errors"]))

    def test_workflow_parser_ignores_block_scalars_and_handles_yaml_variants(self) -> None:
        bom = _make_bom([_lib("a", []), _lib("b", ["a"]), _lib("c", ["a"])])
        bom_p = self._write("bom.json", json.dumps(bom))
        wf_text = "\n".join(
            [
                "name: YAML edge cases",
                "'on':",
                "  workflow_dispatch:",
                "jobs:",
                "  custom-smoke:",
                "    strategy:",
                "      matrix:",
                "        include:",
                "          - name: 'first' # inline comment",
                '            modules: "b" # quoted scalar',
                "            exercised: [a, b]",
                "          - name: second",
                "            modules:",
                "              - c",
                "            exercised:",
                "            - a",
                "            - c",
                "    runs-on: ubuntu-latest",
                "    steps:",
                "      - name: Script with misleading YAML-like text and tabs",
                "        run: |",
                "          cat <<'EOF'",
                "          \tstrategy:",
                "          \t  matrix:",
                "          \t    include:",
                "          \t      - name: fake",
                "          \t        modules: nonexistent",
                "          EOF",
                "",
            ]
        )
        wf_p = self._write("smoke.yml", wf_text)
        proc = _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--require-full-smoke-coverage", "--json")
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["inputs"]["smoke_job"], "custom-smoke")
        self.assertEqual(report["smoke_coverage"]["installed_union"], ["a", "b", "c"])
        self.assertEqual(report["smoke_coverage"]["exercised_union"], ["a", "b", "c"])

    def test_shortest_cycle_helper_directly(self) -> None:
        # Disconnected components: 3-cycle in component 1, 2-cycle in component 2.
        graph = {
            "a": ["b"],
            "b": ["c"],
            "c": ["a"],
            "x": ["y"],
            "y": ["x"],
        }
        self.assertEqual(coverage_report.find_shortest_cycle(graph), ["x", "y", "x"])

        # Overlapping equal-length cycles with unsorted adjacency lists must still be canonical.
        overlap = {"a": ["c", "b"], "b": ["a"], "c": ["a"]}
        self.assertEqual(coverage_report.find_shortest_cycle(overlap), ["a", "b", "a"])

    def test_policy_strict_schema_rejects_missing_or_unknown_keys_and_duplicate_json(self) -> None:
        bom = _make_bom([_lib("a", []), _lib("b", [])])
        bom_p = self._write("bom.json", json.dumps(bom))
        wf_p = self._write(
            "smoke.yml",
            _make_workflow([{"name": "only_a", "modules": "a", "exercised": "a"}]),
        )

        # Missing require_full_installed_coverage must fail closed (exit 2), never default to False.
        pol_missing = self._write(
            "pol_missing.json",
            json.dumps(
                {
                    "schema_version": 1,
                    "require_full_exercised_coverage": False,
                    "historical_attestation_exceptions": [],
                }
            ),
        )
        self.assertEqual(
            _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--policy", str(pol_missing)).returncode,
            2,
        )

        # Misspelled/unknown top-level key must fail closed (exit 2).
        pol_typo = self._write(
            "pol_typo.json",
            json.dumps(
                {
                    "schema_version": 1,
                    "require_full_installed_coverge": True,
                    "require_full_installed_coverage": True,
                    "require_full_exercised_coverage": False,
                    "historical_attestation_exceptions": [],
                }
            ),
        )
        self.assertEqual(
            _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--policy", str(pol_typo)).returncode,
            2,
        )

        # Duplicate JSON keys must fail closed (exit 2).
        pol_dup = self._write(
            "pol_dup.json",
            (
                '{"schema_version":1,"require_full_installed_coverage":true,'
                '"require_full_installed_coverage":false,'
                '"require_full_exercised_coverage":false,'
                '"historical_attestation_exceptions":[]}'
            ),
        )
        self.assertEqual(
            _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--policy", str(pol_dup)).returncode,
            2,
        )

        # Non-standard JSON constant (NaN) must fail closed (exit 2).
        pol_nan = self._write("pol_nan.json", '{"schema_version": NaN}')
        self.assertEqual(
            _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--policy", str(pol_nan)).returncode,
            2,
        )

    def test_bom_malformed_inputs_fail_closed(self) -> None:
        wf_p = self._write(
            "smoke.yml",
            _make_workflow([{"name": "s1", "modules": "a", "exercised": "a"}]),
        )
        cases = [
            ("bad_json.json", "{not json"),
            ("bad_schema.json", json.dumps({"schema_version": 2, "libraries": [_lib("a", [])]})),
            ("null_prov.json", json.dumps({"schema_version": 1, "provenance_notes": None, "libraries": [_lib("a", [])]})),
            (
                "bad_prov.json",
                json.dumps(_make_bom([_lib("a", [], attested=True, provenance="legacy-release")])),
            ),
            ("bool_schema.json", json.dumps({"schema_version": True, "libraries": [_lib("a", [])]})),
        ]
        for fname, payload in cases:
            bp = self._write(fname, payload)
            proc = _run_cli("--bom", str(bp), "--workflow", str(wf_p))
            self.assertEqual(proc.returncode, 2, msg=f"case {fname} unexpectedly returned {proc.returncode}")

    def test_policy_tag_or_provenance_mismatch_and_removed_module_fail_closed(self) -> None:
        bom = _make_bom([_lib("root", [], attested=True), _lib("legacy", ["root"], attested=False, tag="v0.1.1")])
        bom_p = self._write("bom.json", json.dumps(bom))
        wf_p = self._write(
            "smoke.yml",
            _make_workflow([{"name": "s1", "modules": "legacy", "exercised": "legacy root"}]),
        )
        # Tag mismatch on listed module fails closed.
        pol_tag = self._write(
            "pol_tag.json",
            json.dumps(
                {
                    "schema_version": 1,
                    "require_full_installed_coverage": True,
                    "require_full_exercised_coverage": False,
                    "historical_attestation_exceptions": [
                        {"module": "legacy", "tag": "v0.1.0", "provenance": "legacy-release", "reason": "pinned old"},
                    ],
                }
            ),
        )
        self.assertEqual(
            _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--policy", str(pol_tag)).returncode,
            1,
        )

        # Typo / removed_from_bom exception always fails closed.
        pol_ghost = self._write(
            "pol_ghost.json",
            json.dumps(
                {
                    "schema_version": 1,
                    "require_full_installed_coverage": True,
                    "require_full_exercised_coverage": False,
                    "historical_attestation_exceptions": [
                        {"module": "legacy", "tag": "v0.1.1", "provenance": "legacy-release", "reason": "ok"},
                        {"module": "ghost_mod", "tag": "v0.1.0", "provenance": "legacy-release", "reason": "typo"},
                    ],
                }
            ),
        )
        proc_ghost = _run_cli(
            "--bom", str(bom_p), "--workflow", str(wf_p), "--policy", str(pol_ghost), "--json"
        )
        self.assertEqual(proc_ghost.returncode, 1)
        self.assertTrue(any("not present in BOM" in e for e in json.loads(proc_ghost.stdout)["errors"]))

    def test_strict_yaml_parser_rejects_ambiguous_or_unsupported_constructs(self) -> None:
        bom = _make_bom([_lib("a", []), _lib("b", ["a"])])
        bom_p = self._write("bom.json", json.dumps(bom))

        bad_workflows = {
            "nested_submap.yml": (
                "jobs:\n  smoke:\n    strategy:\n      matrix:\n        include:\n"
                "          - name: s1\n            modules: a\n            exercised: a\n"
                "            extra:\n              modules: b\n              exercised: b\n"
            ),
            "dup_prop.yml": (
                "jobs:\n  smoke:\n    strategy:\n      matrix:\n        include:\n"
                "          - name: s1\n            modules: a\n            modules: b\n            exercised: a\n"
            ),
            "anchor.yml": (
                "jobs:\n  smoke:\n    strategy:\n      matrix:\n        include:\n"
                "          - name: &n s1\n            modules: a\n            exercised: a\n"
            ),
            "block_scalar_prop.yml": (
                "jobs:\n  smoke:\n    strategy:\n      matrix:\n        include:\n"
                "          - name: >-\n              s1\n            modules: a\n            exercised: a\n"
            ),
            "extra_axis.yml": (
                "jobs:\n  smoke:\n    strategy:\n      matrix:\n        os: [ubuntu-latest]\n        include:\n"
                "          - name: s1\n            modules: a\n            exercised: a\n"
            ),
            "missing_exercised.yml": (
                "jobs:\n  smoke:\n    strategy:\n      matrix:\n        include:\n"
                "          - name: s1\n            modules: a\n"
            ),
        }
        for fname, text in bad_workflows.items():
            wf_p = self._write(fname, text)
            proc = _run_cli("--bom", str(bom_p), "--workflow", str(wf_p))
            self.assertEqual(proc.returncode, 2, msg=f"{fname} should fail closed with exit 2")

    def test_multiple_smoke_jobs_require_disambiguation(self) -> None:
        bom = _make_bom([_lib("a", [])])
        bom_p = self._write("bom.json", json.dumps(bom))
        wf_text = (
            "jobs:\n"
            "  smoke_a:\n    strategy:\n      matrix:\n        include:\n"
            "          - name: s1\n            modules: a\n            exercised: a\n"
            "  smoke_b:\n    strategy:\n      matrix:\n        include:\n"
            "          - name: s2\n            modules: a\n            exercised: a\n"
        )
        wf_p = self._write("multi.yml", wf_text)
        self.assertEqual(_run_cli("--bom", str(bom_p), "--workflow", str(wf_p)).returncode, 2)
        proc_ok = _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--smoke-job", "smoke_b", "--json")
        self.assertEqual(proc_ok.returncode, 0, msg=proc_ok.stderr)
        self.assertEqual(json.loads(proc_ok.stdout)["inputs"]["smoke_job"], "smoke_b")

    def test_combined_missing_dep_and_cycle_reports_both(self) -> None:
        bom = _make_bom([_lib("a", ["b", "ghost"]), _lib("b", ["a"])])
        bom_p = self._write("bom.json", json.dumps(bom))
        wf_p = self._write("smoke.yml", _make_workflow([{"name": "s1", "modules": "a", "exercised": "a"}]))
        proc = _run_cli("--bom", str(bom_p), "--workflow", str(wf_p), "--json")
        self.assertEqual(proc.returncode, 1)
        rep = json.loads(proc.stdout)
        self.assertEqual(rep["graph"]["shortest_cycle"], ["a", "b", "a"])
        self.assertEqual(len(rep["graph"]["missing_dependencies"]), 1)

    def test_require_full_exercised_coverage_and_human_labels(self) -> None:
        bom = _make_bom([_lib("a", []), _lib("b", ["a"]), _lib("c", [])])
        bom_p = self._write("bom.json", json.dumps(bom))
        wf_p = self._write("smoke.yml", _make_workflow([{"name": "s1", "modules": "b", "exercised": "b"}]))

        # Human output must distinguish missing installed ('c') from installed-only ('a').
        proc_human = _run_cli("--bom", str(bom_p), "--workflow", str(wf_p))
        self.assertEqual(proc_human.returncode, 0, msg=proc_human.stderr)
        self.assertIn("missing installed: c", proc_human.stdout)
        self.assertIn("installed-only:   a", proc_human.stdout)
        self.assertIn("not exercised:    a, c", proc_human.stdout)

        # --require-full-exercised-coverage fails closed even when installed coverage is complete.
        wf_full_inst = self._write(
            "smoke_full.yml",
            _make_workflow([{"name": "s1", "modules": "b c", "exercised": "b c"}]),
        )
        proc_ex = _run_cli(
            "--bom", str(bom_p), "--workflow", str(wf_full_inst), "--require-full-exercised-coverage", "--json"
        )
        self.assertEqual(proc_ex.returncode, 1)
        self.assertTrue(any("exercised coverage incomplete" in e for e in json.loads(proc_ex.stdout)["errors"]))

    def test_deep_dag_iterative_closure_without_recursion_error(self) -> None:
        # 1201-node linear chain (depth 1200) exceeds Python's default recursion limit (1000).
        n = 1201
        graph = {f"m{i}": ([f"m{i - 1}"] if i > 0 else []) for i in range(n)}
        closures, max_depth = coverage_report.compute_transitive_closures(graph)
        self.assertEqual(max_depth, 1200)
        self.assertEqual(sum(len(v) for v in closures.values()), n * (n - 1) // 2)


if __name__ == "__main__":
    unittest.main()
