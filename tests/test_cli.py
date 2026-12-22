# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The oem command line validates records and exports the existing metadata formats."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from oem.__main__ import main

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "standard" / "humeta" / "examples" / "climate-inventory-dataset.json"


def write_record(tmp_path: Path, record: dict) -> Path:
    path = tmp_path / "record.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


def example_record() -> dict:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def test_validate_example_record(capsys):
    assert main(["validate", str(EXAMPLE)]) == 0
    assert "valid" in capsys.readouterr().out


def test_validate_invalid_record_exits_nonzero(tmp_path, capsys):
    record = example_record()
    record["study"]["ethics"]["identifiability"] = "identifiable"
    path = write_record(tmp_path, record)

    assert main(["validate", str(path)]) == 1
    assert "error:" in capsys.readouterr().out


def test_module_entry_point_reports_exit_codes(tmp_path):
    invalid = write_record(tmp_path, {})

    valid_run = subprocess.run(
        [sys.executable, "-m", "oem", "validate", str(EXAMPLE)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    invalid_run = subprocess.run(
        [sys.executable, "-m", "oem", "validate", str(invalid)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert valid_run.returncode == 0
    assert invalid_run.returncode == 1
    assert "error:" in invalid_run.stdout


@pytest.mark.parametrize(
    ("export_format", "expected"),
    [
        ("datacite-json", '"titles"'),
        ("datacite-xml", "<resource"),
        ("ddi", "<codeBook"),
    ],
)
def test_export_example_record(capsys, export_format, expected):
    assert main(["export", str(EXAMPLE), "--format", export_format]) == 0
    output = capsys.readouterr().out
    assert expected in output
    if export_format == "datacite-json":
        assert json.loads(output)["titles"][0]["title"]


def test_export_writes_output_file(tmp_path, capsys):
    output = tmp_path / "record.ddi.xml"

    assert main(["export", str(EXAMPLE), "--format", "ddi", "--output", str(output)]) == 0
    assert capsys.readouterr().out == ""
    assert "<codeBook" in output.read_text(encoding="utf-8")


def test_export_invalid_record_exits_nonzero_and_writes_nothing(tmp_path, capsys):
    path = write_record(tmp_path, {})
    output = tmp_path / "export.json"

    assert main(["export", str(path), "--format", "datacite-json", "--output", str(output)]) == 1
    assert "error:" in capsys.readouterr().err
    assert not output.exists()


def test_datacite_xml_without_doi_exits_nonzero(tmp_path, capsys):
    record = example_record()
    record["resource"]["identifier"] = None
    path = write_record(tmp_path, record)

    assert main(["export", str(path), "--format", "datacite-xml"]) == 1
    assert "needs a DOI" in capsys.readouterr().err


def test_unreadable_and_malformed_records_exit_with_status_two(tmp_path, capsys):
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{", encoding="utf-8")

    assert main(["validate", str(tmp_path / "missing.json")]) == 2
    assert main(["validate", str(malformed)]) == 2
    assert capsys.readouterr().err.count("error:") == 2
