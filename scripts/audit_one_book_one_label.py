#!/usr/bin/env python3
"""Audit a product_safety_record.json before SDS/label release."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path


def text(value):
    return str(value).strip() if value is not None else ""


def present(value):
    if isinstance(value, list):
        return bool(value)
    return bool(text(value))


def get(record, *keys):
    current = record
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


PLACEHOLDER_RE = re.compile(r"\[\s*(?:待确认|地址|电话|24小时可用号码|.*?待补).*?\]|待确认|待补|TBD", re.I)
CAS_RE = re.compile(r"^(\d{2,7})-(\d{2})-(\d)$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$", re.I)
PDF_PAGE_RE = re.compile(rb"/Type\s*/Page(?!s)\b")
PDF_MEDIABOX_RE = re.compile(
    rb"/MediaBox\s*\[\s*([-+]?\d+(?:\.\d+)?)\s+([-+]?\d+(?:\.\d+)?)\s+([-+]?\d+(?:\.\d+)?)\s+([-+]?\d+(?:\.\d+)?)\s*\]"
)
LEGACY_DEFAULTS = {
    "generic '暂无资料'": re.compile(r"暂无资料|暂无数据|\bTBD\b", re.I),
    "obsolete GB 30000 series citation": re.compile(r"GB\s*30000\.(?:[2-9]|[12]\d)-2013", re.I),
}

REQUIRED_SOURCE_FIELDS = {
    "product.chinese_name",
    "product.kind",
    "supplier",
    "classification",
    "sds",
    "label.package_spec",
}

ARTIFACTS = {
    "sds_docx": ".docx",
    "sds_pdf": ".pdf",
    "label_docx": ".docx",
    "label_pdf": ".pdf",
}


def contains_placeholder(value):
    if isinstance(value, dict):
        return any(contains_placeholder(item) for item in value.values())
    if isinstance(value, list):
        return any(contains_placeholder(item) for item in value)
    return isinstance(value, str) and bool(PLACEHOLDER_RE.search(value))


def valid_cas(value):
    """Validate CAS shape and check digit; an empty value is handled separately."""
    match = CAS_RE.fullmatch(text(value))
    if not match:
        return False
    digits = "".join(match.groups()[:-1])
    expected = sum(int(digit) * index for index, digit in enumerate(reversed(digits), 1)) % 10
    return expected == int(match.group(3))


def resolve_artifact(record_path, value):
    path = Path(text(value))
    return path if path.is_absolute() else record_path.parent / path


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def docx_text(path):
    """Extract visible Word text from all document, header, and footer XML parts."""
    parts = []
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if not name.startswith("word/") or not name.endswith(".xml"):
                continue
            try:
                root = ET.fromstring(archive.read(name))
            except ET.ParseError as exc:
                raise ValueError(f"invalid XML in {name}: {exc}") from exc
            parts.extend(node.text or "" for node in root.iter() if node.tag.endswith("}t"))
    return "".join(parts)


def pdf_metrics(path):
    """Return page count and first page size in points without a Python PDF dependency."""
    pdfinfo = shutil.which("pdfinfo")
    if pdfinfo:
        completed = subprocess.run(
            [pdfinfo, str(path)], capture_output=True, text=True, check=False
        )
        if completed.returncode == 0:
            pages = re.search(r"^Pages:\s+(\d+)\s*$", completed.stdout, re.M)
            size = re.search(
                r"^Page size:\s+([0-9.]+)\s+x\s+([0-9.]+)\s+pts",
                completed.stdout,
                re.M,
            )
            if pages and size:
                return int(pages.group(1)), float(size.group(1)), float(size.group(2))

    data = path.read_bytes()
    media_box = PDF_MEDIABOX_RE.search(data)
    if not media_box:
        raise ValueError("cannot read PDF page size")
    left, bottom, right, top = (float(value) for value in media_box.groups())
    pages = len(PDF_PAGE_RE.findall(data))
    if not pages:
        raise ValueError("cannot read PDF page count")
    return pages, abs(right - left), abs(top - bottom)


def normalized(value):
    return re.sub(r"\s+", "", text(value))


def require_docx_values(path, label, expected, errors):
    try:
        body = normalized(docx_text(path))
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        errors.append(f"{label} cannot be read: {exc}")
        return ""
    for field, value in expected.items():
        if normalized(value) not in body:
            errors.append(f"{label} does not contain current {field}")
    return body


def check_template_residue(body, label, errors):
    for description, pattern in LEGACY_DEFAULTS.items():
        if pattern.search(body):
            errors.append(f"{label} contains {description}")


def list_value(record, *keys):
    value = get(record, *keys)
    return value if isinstance(value, list) else []


def first_list_value(record, *keys):
    values = list_value(record, *keys)
    return values[0] if values else ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--json", action="store_true", help="Emit machine-readable results")
    parser.add_argument(
        "--require-artifacts",
        action="store_true",
        help="Deprecated: release records always verify all four local artifacts.",
    )
    args = parser.parse_args()

    try:
        record = json.loads(args.record.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Cannot read record: {exc}", file=sys.stderr)
        return 2

    status = text(record.get("release_status")).lower()
    release = status in {"release", "released", "发布", "发布版"}
    errors, warnings = [], []

    def need(path, label, release_only=False):
        target = get(record, *path)
        if not present(target):
            (errors if release and release_only else warnings).append(f"{label} missing")

    if status not in {"draft", "审核草案", "release", "released", "发布", "发布版"}:
        errors.append("release_status must be draft or release")

    need(("product", "chinese_name"), "product.chinese_name", release_only=True)
    need(("product", "kind"), "product.kind", release_only=True)
    kind = text(get(record, "product", "kind")).lower()
    if kind and kind not in {"substance", "mixture", "物质", "混合物"}:
        errors.append("product.kind must be substance or mixture")
    if kind in {"substance", "物质"}:
        need(("product", "cas"), "product.cas for substance", release_only=True)
        cas = get(record, "product", "cas")
        if present(cas) and not valid_cas(cas):
            errors.append("product.cas is not a valid CAS Registry Number")

    for field in ("name", "address", "phone", "emergency_phone"):
        need(("supplier", field), f"supplier.{field}", release_only=True)
    for field in ("categories", "pictograms", "signal_word", "hazard_statements", "precautionary_statements", "basis"):
        need(("classification", field), f"classification.{field}", release_only=True)
    for field in ("number", "version", "revision_date", "change_summary"):
        need(("sds", field), f"sds.{field}", release_only=True)

    sections = get(record, "sds", "sections")
    if not isinstance(sections, dict):
        (errors if release else warnings).append("sds.sections must list sections 1-16")
    else:
        for number in map(str, range(1, 17)):
            value = text(sections.get(number))
            if value.lower() not in {"complete", "completed", "完成", "已完成"}:
                (errors if release else warnings).append(f"SDS section {number} is not complete")

    need(("label", "template"), "label.template", release_only=True)
    need(("label", "template_mode"), "label.template_mode", release_only=True)
    need(("label", "package_spec"), "label.package_spec", release_only=True)
    need(("label", "actual_size_pdf"), "label.actual_size_pdf", release_only=True)
    for field in ("width", "height"):
        need(("label", "size_mm", field), f"label.size_mm.{field}", release_only=True)
    need(("review", "classification_reviewer"), "review.classification_reviewer", release_only=True)
    need(("review", "release_approver"), "review.release_approver", release_only=True)
    for field in ("output_content_reviewer", "visual_reviewer", "print_reviewer", "print_date"):
        need(("review", field), f"review.{field}", release_only=True)
    need(("sources",), "sources", release_only=True)

    sources = get(record, "sources")
    source_fields = set()
    if isinstance(sources, list):
        for index, source in enumerate(sources, 1):
            if not isinstance(source, dict):
                errors.append(f"sources[{index}] must be an object")
                continue
            for field in ("source", "date", "status"):
                if not present(source.get(field)):
                    errors.append(f"sources[{index}].{field} missing")
            fields = source.get("fields", [source.get("field")])
            if not isinstance(fields, list) or not all(present(item) for item in fields):
                errors.append(f"sources[{index}].fields must list covered fields")
            else:
                source_fields.update(text(item) for item in fields)
            if text(source.get("status")).lower() not in {"confirmed", "已确认", "确认"}:
                errors.append(f"sources[{index}].status is not confirmed")
    elif present(sources):
        errors.append("sources must be a list")

    if release:
        for field in sorted(REQUIRED_SOURCE_FIELDS - source_fields):
            errors.append(f"sources do not confirm {field}")

    if release and contains_placeholder(record):
        errors.append("release record contains an unresolved placeholder")

    signal_word = text(get(record, "classification", "signal_word"))
    if signal_word and signal_word not in {"危险", "警告", "Danger", "Warning"}:
        errors.append("classification.signal_word must be a single valid signal word")

    categories = list_value(record, "classification", "categories")
    pictograms = list_value(record, "classification", "pictograms")
    hazard_statements = list_value(record, "classification", "hazard_statements")
    precautionary_statements = list_value(record, "classification", "precautionary_statements")
    if release:
        if len({normalized(item) for item in categories}) != len(categories):
            errors.append("classification.categories contains duplicate values")
        if len({normalized(item) for item in hazard_statements}) != len(hazard_statements):
            errors.append("classification.hazard_statements contains duplicate values")
        if len({normalized(item) for item in precautionary_statements}) != len(precautionary_statements):
            errors.append("classification.precautionary_statements contains duplicate values")
        allowed_pictograms = {f"GHS{number:02d}" for number in range(1, 10)}
        invalid_pictograms = [item for item in pictograms if text(item).upper() not in allowed_pictograms]
        if invalid_pictograms:
            errors.append("classification.pictograms must use GHS01 through GHS09")
        if len({text(item).upper() for item in pictograms}) != len(pictograms):
            errors.append("classification.pictograms contains duplicate values")

        template_mode = text(get(record, "label", "template_mode")).lower()
        if template_mode not in {"stable_grid", "stable-grid", "稳定网格", "legacy_approved", "legacy-approved", "旧模板已批准"}:
            errors.append("label.template_mode must be stable_grid or legacy_approved")
        if template_mode in {"legacy_approved", "legacy-approved", "旧模板已批准"}:
            for field in ("legacy_template_reviewer", "legacy_template_reason"):
                need(("review", field), f"review.{field}", release_only=True)

        carryover_check = get(record, "template_carryover_check")
        if not isinstance(carryover_check, dict):
            errors.append("template_carryover_check missing")
            carryover_check = {}
        for field in ("result", "reviewer", "checked_date", "excluded_values"):
            if not present(carryover_check.get(field)) and field != "excluded_values":
                errors.append(f"template_carryover_check.{field} missing")
        if text(carryover_check.get("result")).lower() not in {"passed", "pass", "通过", "合格"}:
            errors.append("template_carryover_check.result is not passed")
        excluded_values = carryover_check.get("excluded_values", [])
        if not isinstance(excluded_values, list) or not all(present(value) for value in excluded_values):
            errors.append("template_carryover_check.excluded_values must be a text list")
            excluded_values = []
        if template_mode in {"legacy_approved", "legacy-approved", "旧模板已批准"} and not excluded_values:
            errors.append("legacy template must list excluded carryover values")

        regulations = get(record, "regulatory_snapshot")
        if not isinstance(regulations, dict):
            errors.append("regulatory_snapshot missing")
        else:
            need(("regulatory_snapshot", "checked_date"), "regulatory_snapshot.checked_date", release_only=True)
            for key in ("classification_standard", "sds_standard", "label_standard"):
                standard = regulations.get(key)
                if not isinstance(standard, dict):
                    errors.append(f"regulatory_snapshot.{key} missing")
                    continue
                for field in ("identifier", "source", "status"):
                    if not present(standard.get(field)):
                        errors.append(f"regulatory_snapshot.{key}.{field} missing")
                if text(standard.get("status")).lower() not in {"current", "现行", "有效"}:
                    errors.append(f"regulatory_snapshot.{key}.status is not current")
                if "-2013" in text(standard.get("identifier")):
                    errors.append(f"regulatory_snapshot.{key} uses an obsolete 2013 standard")

        print_check = get(record, "print_check")
        if not isinstance(print_check, dict):
            errors.append("print_check missing")
        else:
            for field in ("result", "package_spec", "checked_width_mm", "checked_height_mm"):
                if not present(print_check.get(field)):
                    errors.append(f"print_check.{field} missing")
            if text(print_check.get("result")).lower() not in {"passed", "pass", "通过", "合格"}:
                errors.append("print_check.result is not passed")
            if text(print_check.get("package_spec")) != text(get(record, "label", "package_spec")):
                errors.append("print_check.package_spec does not match label.package_spec")
            try:
                if float(print_check.get("checked_width_mm")) <= 0 or float(print_check.get("checked_height_mm")) <= 0:
                    errors.append("print_check dimensions must be positive")
                expected = (float(get(record, "label", "size_mm", "width")), float(get(record, "label", "size_mm", "height")))
                checked = (float(print_check.get("checked_width_mm")), float(print_check.get("checked_height_mm")))
                if not (
                    abs(checked[0] - expected[0]) <= 0.5 and abs(checked[1] - expected[1]) <= 0.5
                ) and not (
                    abs(checked[0] - expected[1]) <= 0.5 and abs(checked[1] - expected[0]) <= 0.5
                ):
                    errors.append("print_check dimensions do not match label.size_mm")
            except (TypeError, ValueError):
                errors.append("print_check dimensions must be numeric")

    if release:
        artifacts = get(record, "artifacts")
        if not isinstance(artifacts, dict):
            errors.append("artifacts must describe the four local release files")
            artifacts = {}

        resolved = {}
        for name, extension in ARTIFACTS.items():
            artifact = artifacts.get(name)
            if not isinstance(artifact, dict):
                errors.append(f"artifacts.{name} missing")
                continue
            artifact_path = text(artifact.get("path"))
            artifact_hash = text(artifact.get("sha256"))
            if not artifact_path:
                errors.append(f"artifacts.{name}.path missing")
                continue
            if Path(artifact_path).suffix.lower() != extension:
                errors.append(f"artifacts.{name}.path must end in {extension}")
                continue
            if not SHA256_RE.fullmatch(artifact_hash):
                errors.append(f"artifacts.{name}.sha256 must be a SHA-256 value")
                continue
            path = resolve_artifact(args.record, artifact_path)
            if not path.is_file() or path.stat().st_size == 0:
                errors.append(f"artifacts.{name} does not exist or is empty")
                continue
            if sha256(path).lower() != artifact_hash.lower():
                errors.append(f"artifacts.{name}.sha256 does not match the file")
                continue
            resolved[name] = path

        label_pdf_path = text(get(record, "label", "actual_size_pdf"))
        if label_pdf_path and text(get(record, "artifacts", "label_pdf", "path")) != label_pdf_path:
            errors.append("label.actual_size_pdf must match artifacts.label_pdf.path")

        if "sds_docx" in resolved:
            sds_body = require_docx_values(
                resolved["sds_docx"],
                "artifacts.sds_docx",
                {
                    "product.chinese_name": get(record, "product", "chinese_name"),
                    "supplier.name": get(record, "supplier", "name"),
                    "sds.number": get(record, "sds", "number"),
                    "sds.version": get(record, "sds", "version"),
                    "classification.signal_word": signal_word,
                    "classification.hazard_statements[0]": first_list_value(record, "classification", "hazard_statements"),
                },
                errors,
            )
            check_template_residue(sds_body, "artifacts.sds_docx", errors)
            for value in excluded_values:
                if normalized(value) in sds_body:
                    errors.append("artifacts.sds_docx contains excluded template carryover value")
        if "label_docx" in resolved:
            label_body = require_docx_values(
                resolved["label_docx"],
                "artifacts.label_docx",
                {
                    "product.chinese_name": get(record, "product", "chinese_name"),
                    "supplier.name": get(record, "supplier", "name"),
                    "classification.signal_word": signal_word,
                    "classification.hazard_statements[0]": first_list_value(record, "classification", "hazard_statements"),
                    "classification.precautionary_statements[0]": first_list_value(record, "classification", "precautionary_statements"),
                },
                errors,
            )
            check_template_residue(label_body, "artifacts.label_docx", errors)
            for value in excluded_values:
                if normalized(value) in label_body:
                    errors.append("artifacts.label_docx contains excluded template carryover value")

        if "sds_pdf" in resolved:
            try:
                pages, _, _ = pdf_metrics(resolved["sds_pdf"])
                if pages < 1:
                    errors.append("artifacts.sds_pdf has no pages")
            except (OSError, ValueError) as exc:
                errors.append(f"artifacts.sds_pdf cannot be read: {exc}")
        if "label_pdf" in resolved:
            try:
                pages, width, height = pdf_metrics(resolved["label_pdf"])
                if pages != 1:
                    errors.append("artifacts.label_pdf must contain exactly one label page")
                expected_width = float(get(record, "label", "size_mm", "width")) * 72 / 25.4
                expected_height = float(get(record, "label", "size_mm", "height")) * 72 / 25.4
                if expected_width <= 0 or expected_height <= 0:
                    errors.append("label.size_mm dimensions must be positive")
                if not (
                    abs(width - expected_width) <= 1.5 and abs(height - expected_height) <= 1.5
                ) and not (
                    abs(width - expected_height) <= 1.5 and abs(height - expected_width) <= 1.5
                ):
                    errors.append("artifacts.label_pdf page size does not match label.size_mm")
            except (OSError, ValueError, TypeError) as exc:
                errors.append(f"artifacts.label_pdf cannot be read: {exc}")

    result = {"record": str(args.record), "release": release, "passed": not errors, "errors": errors, "warnings": warnings}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("PASS" if result["passed"] else "FAIL")
        for item in errors:
            print(f"ERROR: {item}")
        for item in warnings:
            print(f"WARNING: {item}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
