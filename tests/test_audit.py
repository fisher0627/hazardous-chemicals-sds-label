import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "audit_one_book_one_label.py"
EVALS = ROOT / "evals"


def run_audit(record, env=None):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(record), "--json"],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, **(env or {})},
    )


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_docx(path, body):
    document = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body><w:p><w:r><w:t>{escape(body)}</w:t></w:r></w:p></w:body></w:document>'
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)


def write_pdf(path, width_mm, height_mm):
    width = width_mm * 72 / 25.4
    height = height_mm * 72 / 25.4
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width:.3f} {height:.3f}] /Contents 4 0 R >>".encode(),
        b"<< /Length 0 >>\nstream\n\nendstream",
    ]
    chunks = [b"%PDF-1.4\n"]
    offsets = [0]
    for number, content in enumerate(objects, 1):
        offsets.append(sum(len(chunk) for chunk in chunks))
        chunks.append(f"{number} 0 obj\n".encode() + content + b"\nendobj\n")
    startxref = sum(len(chunk) for chunk in chunks)
    chunks.append(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    chunks.extend(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:])
    chunks.append(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{startxref}\n%%EOF\n".encode())
    path.write_bytes(b"".join(chunks))


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.directory = Path(self.temporary_directory.name)

    def release_record(self):
        record = json.loads((EVALS / "audit_release_complete_fixture.json").read_text(encoding="utf-8"))
        sds_text = " ".join(
            [
                record["product"]["chinese_name"], record["supplier"]["name"], record["sds"]["number"],
                record["sds"]["version"], record["classification"]["signal_word"],
                record["classification"]["hazard_statements"][0],
            ]
        )
        label_text = " ".join(
            [
                record["product"]["chinese_name"], record["supplier"]["name"], record["classification"]["signal_word"],
                record["classification"]["hazard_statements"][0], record["classification"]["precautionary_statements"][0],
            ]
        )
        files = {
            "sds_docx": self.directory / "sds.docx",
            "sds_pdf": self.directory / "sds.pdf",
            "label_docx": self.directory / "label.docx",
            "label_pdf": self.directory / "label.pdf",
        }
        write_docx(files["sds_docx"], sds_text)
        write_docx(files["label_docx"], label_text)
        write_pdf(files["sds_pdf"], 210, 297)
        write_pdf(files["label_pdf"], 100, 50)
        record["artifacts"] = {
            name: {"path": path.name, "sha256": digest(path)} for name, path in files.items()
        }
        record_path = self.directory / "record.json"
        record_path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        return record, record_path, files

    def update_record(self, record, record_path):
        record_path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")

    def test_complete_fixture_passes(self):
        _, record_path, _ = self.release_record()
        result = run_audit(record_path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["passed"])

    def test_complete_fixture_passes_without_pdfinfo(self):
        _, record_path, _ = self.release_record()
        result = run_audit(record_path, env={"PATH": ""})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["passed"])

    def test_missing_fixture_blocks_release(self):
        result = run_audit(EVALS / "audit_release_missing_fixture.json")
        self.assertEqual(result.returncode, 1)
        self.assertFalse(json.loads(result.stdout)["passed"])

    def test_placeholder_blocks_release(self):
        record, record_path, _ = self.release_record()
        record["supplier"]["address"] = "[待确认]"
        self.update_record(record, record_path)
        result = run_audit(record_path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("unresolved placeholder", result.stdout)

    def test_invalid_cas_blocks_release(self):
        record, record_path, _ = self.release_record()
        record["product"]["cas"] = "64-17-0"
        self.update_record(record, record_path)
        result = run_audit(record_path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("valid CAS", result.stdout)

    def test_missing_artifact_blocks_release(self):
        _, record_path, files = self.release_record()
        files["label_pdf"].unlink()
        result = run_audit(record_path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("label_pdf does not exist", result.stdout)

    def test_template_residue_blocks_release(self):
        record, record_path, files = self.release_record()
        original = files["label_docx"]
        write_docx(
            original,
            " ".join(
                [
                    record["product"]["chinese_name"], record["supplier"]["name"], record["classification"]["signal_word"],
                    record["classification"]["hazard_statements"][0], record["classification"]["precautionary_statements"][0], "暂无资料",
                ]
            ),
        )
        record["artifacts"]["label_docx"]["sha256"] = digest(original)
        self.update_record(record, record_path)
        result = run_audit(record_path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("generic '暂无资料'", result.stdout)

    def test_label_size_mismatch_blocks_release(self):
        record, record_path, files = self.release_record()
        write_pdf(files["label_pdf"], 90, 40)
        record["artifacts"]["label_pdf"]["sha256"] = digest(files["label_pdf"])
        self.update_record(record, record_path)
        result = run_audit(record_path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("page size does not match", result.stdout)
