"""Data dictionaries kept in the data file (oem.dictionary), with made-up 'Love for Ice Cream' data."""
import io

import openpyxl
import pytest

from oem import dictionary as D
from oem import guided as G
from oem import published as P
from oem.library import Library

HEAD = ["ID", "Age", "LICS_1", "LICS_2", "LICS_3", "Flav_Vanilla", "Flav_Chocolate", "Flav_Other", "Hours", "Notes",
        "LICS_mean"]


def workbook(dictionary_rows, data_rows=None, extra=None, formula=True):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(HEAD)
    rows = data_rows or [
        [1, 19, 1, 2, 1, 1, None, None, 3, "ok", None],
        [2, 22, 4, 4, 3, None, 1, "Mint", "2-3", None, None],
        [3, 20, 2, None, 2, 1, 1, None, 5, "x", None],
    ]
    for i, r in enumerate(rows, start=2):
        ws.append(r[:-1] + [f"=AVERAGE(C{i}:E{i})" if formula else 1.5])
    for r in extra or []:
        ws.append(r)
    dd = wb.create_sheet("Data Dictionary")
    for r in dictionary_rows:
        dd.append(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


GOOD = [
    ["Label"] + HEAD,
    ["Variable", "ID", "Age", "LoveForIceCream", "LoveForIceCream", "LoveForIceCream", "Flavors", "Flavors", "Flavors",
     "Hours", "ignore", "LoveForIceCreamMean"],
    ["Type", "ID", "number", "Likert", "Likert", "Likert", "0/1", "0/1", "text", "text", "ignore",
     "mean of 3 items (LICS_1, LICS_2, LICS_3)"],
    ["Values", "string", "years", "1 = strongly agree, 2 = agree, 3 = disagree, 4 = strongly disagree; blank = did "
     "not answer", "1 = strongly agree, 2 = agree, 3 = disagree, 4 = strongly disagree; blank = did not answer",
     "1 = strongly agree, 2 = agree, 3 = disagree, 4 = strongly disagree; blank = did not answer",
     "1 = selected; blank = not selected", "1 = selected; blank = not selected", "blank = none", "hours per week",
     "", "numerical"],
]


def found(data):
    grids = D.read_grids("d.xlsx", data)
    return grids, D.find_dictionary(grids, "Data")


def test_a_good_dictionary_under_the_columns_has_nothing_to_fix():
    data = workbook(GOOD)
    grids, dd = found(data)
    assert dd["layout"] == "under the columns" and dd["fields"] == ["label", "group", "type", "values"]
    assert [f for f in D.check("d.xlsx", data, "Data", dd) if f["level"] == "fix"] == []


def test_finds_what_to_fix():
    bad = [row[:] for row in GOOD]
    bad[0][4] = "LICS 2 (fun)"            # a label that isn't the header
    bad[2][9] = "number"                  # Hours holds "2-3"
    bad[3][4] = "1 = strongly agree, 2 = agree, 3 = disagree"  # 4 is used; a blank, not described
    bad[2][11] = "mean of 4 items (LICS_1, LICS_2, LICS_3, LICS_9)"
    data = workbook(bad, extra=[[None, None, "=SUM(C2:C4)"], [None, None, None, None, None, None, None, None, None,
                                                                "stray note"]])
    _, dd = found(data)
    text = "\n".join(f"{f['level']} {f['column']} {f['message']}" for f in D.check("d.xlsx", data, "Data", dd))
    assert "label is “LICS 2 (fun)” but the data's header is “LICS_2”" in text
    assert "Type is a number, but 1 answer(s) are text, for example “2-3”" in text
    assert "Values not described: “4” (1)" in text
    assert "says 4 items, but the formula uses 3 columns" in text
    assert "“LICS_9”, which isn't a column" in text
    assert "row 5" in text and "totals or averages" in text    # =SUM(C2:C4)
    assert "row 6" in text and "no ID but has something" in text
    assert "say what a blank means" in text


def test_a_shifted_dictionary_is_one_finding():
    shifted = [[row[0]] + row[2:] for row in GOOD]  # one column lost from the dictionary only
    data = workbook(shifted)
    _, dd = found(data)
    findings = D.check("d.xlsx", data, "Data", dd)
    assert findings[0]["message"].startswith("10 labels don't match the header above them")


def test_one_row_per_column_layout():
    long = [["Column", "Group", "Label", "Type", "Values"]] + [
        [h, GOOD[1][i + 1], "", GOOD[2][i + 1], GOOD[3][i + 1]] for i, h in enumerate(HEAD)]
    data = workbook(long)
    _, dd = found(data)
    assert dd["layout"] == "one row per column" and len(dd["entries"]) == len(HEAD)
    assert [f for f in D.check("d.xlsx", data, "Data", dd) if f["level"] == "fix"] == []


def test_dictionary_becomes_guided_questions_and_ignore_is_left_out():
    data = workbook(GOOD, formula=False)  # openpyxl saves no formula results, so the column would read empty
    grids, dd = found(data)
    df = P.read_table("d.xlsx", data)["Data"]
    qs = D.to_questions(dd, grids["Data"][0], D.formulas("d.xlsx", data, "Data")["by_column"], set(df.columns))
    rows = P.suggest(df, "", Library.load())
    cards, leftovers = G.build_cards(rows, qs)
    titles = {c["title"]: c for c in cards}
    assert [c["header"] for c in titles["LoveForIceCream"]["columns"]] == ["LICS_1", "LICS_2", "LICS_3"]
    assert titles["LoveForIceCream"]["options"].startswith("1 = strongly agree; 2 = agree")
    assert titles["Flavors"]["options"] == "0 = Not selected; 1 = Selected"
    assert "Flavors: Flav_Other" in titles
    kinds = {x["header"]: (x["kind"], x.get("calculation", "")) for x in leftovers}
    assert kinds["Notes"] == ("Leave out", "")
    assert kinds["ID"][0] == "Participant ID" and kinds["Age"][0] == "Demographic"
    assert kinds["LICS_mean"] == ("Score", "mean of 3 items (LICS_1, LICS_2, LICS_3)")
    # through the template: the ignored column is not in the shared data
    import oem.measures_template as MT
    answers = {c["id"]: {"source": "own", "construct": c["title"], "definition": "x", "measure": c["title"],
                         "kind": c["kind"], "options": c["options"], "keep": [x["header"] for x in c["columns"]]}
               for c in cards}
    template = G.to_template(cards, answers, leftovers, {}, "survey")
    applied, _ = MT.apply_template(rows, template, Library.load())
    shared = P.renamed_data(df, applied).decode().splitlines()[0]
    assert "Notes" not in shared and "notes" not in shared


def test_starter_sheet_guesses_types_and_values():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(HEAD)
    for i, r in enumerate([[1, 19, 1, 2, 1, 1, None, None, 3, "ok"], [2, 22, 4, 4, 3, 0, 1, "Mint", "2-3", None]], 2):
        ws.append(r + [f"=AVERAGE(C{i}:E{i})"])
    buf = io.BytesIO()
    wb.save(buf)
    out = openpyxl.load_workbook(io.BytesIO(D.starter("d.xlsx", buf.getvalue(), "Data")))
    dd = out["Data Dictionary"]
    col = {dd.cell(1, j).value: (dd.cell(3, j).value, dd.cell(4, j).value) for j in range(2, len(HEAD) + 2)}
    assert col["LICS_1"][0].startswith("✏️ Likert") and col["LICS_1"][1] == "1 = ✏️ … 4 = ✏️"
    assert col["Flav_Vanilla"] == ("0/1", "1 = selected; 0 = not selected")
    assert col["Flav_Chocolate"] == ("0/1", "1 = selected; blank = not selected")
    assert col["LICS_mean"][0].startswith("✏️ score")
    assert col["Notes"][0] == "text" and out["Data"]["K2"].value == "=AVERAGE(C2:E2)"  # the data are untouched
    _, dd2 = found(D.starter("d.xlsx", buf.getvalue(), "Data"))
    assert dd2 and dd2["layout"] == "under the columns"


def test_no_dictionary():
    wb = openpyxl.Workbook()
    wb.active.append(["a", "b"])
    buf = io.BytesIO()
    wb.save(buf)
    assert D.find_dictionary(D.read_grids("d.xlsx", buf.getvalue()), "Sheet") is None


@pytest.mark.parametrize("text,codes", [("1=strongly agree, 2=agree", {"1": "strongly agree", "2": "agree"}),
                                        ("0 = No; 1 = Yes; blank = skipped", {"0": "No", "1": "Yes"})])
def test_codes(text, codes):
    assert D.codes(text) == codes


def test_column_letters_match_the_spreadsheet_when_an_empty_column_is_dropped():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["ID", "Transgender", "Age"])
    ws.append([1, None, 20])
    ws.append([2, None, 21])
    buf = io.BytesIO()
    wb.save(buf)
    df = P.read_table("d.xlsx", buf.getvalue())["Sheet"]
    assert list(df.columns) == ["ID", "Age"]
    assert [c.letter for c in P.profile_columns(df)] == ["A", "C"]
