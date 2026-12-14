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
#: What a data column can be. Items and codes belong to a measure; codes are categories applied when coding
#: interviews, observations, drawings, or other artifacts; rubric criteria are scored at levels.
KINDS = ["Item", "Code", "Rubric criterion", "Open response", "Derived score", "Participant ID", "Demographic",
         "Other", "Leave out"]
MEASURED_KINDS = {"Item", "Code", "Rubric criterion", "Open response"}
CONSTRUCT_HEAD = ["Construct", "Definition (one sentence)"]
MEASURE_HEAD = ["Measure", "Construct it measures", "Kind of measure", "Reference (DOI, citation, or THIS STUDY)",
                "Response options, code values, or rubric levels (for all its columns)"]
COLUMN_HEAD = ["Column", "Header in your data", "What is this column?", "Measure", "Item or code number",
               "Wording (item), definition (code), or description (rubric criterion)",
               "Response options or levels (if different)", "How the derived score is calculated"]
#: The kinds of measure: the HuMeta profile's data collection methods, the list Module 1 uses (id, label)
METHODS = [
    ("survey", "Survey or questionnaire"), ("assessment", "Test or assessment"), ("interview", "Interview"),
    ("focus_group", "Focus group"), ("observation", "Observation (non-participant)"),
    ("ethnography", "Ethnography / participant observation"), ("diaries", "Diaries, journals, or reflective writing"),
    ("recording", "Audio or video recording"), ("visual_methods", "Visual or arts-based methods (e.g., photo "
     "elicitation, photovoice, drawing)"), ("artifacts", "Work samples, documents, or artifacts produced by "
     "participants (e.g., student work)"), ("experiment", "Experiment (laboratory, field, or web-based)"),
    ("archival_research", "Archival research"), ("corpus_collection", "Assembling a corpus of texts, images, or media"),
    ("web_platform_data", "Web or platform data collection"), ("learning_analytics", "Learning analytics or system "
     "log data"), ("institutional_records", "Institutional or administrative records"),
    ("practice_based", "Practice-based or creative making"), ("other_method", "Other"),
]
METHOD_BY_LABEL = {label.lower(): mid for mid, label in METHODS} | {mid: mid for mid, _ in METHODS}
HELP = [
    ("How a study's measures fit together", ""),
    ("", "Construct  →  measured by a Measure (with a Reference)  →  made of Items  →  each with Response options"),
    ("", "A Derived score is calculated from items, with a definition of how."),
    ("", ""),
    ("1 · Constructs", "What the study measured, each with a one-sentence definition. Example: Environmental "
                       "connectedness — the feeling of being part of the natural world."),
    ("2 · Measures", "How each construct was measured: a survey or test, an interview or focus-group protocol with "
                     "its coding scheme, an observation protocol, a rubric or coding scheme for drawings, writing, or "
                     "other work. Kind of measure: from the list (the same list as HuMeta's Module 1). Reference: the "
                     "DOI or citation of a published instrument or coding scheme (e.g. 10.1016/j.jenvp.2004.10.001), "
                     "or THIS STUDY for ones your team made. Response options: the choices for all its items (e.g. "
                     "1 = Strongly agree; 2 = Agree; 3 = Disagree; 4 = Strongly disagree), the values of its codes "
                     "(e.g. 0 = Absent; 1 = Present, or a count), or its rubric levels (e.g. 0 = Missing; 1 = "
                     "Emerging; 2 = Proficient)."),
    ("3 · Columns", "Every column in your data file, already listed. Say what each is:\n"
                    "• Item: a question or prompt participants answered (give its wording).\n"
                    "• Code: a category applied when coding interviews, observations, drawings, or other work "
                    "(give its definition, e.g. River: a river, stream, or creek is drawn).\n"
                    "• Rubric criterion: a criterion scored at levels (give a description).\n"
                    "• Open response: free text, such as an answer to an open question or a transcript excerpt.\n"
                    "• Derived score: calculated from other columns (say how, e.g. Mean of items 1-21, reverse-scored; "
                    "or Number of natural features coded).\n"
                    "• Participant ID, Demographic, Other, or Leave out (not shared)."),
    ("", ""),
    ("Examples", "Survey: Environmental connectedness → Connectedness to Nature Scale (Survey; 10.1016/j.jenvp.2004."
                 "10.001) → items CN_1 … CN_14, 1 = Strongly agree … 5 = Strongly disagree.\n"
                 "Interview: Sense of belonging → Belonging interview coding scheme (Interview; THIS STUDY) → codes "
                 "Peer support, Faculty support, Isolation, each 0 = Absent; 1 = Present.\n"
                 "Drawings: Natural environment model → Drawing codes (Visual or arts-based methods; THIS STUDY) → "
                 "codes River, Plants, Animals → derived score NaturalSum = number of natural features coded.\n"
                 "Observation: Instructor practices → COPUS (Observation; DOI) → codes Lec, PQ, CQ per 2-minute "
                 "interval, 0/1."),
    ("", ""),
    ("Tips", "HuMeta filled in its best guesses from your column names and any survey or paper you uploaded: correct "
             "them. Use the dropdowns so names match across sheets. Response options are written as code = label, "
             "separated by semicolons. Save as .xlsx and upload it to Module 7."),
]


# ------------------------------------------------------------------ writing
def make_template(rows: list[dict], groups: dict[str, dict] | None = None, doc: dict | None = None) -> bytes:
    """The workbook, pre-filled from Module 7's proposals (one per data column), group names and questions, and the
    researcher's own constructs-measures-items document if they uploaded one (:func:`read_document`)."""
    if doc and (doc.get("items") or doc.get("measures")):
        rows = _rows_from_document(rows, doc)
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
    doc = doc or {}
    doc_measures = doc.get("measures") or {}
    labels = {mid: label for mid, label in METHODS}
    measures = list(doc_measures)  # the document's measures first, then HuMeta's groups that aren't in it
    for r in rows:
        g = r.get("construct") or ""
        if r.get("include") and g and g != "Standard variable" and g not in measures:
            measures.append(g)
    constructs = list(doc.get("constructs") or {})
    for g in measures:
        cname = (doc_measures.get(g) or {}).get("construct") or g
        if cname not in constructs:
            constructs.append(cname)

    c = wb.create_sheet("1 Constructs")
    c.append(CONSTRUCT_HEAD)
    for g in constructs:
        c.append([g, (doc.get("constructs") or {}).get(g) or (groups.get(g) or {}).get("definition", "")])
    m = wb.create_sheet("2 Measures")
    m.append(MEASURE_HEAD)
    for g in measures:
        dm = doc_measures.get(g) or {}
        members = [r for r in rows if r.get("construct") == g]
        source = dm.get("reference") or next((r.get("source") for r in members if r.get("source")), "")
        method = METHOD_BY_LABEL.get((dm.get("method") or "").lower()) or _method_guess(dm.get("method") or (g if dm else ""))
        kind = labels.get(method, "") if method else (
            "Visual or arts-based methods (e.g., photo elicitation, photovoice, drawing)" if members and
            members[0].get("kind") == "binary" and not members[0].get("group_question") else "")
        options = dm.get("options") or (_options_text(members[0]) if members else "")
        m.append([g, dm.get("construct") or g, kind, source, options])  # the researcher decides any blank reference
    cols = wb.create_sheet("3 Columns")
    cols.append(COLUMN_HEAD)
    for r in rows:
        kind = ("Participant ID" if r.get("standard") == "participant_id" else
                "Demographic" if r.get("standard") else
                "Leave out" if not r.get("include") else
                "Derived score" if r.get("construct") == "Derived scores" else
                "Open response" if r.get("kind") == "text" else
                "Other" if r.get("construct") in ("Other measures", "") else
                "Code" if r.get("kind") == "binary" and not r.get("group_question") else "Item")
        hit = r.get("_doc")
        if hit:
            kind = hit["kind"]
        measured = kind in MEASURED_KINDS
        number = (hit or {}).get("number") or (_guess_number(r["original"]) if kind == "Item" else "")
        wording = re.sub(r"\s*\[[^\]]*\]$", "", r.get("item_text") or "") if kind in ("Item", "Code") else ""
        cols.append([r["column"], r["original"], kind, r["construct"] if measured else "", number, wording,
                     (hit or {}).get("options", ""), ""])
    lists = wb.create_sheet("Lists")
    lists.append(["Kinds of measure (Module 1)", "What a column can be"])
    for i in range(max(len(METHODS), len(KINDS))):
        lists.append([METHODS[i][1] if i < len(METHODS) else None, KINDS[i] if i < len(KINDS) else None])
    lists.sheet_state = "hidden"
    for sheet, widths in ((c, [36, 90]), (m, [36, 36, 40, 48, 70]), (cols, [8, 36, 18, 36, 12, 70, 40, 60])):
        for i, w in enumerate(widths):
            sheet.column_dimensions[chr(65 + i)].width = w
        for cell in sheet[1]:
            cell.font, cell.fill = Font(bold=True), head
        sheet.freeze_panes = "A2"
    last = max(len(rows) + 1, 2)
    kinds = DataValidation(type="list", formula1=f"=Lists!$B$2:$B${len(KINDS) + 1}", allow_blank=True)
    methods = DataValidation(type="list", formula1=f"=Lists!$A$2:$A${len(METHODS) + 1}", allow_blank=True)
    m.add_data_validation(methods)
    methods.add("C2:C200")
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


def _rows_from_document(rows: list[dict], doc: dict) -> list[dict]:
    """Proposals with the document's constructs, measures, wording, and numbers applied, for pre-filling."""
    matches = match_document(rows, doc)
    out = []
    for r in rows:
        r = dict(r)
        hit = matches.get(r["original"])
        if hit:
            r["construct"] = hit["measure"]
            r["item_text"] = hit["wording"]
            r["_doc"] = hit
        out.append(r)
    return out


def _method_guess(text: str) -> str:
    """A kind of measure from words in the document: 'semi-structured interview protocol' -> interview."""
    low = (text or "").lower()
    for word, mid in (("focus group", "focus_group"), ("interview", "interview"), ("observ", "observation"),
                      ("drawing", "visual_methods"), ("photo", "visual_methods"), ("rubric", "artifacts"),
                      ("artifact", "artifacts"), ("work sample", "artifacts"), ("journal", "diaries"),
                      ("diar", "diaries"), ("test", "assessment"), ("inventory", "assessment"),
                      ("assessment", "assessment"), ("survey", "survey"), ("questionnaire", "survey"),
                      ("scale", "survey")):
        if word in low:
            return mid
    return ""


def _guess_number(header: str):
    found = re.findall(r"\d{1,3}", re.sub(r"\(.*?\)", "", header or ""))
    return int(found[-1]) if found else ""


def _options_text(r: dict) -> str:
    if r.get("kind") == "binary":
        return "0 = Not selected; 1 = Selected" if r.get("group_question") else "0 = Absent; 1 = Present"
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
    measures = {}
    for r in rows("2 Measures"):
        r = (r + [""] * 5)[:5]
        if r[0]:
            measures[r[0]] = {"construct": r[1], "method": METHOD_BY_LABEL.get(r[2].lower(), "") if r[2] else "",
                              "method_text": r[2], "reference": r[3], "options": r[4]}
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
        if not m["method_text"]:
            problems.append(f"Measures: choose the kind of measure for '{name}' (survey, interview, observation, ...).")
        elif not m["method"]:
            problems.append(f"Measures: '{m['method_text']}' isn't on the list of kinds of measure; choose from the dropdown.")
    for name, definition in constructs.items():
        if not definition:
            problems.append(f"Constructs: give '{name}' a one-sentence definition.")
    for c in columns:
        where = f"Columns: {c['column']} ({c['header']})"
        if c["kind"] not in KINDS:
            problems.append(f"{where}: 'What is this column?' must be one of {', '.join(KINDS)}.")
        if c["kind"] in MEASURED_KINDS:
            what = {"Item": "item", "Code": "code", "Rubric criterion": "rubric criterion",
                    "Open response": "open response"}[c["kind"]]
            if not c["measure"]:
                problems.append(f"{where}: a {what} needs its measure.")
            elif c["measure"] not in measures:
                problems.append(f"{where}: measure '{c['measure']}' isn't on the Measures sheet.")
            if not c["wording"] and c["kind"] != "Open response":
                problems.append(f"{where}: give the {what}'s " + {"item": "wording", "code": "definition"}.get(
                    what, "description") + ".")
            if c["kind"] in ("Item", "Rubric criterion") and not (
                    c["options"] or (measures.get(c["measure"]) or {}).get("options")):
                problems.append(f"{where}: give its response options or levels (here, or for its measure).")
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
             "item_numbers": {}, "custom_scales": scales, "measure_references": {},
             "data_collection_methods": list(dict.fromkeys(m["method"] for m in measures.values() if m.get("method"))),
             "measure_methods": {m["construct"] or name: m["method"] for name, m in measures.items() if m.get("method")}}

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
            elif kind in MEASURED_KINDS:
                m = measures.get(c["measure"]) or {}
                r["construct"] = m.get("construct") or c["measure"]
                r["measure_kind"] = kind
                r["item_text"] = (f"Code: {c['wording']}" if kind == "Code" and c["wording"] else
                                  f"Rubric criterion: {c['wording']}" if kind == "Rubric criterion" and c["wording"]
                                  else c["wording"] or r.get("item_text", ""))
                r["item_text_from_group"] = False
                options = c["options"] or m.get("options", "") or ("0 = Absent; 1 = Present" if kind == "Code" else "")
                sid = scale_for(options) if kind != "Open response" else ""
                if sid:
                    r["scale"] = sid
                if kind == "Open response":
                    r["kind"], r["scale"], r["sensitivity"] = "text", "", "quasi_identifier"
                    r["notes"] = "Free text. Review before sharing: free text can identify people."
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


# ------------------------------------------------------------------ the researcher's own document
#: Header words that say what a table column in the researcher's document holds
DOC_FIELDS = [
    ("column", r"\b(column|variable( name)?|header|field)\b"),
    ("definition", r"\b(definition|defined|meaning|description of (the )?construct)\b"),
    ("construct", r"\b(construct|concept|domain|dimension)\b"),
    ("reference", r"\b(reference|citation|source|doi|cite)\b"),
    ("method", r"\b(type|kind|method)\b"),
    ("options", r"\b(response|options|anchors|levels|values|scale points|coding values)\b"),
    ("number", r"(#|\bno\.?(\s|$)|\bnumber\b|^n$)"),
    ("measure", r"\b(measure|instrument|scale|protocol|coding scheme|codebook|rubric|survey|subscale)\b"),
    ("wording", r"\b(item|question|prompt|code|criterion|wording|text|statement)\b"),
]


def _doc_tables(name: str, data: bytes) -> list[list[list[str]]]:
    """Tables in a Word, Excel, or CSV document, as rows of cell text."""
    low = name.lower()
    if low.endswith(".docx"):
        import zipfile
        try:
            xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            return []
        tables = []
        for tbl in re.findall(r"<w:tbl>.*?</w:tbl>", xml, flags=re.S):
            rows = []
            for tr in re.findall(r"<w:tr[ >].*?</w:tr>", tbl, flags=re.S):
                cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", re.sub(r"</w:p>", " ", tc))).strip()
                         for tc in re.findall(r"<w:tc>.*?</w:tc>", tr, flags=re.S)]
                rows.append([_unescape(c) for c in cells])
            tables.append(rows)
        return tables
    if low.endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(data), data_only=True)
        except Exception:  # noqa: BLE001
            return []
        return [[[_cell(v) for v in r] for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets]
    if low.endswith((".csv", ".tsv")):
        import csv as _csv
        text = data.decode("utf-8-sig", errors="replace")
        return [list(_csv.reader(io.StringIO(text), delimiter="\t" if low.endswith(".tsv") else ","))]
    return []


def _unescape(text: str) -> str:
    return text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'")


def _field_map(header: list[str]) -> dict[int, str]:
    out, used = {}, set()
    for i, h in enumerate(header):
        h = (h or "").strip().lower()
        for field, pattern in DOC_FIELDS:
            if field not in used and re.search(pattern, h):
                out[i] = field
                used.add(field)
                break
    return out


def read_document(name: str, data: bytes, text: str = "") -> dict:
    """What a researcher's own constructs-measures-items document says, as far as HuMeta can read it.

    Tables (Word, Excel, CSV) are read by their header row: columns about the construct, its definition, the measure,
    reference, kind, item number, wording, response options, and data column. Blank cells repeat the row above (for
    merged cells). Plain text and PDFs are read by labelled lines ("Construct: ...", "Measure: ...", "Reference: ...",
    "Response options: ...") and numbered items ("1. ...", "Item 3: ...", "Code: River - ..."). Returns
    {constructs: {name: definition}, measures: {name: {...}}, items: [...]}."""
    doc = {"constructs": {}, "measures": {}, "items": []}

    def add(construct, definition, measure, reference, method, options, number, wording, column):
        construct, measure = construct.strip(), (measure or construct).strip()
        if construct and construct not in doc["constructs"]:
            doc["constructs"][construct] = definition.strip()
        elif construct and definition and not doc["constructs"][construct]:
            doc["constructs"][construct] = definition.strip()
        if measure:
            mm = doc["measures"].setdefault(measure, {"construct": construct, "reference": "", "method": "", "options": ""})
            for k, v in (("reference", reference), ("method", method), ("options", options)):
                if v and not mm[k]:
                    mm[k] = v.strip()
        if wording or column:
            kind = "Code" if re.match(r"(?i)code\b", wording or "") else "Item"
            doc["items"].append({"measure": measure, "number": str(number or "").strip(), "column": (column or "").strip(),
                                 "wording": re.sub(r"(?i)^code\s*[:\-–]\s*", "", (wording or "").strip()),
                                 "options": (options or "").strip(), "kind": kind})

    for table in _doc_tables(name, data):
        header_at = next((i for i, r in enumerate(table[:5]) if len(_field_map(r)) >= 2), None)
        if header_at is None:
            continue
        fields = _field_map(table[header_at])
        last: dict[str, str] = {}
        for r in table[header_at + 1:]:
            if not any(c.strip() for c in r):
                continue
            got = {f: (r[i] if i < len(r) else "").strip() for i, f in fields.items()}
            for f in ("construct", "measure", "reference", "method", "definition"):
                if got.get(f):
                    last[f] = got[f]
                elif f in last:
                    got[f] = last[f]
            add(got.get("construct", ""), got.get("definition", ""), got.get("measure", ""), got.get("reference", ""),
                got.get("method", ""), got.get("options", ""), got.get("number", ""), got.get("wording", ""),
                got.get("column", ""))
    if not doc["items"] and text:  # labelled lines
        cur = {"construct": "", "definition": "", "measure": "", "reference": "", "method": "", "options": ""}
        for line in text.splitlines():
            line = line.strip()
            m = re.match(r"(?i)(construct|definition|measure|instrument|scale|reference|citation|type of measure|"
                         r"kind of measure|response options|options)\s*[:\-–]\s*(.+)$", line)
            if m:
                key = m.group(1).lower()
                key = {"instrument": "measure", "scale": "measure", "citation": "reference", "type of measure": "method",
                       "kind of measure": "method", "response options": "options"}.get(key, key)
                if key == "construct":
                    cur = {k: "" for k in cur}
                cur[key] = m.group(2).strip()
                add(cur["construct"], cur["definition"], cur["measure"], cur["reference"], cur["method"],
                    cur["options"], "", "", "")
                continue
            m = re.match(r"(?i)(?:item\s*)?(\d{1,3})[.):]\s+(.{5,})$", line) or re.match(r"(?i)(code)\s*[:\-–]\s*(.{3,})$", line)
            if m and (cur["measure"] or cur["construct"]):
                number = m.group(1) if m.group(1).isdigit() else ""
                wording = m.group(2) if number else f"Code: {m.group(2)}"
                add(cur["construct"], "", cur["measure"], "", "", "", number, wording, "")
    return doc


def match_document(rows: list[dict], doc: dict) -> dict[str, dict]:
    """Data column (original header) -> the document's item for it: by the column named in the document, else by
    the item's wording sharing the header's words, else by item number and the measure's initials."""
    from oem.published import match_item
    out = {}
    items = doc.get("items") or []
    by_column = {(i["column"] or "").strip().lower(): i for i in items if i.get("column")}
    wordings = [i["wording"] for i in items if i.get("wording")]
    for r in rows:
        h = r["original"]
        hit = by_column.get(h.strip().lower())
        if not hit and wordings:
            w = match_item(h, wordings)
            hit = next((i for i in items if i["wording"] == w), None) if w else None
        if not hit:
            num = _guess_number(h)
            prefix = re.match(r"[A-Za-z]+", h)
            if num != "" and prefix:
                hit = next((i for i in items if i["number"] == str(num) and i["measure"] and
                            "".join(w[0] for w in re.findall(r"[A-Za-z]+", i["measure"])).lower()
                            .startswith(prefix.group(0).lower()[:2])), None)
        if hit:
            out[h] = hit
    return out
