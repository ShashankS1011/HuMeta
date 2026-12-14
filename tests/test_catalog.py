# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The variable catalog and data request lists (metadata only)."""
from __future__ import annotations

import csv
import io

import pytest

from oem import catalog as C
from oem.library import Library

DICTIONARY = """column,original_header,humeta_variable,label,construct,type,values,item_wording,sensitivity,notes
A,ID,participant_id,Study participant ID,Standard variable,identifier,,,quasi_identifier,
B,SB_1,sb_fit,I feel I fit in,Belonging,ordinal,1 = Strongly disagree; 2 = Disagree; 3 = Agree; 4 = Strongly agree,I feel I fit in.,none,
C,Age,age_years,Age in years,Standard variable,numeric,,,quasi_identifier,
"""
CODEBOOK = """name,metadata_code,code_level,label,data_type,values,missing,scale_id,question,instrument_id,version_id,item_id,option,standard_variable,construct_ids,timepoint,sensitivity,notes
belong_1,x,item,Belonging item 1,ordinal,1 = No; 2 = Somewhat; 3 = Some; 4 = Mostly; 5 = Yes,,agree5,I belong here.,,,,,,sense_of_belonging,,none,
age_years,y,standard,Age in years,numeric,,,,,,,,,age_years,,,quasi_identifier,
"""


@pytest.fixture(scope="module")
def lib():
    return Library.load()


def index():
    return {"format": "humeta-dataset-index", "fetched": "2026-12-12", "datasets": [
        {"id": "aaaaa-11111", "doi": "10.17613/aaaa", "url": "https://doi.org/10.17613/aaaa", "title": "Study A data",
         "creators": ["Libarkin, Julie C."], "date": "2025-05-01", "licenses": ["CC BY 4.0"], "files_public": True,
         "files": ["data.csv", "data-dictionary.csv", "README.md"], "related": [], "sample_size": 341,
         "metadata_file": "data-dictionary.csv", "variables": C.read_metadata_csv(DICTIONARY),
         "humeta_constructs": [{"label": "Belonging", "construct_id": "sense_of_belonging",
                                "instrument_id": "math-sense-of-belonging"}]},
        # Study B: the metadata in a public record, the data in a restricted record linked to it
        {"id": "bbbbb-22222", "doi": "10.17613/bbbb", "url": "https://doi.org/10.17613/bbbb",
         "title": "Study B documentation", "creators": ["Doe, Jane"], "date": "2026-01-02", "licenses": ["CC BY 4.0"],
         "files_public": True, "files": ["codebook.csv", "README.md", "humeta.json"], "related": ["10.17613/cccc"],
         "metadata_file": "codebook.csv", "variables": C.read_metadata_csv(CODEBOOK), "humeta_constructs": []},
        {"id": "ccccc-33333", "doi": "10.17613/cccc", "url": "https://doi.org/10.17613/cccc", "title": "Study B data",
         "creators": ["Doe, Jane"], "date": "2026-01-02", "licenses": [], "files_public": False, "files": [],
         "related": ["10.17613/bbbb"], "variables": []},
    ]}


def test_reads_both_file_kinds():
    d = C.read_metadata_csv(DICTIONARY)
    assert [r["variable"] for r in d] == ["participant_id", "sb_fit", "age_years"] and d[1]["column"] == "SB_1"
    cb = C.read_metadata_csv(CODEBOOK)
    assert cb[0]["construct_ids"] == ["sense_of_belonging"] and cb[1]["standard"] == "age_years"
    assert C.read_metadata_csv("a,b\n1,2\n") == []
    assert C.metadata_file(["x.csv", "codebook.csv", "data-dictionary.csv"]) == "data-dictionary.csv"


def test_catalog_links_constructs_and_access(lib):
    cat = C.build_catalog(index(), lib)
    assert set(cat["datasets"]) == {"aaaaa-11111", "bbbbb-22222"}  # the data-only record has no variables
    assert cat["datasets"]["aaaaa-11111"]["access"] == "open"
    b = cat["datasets"]["bbbbb-22222"]
    assert b["access"] == "request" and b["data_doi"] == "10.17613/cccc"
    belonging = C.search(cat, construct_id="sense_of_belonging")
    assert {v["dataset"] for v in belonging} == {"aaaaa-11111", "bbbbb-22222"}
    a_item = next(v for v in belonging if v["dataset"] == "aaaaa-11111")
    assert a_item["instrument_id"] == "math-sense-of-belonging"
    assert a_item["item_wording"] == ("I feel I fit in." if lib.item_text_allowed("math-sense-of-belonging") else "")
    assert {v["dataset"] for v in C.search(cat, standard=True, text="age")} == {"aaaaa-11111", "bbbbb-22222"}


def test_request_list(lib):
    cat = C.build_catalog(index(), lib)
    keys = [C.variable_key(v) for v in C.search(cat, construct_id="sense_of_belonging")]
    req = C.request_list(cat, keys, lib)
    assert [d["access"] for d in req["datasets"]] == ["open", "request"]
    assert req["datasets"][0]["columns"] == [{"column": "SB_1", "variable": "sb_fit", "label": "I feel I fit in"}]
    assert any("different instruments" in n for n in req["comparability"])
    assert any("response scales differ" in n for n in req["comparability"])
    rows = list(csv.DictReader(io.StringIO(C.request_csv(req))))
    assert rows[0]["column_in_file"] == "SB_1" and "https://doi.org/10.17613/aaaa" in rows[0]["cite_as"]
    script = C.request_r_script(req)
    assert 'sb_fit = "SB_1"' in script and "bind_rows" in script and 'read_csv("data.csv"' in script
    assert "Restricted" in C.request_markdown(req)


def test_published_instruments_by_doi_in_the_catalog(lib):
    idx = index()
    idx["datasets"][0]["humeta_constructs"] = []
    for r in idx["datasets"][0]["variables"]:
        if r["variable"] == "sb_fit":
            r.update(instrument_doi="10.1234/belong.2019", instrument_name="Belonging Scale")
    cat = C.build_catalog(idx, lib)
    a = next(v for v in cat["variables"] if v["variable"] == "sb_fit")
    assert a["instrument_id"] == "" and C.instrument_key(a) == "doi:10.1234/belong.2019"
    assert C.search(cat, instrument_id="doi:10.1234/belong.2019") == [a]
    req = C.request_list(cat, [C.variable_key(v) for v in C.search(cat, construct_id="sense_of_belonging")] +
                         [C.variable_key(a)], lib)
    assert req["datasets"]


def test_doi_instrument_added_to_the_library_links_to_its_record(lib, monkeypatch):
    iid = next(i for i, x in lib.instruments.items() if (x.get("original_citation") or {}).get("doi"))
    doi = lib.instruments[iid]["original_citation"]["doi"]
    idx = index()
    idx["datasets"][0]["humeta_constructs"] = []
    next(r for r in idx["datasets"][0]["variables"] if r["variable"] == "sb_fit")["instrument_doi"] = doi.lower()
    cat = C.build_catalog(idx, lib)
    assert next(v for v in cat["variables"] if v["variable"] == "sb_fit")["instrument_id"] == iid
