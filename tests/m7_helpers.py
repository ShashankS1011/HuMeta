# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Test helper: fill in a HuMeta measures template the way a researcher would."""
from __future__ import annotations

import io


def fill_template(data: bytes, *, reference: str = "10.1177/0013916508318748", derived: str = "") -> bytes:
    """Fill every blank: definitions, references, response options, wording; mark ``derived`` as a derived score."""
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data))
    for row in wb["1 Constructs"].iter_rows(min_row=2):
        if row[0].value and not row[1].value:
            row[1].value = f"What {row[0].value} means."
    first = True
    for row in wb["2 Measures"].iter_rows(min_row=2):
        if row[0].value:
            row[2].value = row[2].value or "Survey or questionnaire"
            row[3].value = reference if first else "THIS STUDY"
            row[4].value = row[4].value or "1 = Strongly agree; 2 = Agree; 3 = Disagree; 4 = Strongly disagree"
            first = False
    for row in wb["3 Columns"].iter_rows(min_row=2):
        header, kind = row[1].value, row[2].value
        if header == derived:
            row[2].value, row[7].value = "Derived score", "Sum of the drawing codes"
        elif kind in ("Item", "Code", "Rubric criterion") and not row[5].value:
            row[5].value = f"Wording of {header}"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
