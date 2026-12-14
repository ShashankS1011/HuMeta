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
    assert titles[0] == "How much do you agree with each statement?"  # Age is a demographic, not a group
    assert [c["header"] for c in cards[0]["columns"]] == ["LICS_1", "LICS_2", "LICS_3", "LICS_4", "LICS_5"]
    assert cards[1]["options"] == "0 = Not selected; 1 = Selected" and cards[2]["kind"] == "Open response"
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
    assert any("one-sentence definition" in p for p in G.card_problems(cards[0], {"keep": ["LICS_1"], "construct": "x"}))
    assert any("DOI or citation" in p for p in G.card_problems(cards[1], {**answers()["QID4"], "reference": ""}))
    assert any("Factor score" in p or "factor score" in p for p in G.card_problems(
        cards[0], {**answers()["QID3"], "score": "Factor score", "score_details": ""}))
    assert G.card_problems(cards[0], answers()["QID3"]) == []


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


# ------------------------------------------------------------------ making the upload step seamless
def test_time_points_in_column_names():
    assert G.split_timepoint("LICS_1_pre") == ("LICS_1", "pre")
    assert G.split_timepoint("W2_LICS_1") == ("LICS_1", "t2")
    assert G.split_timepoint("Baseline LICS_1") == ("LICS_1", "pre")
    assert G.split_timepoint("LICS_1") == ("LICS_1", "")
    assert G.split_timepoint("Posture") == ("Posture", "")


def prepost(lib):
    df = data()
    for i in range(1, 6):
        df[f"LICS_{i}_post"] = df[f"LICS_{i}"]
        df = df.rename(columns={f"LICS_{i}": f"LICS_{i}_pre"})
    return df, P.suggest(df, "", lib)


def test_the_same_questions_at_two_time_points_are_one_group(lib):
    df, rows = prepost(lib)
    assert set(G.timepoints_found(rows)) == {"pre", "post"}
    cards, leftovers = G.build_cards(rows, G.read_qsf((FIX / "ice-cream.qsf").read_bytes()))
    lics = next(c for c in cards if c["id"] == "QID3")
    assert len(lics["columns"]) == 10 and {c["timepoint"] for c in lics["columns"]} == {"pre", "post"}
    a = {**answers()["QID3"], "keep": [c["header"] for c in lics["columns"]]}
    template = G.to_template(cards, {"QID3": a}, leftovers, {}, "survey")
    by = {c["header"]: c for c in template["columns"]}
    assert by["LICS_4_pre"]["number"] == by["LICS_4_post"]["number"] == "4"
    assert by["LICS_4_post"]["wording"] == "I could easily live without ice cream." and by["LICS_4_post"]["timepoint"] == "post"
    applied, _ = MT.apply_template(rows, template, lib)
    names = {r["original"]: r["name"] for r in applied}
    assert names["LICS_4_pre"].endswith("_pre") and names["LICS_4_post"].endswith("_post")
    again, problems = MT.read_template(G.template_workbook(template, rows))
    assert problems == [] and {c["header"]: c["timepoint"] for c in again["columns"]}["LICS_2_post"] == "post"


REDCAP = '''"Variable / Field Name","Form Name","Section Header","Field Type","Field Label","Choices, Calculations, OR Slider Labels","Field Note"
record_id,survey,,text,Record ID,,
intro,survey,,descriptive,Thank you for taking part.,,
lics_1,survey,Ice cream,radio,I look forward to eating ice cream.,"1, Strongly disagree | 2, Disagree | 3, Agree | 4, Strongly agree",
lics_2,survey,,radio,Ice cream is one of my favorite foods.,"1, Strongly disagree | 2, Disagree | 3, Agree | 4, Strongly agree",
flav,survey,,checkbox,Which flavors do you like?,"1, Vanilla | 2, Chocolate",
lics_mean,survey,,calc,LICS mean,"mean([lics_1],[lics_2])",
likes_cones,survey,,yesno,Do you like cones?,,
'''


def test_reads_a_redcap_data_dictionary(lib):
    assert G.is_redcap(REDCAP.encode())
    qs = G.read_redcap(REDCAP.encode())
    assert [q["tag"] for q in qs] == ["record_id", "lics_1", "lics_2", "flav", "lics_mean", "likes_cones"]
    assert G.options_text(qs[1]["choices"]).startswith("1 = Strongly disagree")
    assert qs[3]["columns"] == [("flav___1", "Which flavors do you like? [Vanilla]"),
                                ("flav___2", "Which flavors do you like? [Chocolate]")]
    header = ["record_id", "lics_1", "lics_2", "flav___1", "flav___2", "lics_mean", "likes_cones"]
    buf = io.StringIO()
    csv.writer(buf).writerows([header] + [[str(i), "1", "2", "1", "0", "1.5", "1"] for i in range(1, 6)])
    rows = P.suggest(P.read_table("d.csv", buf.getvalue().encode())["data"], "", lib)
    cards, leftovers = G.build_cards(rows, qs)
    assert [c["columns"][0]["header"] for c in cards][:2] == ["lics_1", "flav___1"]  # record_id is the participant ID
    assert len(cards[0]["columns"]) == 2  # lics_1 and lics_2 share choices in one section
    assert next(x for x in leftovers if x["header"] == "record_id")["kind"] == "Participant ID"
    score = next(x for x in leftovers if x["header"] == "lics_mean")
    assert score["kind"] == "Score" and score["calculation"] == "mean([lics_1],[lics_2])"
    with pytest.raises(ValueError, match="REDCap"):
        G.read_redcap(b"a,b\n1,2\n")


def test_what_matched_and_linking_renamed_columns(lib):
    df = data().rename(columns={"LICS_4": "LICS4_renamed"})
    rows = P.suggest(df, "", lib)
    qs = G.read_qsf((FIX / "ice-cream.qsf").read_bytes())
    report = G.match_report(rows, qs)
    assert report["expected"] == 11 and report["matched"] == 10 and report["missing"][0][0] == "LICS_4"
    assert G.match_report(rows, qs, {"LICS_4": "LICS4_renamed"})["missing"] == []
    cards, _ = G.build_cards(rows, qs, aliases={"LICS_4": "LICS4_renamed"})
    assert "LICS4_renamed" in [c["header"] for c in cards[0]["columns"]]


def test_answers_are_checked_against_the_data():
    card = {"kind": "Item"}
    a = {"kind": "Item", "keep": ["Q1", "Q2"], "options": "1 = Disagree; 2 = Agree"}
    warnings, recode = G.value_check(card, a, {"Q1": ["Agree", "Disagree"], "Q2": ["1", "2", "7"]})
    assert recode == {"Q1": {"Agree": 2, "Disagree": 1}}
    assert any("answer text" in w for w in warnings) and any("`Q2`: 7" in w for w in warnings)
    assert G.value_check(card, a, {"Q1": ["1", "2"], "Q2": ["2"]}) == ([], {})


def test_renamed_copy_uses_the_codes(lib):
    header = ["ID", "Q1"]
    buf = io.StringIO()
    csv.writer(buf).writerows([header, ["1", "Agree"], ["2", "Disagree"]])
    df = P.read_table("d.csv", buf.getvalue().encode())["data"]
    rows = P.suggest(df, "", lib)
    for r in rows:
        if r["original"] == "Q1":
            r["recode"] = {"Agree": 2, "Disagree": 1}
    out = list(csv.reader(io.StringIO(P.renamed_data(df, rows).decode())))
    assert [r[1] for r in out[1:]] == ["2", "1"]


def test_library_suggestion_from_matching_wording(lib):
    (iid, _), record = next((k, v) for k, v in lib.item_files.items()
                            if lib.item_text_allowed(k[0]) and sum(len((i.get("stem") or "").split()) >= 4 for i in v["items"]) >= 2)
    stems = [i["stem"] for i in record["items"] if len((i.get("stem") or "").split()) >= 4][:2]
    card = {"title": "Some questions", "block": "", "columns": [{"header": f"Q{n}", "text": s} for n, s in enumerate(stems)]}
    hint = G.library_suggestion(card, lib)
    assert hint["instrument_id"] == iid and hint["measure"] == lib.instruments[iid]["name"]
    assert G.library_suggestion({"title": "Shoe sizes", "block": "", "columns": [{"header": "x", "text": "What size?"}]},
                                lib) is None


def test_copy_answers_and_save_and_restore():
    answers_ = {"a": {"source": "published", "reference": "10.1/x", "options": "1 = No; 2 = Yes", "score": "Mean of items",
                      "score_details": "All items."}, "b": {"construct": "B"}}
    G.copy_answers(answers_, "a", ["b"], ["source", "options"])
    assert answers_["b"] == {"construct": "B", "source": "published", "reference": "10.1/x", "options": "1 = No; 2 = Yes"}
    saved = G.answers_json(answers_, {"ID": "Participant ID"}, "survey", {"Q4": "Q4x"}, "pre", ["ID", "Q1"])
    back, notes = G.load_answers_json(saved, ["ID"])
    assert back["answers"] == answers_ and back["file_timepoint"] == "pre" and "Q1" in notes[0]
    with pytest.raises(ValueError):
        G.load_answers_json(b"{}", [])
