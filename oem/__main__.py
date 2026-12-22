# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Command line access to HuMeta record validation and metadata export.

Examples:
    python -m oem validate record.json
    python -m oem export record.json --format datacite-json
    python -m oem export record.json --format datacite-xml --output record.xml
    python -m oem export record.json --format ddi --output record.ddi.xml

Validation errors make the command exit with status 1. Files that cannot be
read or parsed, and output files that cannot be written, exit with status 2.
Warnings are reported but do not make validation fail.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from oem import ddi, profile

EXPORT_FORMATS = ("datacite-json", "datacite-xml", "ddi")


class CliError(Exception):
    """An input or output problem that should be reported without a traceback."""


def _load_record(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise CliError(f"cannot read {path}: {exc.strerror or exc}") from exc
    try:
        record = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CliError(f"cannot parse {path} as JSON: {exc.msg} at line {exc.lineno}, column {exc.colno}") from exc
    if not isinstance(record, dict):
        raise CliError(f"cannot validate {path}: the record must be a JSON object")
    return record


def _format_issue(issue: profile.Issue) -> str:
    rule = f" [{issue.rule}]" if issue.rule else ""
    return f"{issue.severity}: {issue.element}: {issue.message}{rule}"


def _validate(record: dict) -> tuple[list[profile.Issue], list[profile.Issue]]:
    issues = profile.validate(record)
    errors = [issue for issue in issues if issue.severity == "error"]
    warnings = [issue for issue in issues if issue.severity != "error"]
    return errors, warnings


def _run_validate(path: Path) -> int:
    record = _load_record(path)
    errors, warnings = _validate(record)
    for issue in [*errors, *warnings]:
        print(_format_issue(issue))
    if errors:
        return 1
    if not warnings:
        print(f"{path}: valid")
    return 0


def _export_text(record: dict, export_format: str, resource_type: str | None) -> str:
    if export_format == "datacite-json":
        return json.dumps(
            profile.to_datacite_json(record, resource_type=resource_type),
            ensure_ascii=False,
            indent=2,
        ) + "\n"
    if export_format == "datacite-xml":
        return profile.to_datacite_xml(record, resource_type=resource_type).rstrip() + "\n"
    return ddi.to_ddi_codebook_xml(record).rstrip() + "\n"


def _run_export(path: Path, export_format: str, output: Path | None, resource_type: str | None) -> int:
    if export_format == "ddi" and resource_type is not None:
        raise CliError("--resource-type applies only to DataCite exports")
    record = _load_record(path)
    errors, warnings = _validate(record)
    for issue in warnings:
        print(_format_issue(issue), file=sys.stderr)
    if errors:
        for issue in errors:
            print(_format_issue(issue), file=sys.stderr)
        return 1
    try:
        text = _export_text(record, export_format, resource_type)
    except (KeyError, TypeError, ValueError) as exc:
        print(f"error: cannot export {path}: {exc}", file=sys.stderr)
        return 1
    if output is None:
        sys.stdout.write(text)
        return 0
    try:
        output.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise CliError(f"cannot write {output}: {exc.strerror or exc}") from exc
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m oem",
        description="Validate a HuMeta record or export it as DataCite or DDI metadata.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser(
        "validate",
        help="validate a HuMeta record JSON file",
        description="Validate a HuMeta record. The command exits with status 1 when validation finds errors.",
    )
    validate_parser.add_argument("record", type=Path, help="path to a HuMeta record JSON file")

    export_parser = subparsers.add_parser(
        "export",
        help="export a valid HuMeta record",
        description="Validate a HuMeta record and export it. Invalid records are not exported.",
    )
    export_parser.add_argument("record", type=Path, help="path to a HuMeta record JSON file")
    export_parser.add_argument(
        "--format",
        choices=EXPORT_FORMATS,
        required=True,
        help="export format: DataCite JSON, DataCite XML, or DDI Codebook XML",
    )
    export_parser.add_argument("--output", "-o", type=Path, help="write the export to this file instead of stdout")
    export_parser.add_argument(
        "--resource-type",
        choices=profile.RESOURCE_TYPES,
        help="DataCite resource type override; the record value is used by default",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "validate":
            return _run_validate(args.record)
        return _run_export(args.record, args.format, args.output, args.resource_type)
    except CliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
