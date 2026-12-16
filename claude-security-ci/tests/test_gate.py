"""gate.py の判定を、偽のレポートで確かめるテスト（python3 -m unittest で実行）"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GATE = Path(__file__).resolve().parents[1] / "gate.py"


def run(findings, stamp, policy="high"):
    with tempfile.TemporaryDirectory() as d:
        rep = Path(d) / "CLAUDE-SECURITY-1"
        rep.mkdir()
        (rep / "CLAUDE-SECURITY-RESULTS.jsonl").write_text(
            "".join(json.dumps(f) + "\n" for f in findings), encoding="utf-8")
        (rep / "CLAUDE-SECURITY-REVISION-abc.json").write_text(json.dumps(stamp), encoding="utf-8")
        p = subprocess.run([sys.executable, "-I", str(GATE), d, "--fail-on", policy],
                           capture_output=True, text=True)
        return p.returncode, p.stdout


OK = {"verification": {"status": "verified", "researchers_dispatched": 3, "researchers_returned": 3}}
FINDINGS = [
    {"id": "F1", "severity": {"final": "HIGH"}, "confidence": "medium", "title": "SQLi"},
    {"id": "F2", "severity": "CRITICAL", "confidence": "high", "older_than_the_change": True},
    {"id": "F3", "severity": "LOW", "confidence": "high"},
]


class GateTest(unittest.TestCase):
    def test_high_finding_fails(self):
        self.assertEqual(run(FINDINGS, OK, "high")[0], 1)

    def test_confident_high_passes_medium_confidence(self):
        self.assertEqual(run(FINDINGS, OK, "confident-high")[0], 0)

    def test_older_than_change_is_ignored(self):
        self.assertEqual(run([FINDINGS[1]], OK, "any")[0], 0)

    def test_unverified_stamp_fails_even_with_never(self):
        bad = {"verification": {"status": "partial", "researchers_dispatched": 3, "researchers_returned": 3}}
        self.assertEqual(run([], bad, "never")[0], 1)

    def test_lost_researchers_fail(self):
        bad = {"verification": {"status": "verified", "researchers_dispatched": 3, "researchers_returned": 2}}
        self.assertEqual(run([], bad, "never")[0], 1)

    def test_missing_status_key_fails_closed(self):
        self.assertEqual(run([], {"verification": {}}, "never")[0], 1)

    def test_clean_report_passes(self):
        self.assertEqual(run([FINDINGS[2]], OK, "high")[0], 0)


if __name__ == "__main__":
    unittest.main()
