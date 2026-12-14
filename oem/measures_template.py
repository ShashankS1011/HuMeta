# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The HuMeta measures template (Module 7): how a study's data columns relate to what it measured.

A study measures **constructs**. Each construct is measured by a **measure** (a published instrument, cited by DOI
or reference, or items written for THIS STUDY). A measure is made of **items**, and each item has **response
options**. A **derived score** is calculated from items, with a definition of how. The template lays this out in
three linked sheets, pre-filled from the researcher's own data file so they correct rather than type:

1. **Constructs**: construct, one-sentence definition.
2. **Measures**: measure, the construct it measures, reference (DOI or citation, or THIS STUDY), the usual
   response options.
3. **Columns**: one row per data column: what it is (item, derived score, participant ID, demographic, other, or
   leave out), its measure, item number, item wording, response options (if different from the measure's), and for
   a derived score how it is calculated.

:func:`make_template` writes the workbook; :func:`read_template` reads a filled one back and reports problems;
:func:`apply_template` turns it into Module 7's column proposals. No Streamlit here.
"""

from __future__ import annotations

import io
import re

from oem import naming

THIS_STUDY = "THIS STUDY"
KINDS = ["Item", "Derived score", "Participant ID", "Demographic", "Other", "Leave out"]
CONSTRUCT_HEAD = ["Construct", "Definition (one sentence)"]
MEASURE_HEAD = ["Measure", "Construct it measures", "Reference (DOI, citation, or THIS STUDY)",
                "Response options (for all its items)"]
COLUMN_HEAD = ["Column", "Header in your data", "What is this column?", "Measure", "Item number", "Item wording",
               "Response options (if different)", "How the derived score is calculated"]
HELP = [
    ("How a study's measures fit together", ""),
    ("", "Construct  →  measured by a Measure (with a Reference)  →  made of Items  →  each with Response options"),
    ("", "A Derived score is calculated from items, with a definition of how."),
    ("", ""),
    ("1 · Constructs", "What the study measured, each with a one-sentence definition. Example: Environmental "
                       "connectedness — the feeling of being part of the natural world."),
    ("2 · Measures", "The instrument or set of questions used for each construct. Reference: the DOI or citation of a "
                     "published instrument (e.g. 10.1016/j.jenvp.2004.10.001), or THIS STUDY for questions your team "
                     "wrote. Response options: the choices for all its items, e.g. 1 = Strongly agree; 2 = Agree; "
                     "3 = Disagree; 4 = Strongly disagree."),
    ("3 · Columns", "Every column in your data file, already listed. Say what each is: an Item (give its Measure, "
                    "item number, and wording), a Derived score (give its Measure or construct and how it is "
                    "calculated, e.g. Mean of items 1-21, reverse-scored, so 4 is high connectedness), the Participant "
                    "ID, a Demographic, Other, or Leave out (not shared)."),
    ("", ""),
    ("Tips", "HuMeta filled in its best guesses from your column names and any survey or paper you uploaded: correct "
             "them. Use the dropdowns so names match across sheets. Response options are written as code = label, "
             "separated by semicolons. Save as .xlsx and upload it to Module 7."),
]


# ------------------------------------------------------------------ writing
def make_template(rows: list[dict], groups: dict[str, dict] | None = None) -> bytes:
    """The workbook, pre-filled from Module 7's proposals (one per data column) and group names and questions."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    groups = groups or {}
    wb = Workbook()
    ws = wb.active
    ws.title = "Start here"
    for r in HELP:
        ws.append(list(r))
    ws["A1"].font = Font(bold=True, size=14)
    ws["B2"].font = Font(bold=True)
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 120
    for row in ws.iter_rows(min_row=5):
        row[1].alignment = Alignment(wrap_text=True, vertical="top")

    head = PatternFill("solid", fgColor="E8EEF7")
    constructs, measures = [], []
    for r in rows:
        g = r.get("construct") or ""
        if r.get("include") and g and g != "Standard variable" and g not in constructs:
            constructs.append(g)
            measures.append(g)

    c = wb.create_sheet("1 Constructs")
    c.append(CONSTRUCT_HEAD)
    for g in constructs:
        c.append([g, (groups.get(g) or {}).get("definition", "")])
    m = wb.create_sheet("2 Measures")
    m.append(MEASURE_HEAD)
    for g in measures:
        members = [r for r in rows if r.get("construct") == g]
        source = next((r.get("source") for r in members if r.get("source")), "")
        m.append([g, g, source, _options_text(members[0]) if members else ""])  # the researcher decides the reference
    cols = wb.create_sheet("3 Columns")
    cols.append(COLUMN_HEAD)
    for r in rows:
        kind = ("Participant ID" if r.get("standard") == "participant_id" else
                "Demographic" if r.get("standard") else
                "Leave out" if not r.get("include") else
                "Derived score" if r.get("construct") == "Derived scores" else
                "Other" if r.get("construct") in ("Other measures", "Free-text answers", "") else "Item")
        cols.append([r["column"], r["original"], kind, r["construct"] if kind == "Item" else "",
                     _guess_number(r["original"]) if kind == "Item" else "",
                     re.sub(r"\s*\[[^\]]*\]$", "", r.get("item_text") or "") if kind == "Item" else "",
                     "", ""])
    for sheet, widths in ((c, [36, 90]), (m, [36, 36, 48, 70]), (cols, [8, 36, 18, 36, 12, 70, 40, 60])):
        for i, w in enumerate(widths):
            sheet.column_dimensions[chr(65 + i)].width = w
        for cell in sheet[1]:
            cell.font, cell.fill = Font(bold=True), head
        sheet.freeze_panes = "A2"
    last = max(len(rows) + 1, 2)
    kinds = DataValidation(type="list", formula1='"' + ",".join(KINDS) + '"', allow_blank=True)
    cols.add_data_validation(kinds)
    kinds.add(f"C2:C{last + 200}")
    measure_list = DataValidation(type="list", formula1="='2 Measures'!$A$2:$A$200", allow_blank=True)
    cols.add_data_validation(measure_list)
    measure_list.add(f"D2:D{last + 200}")
    construct_list = DataValidation(type="list", formula1="='1 Constructs'!$A$2:$A$200", allow_blank=True)
    m.add_data_validation(construct_list)
    construct_list.add("B2:B200")
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _guess_number(header: str):
    found = re.findall(r"\d{1,3}", re.sub(r"\(.*?\)", "", header or ""))
    return int(found[-1]) if found else ""


def _options_text(r: dict) -> str:
    if r.get("kind") == "binary":
        return "0 = Not selected; 1 = Selected"
    return ""


# ------------------------------------------------------------------ reading
def parse_options(text: str) -> list[tuple[int, str]]:
    """'1 = Strongly agree; 2 = Agree' -> [(1, 'Strongly agree'), (2, 'Agree')]. Also '1: x, 2: y' and line breaks."""
    out = []
    for part in re.split(r"[;\n]|,\s*(?=-?\d+\s*[=:])", text or ""):
        m = re.match(r"\s*(-?\d+)\s*[=:\-–]\s*(.+?)\s*$", part)
        if m:
            out.append((int(m.group(1)), m.group(2)))
    return out


def _cell(v) -> str:
    return "" if v is None else str(v).strip()


def read_template(data: bytes) -> tuple[dict, list[str]]:
    """(template, problems) from a filled workbook. The template: constructs {name: definition}, measures {name:
    {construct, reference, options}}, columns [{column, header, kind, measure, number, wording, options, calculation}]."""
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True)
    except Exception:  # noqa: BLE001 - shown as a problem
        return {}, ["HuMeta couldn't open that file. Upload the template as an Excel (.xlsx) file."]
    need = ["1 Constructs", "2 Measures", "3 Columns"]
    missing = [n for n in need if n not in wb.sheetnames]
    if missing:
        return {}, [f"This isn't the HuMeta measures template: it has no sheet called {', '.join(missing)}. "
                    "Download the template from Module 7 and fill it in."]
    rows = lambda name: [[_cell(v) for v in r] for r in wb[name].iter_rows(min_row=2, values_only=True)  # noqa: E731
                         if any(_cell(v) for v in r)]
    constructs = {r[0]: (r[1] if len(r) > 1 else "") for r in rows("1 Constructs") if r[0]}
    measures = {r[0]: {"construct": r[1] if len(r) > 1 else "", "reference": r[2] if len(r) > 2 else "",
                       "options": r[3] if len(r) > 3 else ""} for r in rows("2 Measures") if r[0]}
    columns = []
    for r in rows("3 Columns"):
        r = (r + [""] * 8)[:8]
        columns.append({"column": r[0], "header": r[1], "kind": r[2] or "Item", "measure": r[3], "number": r[4],
                        "wording": r[5], "options": r[6], "calculation": r[7]})
    problems = []
    for name, m in measures.items():
        if not m["construct"]:
            problems.append(f"Measures: say which construct '{name}' measures.")
        elif m["construct"] not in constructs:
            problems.append(f"Measures: '{name}' measures '{m['construct']}', which isn't on the Constructs sheet.")
        if not m["reference"]:
            problems.append(f"Measures: give a reference for '{name}' (a DOI or citation, or {THIS_STUDY}).")
    for name, definition in constructs.items():
        if not definition:
            problems.append(f"Constructs: give '{name}' a one-sentence definition.")
    for c in columns:
        where = f"Columns: {c['column']} ({c['header']})"
        if c["kind"] not in KINDS:
            problems.append(f"{where}: 'What is this column?' must be one of {', '.join(KINDS)}.")
        if c["kind"] == "Item":
            if not c["measure"]:
                problems.append(f"{where}: an item needs its measure.")
            elif c["measure"] not in measures:
                problems.append(f"{where}: measure '{c['measure']}' isn't on the Measures sheet.")
            if not c["wording"]:
                problems.append(f"{where}: give the item's wording.")
            if not (c["options"] or (measures.get(c["measure"]) or {}).get("options")):
                problems.append(f"{where}: give its response options (here, or for its measure).")
        if c["kind"] == "Derived score" and not c["calculation"]:
            problems.append(f"{where}: say how the derived score is calculated.")
        for text in (c["options"],):
            if text and not parse_options(text):
                problems.append(f"{where}: write response options as code = label; code = label.")
    for name, m in measures.items():
        if m["options"] and not parse_options(m["options"]):
            problems.append(f"Measures: write the response options for '{name}' as code = label; code = label.")
    return {"constructs": constructs, "measures": measures, "columns": columns}, problems


def is_doi(reference: str) -> str:
    m = re.search(r"10\.\d{4,9}/\S+", reference or "")
    return m.group(0).rstrip(".,;)") if m else ""


# ------------------------------------------------------------------ into Module 7
def apply_template(rows: list[dict], template: dict, lib=None) -> tuple[list[dict], dict]:
    """(rows, study additions): Module 7's proposals with the template's answers applied.

    Each column takes its measure's construct, the item wording, and the response options (as a scale made for the
    study); derived scores keep their calculation in the notes; columns to leave out are unticked. The study
    additions are construct definitions, published instruments by DOI (or Library instrument, matched by DOI), item
    numbers, and the study's response scales."""
    from oem.catalog import library_dois
    by_header = {c["header"]: c for c in template.get("columns") or []}
    measures, constructs = template.get("measures") or {}, template.get("constructs") or {}
    doi_to_library = library_dois(lib) if lib is not None else {}
    scales: dict[str, list[tuple[int, str]]] = {}
    study = {"construct_definitions": dict(constructs), "instrument_dois": {}, "shared_instruments": {},
             "item_numbers": {}, "custom_scales": scales, "measure_references": {}}

    def scale_for(text: str) -> str:
        points = parse_options(text)
        if not points:
            return ""
        sid = "resp_" + naming.slugify("_".join(lab for _, lab in points), 20)
        scales.setdefault(sid, points)
        return sid

    for name, m in measures.items():
        construct = m["construct"] or name
        ref = m["reference"]
        study["measure_references"][construct] = ref
        doi = is_doi(ref)
        if doi and doi.lower() in doi_to_library:
            study["shared_instruments"][construct] = doi_to_library[doi.lower()]
        elif doi:
            study["instrument_dois"][construct] = {"doi": doi, "name": name}
    out = []
    for r in rows:
        r = dict(r)
        c = by_header.get(r["original"])
        if c:
            kind = c["kind"]
            if kind == "Leave out":
                r["include"] = False
            elif kind == "Item":
                m = measures.get(c["measure"]) or {}
                r["construct"] = m.get("construct") or c["measure"]
                r["item_text"] = c["wording"] or r.get("item_text", "")
                r["item_text_from_group"] = False
                sid = scale_for(c["options"] or m.get("options", ""))
                if sid:
                    r["scale"] = sid
                ref = m.get("reference", "")
                r["source"] = "" if ref.upper() == THIS_STUDY else (c["measure"] if is_doi(ref) else ref)
                if str(c["number"]).strip().isdigit():
                    study["item_numbers"][r["original"]] = int(str(c["number"]).strip())
            elif kind == "Derived score":
                m = measures.get(c["measure"]) or {}
                r["construct"] = m.get("construct") or c["measure"] or "Derived scores"
                r["scale"] = ""
                r["notes"] = f"Derived score: {c['calculation'].rstrip('.')}."
                r["kind"] = "numeric"
            elif kind == "Participant ID":
                r["construct"], r["name"] = "Standard variable", "participant_id"
            elif kind == "Other" and r.get("construct") not in ("Standard variable",):
                r["construct"] = r.get("construct") or "Other measures"
        out.append(r)
    return out, study
