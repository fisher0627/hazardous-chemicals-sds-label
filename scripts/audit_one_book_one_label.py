#!/usr/bin/env python3
"""Audit a product_safety_record.json before SDS/label release."""

import argparse
import json
import re
import sys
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--json", action="store_true", help="Emit machine-readable results")
    parser.add_argument(
        "--require-artifacts",
        action="store_true",
        help="For a local release gate, require the referenced 1:1 label PDF to exist.",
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
    need(("label", "package_spec"), "label.package_spec", release_only=True)
    need(("label", "actual_size_pdf"), "label.actual_size_pdf", release_only=True)
    need(("review", "classification_reviewer"), "review.classification_reviewer", release_only=True)
    need(("review", "release_approver"), "review.release_approver", release_only=True)
    need(("sources",), "sources", release_only=True)

    sources = get(record, "sources")
    if isinstance(sources, list):
        for index, source in enumerate(sources, 1):
            if not isinstance(source, dict):
                errors.append(f"sources[{index}] must be an object")
                continue
            for field in ("field", "source", "date", "status"):
                if not present(source.get(field)):
                    errors.append(f"sources[{index}].{field} missing")
            if text(source.get("status")).lower() not in {"confirmed", "已确认", "确认"}:
                errors.append(f"sources[{index}].status is not confirmed")

    if release and contains_placeholder(record):
        errors.append("release record contains an unresolved placeholder")

    signal_word = text(get(record, "classification", "signal_word"))
    if signal_word and signal_word not in {"危险", "警告", "Danger", "Warning"}:
        errors.append("classification.signal_word must be a single valid signal word")

    if args.require_artifacts and release:
        label_pdf = text(get(record, "label", "actual_size_pdf"))
        if label_pdf and not (args.record.parent / label_pdf).is_file() and not Path(label_pdf).is_file():
            errors.append("label.actual_size_pdf does not exist for local artifact verification")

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
