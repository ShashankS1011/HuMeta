# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Contributing an instrument to the Library, and linking published items by their wording."""
from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from oem import contribute as C
from oem import recommend as R
from oem.library import Library

SCHEMA = Path(__file__).resolve().parent.parent / "library" / "schema"


@pytest.fixture(scope="module")
def lib():
    return Library.load()


def rows(lib):
    (iid, version), record = next((k, v) for k, v in lib.item_files.items()
                                  if any(len((i.get("stem") or "").split()) >= 4 for i in v["items"]))
    stems = [i for i in record["items"] if len((i.get("stem") or "").split()) >= 4][:2]
    base = {"include": True, "standard": "", "scale": "", "source": "", "group_question": ""}
    out = [{**base, "original": "ID", "name": "participant_id", "label": "ID", "construct": "Standard variable",
            "kind": "identifier"}]
    out += [{**base, "original": f"Q{n}", "name": f"q{n}", "label": f"Item {n}", "construct": "Published items",
             "kind": "single_response", "item_text": s["stem"]} for n, s in enumerate(stems, 1)]
    out += [{**base, "original": h, "name": h.lower().replace(" ", "_"), "label": h, "construct": "Outdoor motivations",
             "kind": "binary", "scale": "selected", "group_question": "Why do you do these activities?",
             "item_text": f"Why do you do these activities? [{h}]"} for h in ("To relax", "To have fun")]
    out += [{**base, "original": "Fit", "name": "fit", "label": "Fit", "construct": "Belonging", "kind": "likert",
             "scale": "likert4", "item_text": "I feel like I fit in on this campus."}]
    return out, iid, [int(s["number"]) for s in stems]


def study():
    return {"title": "Drawings study data", "creators": [{"name": "Libarkin, Julie C."}], "year": 2025,
            "dataset_doi": "10.17613/nb9f6-4hy59", "paper_dois": ["10.1080/13504622.2026.2708244"],
            "participant_roles": ["students"], "shared_constructs": {"Belonging": "sense_of_belonging"}}


def test_published_items_are_found_by_their_wording(lib):
    r, iid, numbers = rows(lib)
    matches = C.match_library_items(r, lib)
    assert [matches[k] for k in ("Q1", "Q2")] == [(iid, n) for n in numbers]
    assert C.instrument_for_group([x for x in r if x["construct"] == "Published items"], matches) == iid
    assert "Fit" not in matches


def test_contribution_links_published_items_and_licenses_own_items(lib):
    r, iid, _ = rows(lib)
    s = study()
    s["shared_instruments"] = {"Published items": iid}
    info = {"name": "Campus Outdoors Survey", "acronym": "COS", "method": "survey",
            "description": "Why students go outdoors and how they feel about campus nature."}
    rec = C.contribution(r, s, info, {}, lib)
    assert not C.contribution_problems(rec)
    assert rec["published_instruments"][0]["instrument_id"] == iid  # linked, not copied
    items = rec["draft_items"]["items"]
    assert [i["response_type"] for i in items] == ["multiple_response", "likert"]
    assert items[0]["stem"] == "Why do you do these activities?" and [o["label"] for o in items[0]["options"]] == \
        ["To relax", "To have fun"]
    assert all(i["stem"] != r[1]["item_text"] for i in items)  # the published wording isn't in the contribution
    draft = rec["draft_instrument"]
    assert draft["data_collection_method"] == "survey" and draft["related_instrument_ids"] == [iid]
    assert draft["access"]["item_text_basis"]["license"] == "CC BY 4.0"
    assert draft["construct_ids"] == ["sense_of_belonging"]
    jsonschema.validate(draft, json.loads((SCHEMA / "instrument.schema.json").read_text()))
    jsonschema.validate(rec["draft_items"], json.loads((SCHEMA / "items.schema.json").read_text()))
    path, text = R.file_for(rec)
    assert path.startswith("suggestions/contributed-instruments/campus") and json.loads(text)["license"] == "CC BY 4.0"
    assert "linked, not copied" in R.pr_description(rec)


def test_published_instrument_not_in_the_library_is_named_for_maintainers(lib):
    r, _, _ = rows(lib)
    rec = C.contribution(r, study(), {"name": "Campus Outdoors Survey", "method": "interview"},
                         {"Published items": {"owner": "published", "instrument_name": "Nature Relatedness Scale",
                                              "doi": "10.1177/0013916508318748"}}, lib)
    pub = rec["published_instruments"][0]
    assert pub["instrument_id"] is None and pub["instrument_name"] == "Nature Relatedness Scale"
    assert any("not in the Library" in n for n in rec["draft_instrument"]["review"]["needs_check"])
    assert rec["draft_instrument"]["instrument_type"] == "interview_protocol"


def test_contact_details_stop_a_contribution(lib):
    r, _, _ = rows(lib)
    r[-1]["item_text"] = "Questions? Email jane@example.edu or call 517-555-0100."
    rec = C.contribution(r, study(), {"name": "Campus Outdoors Survey"}, {}, lib)
    assert rec["privacy_flags"] == ["jane@example.edu", "517-555-0100"]
    assert any("contact details" in p for p in C.contribution_problems(rec))


def test_a_section_from_several_published_instruments_keeps_every_doi(lib):
    r, _, _ = rows(lib)
    dois = ["10.9999/lics.2019", "10.9999/cones.2020", "10.9999/sprinkles.2021"]
    rec = C.contribution(r, study(), {"name": "Campus Outdoors Survey"},
                         {"Published items": {"owner": "published", "instrument_name": "Three ice cream scales",
                                              "dois": dois},
                          "Belonging": {"owner": "adapted", "instrument_name": "A belonging scale",
                                        "dois": ["10.9999/belong.2015"]}}, lib)
    pub = rec["published_instruments"][0]
    assert pub["dois"] == dois and pub["doi"] == dois[0]
    assert rec["adapted_from"] == [{"section": "Belonging", "instrument_id": None, "instrument_name": "A belonging scale",
                                    "dois": ["10.9999/belong.2015"]}]
    text = R.pr_description(rec)
    assert ", ".join(dois) in text and "10.9999/belong.2015" in text
    # an older single "doi" still works
    rec = C.contribution(r, study(), {"name": "Campus Outdoors Survey"},
                         {"Published items": {"owner": "published", "doi": dois[1]}}, lib)
    assert rec["published_instruments"][0]["dois"] == [dois[1]]
