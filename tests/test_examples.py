# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The made-up example study (oem/examples): valid, complete, and clearly made up."""

import json
from pathlib import Path

from oem import plan as P
from oem import profile
from oem.library import Library

EXAMPLES = Path(__file__).resolve().parent.parent / "oem" / "examples"


def test_the_example_project_is_valid_and_complete():
    lib = Library.load()
    project = json.loads((EXAMPLES / "ice-cream-project.json").read_text())
    record = project["profile_record"]
    assert "made-up" in record["resource"]["title"]
    errors = [i for i in profile.validate(record, lib, profile.load()) if i.severity == "error"]
    assert not errors, errors
    plan = P.normalize(project["module2_plan"], lib)
    assert P.problems(lib, plan) == []
    assert {c["label"] for c in plan["constructs"]} == {"Love for ice cream", "Favorite ice cream flavors"}
    assert len(plan["measures"]) == 9 and plan["relationships"]
