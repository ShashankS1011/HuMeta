# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Module 7: from existing data (and its paper or report) to HuMeta metadata."""
from __future__ import annotations

import csv
import io
import json
import zipfile

import pytest

from oem import published as P
from oem.library import Library

HEADER = ["ID (leave blank if no survey)", "CN_1.Oneness", "CN_2.Community", "NR_3.Wildlife", "River", "Plants",
          "Outside Activities", "Age", "White/ Caucasian", "Asian/ Asian American", "Notes column"]
ROWS = [
    ["1", "1", "2", "1", "1", "0", "Hiking with my sister on weekends near the lake", "19", "1", "", ""],
    ["2", "3", "4", "2", "0", "1", "Running", "20", "", "1", ""],
    ["3", "2", "2", "4", "1", "1", "Reading outside, photography, and long walks", "22", "1", "", ""],
    ["4", "4", "1", "3", "0", "0", "Soccer and frisbee on the quad most days", "19", "1", "", ""],
    ["", "0.5", "0.25", "0.5", "0.5", "0.5", "", "", "0.75", "0.25", ""],  # a summary row: no ID
]
PAPER = """Drawings as measures. DOI: 10.1080/13504622.2026.2708244
Participants (n=341) ... determined exempt by the Institutional Review Board (IRB# x12-956e).
Table 1. 1. I often feel a sense of oneness with the natural world around me. .614
2. I think of the natural world as a community to which I belong. .605
10. I take notice of wildlife wherever I am. .535
Mayer, F. S., and C. M. Frantz. 2004. https://doi.org/10.1016/j.jenvp.2004.10.001."""


def table():
    buf = io.StringIO()
    csv.writer(buf).writerows([HEADER] + ROWS)
    return P.read_table("data.csv", buf.getvalue().encode())["data"]


@pytest.fixture(scope="module")
def lib():
    return Library.load()


def test_reads_csv_and_spots_summary_rows():
    df = table()
    people, summary = P.participant_rows(df)
    assert len(people) == 4 and summary == [4]


def test_column_kinds():
    kinds = {c.header: c.kind for c in P.profile_columns(table())}
    assert kinds["ID (leave blank if no survey)"] == "identifier"
    assert kinds["CN_1.Oneness"] == "likert" and kinds["River"] == "binary"
    assert kinds["Outside Activities"] == "text" and kinds["Age"] == "numeric"
    assert kinds["Notes column"] == "empty"


def test_paper_facts_and_items():
    facts = P.paper_facts(PAPER)
    assert facts["doi"] == "10.1080/13504622.2026.2708244" and facts["sample_size"] == 341
    assert facts["exempt"] and facts["irb"] == "x12-956e"
    assert "10.1016/j.jenvp.2004.10.001" in facts["dois"]
    items = P.candidate_items(PAPER)
    assert P.match_item("CN_1.Oneness", items).startswith("I often feel a sense of oneness")
    assert P.match_item("NR_3.Wildlife", items) == "I take notice of wildlife wherever I am."
    assert P.match_item("River", items) == ""


def test_suggestions(lib):
    rows = {r["original"]: r for r in P.suggest(table(), PAPER, lib)}
    assert rows["ID (leave blank if no survey)"]["name"] == "participant_id"
    assert rows["Age"]["name"] == "age_years" and rows["Age"]["sensitivity"] == "quasi_identifier"
    assert rows["White/ Caucasian"]["name"] == "race_eth_white"
    one = rows["CN_1.Oneness"]
    assert one["construct"] == "Scale items (CN)" and one["scale"] == "likert4"
    assert one["item_text"].startswith("I often feel")
    assert rows["NR_3.Wildlife"]["construct"] == "Scale items (NR)"
    assert rows["River"]["construct"] == rows["Plants"]["construct"]  # consecutive codes grouped
    assert rows["Outside Activities"]["sensitivity"] == "quasi_identifier"
    assert not rows["Notes column"]["include"]


def study():
    return {"title": "Drawings study data", "creators": [{"name": "Libarkin, Julie C."}], "year": 2025,
            "dataset_doi": "10.17613/nb9f6-4hy59", "paper_dois": ["10.1080/13504622.2026.2708244"],
            "description": "Drawings and a survey.", "keywords": ["drawings"], "fields": ["education"],
            "participant_roles": ["students"], "sample_size": 341, "human_subjects_review": "exempt",
            "scale_anchors": {"likert4": ["Strongly agree", "Agree", "Disagree", "Strongly disagree"]},
            "construct_definitions": {"Scale items (CN)": "Feeling part of nature."}}


def test_package(lib):
    rows = P.suggest(table(), PAPER, lib)
    for r in rows:
        if r["original"].startswith(("CN_", "NR_")):
            r["construct"], r["source"] = "Environmental connectedness", "Connectedness to Nature Scale"
    files = P.build_package(rows, study(), lib)
    assert {"humeta.json", "variable-plan.json", "codebook.csv", "ddi-codebook.xml", "datacite.json", "datacite.xml",
            "crosswalk.csv", "data-dictionary.csv", "README.md"} <= set(files)
    dictionary = list(csv.DictReader(io.StringIO(files["data-dictionary.csv"].decode())))
    names = [d["humeta_variable"] for d in dictionary]
    assert "participant_id" in names and "race_eth_white" in names and "race_eth_aian" not in names
    oneness = next(d for d in dictionary if d["original_header"] == "CN_1.Oneness")
    assert "1 = Strongly agree" in oneness["values"] and oneness["item_wording"].startswith("I often feel")
    assert "Original column B" in oneness["notes"]
    assert "<var " in files["ddi-codebook.xml"].decode()
    record = json.loads(files["humeta.json"])
    assert record["resource"]["identifier"]["value"] == "10.17613/nb9f6-4hy59"
    assert "indirect_identifiers" in record["study"]["ethics"]["sensitivity_flags"]
    assert any(c["label"] == "Environmental connectedness" for c in record["study"]["constructs"])
    with zipfile.ZipFile(io.BytesIO(P.zip_package(files))) as z:
        assert "README.md" in z.namelist()


def test_problems_stop_the_package(lib):
    rows = P.suggest(table(), "", lib)
    rows[1]["name"] = "1bad name"
    with pytest.raises(ValueError, match="name"):
        P.build_package(rows, {"title": "", "creators": []}, lib)


def test_library_additions(lib):
    rows = P.suggest(table(), PAPER, lib)
    for r in rows:
        if r["original"].startswith(("CN_", "NR_")):
            r["construct"], r["source"] = "Environmental connectedness", "Connectedness to Nature Scale"
    rec = P.library_additions(rows, study(), lib)
    assert rec["recommendation"] == "additions" and not P.additions_problems(rec)
    inst = rec["instruments"][0]
    assert inst["name"] == "Connectedness to Nature Scale" and len(inst["items"]) == 3
    assert any(c["label"] == "Environmental connectedness" for c in rec["constructs"])
    assert rec["scales"] == [{"id": "likert4", "points": ["Strongly agree", "Agree", "Disagree", "Strongly disagree"]}]
    assert "Hiking" not in json.dumps(rec)  # metadata only: no data values


def test_start_here_says_what_to_do(lib):
    rows = P.suggest(table(), PAPER, lib)
    for r in rows:
        if r["original"].startswith("CN_"):
            r["construct"] = "Environmental connectedness"
    s = study()
    s["shared_constructs"] = {"Environmental connectedness": next(iter(lib.constructs))}
    files = P.build_package(rows, s, lib)
    guide = files["START-HERE.md"].decode()
    assert "New version" in guide and "10.1080/13504622.2026.2708244" in guide
    assert f"humeta:construct:{next(iter(lib.constructs))}" in guide
    assert "START-HERE" not in files["README.md"].decode()


def test_group_names_match_library_constructs(lib):
    assert P.match_construct("Belonging", lib) == "sense_of_belonging"
    assert P.match_construct("Sense of belonging scale", lib) == "sense_of_belonging"
    assert P.match_construct("Scale items (CN)", lib) is None
    assert P.match_instrument(["Sense of Belonging to Math Scale"], lib) == "math-sense-of-belonging"
    assert P.match_instrument(["My own survey"], lib) is None
    assert P.instrument_choices("sense_of_belonging", lib)[0] in {
        i["id"] for i in lib.instruments_for_constructs(["sense_of_belonging"])}


def test_two_studies_with_different_instruments_connect_through_the_construct(lib):
    """Study A links a Library instrument; study B uses its own items. Both carry the construct keyword."""
    from oem import datasets
    keywords = []
    for instrument in ("math-sense-of-belonging", None):
        rows = P.suggest(table(), PAPER, lib)
        for r in rows:
            if r["original"].startswith(("CN_", "NR_")):
                r["construct"] = "Belonging"
        s = study()
        s["shared_constructs"] = {"Belonging": "sense_of_belonging"}
        if instrument:
            s["shared_instruments"] = {"Belonging": instrument}
        files = P.build_package(rows, s, lib)
        keywords.append(datasets.linking_keywords(json.loads(files["humeta.json"])))
        if instrument:
            assert "humeta:instrument:math-sense-of-belonging" in files["START-HERE.md"].decode()
            assert not P.library_additions(rows, s, lib)["instruments"]  # already in the Library
    assert "humeta:construct:sense_of_belonging" in keywords[0] and "humeta:construct:sense_of_belonging" in keywords[1]
    assert "humeta:instrument:math-sense-of-belonging" in keywords[0]
    assert not any(k.startswith("humeta:instrument:") for k in keywords[1])


def test_same_instrument_item_gets_the_same_metadata_in_every_study(lib):
    """Study A calls the column SB_1, study B calls it Q14: both are item 1 of the same Library instrument."""
    assert P.guess_item_number("SB_1") == 1 and P.guess_item_number("CN_10.Embedded") == 10
    assert P.guess_item_number("Outside Activities") is None
    out = []
    for header in ("CN_1.Oneness", "Q14 belong"):
        df = table().rename(columns={"CN_1.Oneness": header})
        rows = P.suggest(df, PAPER, lib)
        for r in rows:
            if r["original"] in (header, "CN_2.Community"):
                r["construct"] = "Belonging"
        s = study()
        s.update(shared_constructs={"Belonging": "sense_of_belonging"},
                 shared_instruments={"Belonging": "math-sense-of-belonging"},
                 item_numbers={header: 1, "CN_2.Community": 2})
        files = P.build_package(rows, s, lib)
        d = {x["original_header"]: x for x in csv.DictReader(io.StringIO(files["data-dictionary.csv"].decode()))}
        out.append((d[header]["humeta_variable"], d[header]["metadata_code"]))
        assert d["CN_2.Community"]["humeta_variable"] == "sbm_q02"
    assert out[0] == out[1] and out[0][0] == "sbm_q01"
    assert out[0][1].startswith("sense_of_belonging_") and out[0][1].endswith("_item1")


def test_items_matching_the_catalog_reuse_its_name_and_code(lib):
    from oem import catalog as CAT
    catalog = {"datasets": {"x": {"title": "Earlier study"}}, "variables": [
        {"dataset": "x", "variable": "nature_oneness", "metadata_code": "nature_Own_item1", "construct": "Nature",
         "construct_id": "", "item_wording": "I often feel a sense of oneness with the natural world around me."}]}
    rows = P.suggest(table(), PAPER, lib)
    matches = P.catalog_matches(rows, catalog)
    assert list(matches) == ["CN_1.Oneness"] and matches["CN_1.Oneness"][0]["variable"] == "nature_oneness"
    s = study()
    s["same_as"] = {"CN_1.Oneness": matches["CN_1.Oneness"][0]}
    files = P.build_package(rows, s, lib)
    d = {x["original_header"]: x for x in csv.DictReader(io.StringIO(files["data-dictionary.csv"].decode()))}
    assert d["CN_1.Oneness"]["humeta_variable"] == "nature_oneness"
    assert d["CN_1.Oneness"]["metadata_code"] == "nature_Own_item1"
    assert CAT.read_metadata_csv(files["data-dictionary.csv"].decode())[1]["metadata_code"]


def test_renamed_copy_of_the_data(lib):
    rows = P.suggest(table(), PAPER, lib)
    rows = P.standardize(rows, study(), lib)
    data = list(csv.reader(io.StringIO(P.renamed_data(table(), rows).decode())))
    assert data[0][:2] == ["participant_id", "cn_1_oneness"] and len(data) == 5  # header + 4 people, no summary row
    assert "Notes column" not in data[0] and "notes_column" not in data[0]  # unticked: left out


@pytest.mark.parametrize("kind", ["csv", "xlsx"])
def test_repeated_headers_are_told_apart(kind, lib):
    """Survey exports repeat headers (an 'Other' under several questions, sometimes with a trailing space)."""
    header = ["ID", "Male", "Other", "White", "Other ", "Education", "Other", "Q3.1"]
    rows = [[str(i), "1", "a" if i == 3 else "", "1", "x" if i == 2 else "", "1", "y" if i == 4 else "", "2"]
            for i in range(1, 6)]
    if kind == "csv":
        buf = io.StringIO()
        csv.writer(buf).writerows([header] + rows)
        data = buf.getvalue().encode()
    else:
        from openpyxl import Workbook
        wb = Workbook()
        for r in [header] + rows:
            wb.active.append(r)
        out = io.BytesIO()
        wb.save(out)
        data = out.getvalue()
    df = P.read_table(f"data.{kind}", data)[next(iter(P.read_table(f"data.{kind}", data)))]
    assert list(df.columns) == ["ID", "Male", "Other", "White", "Other (2)", "Education", "Other (3)", "Q3.1"]
    suggestions = P.suggest(df, "", lib)
    assert len({r["name"] for r in suggestions}) == len(suggestions)
    files = P.build_package(suggestions, study(), lib)
    assert "Other (3)" in files["crosswalk.csv"].decode()
    assert P.renamed_data(df, P.standardize(suggestions, study(), lib))


def test_other_columns_are_named_by_the_group_they_follow(lib):
    header = ["ID", "Male", "Female", "Transgender", "Other", "White/ Caucasian", "Asian/ Asian American", "Other",
              "Agriculture and Natural Resources", "Education", "Other", "Undecided", "Dog", "Cat", "Other"]
    rows = [[str(i)] + ["1" if (i + j) % 2 else "" for j in range(14)] for i in range(1, 8)]
    buf = io.StringIO()
    csv.writer(buf).writerows([header] + rows)
    df = P.read_table("data.csv", buf.getvalue().encode())["data"]
    s = {r["original"]: r for r in P.suggest(df, "", lib)}
    assert s["Other"]["name"] == "other_gender" and s["Other"]["label"] == "Other: gender"
    assert s["Other (2)"]["name"] == "other_race_and_ethnicity"
    assert s["Other (3)"]["name"] == "other_college_or_major"
    assert s["Other (4)"]["name"] == "other" and s["Other (4)"]["label"] == "Other: after Cat"
    assert s["Other"]["construct"] == s["Transgender"]["construct"]  # stays with its checklist



def test_side_by_side_checkboxes_split_into_groups(lib):
    header = ["ID", "Male", "Female", "Transgender", "Other", "White/ Caucasian", "Asian/ Asian American", "Other",
              "Agriculture and Natural Resources", "Eli Broad College of Buisness", "Other", "Undecided", "River",
              "Plants", "Animals"]
    rows = [[str(i)] + ["1" if (i + j) % 2 else "" for j in range(14)] for i in range(1, 8)]
    buf = io.StringIO()
    csv.writer(buf).writerows([header] + rows)
    s = {r["original"]: r for r in P.suggest(P.read_table("d.csv", buf.getvalue().encode())["data"], "", lib)}
    assert {s[c]["construct"] for c in ("Male", "Female", "Transgender", "Other")} == {"Gender"}
    assert s["White/ Caucasian"]["construct"] == "Standard variable"
    assert s["Other (2)"]["construct"] == "Race and ethnicity" and s["Other (2)"]["name"] == "other_race_and_ethnicity"
    assert {s[c]["construct"] for c in ("Agriculture and Natural Resources", "Eli Broad College of Buisness",
                                        "Other (3)", "Undecided")} == {"College or major"}
    assert {s[c]["construct"] for c in ("River", "Plants", "Animals")} == {"Checklist or codes: River ... Animals"}


def test_other_means_an_other_answer_not_any_name_starting_with_other():
    for h in ("Other", "Other (2)", "Other:", "Other (please specify)", "Other - specify", "Not listed",
              "Prefer to self-describe"):
        assert P.OTHER.match(h), h
    for h in ("Other Inside", "Others in my class", "Otherwise"):
        assert not P.OTHER.match(h), h


def test_other_takes_the_group_name_the_researcher_gives(lib):
    header = ["ID", "To relax", "To have fun", "Other", "Age"]
    rows = [[str(i), "1" if i % 2 else "", "1", "" if i % 3 else "1", "20"] for i in range(1, 8)]
    buf = io.StringIO()
    csv.writer(buf).writerows([header] + rows)
    rows = P.suggest(P.read_table("d.csv", buf.getvalue().encode())["data"], "", lib)
    other = next(r for r in rows if r["original"] == "Other")
    assert other["name"] == "other"  # nothing in the headers says what the list is about
    for r in rows:
        if r["construct"].startswith("Checklist or codes"):
            r["construct"] = "Outdoor motivations"  # the researcher names the group
    other = next(r for r in P.standardize(rows, study(), lib) if r["original"] == "Other")
    assert other["name"] == "other_outdoor_motivations" and other["label"] == "Other: outdoor motivations"


def test_other_is_named_by_the_linked_constructs_code(lib):
    header = ["ID", "I fit in", "I belong", "Other", "Age"]
    rows = [[str(i), "1" if i % 2 else "", "1", "" if i % 3 else "1", "20"] for i in range(1, 8)]
    buf = io.StringIO()
    csv.writer(buf).writerows([header] + rows)
    rows = P.suggest(P.read_table("d.csv", buf.getvalue().encode())["data"], "", lib)
    for r in rows:
        if r["construct"].startswith("Checklist or codes"):
            r["construct"] = "Belonging"
    s = study()
    s["shared_constructs"] = {"Belonging": "sense_of_belonging"}
    other = next(r for r in P.standardize(rows, s, lib) if r["original"] == "Other")
    assert other["name"] == "other_sense_of_belonging"


SURVEY = """Outdoor survey
Q3. How much time do you spend outside each week?
Q4. Why do you do these activities? Select all that apply.
To Relax
To Keep Fit and Healthy
To have fun
Other (please specify)
Q5. What is your gender?
Male  Female  Transgender  Other
"""


def test_checklist_questions_come_from_the_survey(lib):
    assert P.group_question(SURVEY, ["To Relax", "To Keep Fit and Healthy", "To have fun", "Other"]) == \
        "Q4. Why do you do these activities?"
    header = ["ID", "To Relax", "To Keep Fit and Healthy", "To have fun", "Other", "Male", "Female"]
    rows = [[str(i)] + ["1" if (i + j) % 2 else "" for j in range(6)] for i in range(1, 8)]
    buf = io.StringIO()
    csv.writer(buf).writerows([header] + rows)
    s = {r["original"]: r for r in P.suggest(P.read_table("d.csv", buf.getvalue().encode())["data"], SURVEY, lib)}
    assert s["To Relax"]["construct"] == "Q4. Why do you do these activities"
    assert s["To Relax"]["item_text"] == "Q4. Why do you do these activities? [To Relax]"
    assert s["Male"]["construct"] == "Gender" and s["Male"]["group_question"] == "Q5. What is your gender?"
    groups = P.group_summary(list(s.values()))
    assert groups[0]["columns"] == "B–E" and groups[0]["count"] == 4
    renamed = P.apply_groups(list(s.values()), {groups[0]["group"]: {"name": "Outdoor motivations",
                                                                     "question": "Why do you do these activities?"}})
    r = next(x for x in renamed if x["original"] == "To have fun")
    assert r["construct"] == "Outdoor motivations" and r["item_text"] == "Why do you do these activities? [To have fun]"
    other = next(x for x in P.standardize(renamed, study(), lib) if x["original"] == "Other")
    assert other["name"] == "other_outdoor_motivations"


def test_reads_word_and_text_instruments():
    from io import BytesIO
    from zipfile import ZipFile
    buf = BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", '<w:document><w:body><w:p><w:r><w:t>Why do you go outside?</w:t></w:r></w:p>'
                                        '<w:p><w:r><w:t>To relax &amp; unwind</w:t></w:r></w:p></w:body></w:document>')
    assert P.document_text("survey.docx", buf.getvalue()).split("\n")[:2] == ["Why do you go outside?", "To relax & unwind"]
    assert P.document_text("protocol.txt", b"Q1. Tell me about...") == "Q1. Tell me about..."


def test_published_instruments_not_in_the_library_link_studies_by_doi(lib):
    """Two studies used the Nature Relatedness Scale, which isn't in the Library: its DOI links them."""
    from oem import datasets
    records = []
    for header in ("NR_13.AffectEnvir", "NR_99.Other"):  # different headers, same instrument
        df = table().rename(columns={"NR_3.Wildlife": header})
        rows = P.suggest(df, PAPER, lib)
        for r in rows:
            if r["original"] == header:
                r["construct"] = "Nature relatedness"
        s = study()
        s["instrument_dois"] = {"Nature relatedness": {"doi": "https://doi.org/10.1177/0013916508318748",
                                                       "name": "Nature Relatedness Scale"}}
        files = P.build_package(rows, s, lib)
        records.append(json.loads(files["humeta.json"]))
        assert "humeta:instrument-doi:10.1177/0013916508318748" in files["START-HERE.md"].decode()
    assert {"identifier": "10.1177/0013916508318748", "identifier_type": "DOI", "relation": "IsCollectedBy"} in \
        records[0]["resource"]["related"]
    from oem import catalog
    rows = catalog.read_metadata_csv(files["data-dictionary.csv"].decode())
    nr = next(r for r in rows if r["column"] == "NR_99.Other")
    assert nr["instrument_doi"] == "10.1177/0013916508318748" and nr["instrument_name"] == "Nature Relatedness Scale"
    index = {"datasets": [{"id": "other", "title": "B", "instrument_dois": ["10.1177/0013916508318748"]}]}
    match = datasets.related(index, records[0])
    assert match and "published instrument (by DOI)" in match[0].reasons[0]


def test_renaming_a_group_renames_its_other_in_the_table(lib):
    header = ["ID", "To relax", "To have fun", "Other", "Age"]
    rows = [[str(i), "1" if i % 2 else "", "1", "" if i % 3 else "1", "20"] for i in range(1, 8)]
    buf = io.StringIO()
    csv.writer(buf).writerows([header] + rows)
    rows = P.suggest(P.read_table("d.csv", buf.getvalue().encode())["data"], "", lib)
    group = next(r["construct"] for r in rows if r["original"] == "Other")
    other = next(r for r in P.apply_groups(rows, {group: {"name": "Outdoor motivations"}}) if r["original"] == "Other")
    assert other["name"] == "other_outdoor_motivations" and other["label"] == "Other: outdoor motivations"


def test_moving_columns_between_groups(lib):
    header = ["ID", "To relax", "To have fun", "Male", "Female", "Other", "Age"]
    rows = [[str(i)] + ["1" if (i + j) % 2 else "" for j in range(5)] + ["20"] for i in range(1, 8)]
    buf = io.StringIO()
    csv.writer(buf).writerows([header] + rows)
    rows = P.suggest(P.read_table("d.csv", buf.getvalue().encode())["data"], SURVEY.replace("Q5", "Q6"), lib)
    by = {r["original"]: r for r in rows}
    motivations = by["To relax"]["construct"]
    assert by["Other"]["construct"] == "Gender"
    moved = {r["original"]: r for r in P.move_columns(rows, {"Other": motivations, "Female": "Sex"})}
    assert moved["Other"]["construct"] == motivations and moved["Female"]["construct"] == "Sex"
    assert moved["Other"]["group_question"] == by["To relax"]["group_question"]
    assert moved["Other"]["name"].startswith("other_") and moved["Other"]["name"] != "other_gender"
    # renaming the group afterwards carries the moved column along
    renamed = {r["original"]: r for r in P.apply_groups(list(moved.values()), {motivations: {"name": "Outdoor motivations"}})}
    assert renamed["Other"]["construct"] == "Outdoor motivations" and renamed["Other"]["name"] == "other_outdoor_motivations"


@pytest.mark.parametrize("typed,expected", [
    ("https://doi.org/10.17613/abc12-3de45", {"identifier": "10.17613/abc12-3de45", "identifier_type": "DOI"}),
    ("doi:10.5061/dryad.xyz", {"identifier": "10.5061/dryad.xyz", "identifier_type": "DOI"}),
    ("https://example.org/data/icecream-2019", {"identifier": "https://example.org/data/icecream-2019",
                                                 "identifier_type": "URL"}),
    ("", None)])
def test_version_link(typed, expected):
    assert P.version_link(typed) == expected


def test_version_link_rejects_other_text():
    with pytest.raises(ValueError, match="DOI"):
        P.version_link("the old spreadsheet")


@pytest.mark.parametrize("previous", [{"identifier": "10.17613/abc12-3de45", "identifier_type": "DOI"},
                                      {"identifier": "https://example.org/data/old", "identifier_type": "URL"}])
def test_new_version_of_an_earlier_dataset(lib, previous):
    rows = P.suggest(table(), PAPER, lib)
    s = {**study(), "previous_version": previous, "version_changes": "Added a data dictionary."}
    files = P.build_package(rows, s, lib)
    record = json.loads(files["humeta.json"])
    assert {**previous, "relation": "IsNewVersionOf"} in record["resource"]["related"]
    datacite = json.loads(files["datacite.json"])
    found = json.dumps(datacite)
    assert '"relationType": "IsNewVersionOf"' in found and previous["identifier"] in found
    readme = files["README.md"].decode()
    assert f"New version of: [{previous['identifier']}]" in readme
    assert "## Changes from the previous version\n\nAdded a data dictionary." in readme
    assert ("web address checked" in readme) == (previous["identifier_type"] == "URL")
    steps = " ".join(text for _, text in P.next_steps(record))
    assert "*Is new version of*" in steps
    assert ("Open that record in the STEMEd+ Commons Library" in steps) == (previous["identifier_type"] == "DOI")
    assert ("identifier type set to URL" in steps) == (previous["identifier_type"] == "URL")
