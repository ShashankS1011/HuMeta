# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Module 7's guided questions: read the instrument, group its questions with the data, answers -> template."""
from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest

from oem import guided as G
from oem import measures_template as MT
from oem import published as P
from oem.library import Library

FIX = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="module")
def lib():
    return Library.load()


def data():
    df = P.read_table("export.csv", (FIX / "ice-cream-qualtrics.csv").read_bytes())["data"]
    return df


def test_qualtrics_export_rows_are_dropped_and_kept_as_wording():
    df = data()
    assert len(df) == 20 and df.iloc[0]["ResponseId"] == "R_001"
    assert df.attrs["question_text"]["Age"] == "How old are you?"


def test_reads_a_qualtrics_survey():
    qs = G.read_qsf((FIX / "ice-cream.qsf").read_bytes())
    assert [q["tag"] for q in qs] == ["Age", "LICS", "Flav", "Memory"]  # the descriptive text block is skipped
    lics = qs[1]
    assert lics["columns"][3] == ("LICS_4", "I could easily live without ice cream.")
    assert G.options_text(lics["choices"]).startswith("1 = Strongly disagree; 2 = Disagree")
    assert qs[2]["columns"][0] == ("Flav_1", "Which flavors do you like? Select all that apply. [Vanilla]")
    with pytest.raises(ValueError, match="Qualtrics"):
        G.read_qsf(b"not json")


def cards_and_leftovers(lib):
    df = data()
    rows = P.suggest(df, "", lib)
    return rows, *G.build_cards(rows, G.read_qsf((FIX / "ice-cream.qsf").read_bytes()), df.attrs["question_text"])


def test_cards_group_questions_with_their_columns(lib):
    rows, cards, leftovers = cards_and_leftovers(lib)
    titles = [c["title"] for c in cards]
    assert titles[1] == "How much do you agree with each statement?"
    assert [c["header"] for c in cards[1]["columns"]] == ["LICS_1", "LICS_2", "LICS_3", "LICS_4", "LICS_5"]
    assert cards[2]["options"] == "0 = Not selected; 1 = Selected" and cards[3]["kind"] == "Open response"
    kinds = {x["header"]: (x["kind"], x["why"]) for x in leftovers}
    assert kinds["ResponseId"][0] == "Participant ID" and kinds["IPAddress"] == ("Leave out", "identifies people")
    assert "LICS_mean" in G.score_candidates(leftovers)


def answers():
    return {
        "QID1": {"keep": ["Age"], "construct": "Age", "definition": "Age in years.", "source": "own", "kind": "Open response",
                 "score": "No overall score (items used separately)"},
        "QID3": {"keep": ["LICS_1", "LICS_2", "LICS_3", "LICS_4", "LICS_5"], "construct": "Love for ice cream",
                 "definition": "How much a person enjoys ice cream.", "measure": "Love for Ice Cream Scale",
                 "source": "own", "kind": "Item",
                 "options": "1 = Strongly disagree; 2 = Disagree; 3 = Neither; 4 = Agree; 5 = Strongly agree",
                 "score": "Mean of items", "score_details": "Item 4 reverse-scored.", "score_column": "LICS_mean"},
        "QID4": {"keep": ["Flav_1", "Flav_2", "Flav_3", "Flav_4"], "construct": "Ice cream preferences",
                 "definition": "Flavors a person likes.", "source": "published", "reference": "10.1234/flavors.2020",
                 "kind": "Item", "options": "0 = Not selected; 1 = Selected",
                 "score": "No overall score (items used separately)"},
        "QID5": {"keep": [], "construct": ""},  # moved out
    }


def test_missing_answers_are_listed(lib):
    _, cards, _ = cards_and_leftovers(lib)
    assert any("one-sentence definition" in p for p in G.card_problems(cards[1], {"keep": ["LICS_1"], "construct": "x"}))
    assert any("DOI or citation" in p for p in G.card_problems(cards[2], {**answers()["QID4"], "reference": ""}))
    assert any("Factor score" in p or "factor score" in p for p in G.card_problems(
        cards[1], {**answers()["QID3"], "score": "Factor score", "score_details": ""}))
    assert G.card_problems(cards[1], answers()["QID3"]) == []


def test_answers_become_a_template_and_the_metadata(lib):
    rows, cards, leftovers = cards_and_leftovers(lib)
    template = G.to_template(cards, answers(), leftovers, {"StartDate": "Leave out"}, "survey")
    by = {c["header"]: c for c in template["columns"]}
    assert by["LICS_4"]["wording"] == "I could easily live without ice cream." and by["LICS_4"]["number"] == "4"
    assert by["LICS_mean"]["kind"] == "Score" and by["LICS_mean"]["measure"] == "Love for Ice Cream Scale"
    assert by["Memory"]["kind"] == "Other" and by["IPAddress"]["kind"] == "Leave out"
    assert template["measures"]["Ice cream preferences"]["reference"] == "10.1234/flavors.2020"
    # the downloadable template reads back the same, with no problems
    df = data()
    book = G.template_workbook(template, rows)
    again, problems = MT.read_template(book)
    assert problems == [] and again["measures"].keys() == template["measures"].keys()
    applied, extra = MT.apply_template(rows, again, lib)
    s = {"title": "Ice cream", "creators": [{"name": "Example, R."}],
         **{k: extra[k] for k in ("construct_definitions", "instrument_dois", "shared_instruments", "item_numbers",
                                  "custom_scales", "data_collection_methods", "measure_scores")}}
    files = P.build_package(applied, s, lib)
    d = {x["original_header"]: x for x in csv.DictReader(io.StringIO(files["data-dictionary.csv"].decode()))}
    assert d["LICS_1"]["values"].startswith("1 = Strongly disagree") and d["Flav_2"]["instrument_doi"] == "10.1234/flavors.2020"
    assert "IPAddress" not in d and d["ResponseId"]["humeta_variable"] == "participant_id"
    tree = G.summary_markdown(template)
    assert "**Love for ice cream**" in tree and "Mean of items → `LICS_mean`" in tree and "**Leave out:**" in tree
    assert len(df) == 20


def test_without_a_qualtrics_file_cards_come_from_the_columns(lib):
    df = data()
    rows = P.suggest(df, "", lib)
    cards, leftovers = G.build_cards(rows, None, df.attrs["question_text"])
    lics = next(c for c in cards if any(x["header"] == "LICS_1" for x in c["columns"]))
    assert lics["columns"][0]["text"].startswith("How much do you agree")
