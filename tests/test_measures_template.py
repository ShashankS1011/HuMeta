# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The measures template: construct -> measure (reference) -> items -> response options; derived scores."""
from __future__ import annotations

import csv
import io
import json

import pytest

from m7_helpers import fill_template
from oem import measures_template as MT
from oem import published as P
from oem.library import Library
from test_published import PAPER, study, table


@pytest.fixture(scope="module")
def lib():
    return Library.load()


def test_template_is_prefilled_from_the_data(lib):
    from openpyxl import load_workbook
    rows = P.suggest(table(), PAPER, lib)
    wb = load_workbook(io.BytesIO(MT.make_template(rows)))
    assert wb.sheetnames == ["Start here", "1 Constructs", "2 Measures", "3 Columns", "Lists"]
    cols = [[c.value for c in r] for r in wb["3 Columns"].iter_rows(min_row=2)]
    assert [c[1] for c in cols] == list(table().columns)
    kinds = {c[1]: c[2] for c in cols}
    assert kinds["ID (leave blank if no survey)"] == "Participant ID" and kinds["Age"] == "Demographic"
    assert kinds["CN_1.Oneness"] == "Item" and kinds["Notes column"] == "Leave out"
    assert "Construct  →  measured by a Measure" in wb["Start here"]["B2"].value


def test_an_unfilled_template_lists_what_is_missing(lib):
    rows = P.suggest(table(), "", lib)
    template, problems = MT.read_template(MT.make_template(rows))
    assert any("one-sentence definition" in p for p in problems)
    assert any("give a reference" in p for p in problems)
    assert any("response options" in p for p in problems)
    assert MT.read_template(b"not a workbook")[1]


def test_filled_template_becomes_the_metadata(lib):
    rows = P.suggest(table(), PAPER, lib)
    template, problems = MT.read_template(fill_template(MT.make_template(rows), derived="Plants"))
    assert problems == []
    applied, extra = MT.apply_template(rows, template, lib)
    s = study()
    for k in ("construct_definitions", "instrument_dois", "shared_instruments", "item_numbers", "custom_scales"):
        s[k] = extra[k]
    files = P.build_package(applied, s, lib)
    d = {x["original_header"]: x for x in csv.DictReader(io.StringIO(files["data-dictionary.csv"].decode()))}
    one = d["CN_1.Oneness"]
    assert one["item_wording"] == "I often feel a sense of oneness with the natural world around me."
    assert "1 = Strongly agree" in one["values"] and one["instrument_doi"] == "10.1177/0013916508318748"
    assert "Derived score: Sum of the drawing codes" in d["Plants"]["notes"]
    record = json.loads(files["humeta.json"])
    assert {"identifier": "10.1177/0013916508318748", "identifier_type": "DOI", "relation": "IsCollectedBy"} in \
        record["resource"]["related"]
    assert any(c.get("definition", "").startswith("What ") for c in record["study"]["constructs"])


def test_response_options_formats():
    assert MT.parse_options("1 = Strongly agree; 2 = Agree") == [(1, "Strongly agree"), (2, "Agree")]
    assert MT.parse_options("0: No, 1: Yes") == [(0, "No"), (1, "Yes")]
    assert MT.parse_options("1 - Never\n2 - Sometimes") == [(1, "Never"), (2, "Sometimes")]
    assert MT.parse_options("agree or disagree") == []
