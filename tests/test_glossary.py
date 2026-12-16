# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The plain-language glossary and the plain problems list."""

from oem import glossary as W
from oem import published as P


def test_every_term_has_a_word_and_an_explanation():
    for key, (word, _technical, text) in W.TERMS.items():
        assert word and text.endswith((".", ")")), key
    assert W.term("construct") == "What it measures (construct)"
    assert "Also called: construct." in W.explain("construct")
    assert "**Data dictionary**" in W.markdown()


def test_problems_say_where_and_group_columns():
    rows = [{"include": True, "column": c, "original": f"Q{c}", "name": f"q{c.lower()}", "label": "",
             "construct": "Love for ice cream" if c != "C" else ""} for c in "ABC"]
    issues = P.problems(rows, {"title": "", "creators": []})
    assert issues[0].startswith("**No dataset title** (Step 3)")
    assert any(i.startswith("**3 columns have no short label** (A, B, C)") for i in issues), issues
    assert any("**HuMeta doesn't know what 1 column measure** (C)" in i for i in issues), issues
    assert P.unlabeled(rows) == ["QA", "QB", "QC"] and P.ungrouped(rows) == ["QC"]
    assert all(name in P.WHAT_TO_DO for name, _ in P.WHAT_YOU_GET)


def test_needs_a_look():
    base = {"include": True, "original": "LICS_1", "construct": "Love for ice cream", "label": "Loves ice cream",
            "kind": "likert", "scale": "likert5", "measure_kind": "Item", "item_text": "I look forward to it.",
            "sensitivity": "none"}
    assert P.needs_look(base) == ""
    assert P.needs_look({**base, "original": "IPAddress"}).startswith("Could identify someone")
    assert P.needs_look({**base, "construct": "Other measures"}) == "Which group does it belong to?"
    assert P.needs_look({**base, "item_text": ""}) == "No question wording"
    assert P.needs_look({**base, "kind": "text", "measure_kind": "Open response"}).startswith("Free text")
    assert P.needs_look({**base, "include": False, "original": "IPAddress"}) == ""
    assert P.needs_look({**base, "original": "ResponseId", "kind": "text", "construct": "Standard variable",
                         "standard": "participant_id"}) == ""
