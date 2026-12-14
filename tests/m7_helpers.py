# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Test helper: fill in a HuMeta measures template the way a researcher would."""
from __future__ import annotations

import io
import re


def fill_template(data: bytes, *, reference: str = "10.1177/0013916508318748", derived: str = "") -> bytes:
    """Fill every blank: definitions, kinds, references, wording, labels for response options; mark ``derived`` as a
    score."""
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data))
    first, n = True, 0
    for row in wb["Measures"].iter_rows(min_row=2):
        if str(row[2].value or "").startswith("✏️"):  # name HuMeta's placeholder measures
            n += 1
            row[2].value, row[0].value = f"Measure {n}", row[0].value or f"Construct {n}"
        if row[2].value or row[0].value:
            row[1].value = row[1].value or f"What {row[0].value} means."
            row[3].value = row[3].value or "Survey or questionnaire"
            row[4].value = row[4].value or (reference if first else "THIS STUDY")
            row[5].value = row[5].value or "Mean of items"
            first = False
    for row in wb["Items"].iter_rows(min_row=2):
        header, kind = row[1].value, row[4].value
        if header == derived:
            row[4].value, row[8].value = "Score", "Sum of the drawing codes"
        elif kind in ("Item", "Code", "Rubric criterion"):
            row[6].value = row[6].value or f"Wording of {header}"
            options = row[7].value or "1 = ; 2 = ; 3 = ; 4 ="
            row[7].value = re.sub(r"(-?\d+)\s*=\s*(?=;|$)", lambda m: f"{m.group(1)} = Label {m.group(1)}", options)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
