import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


TOOLS = Path(__file__).resolve().parent
FIXTURE = TOOLS / "fixtures" / "v-cover.json"
ABSOLUTE = "/workspace/src/a.v"


class CheckVCoverageTest(unittest.TestCase):
    def gate(self, threshold, *files, report=FIXTURE):
        command = [sys.executable, str(TOOLS / "check_v_coverage.py"), str(report), "--fail-under", threshold]
        for path in files:
            command += ["--expect", path]
        return subprocess.run(command, text=True, capture_output=True)

    def test_uses_exact_counts_and_sorts_expected_paths(self):
        passed = self.gate("66.66", "src/z.v", ABSOLUTE)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertEqual(passed.stdout.splitlines(), [f"{ABSOLUTE}: 100.00% (2/2)", "src/z.v: 66.67% (2/3)"])
        self.assertEqual(self.gate("66.67", "src/z.v", ABSOLUTE).returncode, 1)
        self.assertEqual(self.gate("100", ABSOLUTE).returncode, 0)

    def test_missing_file_is_zero_and_no_points_never_passes(self):
        missing = self.gate("1", ABSOLUTE, "src/missing.v")
        self.assertEqual(missing.returncode, 1)
        self.assertIn("src/missing.v: 0.00% (missing)", missing.stdout)
        self.assertEqual(self.gate("0", ABSOLUTE, "src/missing.v").returncode, 0)
        self.assertEqual(self.gate("0", "src/missing.v").returncode, 1)
        self.assertEqual(self.gate("0", ABSOLUTE, "src/no_points.v").returncode, 1)

    def test_invalid_report_and_policy_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "invalid.json"
            for payload in ('{"files": []', '{"files":[{"file":"a.v","points":1,"covered":true}]}',
                            '{"files":[],"files":[{"file":"a.v","points":1,"covered":1}]}',
                            '{"files":[],"totals":{"percent":NaN}}',
                            '{"files":[{"file":"a.v","points":1,"covered":2}]}'):
                with self.subTest(payload=payload):
                    report.write_text(payload, encoding="utf-8")
                    self.assertEqual(self.gate("0", "a.v", report=report).returncode, 2)
        self.assertEqual(self.gate("101", "src/a.v").returncode, 2)
        self.assertEqual(self.gate("NaN", "src/a.v").returncode, 2)
        self.assertEqual(self.gate("1/0", "src/a.v").returncode, 2)
        self.assertEqual(self.gate("0").returncode, 2)
