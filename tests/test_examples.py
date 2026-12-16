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


def test_tick_boxes_are_counted_not_averaged():
    """Questions answered with a tick box are binary, so Module 5 shows how often each is chosen."""
    from oem import analysis as A
    lib = Library.load()
    plan = P.normalize(json.loads((EXAMPLES / "ice-cream-project.json").read_text())["module2_plan"], lib)
    types = {v.name: v.data_type for v in P.build_codebook(lib, plan).variables}
    assert types["flav_vanilla"] == "binary" and types["lics_1"] == "ordinal"
    scales, _, _ = A.match_columns(lib, plan, list(A.example_data(lib, plan).columns))
    assert {s.construct: s.data_type for s in scales} == {"Love for ice cream": "ordinal",
                                                         "Favorite ice cream flavors": "binary"}


def test_the_example_constructs_keep_their_keys():
    """Module 2 makes each own construct's key from its name; the example's must match, or its relationship is lost."""
    plan = json.loads((EXAMPLES / "ice-cream-project.json").read_text())["module2_plan"]
    keys = {c["id"] for c in plan["constructs"]}
    assert keys == {P.construct_key(None, c["label"]) for c in plan["constructs"]}
    assert all(r["from"] in keys and r["to"] in keys for r in plan["relationships"]) and plan["relationships"]
    assert all(m["construct"] in keys for m in plan["measures"])
