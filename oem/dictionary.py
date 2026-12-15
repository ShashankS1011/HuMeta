# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Data dictionaries kept in the data file, for Module 7: find one, check it against the data, turn it into guided
questions, and start one for a file that has none.

Two layouts are read, both on their own sheet of the workbook:

* **Under the columns** (one dictionary column per data column, in the same order), with a row for each field:
  ``Label`` (the column's header), ``Variable`` (the measure or group it belongs to), ``Type``, ``Values``, and
  optionally ``Description``.
* **One row per column**, with a column for each field: ``Column`` (or ``Header``, ``Variable name``), ``Group``
  (or ``Construct``, ``Measure``, ``Scale``), ``Label`` (or ``Question``, ``Wording``), ``Type``, ``Values``.

A Type of ``ignore`` (or ``drop``, ``exclude``) leaves the column out of the shared data.
"""

from __future__ import annotations

import io
import re
from collections import Counter

import pandas as pd

# Under-the-columns layout: the row names in the first column.
SIDEWAYS = {
    "label": ("label", "header", "column", "column name", "column header"),
    "group": ("variable", "group", "construct", "measure", "scale", "variable group"),
    "type": ("type", "data type", "kind"),
    "values": ("values", "value", "codes", "coding", "value labels", "response options", "missing"),
    "description": ("description", "definition", "notes", "note", "calculation"),
}
# One-row-per-column layout: the column names in the first row.
LONG = {
    "label": ("column", "header", "column name", "column header", "variable name", "variable", "field", "name"),
    "group": ("group", "construct", "measure", "scale", "subscale", "variable group", "instrument"),
    "wording": ("label", "question", "wording", "item text", "item", "description"),
    "type": ("type", "data type", "kind"),
    "values": ("values", "value", "codes", "coding", "value labels", "response options"),
    "description": ("notes", "note", "definition", "calculation"),
}
IGNORE = re.compile(r"^\s*(ignore|ignored|drop|exclude|excluded|leave out|do not share|don'?t share)\b", re.I)
TEXT_TYPES = re.compile(r"\b(text|string|open|free)\b", re.I)
NUMBER_TYPES = re.compile(r"\b(number|numeric|numerical|integer|continuous|years|hours|count)\b", re.I)
BINARY_TYPES = re.compile(r"^\s*(0\s*/\s*1|binary|yes\s*/\s*no|checkbox|dummy)\s*$", re.I)
SCALE_TYPES = re.compile(r"\b(likert|scale|rating|ordinal)\b", re.I)
ID_TYPES = re.compile(r"\b(id|identifier|deidentified)\b", re.I)
DERIVED = re.compile(r"\b(sum|mean|average|total|minus|score|index|computed|calculated|formula)\b", re.I)
CODES = re.compile(r"(-?\d+(?:\.\d+)?)\s*=\s*([^,;|=]+?)(?=\s*(?:[,;|]|-?\d+(?:\.\d+)?\s*=|$))")
FORMULA_CELL = re.compile(r"\$?([A-Z]{1,3})\$?(\d+)(?::\$?([A-Z]{1,3})\$?(\d+))?")

GUIDE = """**A good data dictionary says, for every column of the data:**

| Row | What to write | Example |
|---|---|---|
| **Label** | The column's header, exactly as in the data (spelling and spaces included) | `CN_2.Community` |
| **Variable** | The measure or group the column belongs to; the same name for every column in the group | `EnvironmentalConnectedness` |
| **Type** | number, text, 0/1, Likert, ID, a score, or **ignore** | `Likert` |
| **Values** | What each code means, and what a **blank** means | `1 = strongly agree … 4 = strongly disagree; blank = did not answer` |

Put it on its own sheet, with one dictionary column under each data column (or one row per column). Then:

* **Scores and sums:** in Type, name every column used and how: `5 minus the mean of 21 items: CN1, CN2, …`. HuMeta
  checks this against the spreadsheet formula.
* **Checklists** (select all that apply): `1 = selected; blank = not selected`. If no box in the group means the
  person skipped the question, say so in the group's first column.
* **ignore** leaves the column out of the shared data (columns kept only for your own use).
* **Keep only participants' rows** in the data: no totals, percentages, or notes under the table, and no rows
  without answers.
"""


def _norm(text) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _field(name, table: dict) -> str | None:
    n = _norm(name)
    return next((f for f, names in table.items() if n in names), None)


def _cell(v) -> str:
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()


def read_grids(filename: str, data: bytes) -> dict[str, list[list[str]]]:
    """Every sheet as a grid of text cells (no header row taken out)."""
    name = filename.lower()
    if name.endswith((".xlsx", ".xlsm", ".xls")):
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=str)
    else:
        text = data.decode("utf-8-sig", errors="replace")
        sep = "\t" if name.endswith(".tsv") or text.count("\t") > text.count(",") else ","
        sheets = {"data": pd.read_csv(io.StringIO(text), header=None, dtype=str, sep=sep, keep_default_na=False)}
    return {str(s): [[_cell(v) for v in row] for row in df.itertuples(index=False)] for s, df in sheets.items()}


def find_dictionary(grids: dict[str, list[list[str]]], data_sheet: str) -> dict | None:
    """The data dictionary in the workbook: {sheet, layout, entries [{label, group, type, values, wording, description,
    position}]}. ``position`` is the data column's index (under-the-columns layout) or None."""
    for sheet, grid in grids.items():
        if sheet == data_sheet or not grid:
            continue
        rows = {}
        for i, row in enumerate(grid[:12]):
            f = _field(row[0] if row else "", SIDEWAYS)
            if f and f not in rows:
                rows[f] = i
        long_fields = {_field(name, LONG) for name in grid[0]} - {None}
        if "label" in rows and ({"group", "type", "values"} & set(rows)) and len(long_fields) < 3:
            width = max(len(r) for r in grid)
            get = lambda f, j: (grid[rows[f]][j] if f in rows and j < len(grid[rows[f]]) else "")  # noqa: E731
            entries = [{"position": j - 1, "label": get("label", j), "group": get("group", j), "type": get("type", j),
                        "values": get("values", j), "description": get("description", j), "wording": ""}
                       for j in range(1, width)]
            return {"sheet": sheet, "layout": "under the columns", "fields": sorted(rows, key=rows.get),
                    "entries": [e for e in entries if any(e[k] for k in ("label", "group", "type", "values"))]}
        head = {}
        for j, name in enumerate(grid[0]):
            f = _field(name, LONG)
            if f and f not in head:
                head[f] = j
        if "label" in head and len(head) >= 2 and ({"type", "values", "group"} & set(head)):
            get = lambda row, f: (row[head[f]] if f in head and head[f] < len(row) else "")  # noqa: E731
            entries = [{"position": None, **{f: get(row, f) for f in ("label", "group", "type", "values", "wording",
                                                                       "description")}}
                       for row in grid[1:] if get(row, "label")]
            return {"sheet": sheet, "layout": "one row per column", "fields": sorted(head, key=head.get),
                    "entries": entries}
    return None


def match(dictionary: dict, raw_headers: list[str]) -> dict:
    """Pair entries with data columns: {pairs [(entry, column index)], label_mismatch [(entry, header)],
    no_entry [(index, header)], no_column [entry]}. Under-the-columns entries pair by position (a label that
    differs from the header is reported); one-row-per-column entries pair by name, repeats in order."""
    pairs, mismatch, no_column = [], [], []
    taken: set[int] = set()
    if dictionary["layout"] == "under the columns":
        for e in dictionary["entries"]:
            j = e["position"]
            header = raw_headers[j] if j < len(raw_headers) else ""
            if not header:
                no_column.append(e)
                continue
            pairs.append((e, j))
            taken.add(j)
            if e["label"] and _norm(e["label"]) != _norm(header):
                mismatch.append((e, header))
    else:
        by_name: dict[str, list[int]] = {}
        for j, h in enumerate(raw_headers):
            if h:
                by_name.setdefault(_norm(h), []).append(j)
        for e in dictionary["entries"]:
            free = [j for j in by_name.get(_norm(e["label"]), []) if j not in taken]
            if free:
                pairs.append((e, free[0]))
                taken.add(free[0])
            else:
                no_column.append(e)
    no_entry = [(j, h) for j, h in enumerate(raw_headers) if h and j not in taken]
    return {"pairs": pairs, "label_mismatch": mismatch, "no_entry": no_entry, "no_column": no_column}


def codes(values_text: str) -> dict[str, str]:
    """'1 = strongly agree, 2 = agree' -> {'1': 'strongly agree', '2': 'agree'}."""
    return {_num(c): lab.strip() for c, lab in CODES.findall(values_text or "")}


def _num(text: str) -> str:
    try:
        x = float(text)
        return str(int(x)) if x == int(x) else str(x)
    except ValueError:
        return str(text).strip()


def is_ignored(e: dict) -> bool:
    return bool(IGNORE.match(e.get("type") or "") or IGNORE.match(e.get("group") or ""))


def is_text(e: dict) -> bool:
    return bool(TEXT_TYPES.search(e.get("type") or "")) or _norm(e.get("group")) == "text"


def is_derived(e: dict, formula: str = "") -> bool:
    return bool(formula) or bool(DERIVED.search(e.get("type") or "") and not SCALE_TYPES.search(e.get("type") or ""))


def formulas(filename: str, data: bytes, sheet: str) -> dict:
    """Spreadsheet formulas in the data sheet: {by_column {index: formula in the first data row},
    summary_rows [spreadsheet row numbers whose formulas total a column]}. Empty for CSV files."""
    if not filename.lower().endswith((".xlsx", ".xlsm")):
        return {"by_column": {}, "summary_rows": []}
    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(data), read_only=True)[sheet]
    by_column, summary = {}, []
    for r, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        for j, v in enumerate(row):
            if isinstance(v, str) and v.startswith("="):
                refs = FORMULA_CELL.findall(v)
                # a range down a column (E2:E401) or a cell in another row (=E403/343): a summary, not a person
                if any(int(r1) != r or (r2 and int(r2) != r) for _, r1, _, r2 in refs):
                    summary.append(r)
                    break
                by_column.setdefault(j, (r, v))
    return {"by_column": {j: f for j, (_, f) in by_column.items()}, "summary_rows": sorted(set(summary)),
            "formula_rows": {j: r for j, (r, _) in by_column.items()}}


def formula_columns(formula: str, row: int) -> list[int]:
    """The column indexes a one-row formula uses: =SUM(AQ2,AR2) or =AVERAGE(BC2:BD2)."""
    from openpyxl.utils import column_index_from_string as ci
    out = []
    for a, r1, b, r2 in FORMULA_CELL.findall(formula):
        if int(r1) != row:
            continue
        start = ci(a) - 1
        end = ci(b) - 1 if b else start
        out += list(range(start, end + 1))
    return list(dict.fromkeys(out))


def _named_columns(text: str, headers: list[str]) -> tuple[list[str], int | None]:
    """Columns a description names (in parentheses or after a colon), and a stated item count ('21 items')."""
    count = re.search(r"\b(\d+)\s+items?\b", text or "", re.I)
    inside = re.findall(r"\(([^()]*)\)", text or "") or re.findall(r":\s*(.+)$", text or "")
    names = []
    for chunk in inside:
        names += [p.strip() for p in re.split(r",|\band\b", chunk) if p.strip()]
    return names, int(count.group(1)) if count else None


def _present(name: str, headers: list[str]) -> bool:
    """A header named, or abbreviated by its start ('CN1' for 'CN1 Oneness', 'NR13' for 'NR_13.AffectEnvir')."""
    n = re.sub(r"[^a-z0-9]", "", name.lower())
    return bool(n) and any(n == re.sub(r"[^a-z0-9]", "", h.lower()) or (len(n) >= 3 and re.sub(
        r"[^a-z0-9]", "", h.lower()).startswith(n)) for h in headers if h)


def check(filename: str, data: bytes, sheet: str, dictionary: dict) -> list[dict]:
    """What to fix or check, as [{level ('fix' or 'check'), column, message}], most important first."""
    grids = read_grids(filename, data)
    grid = grids[sheet]
    raw_headers = grid[0] if grid else []
    body = grid[1:]
    m = match(dictionary, raw_headers)
    f = formulas(filename, data, sheet)
    out: list[dict] = []
    add = lambda level, column, message: out.append({"level": level, "column": column, "message": message})  # noqa: E731
    from oem.published import column_letter

    def where(j):
        return f"{column_letter(j)} ({raw_headers[j]})" if j < len(raw_headers) and raw_headers[j] else column_letter(j)

    # 1. the dictionary and the data line up
    if len(m["label_mismatch"]) > 5:  # columns moved, added, or deleted in the data but not in the dictionary
        e, header = m["label_mismatch"][0]
        add("fix", where(e["position"]) + " onward", f"{len(m['label_mismatch'])} labels don't match the header above "
            f"them, starting here: the dictionary says “{e['label']}”, the data says “{header}”. Columns were "
            "probably moved, added, or deleted in the data but not in the dictionary: line the dictionary up again.")
    else:
        for e, header in m["label_mismatch"]:
            add("fix", where(e["position"]), f"The dictionary's label is “{e['label']}” but the data's header is "
                f"“{header}”. Copy the header exactly, so the dictionary matches its column.")
    for j, h in m["no_entry"]:
        add("fix", where(j), "This column has no entry in the dictionary.")
    for e in m["no_column"][:5]:
        add("fix", e["label"] or "", "This dictionary entry has no column in the data (renamed or deleted?).")
    # 2. rows
    for r in f["summary_rows"]:
        add("fix", f"row {r}", "This row totals or averages columns (a formula such as =SUM(E2:E401)). Keep only "
            "participants' rows in the shared data; put summaries on another sheet.")
    id_entry = next(((e, j) for e, j in m["pairs"] if ID_TYPES.search(e["type"] or "") or _norm(e["group"]) == "id"),
                    None)
    id_col = id_entry[1] if id_entry else 0
    for i, row in enumerate(body, start=2):
        cells = [c for k, c in enumerate(row) if k != id_col]
        has_id = id_col < len(row) and row[id_col]
        if has_id and not any(cells):
            add("check", f"row {i}", f"ID {row[id_col]} has no answers. Delete the row, or say in the dictionary what "
                "an ID without answers means.")
        elif not has_id and any(cells) and i not in f["summary_rows"]:
            add("fix", f"row {i}", "This row has no ID but has something in it"
                + (" (a leftover formula?)" if any(c.startswith("=") for c in cells) else "") + ". Delete it, or give "
                "it an ID.")
    # 3. each column against its entry
    for e, j in m["pairs"]:
        col = [row[j] if j < len(row) else "" for row in body if id_col < len(row) and row[id_col]]
        filled = [c for c in col if c]
        blanks = len(col) - len(filled)
        formula = f["by_column"].get(j, "")
        typ, vals = e["type"] or "", e["values"] or ""
        if is_ignored(e):
            continue
        if not typ and _norm(e["group"]) != "id":
            add("fix", where(j), "Add a Type (number, text, 0/1, Likert, ID, a score, or ignore).")
        known = codes(vals)
        if formula:
            used = [raw_headers[k] for k in formula_columns(formula, f["formula_rows"].get(j, 2)) if k < len(raw_headers)]
            text = " ".join(x for x in (typ, vals, e["description"]) if x)
            named, count = _named_columns(text, raw_headers)
            if not named and count is None:
                add("fix", where(j), f"This column is a formula ({formula[:60]}). Say how it is calculated and which "
                    f"columns it uses: {', '.join(used[:8])}{' …' if len(used) > 8 else ''}.")
            if count is not None and count != len(used):
                add("fix", where(j), f"The dictionary says {count} items, but the formula uses {len(used)} columns.")
            not_columns = [n for n in named if not _present(n, raw_headers)
                           and not re.search(r"\d+\s*[–-]", n) and not re.search(r"\bthrough\b", n)]
            if not_columns:
                add("fix", where(j), f"The description names {', '.join('“' + n + '”' for n in not_columns)}, which "
                    f"isn't a column. The formula uses: {', '.join(used)}.")
            if named and not count and len(named) >= 2:
                missing = [u for u in used if not any(_present(n, [u]) for n in named)]
                if missing:
                    add("fix", where(j), f"The formula also uses {', '.join(missing)}, which the description doesn't "
                        "name.")
            continue
        if is_text(e):
            if blanks and not re.search(r"blank|missing|empty|none", vals, re.I) and vals:
                add("check", where(j), BLANKS)
            continue
        if NUMBER_TYPES.search(typ) and not known:
            words = [c for c in filled if not re.fullmatch(r"-?\d+(\.\d+)?", c)]
            if words:
                add("fix", where(j), f"Type is a number, but {len(words)} answer(s) are text, for example "
                    + ", ".join(f"“{w[:30]}”" for w in words[:3]) + ". Call it text, or add a cleaned number column.")
        if BINARY_TYPES.match(typ):
            known = known or {"0": "", "1": ""}
            if "1" in known and "0" not in known and "0" in {_num(c) for c in filled}:
                add("fix", where(j), "The data use 0, but Values doesn't say what 0 means (for example, "
                    "“1 = selected; 0 = not selected”).")
                known["0"] = ""
        if known:
            odd = Counter(c for c in filled if _num(c) not in known)
            if odd and BINARY_TYPES.match(typ) and sum(1 for v in odd if not re.fullmatch(r"-?[\d.]+", v)) >= 3:
                add("fix", where(j), "Type is 0/1, but this column holds written answers, for example "
                    + ", ".join(f"“{v[:30]}”" for v, _ in odd.most_common(3)) + ". Call it text.")
            elif odd:
                add("fix", where(j), "Values not described: " + ", ".join(f"“{v}” ({n})" for v, n in odd.most_common(4))
                    + ".")
        elif SCALE_TYPES.search(typ) and not vals:
            add("fix", where(j), "Say what each number means, for example “1 = strongly agree … 4 = strongly disagree”.")
        if blanks and not re.search(r"blank|missing|empty|skip", vals, re.I):
            add("check", where(j), BLANKS)
        if not vals and not NUMBER_TYPES.search(typ) and not ID_TYPES.search(typ):
            add("check", where(j), "Add Values: what each code means.")
    return _merge(out)


BLANKS = ("Some cells are blank: say what a blank means in Values (for example, “blank = did not answer” or "
          "“blank = not selected”).")


def _merge(findings: list[dict]) -> list[dict]:
    """One line for the same message over many columns."""
    by_msg: dict[tuple, list[str]] = {}
    for x in findings:
        by_msg.setdefault((x["level"], x["message"]), []).append(x["column"])
    out = [{"level": level, "column": ", ".join(c for c in cols if c), "message": message, "count": len(cols)}
           for (level, message), cols in by_msg.items()]
    return sorted(out, key=lambda x: x["level"] != "fix")


def ignored_headers(dictionary: dict, raw_headers: list[str]) -> list[str]:
    return [raw_headers[j] for e, j in match(dictionary, raw_headers)["pairs"] if is_ignored(e)]


DEMOGRAPHIC = re.compile(r"\b(gender|sex|race|ethnicity|age|years|year in school|class standing|major|college|"
                         r"education level|income|first[- ]generation)\b", re.I)


def to_questions(dictionary: dict, raw_headers: list[str], formula_by_column: dict | None = None,
                 present: set[str] | None = None) -> list[dict]:
    """The dictionary as questions like guided.read_qsf returns, so each Variable group becomes a card: checklists are
    one select-all question; scales one matrix; text columns their own question; scores calculated fields; ignored
    columns ``type="ignore"``."""
    from oem.published import unique_headers
    names = dict(zip([j for j, h in enumerate(raw_headers) if h], unique_headers([h for h in raw_headers if h])))
    formula_by_column = formula_by_column or {}
    groups: dict[tuple, dict] = {}
    out = []
    for e, j in match(dictionary, raw_headers)["pairs"]:
        header = names.get(j)
        if not header or (present is not None and header not in present):
            continue
        text = e.get("wording") or (e["label"] if _norm(e["label"]) != _norm(header) else header)
        if ID_TYPES.search(e["type"] or "") or _norm(e["group"]) == "id":
            out.append({"id": f"dd_id_{j}", "tag": header, "type": "id", "text": text, "block": "", "choices": [],
                        "statements": [], "selector": "", "columns": [(header, text)]})
            continue
        if DEMOGRAPHIC.search(e["group"] or "") and not is_derived(e, formula_by_column.get(j, "")):
            out.append({"id": f"dd_demo_{j}", "tag": header, "type": "demographic", "text": text, "block": "",
                        "choices": [], "statements": [], "selector": "", "columns": [(header, text)]})
            continue
        if is_ignored(e):
            out.append({"id": f"dd_ignore_{j}", "tag": header, "type": "ignore", "text": text, "block": "",
                        "choices": [], "statements": [], "selector": "", "columns": [(header, text)]})
            continue
        formula = formula_by_column.get(j, "")
        if is_derived(e, formula):
            calc = " ".join(x for x in (e["type"], e["description"]) if x and not re.fullmatch(r"numerical|number", x, re.I))
            out.append({"id": f"dd_score_{j}", "tag": header, "type": "calc", "calculation": calc or formula,
                        "text": text, "block": e["group"], "choices": [], "statements": [], "selector": "",
                        "columns": [(header, text)]})
            continue
        group = e["group"] if _norm(e["group"]) not in ("", "text") else header
        kind = ("TE" if is_text(e) else "MAVR" if BINARY_TYPES.match(e["type"] or "") else
                "NUM" if NUMBER_TYPES.search(e["type"] or "") or NUMBER_TYPES.search(e["group"] or "") else "Matrix")
        if kind == "NUM" and _norm(e["group"]) in ("years", "hours", "number", "count", ""):
            group = header
        key = (group, kind, e["values"] if kind == "Matrix" else "")
        if kind == "TE" and group != header:  # a write-in answer within a group: its own question
            text = f"{group}: {text}"
            group = text
            key = (group, kind, "")
        q = groups.get(key)
        if q is None:
            choices = [(c, lab) for c, lab in codes(e["values"]).items()]
            if kind == "MAVR":
                choices = [(0, "Not selected"), (1, "Selected")]
            elif kind in ("TE", "NUM"):
                choices = []
            q = {"id": f"dd_{len(groups) + 1}", "tag": group, "type": "TE" if kind == "TE" else "Matrix" if kind ==
                 "Matrix" else "MC", "selector": "MAVR" if kind == "MAVR" else "", "text": group if kind != "TE" or
                 group != header else text, "block": group, "choices": choices, "statements": [], "columns": []}
            groups[key] = q
            out.append(q)
        q["columns"].append((header, text))
        if kind in ("Matrix", "MAVR"):
            q["statements"].append((header, text))
    return out


def starter(filename: str, data: bytes, sheet: str) -> bytes:
    """The workbook with a 'Data Dictionary' sheet started under the columns: Label filled in from the headers, Type
    and Values guessed from the data, Variable left for the researcher."""
    import openpyxl
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Font, PatternFill
    grids = read_grids(filename, data)
    grid = grids[sheet]
    headers, body = (grid[0] if grid else []), grid[1:]
    f = formulas(filename, data, sheet)
    if filename.lower().endswith((".xlsx", ".xlsm")):
        wb = openpyxl.load_workbook(io.BytesIO(data))
        if "Data Dictionary" in wb.sheetnames:
            del wb["Data Dictionary"]
    else:
        wb = openpyxl.Workbook()
        ws0 = wb.active
        ws0.title = "Data"
        for row in grid:
            ws0.append(row)
    ws = wb.create_sheet("Data Dictionary")
    notes = {"Label": "The column's header, exactly as in the data.",
             "Variable": "The measure or group the column belongs to: the same name for every column in the group.",
             "Type": "number, text, 0/1, Likert, ID, a score (say how it is calculated), or ignore (left out of the "
                     "shared data).",
             "Values": "What each code means, and what a blank means: 1 = strongly agree … 4 = strongly disagree; "
                       "blank = did not answer."}
    for i, (name, note) in enumerate(notes.items(), start=1):
        c = ws.cell(i, 1, name)
        c.font = Font(bold=True)
        c.comment = Comment(note, "HuMeta")
    for j, h in enumerate(headers):
        if not h:
            continue
        col = [row[j] if j < len(row) else "" for row in body]
        filled = [c for c in col if c]
        nums = {c for c in filled if re.fullmatch(r"-?\d+(\.\d+)?", c)}
        formula = f["by_column"].get(j)
        if formula:
            typ, vals = f"✏️ score: how is it calculated? (formula {formula[:40]})", "numerical"
        elif not filled:
            typ, vals = "✏️", ""
        elif nums == set(filled) and set(map(_num, nums)) <= {"0", "1"}:
            typ = "0/1"
            vals = "1 = selected; " + ("0 = not selected" if "0" in map(_num, nums) else "blank = not selected")
        elif nums == set(filled) and len(set(nums)) <= 7 and all(float(x) == int(float(x)) for x in nums):
            lo, hi = min(int(float(x)) for x in nums), max(int(float(x)) for x in nums)
            typ, vals = "✏️ Likert or rating?", f"{lo} = ✏️ … {hi} = ✏️"
        elif len(nums) >= len(filled) * 0.9:
            typ, vals = "number", ""
        else:
            typ, vals = "text", ""
        if len(filled) < len(col) and filled and "blank" not in vals:
            vals = (vals + "; " if vals else "") + "blank = ✏️"
        for i, v in enumerate((h, "", typ, vals), start=1):
            c = ws.cell(i, j + 2, v)
            c.alignment = Alignment(wrap_text=True, vertical="top")
            if "✏️" in v or (i == 2):
                c.fill = PatternFill("solid", fgColor="FFF4CC")
        ws.column_dimensions[openpyxl.utils.get_column_letter(j + 2)].width = 22
    ws.column_dimensions["A"].width = 12
    ws.freeze_panes = "B2"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
