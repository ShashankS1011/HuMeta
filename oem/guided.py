# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Module 7's guided questions: read the instrument, show what it found one group at a time, and ask about each.

The researcher uploads the data and the instrument (best: a Qualtrics survey export, .qsf; also a PDF, Word, or text
survey, protocol, or coding scheme). HuMeta groups the instrument's questions with the data columns that hold their
answers (:func:`build_cards`), and Module 7 asks, for each group: do these belong together, what do they measure
(construct and definition), where did they come from (this study, or a published instrument and its reference), are
these the answer choices, and is there an overall score (how it is determined, and which column holds it). The
columns that are not answers to a measure (participant ID, demographics, survey metadata) are answered in one table.

:func:`to_template` turns the answers into the same measures template a researcher could fill in by hand, so the rest
of Module 7 is unchanged, and the template can be downloaded as a record and uploaded again later. No Streamlit here.
"""

from __future__ import annotations

import html
import json
import re

from oem import measures_template as MT
from oem import naming

#: Qualtrics columns that describe the response, not the participant's answers: what each is, and why
QUALTRICS_META = {
    "responseid": ("Participant ID", ""),
    "startdate": ("Leave out", "survey metadata"), "enddate": ("Leave out", "survey metadata"),
    "status": ("Leave out", "survey metadata"), "progress": ("Leave out", "survey metadata"),
    "duration (in seconds)": ("Leave out", "survey metadata"), "finished": ("Leave out", "survey metadata"),
    "recordeddate": ("Leave out", "survey metadata"), "distributionchannel": ("Leave out", "survey metadata"),
    "userlanguage": ("Leave out", "survey metadata"),
    "ipaddress": ("Leave out", "identifies people"), "locationlatitude": ("Leave out", "identifies people"),
    "locationlongitude": ("Leave out", "identifies people"), "recipientlastname": ("Leave out", "identifies people"),
    "recipientfirstname": ("Leave out", "identifies people"), "recipientemail": ("Leave out", "identifies people"),
    "externalreference": ("Leave out", "may identify people"),
}
SOURCES = {"own": "Our team wrote them", "published": "A published instrument", "adapted": "Adapted from a published one"}
GROUP_KINDS = ["Item", "Code", "Rubric criterion", "Open response"]
LEFTOVER_KINDS = ["Participant ID", "Demographic", "Other", "Leave out", "Score", "Theme"]


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", html.unescape(str(text or "")))
    return re.sub(r"\s+", " ", text).strip()


# ------------------------------------------------------------------ Qualtrics .qsf
def read_qsf(data: bytes) -> list[dict]:
    """The questions in a Qualtrics survey export, in survey order.

    Each: {id, tag (its data export tag), type, selector, text, block, choices [(code, label)], statements
    [(column suffix, text)], columns [(column name, item text)]}. Raises ValueError for a file that isn't a .qsf."""
    try:
        survey = json.loads(data.decode("utf-8-sig"))
        elements = survey["SurveyElements"]
    except Exception as error:  # noqa: BLE001
        raise ValueError("That isn't a Qualtrics survey file (.qsf). In Qualtrics: Tools → Import/Export → "
                         "Export Survey.") from error
    questions, order, block_of = {}, [], {}
    for el in elements:
        if el.get("Element") == "BL":
            payload = el.get("Payload") or []
            blocks = payload.values() if isinstance(payload, dict) else payload
            for b in blocks:
                for item in b.get("BlockElements") or []:
                    if item.get("Type") == "Question":
                        order.append(item["QuestionID"])
                        block_of[item["QuestionID"]] = b.get("Description") or ""
        elif el.get("Element") == "SQ":
            questions[el["PrimaryAttribute"]] = el.get("Payload") or {}
    out = []
    for qid in order or list(questions):
        p = questions.get(qid)
        if not p or p.get("QuestionType") in ("DB", "Timing", "Meta"):
            continue  # descriptive text, timers, browser metadata
        tag = p.get("DataExportTag") or qid
        recode = p.get("RecodeValues") or {}
        def coded(choices):
            return [(int(recode.get(k, k)) if str(recode.get(k, k)).lstrip("-").isdigit() else k,
                     _clean(v.get("Display"))) for k, v in sorted((choices or {}).items(), key=lambda kv: _order(
                         p, kv[0]))]
        qtype, selector = p.get("QuestionType"), p.get("Selector", "")
        text = _clean(p.get("QuestionText"))
        q = {"id": qid, "tag": tag, "type": qtype, "selector": selector, "text": text, "block": block_of.get(qid, ""),
             "choices": [], "statements": [], "columns": []}
        if qtype == "Matrix":
            q["statements"] = [(str(k), _clean(v.get("Display"))) for k, v in sorted(
                (p.get("Choices") or {}).items(), key=lambda kv: _order(p, kv[0]))]
            answers = p.get("Answers") or {}
            arecode = p.get("RecodeValues") or {}
            q["choices"] = [(int(arecode.get(k, k)) if str(arecode.get(k, k)).lstrip("-").isdigit() else k,
                             _clean(v.get("Display"))) for k, v in sorted(answers.items(), key=lambda kv: int(kv[0])
                                                                           if str(kv[0]).isdigit() else 0)]
            tags = p.get("ChoiceDataExportTags") or {}
            q["columns"] = [(tags.get(k) or f"{tag}_{k}", t) for k, t in q["statements"]]
        elif qtype == "MC" and selector in ("MAVR", "MAHR", "MACOL", "MSB"):  # select all that apply
            q["choices"] = [(0, "Not selected"), (1, "Selected")]
            q["statements"] = [(str(k), _clean(v.get("Display"))) for k, v in sorted(
                (p.get("Choices") or {}).items(), key=lambda kv: _order(p, kv[0]))]
            q["columns"] = [(f"{tag}_{k}", f"{text} [{t}]") for k, t in q["statements"]]
        elif qtype == "MC":
            q["choices"] = coded(p.get("Choices"))
            q["columns"] = [(tag, text)]
        else:  # text entry, slider, rank, ...: one column per part
            parts = p.get("Choices") or {}
            q["columns"] = [(tag, text)] if qtype == "TE" or not parts else [
                (f"{tag}_{k}", f"{text} [{_clean(v.get('Display'))}]") for k, v in parts.items()]
        out.append(q)
    return out


def _order(payload: dict, key) -> int:
    order = [str(x) for x in payload.get("ChoiceOrder") or []]
    return order.index(str(key)) if str(key) in order else (int(key) if str(key).isdigit() else 0)


def options_text(choices: list[tuple]) -> str:
    return "; ".join(f"{c} = {label}" for c, label in choices if str(c).lstrip("-").isdigit())


# ------------------------------------------------------------------ the cards
# Columns a data dictionary marks: (kind in "The other columns", why).
MARKED = {"ignore": ("Leave out", "ignore, in your data dictionary"), "id": ("Participant ID", ""),
          "demographic": ("Demographic", "")}


def build_cards(rows: list[dict], questions: list[dict] | None = None, question_text: dict | None = None,
                observed: dict | None = None, aliases: dict[str, str] | None = None) -> tuple[list[dict], list[dict]]:
    """(cards, leftovers). A card is a group of data columns that answer one measure's questions:
    {id, title, stem, block, kind, options, columns [{header, letter, text}]}. Leftovers are the other columns:
    {header, letter, kind, why}.

    With a Qualtrics survey, each matrix is a card, a select-all question is a card, and single-choice questions in
    one block that share their answer choices are one card. Without one, cards are HuMeta's own groups of columns
    (by header and values), with wording from the paper, survey, or a Qualtrics export's question row."""
    question_text, observed = question_text or {}, observed or {}
    aliases = {k.lower(): v for k, v in (aliases or {}).items()}
    letter = {r["original"]: r["column"] for r in rows}
    # each expected column name -> the data columns that hold it (several when it was asked at several time points)
    by_base: dict[str, list[str]] = {}
    for r in rows:
        base, tp = split_timepoint(r["original"])
        by_base.setdefault(r["original"].lower(), []).append(r["original"])
        if tp:
            by_base.setdefault(base.lower(), []).append(r["original"])
    used: set[str] = set()
    cards: list[dict] = []
    calculated: dict[str, str] = {}
    marked: dict[str, str] = {}
    # the participant ID, standard demographics (age, race and ethnicity, ...), and survey metadata aren't measures
    not_questions = {r["original"] for r in rows if r.get("standard")} | {
        r["original"] for r in rows if r["original"].strip().lower() in QUALTRICS_META | {"record_id": None}}
    if questions:
        pending: dict | None = None
        for q in questions:
            found = []
            for c, t in q["columns"]:
                headers = by_base.get(c.lower()) or ([aliases[c.lower()]] if c.lower() in aliases else [])
                found += [(h, t) for h in dict.fromkeys(headers) if h not in used
                          and (h not in not_questions or q.get("type") in MARKED)]
            cols = found
            if q.get("type") == "calc":  # a calculated field (REDCap): a score, not a question
                for h, _ in cols:
                    calculated[h] = q.get("calculation", "")
                continue
            if q.get("type") in MARKED:  # from a data dictionary: left out, the participant ID, or a demographic
                for h, _ in cols:
                    marked[h] = q["type"]
                used.update(h for h, _ in cols)
                continue
            if not cols:
                continue
            kind = "Open response" if q["type"] == "TE" else "Item"
            card = {"id": q["id"], "title": q["text"][:90] or q["tag"], "stem": q["text"] if q["statements"] else "",
                    "block": q["block"], "kind": kind, "options": options_text(q["choices"]),
                    "columns": [{"header": h, "letter": letter[h], "text": t, "timepoint": split_timepoint(h)[1]}
                                for h, t in cols]}
            single = q["type"] == "MC" and not q["statements"]
            if single and pending and pending["block"] == q["block"] and pending["options"] == card["options"] \
                    and pending.get("_single"):
                pending["columns"] += card["columns"]
                pending["title"] = pending["block"] or pending["title"]
            else:
                if single:
                    card["_single"] = True
                cards.append(card)
                pending = card
            used.update(h for h, _ in cols)
    else:
        groups: dict[str, list[dict]] = {}
        for r in rows:
            g = r.get("construct") or ""
            if r.get("include") and g and g not in MT.NOT_MEASURES:
                groups.setdefault(g, []).append(r)
        for i, (g, members) in enumerate(groups.items(), 1):
            first = members[0]
            kind = ("Open response" if first.get("kind") == "text" else
                    "Code" if first.get("kind") == "binary" and not first.get("group_question") else "Item")
            options = MT._options_text(first, observed.get(first["original"]))
            cards.append({"id": f"g{i}", "title": first.get("group_question") or (
                f"Columns {first['column']}–{members[-1]['column']}: {first['original']} … {members[-1]['original']}"
                if len(members) > 1 else f"Column {first['column']}: {first['original']}"),
                "stem": first.get("group_question", ""), "block": "", "kind": kind, "options": options,
                "columns": [{"header": r["original"], "letter": r["column"], "timepoint": split_timepoint(r["original"])[1],
                             "text": question_text.get(r["original"]) or re.sub(r"\s*\[[^\]]*\]$", "", r.get("item_text") or "")}
                            for r in members]})
            used.update(r["original"] for r in members)
    for c in cards:
        c.pop("_single", None)
    leftovers = []
    for r in rows:
        if r["original"] in marked:
            kind, why = MARKED[marked[r["original"]]]
            leftovers.append({"header": r["original"], "letter": r["column"], "kind": kind, "why": why})
            continue
        if r["original"] in used:
            continue
        meta = QUALTRICS_META.get(r["original"].strip().lower())
        if r["original"] in calculated:
            leftovers.append({"header": r["original"], "letter": r["column"], "kind": "Score",
                              "why": "calculated field", "calculation": calculated[r["original"]]})
            continue
        kind, why = meta if meta else (
            ("Participant ID", "") if r.get("standard") == "participant_id" else
            ("Demographic", "") if r.get("standard") or r.get("construct") in MT.DEMOGRAPHIC_GROUPS else
            ("Score", "looks like a calculated score") if r.get("construct") == "Derived scores" else
            ("Leave out", "not shared") if not r.get("include") else ("Other", ""))
        leftovers.append({"header": r["original"], "letter": r["column"], "kind": kind, "why": why})
    return cards, leftovers


def score_candidates(leftovers: list[dict]) -> list[str]:
    """Columns that may hold a measure's score: those HuMeta thinks are calculated, then any 'other' column."""
    first = [x["header"] for x in leftovers if x["kind"] == "Score"]
    return first + [x["header"] for x in leftovers if x["kind"] == "Other"]


# ------------------------------------------------------------------ answers -> template
def card_problems(card: dict, a: dict) -> list[str]:
    """What is missing from one card's answers."""
    where = f"“{card['title'][:60]}”"
    out = []
    if not a.get("keep"):
        return out  # every column moved out of this group
    if not (a.get("construct") or "").strip():
        out.append(f"{where}: say what these measure (the construct).")
    if not (a.get("definition") or "").strip():
        out.append(f"{where}: give the construct a one-sentence definition.")
    if a.get("source") in ("published", "adapted") and not (a.get("reference") or "").strip():
        out.append(f"{where}: give the published instrument's DOI or citation.")
    if a.get("kind") in MT.OPTION_KINDS:
        options = a.get("options") or ""
        if not options.strip():
            out.append(f"{where}: give the answer choices (code = label; code = label).")
        elif MT.unlabelled_options(options):
            out.append(f"{where}: add labels to the answer choices.")
    if not a.get("score"):
        out.append(f"{where}: say whether there is an overall score (or choose No overall score).")
    elif a["score"] in MT.NEEDS_DETAILS and not (a.get("score_details") or "").strip():
        out.append(f"{where}: say how the {a['score'].lower()} is determined.")
    return out


def measure_name(card: dict, a: dict) -> str:
    return (a.get("measure") or "").strip() or (a.get("construct") or "").strip() or card["title"]


def to_template(cards: list[dict], answers: dict[str, dict], leftovers: list[dict], leftover_answers: dict[str, str],
                method: str, file_timepoint: str = "") -> dict:
    """The answers as a measures template ({constructs, measures, columns}), as :func:`MT.read_template` returns."""
    labels = dict(MT.METHODS)
    constructs: dict[str, str] = {}
    measures: dict[str, dict] = {}
    columns: list[dict] = []
    scored: dict[str, tuple[str, str]] = {}
    moved_out: list[dict] = []
    for card in cards:
        a = answers.get(card["id"]) or {}
        keep = set(a.get("keep") or [])
        if not keep:
            moved_out += card["columns"]
            continue
        construct, name = a["construct"].strip(), measure_name(card, a)
        constructs.setdefault(construct, a.get("definition", "").strip())
        ref = MT.THIS_STUDY if a.get("source", "own") == "own" else (
            a.get("reference", "").strip() + (" (adapted)" if a.get("source") == "adapted" else ""))
        measures[name] = {"construct": construct, "definition": a.get("definition", ""),
                          "method_text": labels.get(method, ""), "method": method, "reference": ref, "options": "",
                          "score": a.get("score", ""), "score_details": a.get("score_details", ""),
                          "score_column": a.get("score_column", "")}
        if a.get("score_column"):
            scored[a["score_column"]] = (name, a.get("score", ""))
        numbers: dict[str, int] = {}
        for col in card["columns"]:
            if col["header"] not in keep:
                moved_out.append(col)
                continue
            base = split_timepoint(col["header"])[0] if col.get("timepoint") else col["header"]
            numbers.setdefault(base.lower(), len(numbers) + 1)  # the same item at each time point keeps its number
            columns.append({"column": col["letter"], "header": col["header"], "kind": a.get("kind", "Item"),
                            "measure": name, "number": str(numbers[base.lower()]), "wording": col["text"] or base,
                            "options": a.get("options", "") if a.get("kind") in MT.OPTION_KINDS else "",
                            "calculation": "", "timepoint": col.get("timepoint") or file_timepoint,
                            "recode": (a.get("recode") or {}).get(col["header"]) if a.get("use_recode") else None})
    for x in leftovers + [{"header": c["header"], "letter": c["letter"], "kind": "Other"} for c in moved_out]:
        h = x["header"]
        if h in scored:
            name, method_ = scored[h]
            columns.append({"column": x["letter"], "header": h, "kind": "Score", "measure": name, "number": "",
                            "wording": "", "options": "", "calculation": f"The measure score ({method_})."})
            continue
        kind = leftover_answers.get(h, x["kind"])
        calc = x.get("calculation") or ("Calculated (see the README)." if kind in MT.DERIVED_KINDS else "")
        columns.append({"column": x["letter"], "header": h, "kind": kind, "measure": "", "number": "", "wording": "",
                        "options": "", "calculation": calc if kind in MT.DERIVED_KINDS else "", "timepoint": ""})
    order = {c["header"]: i for i, c in enumerate(sorted(columns, key=lambda c: (_letter_n(c["column"]))))}
    columns.sort(key=lambda c: order[c["header"]])
    return {"constructs": constructs, "measures": measures, "columns": columns}


def _letter_n(letters: str) -> int:
    n = 0
    for ch in letters or "":
        n = n * 26 + ord(ch) - 64
    return n


def template_workbook(template: dict, rows: list[dict], observed: dict | None = None) -> bytes:
    """The answers as a filled measures template (.xlsx), to keep, share, edit offline, or upload again."""
    import io

    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(MT.make_template(rows, observed=observed or {})))
    ms = wb[MT.MEASURES_SHEET]
    ms.delete_rows(2, ms.max_row)
    for name, m in template["measures"].items():
        ms.append([m["construct"], template["constructs"].get(m["construct"], ""), name, m.get("method_text", ""),
                   m["reference"], m.get("score", ""), m.get("score_details", ""), m.get("score_column", "")])
    by_header = {c["header"]: c for c in template["columns"]}
    for row in wb[MT.ITEMS_SHEET].iter_rows(min_row=2):
        c = by_header.get(row[2].value)
        if c:
            row[1].value, row[3].value, row[5].value = c["kind"], c["measure"], c["number"]
            row[6].value, row[7].value, row[8].value = c["wording"], c["options"], c["calculation"]
            row[9].value = c.get("timepoint") or None
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def summary_markdown(template: dict) -> str:
    """The answers as a tree: construct → measure (reference, score) → its columns and answer choices."""
    lines = []
    by_measure: dict[str, list[dict]] = {}
    for c in template["columns"]:
        if c["measure"]:
            by_measure.setdefault(c["measure"], []).append(c)
    for construct, definition in template["constructs"].items():
        lines.append(f"**{construct}** — {definition or '*no definition yet*'}")
        for name, m in template["measures"].items():
            if m["construct"] != construct:
                continue
            score = m.get("score") or "score not given"
            sc = f" → `{m['score_column']}`" if m.get("score_column") else ""
            lines.append(f"- **{name}** · {m['reference'] or 'no reference'} · {score}{sc}"
                         + (f": {m['score_details']}" if m.get("score_details") else ""))
            items = [c for c in by_measure.get(name, []) if c["kind"] not in MT.DERIVED_KINDS]
            if items:
                cols = ", ".join(f"`{c['header']}`" for c in items[:8]) + (" …" if len(items) > 8 else "")
                opts = items[0]["options"]
                lines.append(f"    - {len(items)} {items[0]['kind'].lower()}{'s' if len(items) != 1 else ''}: {cols}"
                             + (f" · answers: {opts}" if opts else ""))
    rest: dict[str, list[str]] = {}
    for c in template["columns"]:
        if not c["measure"]:
            rest.setdefault(c["kind"], []).append(c["header"])
    for kind, headers in rest.items():
        lines.append(f"**{kind}:** " + ", ".join(f"`{h}`" for h in headers[:12]) + (" …" if len(headers) > 12 else ""))
    return "\n".join(lines)


def slug(text: str) -> str:
    return naming.slugify(text, 40) or "x"


# ------------------------------------------------------------------ repeated measures (time points)
#: A time point at the start or end of a column name: LICS_1_pre, LICS_1_T2, W1_LICS_1, LICS_1_post
TIMEPOINT = re.compile(r"(?:^(?P<pre>pre|post|mid|fu|followup|baseline|t\d|w\d|wave\d|time\d)[_.\s-]+)|"
                       r"(?:[_.\s-]+(?P<post>pre|post|mid|fu|followup|baseline|t\d|w\d|wave\d|time\d)$)", re.I)
TIMEPOINT_NAMES = {"baseline": "pre", "followup": "fu", "w1": "t1", "w2": "t2", "w3": "t3", "w4": "t4", "w5": "t5",
                   "w6": "t6", "wave1": "t1", "wave2": "t2", "wave3": "t3", "wave4": "t4", "time1": "t1", "time2": "t2",
                   "time3": "t3", "time4": "t4"}


def split_timepoint(header: str) -> tuple[str, str]:
    """('LICS_1', 'pre') from 'LICS_1_pre'; (header, '') when the name has no time point."""
    m = TIMEPOINT.search(header or "")
    if not m:
        return header, ""
    tp = (m.group("pre") or m.group("post")).lower()
    base = (header[:m.start()] + header[m.end():]).strip("_. -")
    return base, TIMEPOINT_NAMES.get(tp, tp)


def timepoints_found(rows: list[dict]) -> dict[str, list[str]]:
    """Time point -> columns, when at least two time points share the same base names."""
    by_tp: dict[str, set[str]] = {}
    for r in rows:
        base, tp = split_timepoint(r["original"])
        if tp:
            by_tp.setdefault(tp, set()).add(base.lower())
    shared = [tp for tp, bases in by_tp.items() if any(bases & other for t2, other in by_tp.items() if t2 != tp)]
    return {tp: sorted(r["original"] for r in rows if split_timepoint(r["original"])[1] == tp) for tp in shared}


# ------------------------------------------------------------------ REDCap data dictionaries
REDCAP_HEADER = "variable / field name"


def is_redcap(data: bytes) -> bool:
    return REDCAP_HEADER in data[:400].decode("utf-8-sig", errors="replace").lower()


def read_redcap(data: bytes) -> list[dict]:
    """The fields in a REDCap data dictionary (.csv), as questions like :func:`read_qsf` returns.

    Radio, dropdown, yes/no, and true/false fields with the same choices in one section become one group; checkboxes
    are one question with a column per choice (field___code); calculated fields are kept as scores with their formula;
    descriptive fields are skipped."""
    import csv as _csv
    rows = list(_csv.DictReader(io_text(data)))
    if not rows or REDCAP_HEADER not in {k.strip().lower() for k in rows[0]}:
        raise ValueError("That isn't a REDCap data dictionary (its first column should be 'Variable / Field Name').")
    get = lambda r, name: next((v for k, v in r.items() if k and k.strip().lower().startswith(name)), "") or ""  # noqa: E731
    out, section = [], ""
    for r in rows:
        var, ftype = get(r, "variable").strip(), get(r, "field type").strip().lower()
        label, choices = _clean(get(r, "field label")), get(r, "choices")
        section = _clean(get(r, "section header")) or section
        block = section or get(r, "form name")
        if not var or ftype == "descriptive":
            continue
        q = {"id": var, "tag": var, "type": "MC", "selector": "", "text": label, "block": block, "choices": [],
             "statements": [], "columns": [(var, label)]}
        if ftype in ("radio", "dropdown"):
            q["choices"] = _redcap_choices(choices)
        elif ftype == "yesno":
            q["choices"] = [(1, "Yes"), (0, "No")]
        elif ftype == "truefalse":
            q["choices"] = [(1, "True"), (0, "False")]
        elif ftype == "checkbox":
            pairs = _redcap_choices(choices)
            q.update(selector="MAVR", choices=[(0, "Not selected"), (1, "Selected")],
                     statements=[(str(c), lab) for c, lab in pairs],
                     columns=[(f"{var}___{str(c).lower()}", f"{label} [{lab}]") for c, lab in pairs])
        elif ftype == "calc":
            q.update(type="calc", calculation=choices.strip())
        elif ftype == "slider":
            q.update(type="Slider")
        else:  # text, notes, file
            q.update(type="TE")
        out.append(q)
    return out


def io_text(data: bytes):
    import io as _io
    return _io.StringIO(data.decode("utf-8-sig", errors="replace"))


def _redcap_choices(text: str) -> list[tuple]:
    out = []
    for part in (text or "").split("|"):
        if "," in part:
            code, label = part.split(",", 1)
            code = code.strip()
            out.append((int(code) if code.lstrip("-").isdigit() else code, _clean(label)))
    return out


# ------------------------------------------------------------------ what matched
def match_report(rows: list[dict], questions: list[dict], aliases: dict[str, str] | None = None) -> dict:
    """How the instrument's questions matched the data: {matched, expected, missing [(column, text)]}."""
    aliases = {k.lower(): v for k, v in (aliases or {}).items()}
    bases = {split_timepoint(r["original"])[0].lower() for r in rows} | {r["original"].lower() for r in rows}
    expected = [(c, t) for q in questions or [] if q.get("type") != "calc" for c, t in q["columns"]]
    missing = [(c, t) for c, t in expected if c.lower() not in bases and c.lower() not in aliases]
    return {"matched": len(expected) - len(missing), "expected": len(expected), "missing": missing}


# ------------------------------------------------------------------ do the answers fit the data?
def value_check(card: dict, a: dict, observed: dict) -> tuple[list[str], dict[str, dict[str, int]]]:
    """(warnings, recode) for one group: data values that aren't among the answer choices, and, when the data hold the
    choices' labels (e.g. a Qualtrics export with 'choice text'), the label -> code translation for each column."""
    points = MT.parse_options(a.get("options") or "")
    if not points or a.get("kind") not in MT.OPTION_KINDS:
        return [], {}
    codes = {str(c) for c, _ in points}
    labels = {lab.strip().lower(): c for c, lab in points}
    warnings, recode, unexpected = [], {}, {}
    for header in a.get("keep") or []:
        values = [v for v in observed.get(header) or [] if str(v).strip() != ""]
        num = lambda v: re.sub(r"\.0+$", "", str(v).strip())  # noqa: E731
        texts = [v for v in values if not re.fullmatch(r"-?\d+(\.0+)?", str(v).strip())]
        if texts and all(str(v).strip().lower() in labels for v in texts):
            recode[header] = {str(v): labels[str(v).strip().lower()] for v in texts}
            continue
        if card.get("kind") != "Open response" and a.get("kind") in ("Item", "Rubric criterion") or a.get("kind") == "Code":
            odd = sorted({num(v) for v in values if num(v) not in codes and str(v).strip().lower() not in labels})
            if odd and not (set(codes) == {"0", "1"} and set(odd) <= {""}):
                unexpected[header] = odd
    if recode:
        warnings.append(f"Your data hold the answer text (e.g. “{next(iter(next(iter(recode.values()))))}”) rather than "
                        "codes, in " + ", ".join(f"`{h}`" for h in list(recode)[:5]) + (" …" if len(recode) > 5 else "")
                        + ". HuMeta can describe them with these codes, and use the codes in the copy of your data "
                        "with HuMeta names. (In Qualtrics, export with **Use numeric values** to get codes directly.)")
    if unexpected:
        sample = "; ".join(f"`{h}`: {', '.join(v[:5])}" for h, v in list(unexpected.items())[:4])
        warnings.append(f"Some values in your data aren't among these answer choices ({sample}). Check the codes, or "
                        "whether these columns belong here.")
    return warnings, recode


# ------------------------------------------------------------------ suggestions from the Library
def library_suggestion(card: dict, lib) -> dict | None:
    """Details to offer for a group whose wording matches a Library instrument's items (or whose title names one):
    {instrument_id, measure, construct, definition, reference, construct_id}."""
    from oem import contribute
    from oem import published as PD
    rows = [{"original": c["header"], "item_text": c["text"], "include": True} for c in card["columns"]]
    matches = contribute.match_library_items(rows, lib)
    iid = contribute.instrument_for_group(rows, matches) if matches else None
    if not iid:
        iid = PD.match_instrument([card.get("title", ""), card.get("block", "")], lib)
    if not iid or iid not in lib.instruments:
        cid = PD.match_construct(card.get("title", ""), lib) or PD.match_construct(card.get("block", ""), lib)
        if not cid:
            return None
        c = lib.constructs[cid]
        return {"instrument_id": "", "measure": "", "construct": c["label"], "construct_id": cid,
                "definition": c.get("definition", ""), "reference": ""}
    inst = lib.instruments[iid]
    cid = next(iter(inst.get("construct_ids") or []), "")
    cit = inst.get("original_citation") or {}
    return {"instrument_id": iid, "measure": inst.get("name", iid), "construct_id": cid,
            "construct": lib.constructs.get(cid, {}).get("label", ""),
            "definition": lib.constructs.get(cid, {}).get("definition", ""),
            "reference": cit.get("doi") or cit.get("text", ""), "matched_items": len(matches)}


# ------------------------------------------------------------------ copy answers between groups
COPYABLE = {"source": "Where they came from (and the reference)", "options": "Answer choices",
            "kind": "Items, codes, rubric criteria, or open responses", "score": "Overall score (and how)"}


def copy_answers(answers: dict[str, dict], source_id: str, target_ids: list[str], fields: list[str]) -> None:
    """Copy chosen answers from one group to others."""
    keys = {"source": ["source", "reference"], "options": ["options"], "kind": ["kind"],
            "score": ["score", "score_details"]}
    src = answers.get(source_id) or {}
    for t in target_ids:
        a = answers.setdefault(t, {})
        for f in fields:
            for k in keys[f]:
                if k in src:
                    a[k] = src[k]


# ------------------------------------------------------------------ saving and restoring answers
ANSWERS_FORMAT = "humeta-module7-answers"


def answers_json(answers: dict, rest: dict, method: str, aliases: dict, file_timepoint: str, headers: list[str]) -> bytes:
    """Everything answered so far, to save and upload later (also onto another file with the same columns)."""
    return json.dumps({"format": ANSWERS_FORMAT, "version": 1, "method": method, "answers": answers,
                       "other_columns": rest, "aliases": aliases, "file_timepoint": file_timepoint,
                       "headers": headers}, indent=2, ensure_ascii=False).encode()


def load_answers_json(data: bytes, headers: list[str]) -> tuple[dict, list[str]]:
    """(saved, notes) from a saved answers file; notes say what didn't fit this data file."""
    try:
        saved = json.loads(data.decode("utf-8-sig"))
    except Exception as error:  # noqa: BLE001
        raise ValueError("That isn't a HuMeta answers file (.json).") from error
    if saved.get("format") != ANSWERS_FORMAT:
        raise ValueError("That isn't a HuMeta answers file (.json).")
    notes = []
    missing = sorted(set(saved.get("headers") or []) - set(headers))
    if missing:
        notes.append(f"{len(missing)} column(s) in the saved answers aren't in this data file: "
                     + ", ".join(missing[:8]) + (" …" if len(missing) > 8 else ""))
    return saved, notes
