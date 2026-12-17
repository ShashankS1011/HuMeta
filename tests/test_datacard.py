# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Data cards: the Library's card for a deposit, previewed in Module 7, and read back to update it."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from oem import datacard as DC
from oem import profile as profile_model
from oem import published as P
from oem.library import Library

EXAMPLES = Path(__file__).resolve().parent.parent / "oem" / "examples"



def ice_cream_package(lib):
    data = (EXAMPLES / "ice-cream-data.csv").read_bytes()
    df = next(iter(P.read_table("ice-cream-data.csv", data).values()))
    rows = P.suggest(df, "", lib)
    groups = {"LICS_": "Love for ice cream", "Flav_": "Favorite ice cream flavors", "Memory": "Ice cream memories"}
    for r in rows:
        if r["original"] in ("StartDate", "EndDate", "IPAddress"):
            r["include"] = False
        elif r["original"] == "ResponseId":
            r["name"], r["construct"], r["sensitivity"] = "participant_id", "Standard variable", "none"
        elif r["original"] == "Memory":  # an open response in the survey file
            r["construct"], r["kind"], r["measure_kind"], r["sensitivity"] = "Ice cream memories", "text", "Open response", "quasi_identifier"
        elif r["original"] == "LICS_mean":
            r["construct"], r["measure_kind"] = "Love for ice cream", "Score"
        else:
            for prefix, g in groups.items():
                if r["original"].startswith(prefix):
                    r["construct"] = g
    study = {"title": "Love for Ice Cream among First-Year College Students: survey data (made-up example)",
             "creators": [{"name": "Example, Rosa"}, {"name": "Sample, Sam"}], "year": 2026,
             "description": "Survey answers from 20 pretend first-year students.", "keywords": ["ice cream"],
             "fields": ["education"], "participant_roles": ["students"], "sample_size": 20,
             "population": "Twenty pretend first-year students at a pretend university.",
             "study_designs": ["cross_sectional"], "human_subjects_review": "exempt", "consent": "informed_consent",
             "consent_for_sharing": "broad_sharing", "identifiability": "deidentified", "access_level": "open",
             "paper_dois": ["10.1234/made-up.paper"], "source_dois": ["10.1234/made-up.scale"],
             "construct_definitions": {"Love for ice cream": "How much a person enjoys and seeks out ice cream."},
             "measure_scores": {"Love for Ice Cream Scale": {"construct": "Love for ice cream", "method": "Mean of items",
                                                             "details": "Item 4 is reverse-scored", "column": "LICS_mean"}}}
    return P.build_package(rows, study, lib), study


@pytest.fixture(scope="module")
def lib():
    return Library.load()


@pytest.fixture(scope="module")
def package(lib):
    return ice_cream_package(lib)


def test_whats_in_the_data_from_a_real_module_7_package(package):
    files, _ = package
    groups = {g["group"]: g for g in DC.dictionary_groups(files["data-dictionary.csv"].decode(),
                                                          DC.score_notes(files["README.md"].decode()))}
    assert list(groups)[-1] == DC.STANDARD_GROUP == "Standard columns"
    love = groups["Love for ice cream"]
    assert (love["columns"], love["count"]) == ("F–J", 5)
    assert love["scores"] == [("lics_mean", "Mean of items. Item 4 is reverse-scored")]
    assert groups["Favorite ice cream flavors"]["answers"] == "Tick box: 1 chosen, 0 not"
    assert groups["Ice cream memories"]["answers"] == "Free text" and groups["Ice cream memories"]["free_text"] == ["memory"]


def test_answer_summaries_and_ranges():
    assert DC.answer_summary("1 = Strongly disagree; 2 = Disagree; 3 = Neutral; 4 = Agree; 5 = Strongly agree") == \
        "1 Strongly disagree … 5 Strongly agree"
    assert DC.answer_summary("1 = Yes; 2 = No") == "1 = Yes; 2 = No"
    assert DC.letter_ranges(["F", "G", "H", "K", "Z", "AA"]) == "F–H, K, Z–AA"
    assert DC.dictionary_groups("name,label\nx,y\n") == []  # not a data dictionary


def test_preview_shows_the_card_and_what_is_missing(lib, package):
    files, _ = package
    p = profile_model.load()
    html = DC.preview_html(json.loads(files["humeta.json"]), files["data-dictionary.csv"].decode(),
                           files["README.md"].decode(), lambda v, t: p.label(v, t) if t else "", flag="Made-up example")
    assert "Love for Ice Cream among First-Year College Students" in html and "Made-up example" in html
    assert "<code>lics_mean</code>: Mean of items. Item 4 is reverse-scored" in html
    assert "Twenty pretend first-year students" in html and "Exempt determination" in html
    assert "Free-text answers (memory)" in html
    # no DOI before depositing: the only thing missing, said as an invitation, never a score
    assert "Help complete this card" in html and "How to cite" in html and "given when you deposit" in html
    assert " of 6" not in html


def test_reading_humeta_json_back_fills_step_3(package):
    files, study = package
    answers = DC.step3_answers(json.loads(files["humeta.json"]))
    assert answers["title"] == study["title"] and answers["authors"] == "Example, Rosa\nSample, Sam"
    assert answers["pdoi"] == "10.1234/made-up.paper" and answers["sources"] == "10.1234/made-up.scale"
    assert answers["roles"] == ["students"] and answers["designs"] == ["cross_sectional"] and answers["n"] == 20
    assert answers["pop"] == study["population"] and answers["desc"] == study["description"]
    assert (answers["review"], answers["consent"], answers["sharing"], answers["ident"], answers["access"]) == \
        ("exempt", "informed_consent", "broad_sharing", "deidentified", "open")
    assert "ddoi" not in answers  # no DOI yet: nothing guessed
    assert DC.construct_definitions(json.loads(files["humeta.json"]))["Love for ice cream"].startswith("How much")


def test_only_humeta_json_is_accepted():
    with pytest.raises(ValueError):
        DC.read_humeta(b"not json")
    with pytest.raises(ValueError):
        DC.read_humeta({"profile": "something else"})
    with pytest.raises(ValueError):
        DC.fetch_humeta("../../etc")  # only a record id, never a path or address
    assert DC.read_humeta(b'{"profile": "humeta"}') == {"profile": "humeta"}


def test_every_file_in_the_zip_says_what_to_do_with_it(package):
    files, _ = package
    grouped = [n for _, _, names in P.FILE_GROUPS for n in names]
    assert sorted(grouped) == sorted(n for n, _ in P.WHAT_YOU_GET) == sorted(P.WHAT_TO_DO)  # each file in one group
    for name in grouped:  # and every file named in a group is in the .zip (datacite.xml only once there is a DOI)
        assert any(part.strip() in files for part in name.split(" / ")), name
    named = {part.strip() for name in grouped for part in name.split(" / ")}
    assert set(files) <= named, set(files) - named  # and nothing in the .zip is left out
    assert set(P.UPLOAD_FILES) == {"README.md", "data-dictionary.csv", "humeta.json", "ddi-codebook.xml"}


def test_the_next_steps_upload_humeta_json_with_the_data(package):
    files, _ = package
    steps = dict(P.next_steps(json.loads(files["humeta.json"])))
    upload = steps["Upload four files next to your data"]
    assert all(f"`{n}`" in upload for n in P.UPLOAD_FILES) and "card" in upload
    start = files["START-HERE.md"].decode()
    assert "## Every file in the .zip" in start and all(f"`{n}`" in start for n, _ in P.WHAT_YOU_GET)
    readme = files["README.md"].decode()  # the README goes in the deposit: it lists only files that may be there
    assert "`humeta.json`" in readme and "`datacite.json / datacite.xml`" not in readme


def test_standard_columns_say_each_family_once():
    header = "column,original_header,humeta_variable,label,construct,type,values,sensitivity\n"
    rows = ["A,ID,participant_id,Participant ID,Standard variable,text,,none",
            "B,Age,age,Age in years,Standard variable,numeric,,quasi_identifier"]
    rows += [f"{c},{o},race_eth_{v},{o},Standard variable,binary,0 = Not selected; 1 = Selected,quasi_identifier"
             for c, o, v in (("W", "Asian", "asian"), ("X", "Black", "black"), ("Y", "White", "white"))]
    rows += ["C,Q1,q1,Question 1,Made-up scale,ordinal,1 = No; 2 = Yes,none"]
    groups = DC.dictionary_groups(header + "\n".join(rows) + "\n")
    standard = groups[-1]
    assert standard["group"] == "Standard columns" and standard["columns"] == "A–B, W–Y" and standard["count"] == 5
    assert standard["answers"] == "Participant ID; Age in years; race and ethnicity (3 tick boxes)"
    assert groups[0]["group"] == "Made-up scale"
