import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "audit_one_book_one_label.py"
EVALS = ROOT / "evals"


def run_audit(record):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(record), "--json"],
        capture_output=True,
        text=True,
        check=False,
    )


class AuditTests(unittest.TestCase):
    def test_complete_fixture_passes(self):
        result = run_audit(EVALS / "audit_release_complete_fixture.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["passed"])

    def test_missing_fixture_blocks_release(self):
        result = run_audit(EVALS / "audit_release_missing_fixture.json")
        self.assertEqual(result.returncode, 1)
        self.assertFalse(json.loads(result.stdout)["passed"])

    def test_placeholder_blocks_release(self):
        record = json.loads((EVALS / "audit_release_complete_fixture.json").read_text(encoding="utf-8"))
        record["supplier"]["address"] = "[待确认]"
        temporary = ROOT / "tests" / "placeholder_record.json"
        self.addCleanup(temporary.unlink, missing_ok=True)
        temporary.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        result = run_audit(temporary)
        self.assertEqual(result.returncode, 1)
        self.assertIn("unresolved placeholder", result.stdout)

    def test_invalid_cas_blocks_release(self):
        record = json.loads((EVALS / "audit_release_complete_fixture.json").read_text(encoding="utf-8"))
        record["product"]["cas"] = "64-17-0"
        temporary = ROOT / "tests" / "invalid_cas_record.json"
        self.addCleanup(temporary.unlink, missing_ok=True)
        temporary.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        result = run_audit(temporary)
        self.assertEqual(result.returncode, 1)
        self.assertIn("valid CAS", result.stdout)
