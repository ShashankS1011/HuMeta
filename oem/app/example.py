# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The made-up example for Modules 1–6: one pretend study, Love for Ice Cream among First-Year College Students, with
its study profile (Module 1) and variable plan (Module 2), so people can try every module safely.

Starting the example puts your own project aside, in this session, and stopping it brings it back. While the example
is on, nothing can be submitted for public review (openscience.py turns publishing off). Module 7 has its own example
(oem/examples/ice-cream-data.csv), started and stopped there.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import streamlit as st

from oem import usage

FLAG = "humeta_example"  # session flag: the example is on
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
_SAVED = "_project_before_example"


def active() -> bool:
    return bool(st.session_state.get(FLAG))


def project() -> dict:
    """A fresh copy of the example project (study profile and variable plan)."""
    return json.loads((EXAMPLES / "ice-cream-project.json").read_text())


def start() -> None:
    ss = st.session_state
    if not active():
        ss[_SAVED] = {"project": copy.deepcopy(ss.get("project")), "profile_record": copy.deepcopy(ss.get("profile_record"))}
    example = project()
    ss["project"], ss["profile_record"] = example, example["profile_record"]
    ss["profile_form_version"] = ss.get("profile_form_version", 0) + 1  # Module 1's boxes show the example
    ss[FLAG] = True
    usage.count(usage.path(ss.get("app_mode", ""), "try-the-example"), event=True)


def stop() -> None:
    ss = st.session_state
    saved = ss.pop(_SAVED, None) or {}
    for key in ("project", "profile_record"):
        if saved.get(key) is None:
            ss.pop(key, None)
        else:
            ss[key] = saved[key]
    ss["profile_form_version"] = ss.get("profile_form_version", 0) + 1
    for key in [k for k in ss if isinstance(k, str) and (k.startswith("m2_") or k.startswith("m5_"))]:
        del ss[key]  # the example's plan and analysis widgets
    ss.pop(FLAG, None)


def banner() -> None:
    """At the top of a module while the example is on."""
    if not active():
        return
    with st.container(border=True):
        c1, c2 = st.columns([4, 1.3])
        c1.markdown("🍦 **You're trying HuMeta with a made-up study**: *Love for Ice Cream among First-Year College "
                    "Students*. Every module works with it, and nothing can be sent anywhere. Your own work is put "
                    "aside and comes back when you stop.")
        c2.button("Stop the example", key="example_stop", on_click=stop, use_container_width=True)


def choice(where: str):
    """The example as a card in a module's "How do you want to start?" row (steps.start_choices); None while it's on."""
    from oem.app.steps import Choice
    if active():
        return None
    return Choice("🍦", "Try the example", "A made-up study, *Love for Ice Cream*, filled in. Your own work is put aside "
                  "until you stop.", button="Try the example", key=f"example_start_{where}", on_click=start)


def offer(where: str) -> None:
    """A box in a module's introduction: try every module with the made-up study."""
    if active():
        return
    with st.container(border=True):
        c1, c2 = st.columns([4, 1.3])
        c1.markdown("**New to this?** Try HuMeta first with a made-up study, *Love for Ice Cream*: its profile, "
                    "theory, and measures are filled in, so you can see what every module does. Your own work is "
                    "put aside, and comes back when you stop.")
        c2.button("🍦 Try the example", key=f"example_start_{where}", on_click=start, use_container_width=True)
