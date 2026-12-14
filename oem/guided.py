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
def build_cards(rows: list[dict], questions: list[dict] | None = None, question_text: dict | None = None,
                observed: dict | None = None) -> tuple[list[dict], list[dict]]:
    """(cards, leftovers). A card is a group of data columns that answer one measure's questions:
    {id, title, stem, block, kind, options, columns [{header, letter, text}]}. Leftovers are the other columns:
    {header, letter, kind, why}.

    With a Qualtrics survey, each matrix is a card, a select-all question is a card, and single-choice questions in
    one block that share their answer choices are one card. Without one, cards are HuMeta's own groups of columns
    (by header and values), with wording from the paper, survey, or a Qualtrics export's question row."""
    question_text, observed = question_text or {}, observed or {}
    letter = {r["original"]: r["column"] for r in rows}
    by_lower = {r["original"].lower(): r["original"] for r in rows}
    used: set[str] = set()
    cards: list[dict] = []
    if questions:
        pending: dict | None = None
        for q in questions:
            cols = [(by_lower[c.lower()], t) for c, t in q["columns"] if c.lower() in by_lower]
            if not cols:
                continue
            kind = "Open response" if q["type"] == "TE" else "Item"
            card = {"id": q["id"], "title": q["text"][:90] or q["tag"], "stem": q["text"] if q["statements"] else "",
                    "block": q["block"], "kind": kind, "options": options_text(q["choices"]),
                    "columns": [{"header": h, "letter": letter[h], "text": t} for h, t in cols]}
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
                "columns": [{"header": r["original"], "letter": r["column"],
                             "text": question_text.get(r["original"]) or re.sub(r"\s*\[[^\]]*\]$", "", r.get("item_text") or "")}
                            for r in members]})
            used.update(r["original"] for r in members)
    for c in cards:
        c.pop("_single", None)
    leftovers = []
    for r in rows:
        if r["original"] in used:
            continue
        meta = QUALTRICS_META.get(r["original"].strip().lower())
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
                method: str) -> dict:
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
        for n, col in enumerate(card["columns"], 1):
            if col["header"] not in keep:
                moved_out.append(col)
                continue
            text = col["text"]
            columns.append({"column": col["letter"], "header": col["header"], "kind": a.get("kind", "Item"),
                            "measure": name, "number": str(n), "wording": text or col["header"],
                            "options": a.get("options", "") if a.get("kind") in MT.OPTION_KINDS else "",
                            "calculation": ""})
    for x in leftovers + [{"header": c["header"], "letter": c["letter"], "kind": "Other"} for c in moved_out]:
        h = x["header"]
        if h in scored:
            name, method_ = scored[h]
            columns.append({"column": x["letter"], "header": h, "kind": "Score", "measure": name, "number": "",
                            "wording": "", "options": "", "calculation": f"The measure score ({method_})."})
            continue
        kind = leftover_answers.get(h, x["kind"])
        columns.append({"column": x["letter"], "header": h, "kind": kind, "measure": "", "number": "", "wording": "",
                        "options": "", "calculation": "Calculated (see the README)." if kind in MT.DERIVED_KINDS else ""})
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
