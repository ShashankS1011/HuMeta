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
    people, _ = P.participant_rows(table())
    observed = {c: sorted(set(people[c]) - {""}) for c in people.columns}
    wb = load_workbook(io.BytesIO(MT.make_template(rows, observed=observed)))
    assert wb.sheetnames == ["Start here", "Measures", "Items", "Dropdown choices"]
    assert wb["Dropdown choices"].sheet_state == "hidden" and "dropdown menus" in wb["Dropdown choices"]["A1"].value
    items = [[c.value for c in r] for r in wb["Items"].iter_rows(min_row=2)]
    assert [c[2] for c in items] == list(table().columns)
    kinds = {c[2]: c[1] for c in items}
    assert kinds["ID (leave blank if no survey)"] == "Participant ID" and kinds["Age"] == "Demographic"
    assert kinds["CN_1.Oneness"] == "Item" and kinds["Notes column"] == "Leave out" and kinds["River"] == "Code"
    one = next(c for c in items if c[2] == "CN_1.Oneness")
    assert one[3] == "=Measures!$C$2" and one[4].startswith("=IFERROR(INDEX(Measures!")  # both follow the Measures sheet
    measures = [[c.value for c in r] for r in wb["Measures"].iter_rows(min_row=2)]
    assert measures[0][2].startswith("✏️ Name this measure (columns B–C") and measures[0][0] is None
    assert not any("Gender" == m[2] or "Free-text" in (m[2] or "") for m in measures)  # demographics aren't measures
    assert one[7] == "1 = ; 2 = ; 3 = ; 4 = "  # the values found, to label
    assert next(c for c in items if c[2] == "River")[7] == "0 = Absent; 1 = Present"
    rules = [r.formula[0] for rng in wb["Items"].conditional_formatting for r in rng.rules]
    assert 'OR($B2="Score",$B2="Theme")' in rules  # scores and themes stand out
    assert "Construct  →  Measure  →  Items  →  Response options" in wb["Start here"]["B2"].value


def test_an_unfilled_template_lists_what_is_missing(lib):
    rows = P.suggest(table(), "", lib)
    template, problems = MT.read_template(MT.make_template(rows))
    assert any("give this measure its name" in p for p in problems)
    assert any("say which construct" in p for p in problems)
    assert any("give a reference" in p for p in problems)
    assert any("response options" in p for p in problems)
    assert MT.unlabelled_options("1 = ; 2 = Agree") == ["1"]
    assert MT.read_template(b"not a workbook")[1]


def test_filled_template_becomes_the_metadata(lib):
    rows = P.suggest(table(), PAPER, lib)
    template, problems = MT.read_template(fill_template(MT.make_template(rows), derived="Plants"))
    assert problems == []
    applied, extra = MT.apply_template(rows, template, lib)
    s = study()
    for k in ("construct_definitions", "instrument_dois", "shared_instruments", "item_numbers", "custom_scales",
              "data_collection_methods", "measure_scores"):
        s[k] = extra[k]
    files = P.build_package(applied, s, lib)
    d = {x["original_header"]: x for x in csv.DictReader(io.StringIO(files["data-dictionary.csv"].decode()))}
    one = d["CN_1.Oneness"]
    assert one["item_wording"] == "I often feel a sense of oneness with the natural world around me."
    assert "1 = Label 1" in one["values"] and one["instrument_doi"] == "10.1177/0013916508318748"
    assert "Score: Sum of the drawing codes" in d["Plants"]["notes"]
    record = json.loads(files["humeta.json"])
    assert {"identifier": "10.1177/0013916508318748", "identifier_type": "DOI", "relation": "IsCollectedBy"} in \
        record["resource"]["related"]
    assert any(c.get("definition", "").startswith("What ") for c in record["study"]["constructs"])
    assert "survey" in record["study"]["evidence"]["data_collection_methods"]
    assert "## How measure scores are determined" in files["README.md"].decode() and "Mean of items" in files["README.md"].decode()


def test_response_options_formats():
    assert MT.parse_options("1 = Strongly agree; 2 = Agree") == [(1, "Strongly agree"), (2, "Agree")]
    assert MT.parse_options("0: No, 1: Yes") == [(0, "No"), (1, "Yes")]
    assert MT.parse_options("1 - Never\n2 - Sometimes") == [(1, "Never"), (2, "Sometimes")]
    assert MT.parse_options("agree or disagree") == []


def _docx(rows):
    from zipfile import ZipFile
    cell = lambda t: f"<w:tc><w:p><w:r><w:t>{t}</w:t></w:r></w:p></w:tc>"  # noqa: E731
    body = "".join("<w:tr>" + "".join(cell(c) for c in r) + "</w:tr>" for r in rows)
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f"<w:document><w:body><w:tbl>{body}</w:tbl></w:body></w:document>")
    return buf.getvalue()


def test_reads_a_measures_table_from_word_and_fills_the_template(lib):
    from openpyxl import load_workbook
    data = _docx([
        ["Construct", "Definition", "Measure", "Reference", "Item #", "Item", "Response options", "Scoring"],
        ["Environmental connectedness", "Feeling part of nature.", "Connectedness to Nature Scale",
         "10.1016/j.jenvp.2004.10.001", "1", "I often feel a sense of oneness with the natural world around me.",
         "1 = Strongly agree; 4 = Strongly disagree", "Mean of the 14 items, 4 reverse-scored"],
        ["", "", "", "", "2", "I think of the natural world as a community to which I belong.", ""],
        ["Natural environment model", "Natural features drawn.", "Drawing codes", "THIS STUDY", "", "Code: River - a river or stream is drawn", "0 = Absent; 1 = Present"],
    ])
    doc = MT.read_document("measures.docx", data)
    assert doc["constructs"]["Environmental connectedness"] == "Feeling part of nature."
    cns = doc["measures"]["Connectedness to Nature Scale"]
    assert cns["reference"] == "10.1016/j.jenvp.2004.10.001" and cns["construct"] == "Environmental connectedness"
    assert [i["number"] for i in doc["items"][:2]] == ["1", "2"] and doc["items"][2]["kind"] == "Code"
    rows = P.suggest(table(), "", lib)
    matches = MT.match_document(rows, doc)
    assert matches["CN_1.Oneness"]["number"] == "1" and matches["CN_2.Community"]["number"] == "2"
    assert matches["River"]["kind"] == "Code"
    wb = load_workbook(io.BytesIO(MT.make_template(rows, doc=doc)))
    measures = {r[2].value: [x.value for x in r] for r in wb["Measures"].iter_rows(min_row=2)}
    assert measures["Connectedness to Nature Scale"][:5] == ["Environmental connectedness", "Feeling part of nature.",
                                                         "Connectedness to Nature Scale", "Survey or questionnaire",
                                                         "10.1016/j.jenvp.2004.10.001"]
    items = {r[2].value: [x.value for x in r] for r in wb["Items"].iter_rows(min_row=2)}
    assert items["CN_1.Oneness"][3].startswith("=Measures!") and items["CN_1.Oneness"][1] == "Item"
    assert items["CN_1.Oneness"][5] == "1"
    assert items["River"][1] == "Code" and items["River"][6].startswith("River")
    template, _ = MT.read_template(MT.make_template(rows, doc=doc))
    by = {c["header"]: c for c in template["columns"]}
    assert by["CN_1.Oneness"]["measure"] == "Connectedness to Nature Scale" and by["River"]["measure"] == "Drawing codes"
    assert items["River"][7] == "0 = Absent; 1 = Present"
    assert measures["Connectedness to Nature Scale"][5:7] == ["Mean of items", "Mean of the 14 items, 4 reverse-scored"]


def test_reads_a_plain_text_interview_codebook():
    text = """Construct: Sense of belonging
Definition: Feeling accepted and valued in a community.
Measure: Belonging interview coding scheme
Type of measure: Semi-structured interview
Reference: THIS STUDY
Response options: 0 = Absent; 1 = Present
Scoring: Themes built from the codes by two coders
Code: Peer support - mentions friends or classmates who help
Code: Isolation - describes feeling alone or left out
"""
    doc = MT.read_document("codebook.txt", text.encode(), text)
    m = doc["measures"]["Belonging interview coding scheme"]
    assert m["reference"] == "THIS STUDY" and MT._method_guess(m["method"]) == "interview"
    assert m["score"] == "Qualitative theme(s)" and m["score_details"].startswith("Themes built")
    assert [i["kind"] for i in doc["items"]] == ["Code", "Code"]
    assert doc["items"][0]["wording"].startswith("Peer support")



def test_codes_are_contributed_as_observation_codes(lib):
    import jsonschema
    from pathlib import Path
    from oem import contribute as CI
    rows = [{"include": True, "original": h, "name": h.lower(), "label": h, "construct": "Natural environment model",
             "kind": "binary", "measure_kind": "Code", "scale": "resp_absent_present", "source": "", "standard": "",
             "item_text": f"Code: {h} is drawn"} for h in ("River", "Plants")]
    s = study()
    s["shared_constructs"] = {"Natural environment model": "sense_of_belonging"}  # any Library construct, for the schema
    rec = CI.contribution(rows, s, {"name": "Campus Drawing Codes", "method": "visual_methods",
                                          "description": "Codes for natural and built features in campus drawings."}, {}, lib)
    items = rec["draft_items"]["items"]
    assert [i["response_type"] for i in items] == ["observation_code", "observation_code"]
    schema = Path(__file__).resolve().parent.parent / "library" / "schema"
    jsonschema.validate(rec["draft_items"], json.loads((schema / "items.schema.json").read_text()))
    jsonschema.validate(rec["draft_instrument"], json.loads((schema / "instrument.schema.json").read_text()))



def test_measure_score_is_required_and_its_column_linked(lib):
    from openpyxl import load_workbook
    rows = P.suggest(table(), PAPER, lib)
    data = fill_template(MT.make_template(rows))
    wb = load_workbook(io.BytesIO(data))
    first = wb["Measures"][2]
    first[5].value, first[6].value, first[7].value = "Factor score", "", "Age"
    out = io.BytesIO()
    wb.save(out)
    template, problems = MT.read_template(out.getvalue())
    assert any("describe how the factor score is determined" in p for p in problems)
    first[6].value = "One-factor CFA; loadings in Table 1 of the paper."
    first[5].value = None
    wb.save(out := io.BytesIO())
    assert any("say how its measure score is determined" in p for p in MT.read_template(out.getvalue())[1])
    first[5].value = "Factor score"
    wb.save(out := io.BytesIO())
    template, problems = MT.read_template(out.getvalue())
    assert problems == []
    applied, extra = MT.apply_template(rows, template, lib)
    age = next(r for r in applied if r["original"] == "Age")
    assert age["measure_kind"] == "Score" and age["notes"].startswith("Measure score of ")
    assert "Factor score. One-factor CFA" in age["notes"]
    assert next(iter(extra["measure_scores"].values()))["method"] == "Factor score"



def test_answers_described_in_words_are_kept(lib):
    rows = P.suggest(table(), PAPER, lib)
    template, problems = MT.read_template(fill_template(MT.make_template(rows)))
    for c in template["columns"]:
        if c["header"] == "CN_2.Community":
            c["options"] = "Number of hours per week"
    applied, _ = MT.apply_template(rows, template, lib)
    two = next(r for r in applied if r["original"] == "CN_2.Community")
    assert two["scale"] == "" and two["notes"] == "Responses: Number of hours per week."


def test_two_measures_of_one_construct_keep_their_own_references(lib):
    from openpyxl import load_workbook
    rows = P.suggest(table(), PAPER, lib)
    wb = load_workbook(io.BytesIO(fill_template(MT.make_template(rows))))
    ms = wb["Measures"]
    ms[2][0].value = ms[3][0].value = "Environmental connectedness"  # both CN and NR groups measure one construct
    ms[2][4].value, ms[3][4].value = "10.1016/j.jenvp.2004.10.001", "10.1177/0013916508318748"
    out = io.BytesIO()
    wb.save(out)
    template, problems = MT.read_template(out.getvalue())
    assert problems == []
    applied, extra = MT.apply_template(rows, template, lib)
    s = study()
    for k in ("construct_definitions", "instrument_dois", "shared_instruments", "item_numbers", "custom_scales"):
        s[k] = extra[k]
    files = P.build_package(applied, s, lib)
    d = {x["original_header"]: x for x in csv.DictReader(io.StringIO(files["data-dictionary.csv"].decode()))}
    assert d["CN_1.Oneness"]["instrument_doi"] == "10.1016/j.jenvp.2004.10.001"
    assert d["NR_3.Wildlife"]["instrument_doi"] == "10.1177/0013916508318748"
    related = {r["identifier"] for r in json.loads(files["humeta.json"])["resource"]["related"]
               if r["relation"] == "IsCollectedBy"}
    assert related == {"10.1016/j.jenvp.2004.10.001", "10.1177/0013916508318748"}


def test_participant_id_and_theme_values(lib):
    header = ["ResponseID", "Code_Family", "Theme_Social"]
    rows = [[f"R{i}", str(i % 2), str(i % 2)] for i in range(1, 9)]
    buf = io.StringIO()
    csv.writer(buf).writerows([header] + rows)
    df = P.read_table("d.csv", buf.getvalue().encode())["data"]
    suggested = P.suggest(df, "", lib)
    template = {"constructs": {"Meaning": "What it means."},
                "measures": {"Codes": {"construct": "Meaning", "reference": "THIS STUDY", "method": "diaries"}},
                "columns": [{"header": "ResponseID", "kind": "Participant ID", "measure": "", "number": "", "wording": "",
                             "options": "", "calculation": ""},
                            {"header": "Code_Family", "kind": "Code", "measure": "Codes", "number": "1",
                             "wording": "Family is mentioned.", "options": "", "calculation": ""},
                            {"header": "Theme_Social", "kind": "Theme", "measure": "Codes", "number": "",
                             "wording": "", "options": "0 = Absent; 1 = Present", "calculation": "Present if Family."}]}
    applied, extra = MT.apply_template(suggested, template, lib)
    s = study()
    s["custom_scales"] = extra["custom_scales"]
    files = P.build_package(applied, s, lib)
    d = {x["original_header"]: x for x in csv.DictReader(io.StringIO(files["data-dictionary.csv"].decode()))}
    assert d["ResponseID"]["humeta_variable"] == "participant_id"
    assert d["Theme_Social"]["values"] == "0 = Absent; 1 = Present" and "Theme: Present if Family" in d["Theme_Social"]["notes"]


def _table(header, rows):
    buf = io.StringIO()
    csv.writer(buf).writerows([header] + rows)
    return next(iter(P.read_table("d.csv", buf.getvalue().encode()).values()))


def test_template_fits_the_copy_with_humeta_names(lib):
    """A template made for the original file also describes the copy with HuMeta names (as in the package)."""
    original = ["ID", "Age", "Male", "Female", "Other", "American Indian/Native American", "Asian/ Asian American",
                "Black/ African American", "Other", "Agriculture", "Education", "Other", "LICS_1.Look", "LICS_2.Fav",
                "LICS_Total"]
    rows = [["1", "19", "1", "", "", "1", "", "", "", "1", "", "", "4", "5", "4.5"],
            ["2", "21", "", "1", "", "", "1", "", "", "", "1", "", "3", "4", "3.5"],
            ["3", "20", "1", "", "nb", "", "", "1", "Cherokee", "", "1", "Art", "5", "5", "5"]]
    first = P.suggest(_table(original, rows), "", lib)
    template = {"constructs": {"Love for ice cream": "How much a person loves ice cream."},
                "measures": {"LICS": {"construct": "Love for ice cream", "reference": "THIS STUDY", "kind": "survey",
                                      "method": "survey", "score": "Mean of items", "score_details": "",
                                      "score_column": "LICS_Total"}},
                "columns": [{"column": c["column"], "header": c["original"], "kind": k, "measure": m, "number": "",
                             "wording": "", "options": "", "calculation": "", "timepoint": ""}
                            for c, (k, m) in zip(first, [("Participant ID", "")] + [("Demographic", "")] * 11
                                                 + [("Item", "LICS"), ("Item", "LICS"), ("Score", "LICS")])]}
    renamed = list(csv.reader(io.StringIO(P.renamed_data(_table(original, rows), first).decode())))
    copy = P.suggest(_table(renamed[0], renamed[1:]), "", lib)
    matched = MT.match_columns(copy, template, lib)
    assert len(matched) == len(copy) == len(original), [r["original"] for r in copy if r["original"] not in matched]
    applied, _ = MT.apply_template(copy, template, lib)
    by = {r["original"]: r for r in applied}
    assert by["lics_1_look"]["construct"] == by["lics_2_fav"]["construct"] == "Love for ice cream"
    assert by["lics_total"]["construct"] == "Love for ice cream" and "Mean of items" in by["lics_total"]["notes"]
    assert by["race_eth_aian"]["standard"] == "race_eth_aian" and by["age_years"]["standard"] == "age_years"
    others = {h: by[h]["construct"] for h in by if h.startswith("other_")}
    assert set(others.values()) <= MT.DEMOGRAPHIC_GROUPS and "Other measures" not in others.values(), others
    group = next(g for g in P.group_summary(applied) if g["group"] == "Love for ice cream")
    assert group["count"] == 2 and group["scores"] == [f"{by['lics_total']['column']} lics_total"]  # a score is no item
