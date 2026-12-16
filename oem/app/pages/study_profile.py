# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Module 1: Describe Your Study.

The study is described directly with the HuMeta
Profile. Constructs are added in Module 3 after Module 2's variable plan.
"""

from __future__ import annotations

import json

import streamlit as st

from oem import profile
from oem.app.common import navigate_to_module, open_profile_proposal, public_submission_warning, render_project_download
from oem.app import example as EX
from oem.app.profile_form import SPEC_URL, current_record, record_form, show_issues, store_record
from oem.app.steps import Step, StepFlow, glossary_hint, glossary_sidebar

CONSTRUCT_RULES = {"R1"}  # constructs are completed in Module 3


STEPS = [
    Step("Your field", "Field", "Your research field decides which questions come later. Choose all that apply.",
         "Choose your field to go on."),
    Step("The study", "The study", "What people see first when they find your study: its title, the team, and a "
         "short summary."),
    Step("Study design", "Design", "How the study works: its design, research questions, and how data are collected. "
         "Your theory comes later, in Module 2."),
    Step("People and place", "People", "Who takes part, or what you study if no people take part, and where."),
    Step("About your field", "Field details", "A few questions for your field, so studies like yours can find "
         "each other."),
    Step("Ethics, consent, and access", "Ethics", "What was approved, what people agreed to, and who may see the "
         "data. Plan this before you collect data."),
    Step("Check and save", "Check", "What's still missing, your project file, and where to go next."),
]


def render(*, signed_in: bool, publish_disabled: bool, publish_hint: str | None) -> None:
    st.header("1. Describe Your Study")
    p = profile.load()
    record = current_record()
    flow = StepFlow("m1_", STEPS, example_key=EX.FLAG)
    with st.container(key=flow.intro_key):  # shown with Step 1 only
        EX.offer("m1")
        st.markdown("Seven short steps describe your study in the [HuMeta profile]"
                    f"({SPEC_URL}) (version {p.version}), the shared description that makes studies findable and "
                    "comparable. Only questions marked * are required; the rest are folded under **More details**. "
                    "Your answers are kept as you go; download the project file (Step 7) to keep them.")
        with st.container(border=True):
            c1, c2 = st.columns([3, 1], vertical_alignment="center")
            c1.markdown("📚 **Already have data?** Whether the study is published or not, upload the data file (and "
                        "the paper or report, if there is one) in **Module 7**. HuMeta describes every variable for "
                        "you, so your data can connect with other studies.")
            c2.button("Go to Module 7 →", key="module1_to_module7", on_click=navigate_to_module,
                      args=("7. Describe Existing Data",), use_container_width=True)
        with st.expander("Continue from a saved study profile (.humeta.json)", expanded=False):
            uploaded = st.file_uploader("Study profile (.humeta.json)", type=["json"], key="module1_import")
            if uploaded is not None and st.button("Use this study profile", key="module1_import_go"):
                try:
                    loaded = json.loads(uploaded.getvalue().decode("utf-8"))
                    if loaded.get("profile") != profile.PROFILE_ID:
                        raise ValueError("This file is not a HuMeta study profile.")
                    store_record(profile.migrate(loaded, p), reset_widgets=True)
                    st.rerun()
                except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as error:
                    st.error(f"Could not import the record: {error}")
        glossary_hint()
    glossary_sidebar()

    new = record_form(record or profile.empty_record(p), flow)
    if new is not None and record is not None and new != record:
        store_record(new)  # kept as you go (Step 1 makes the record, when a field is chosen)
        record = new
    if new is not None and record is not None:
        with flow.step(7):
            _check_and_save(record, p, publish_disabled, publish_hint)
    flow.finish()


def _check_and_save(record: dict, p, publish_disabled: bool, publish_hint: str | None) -> None:
    issues = [i for i in profile.validate(record) if i.rule not in CONSTRUCT_RULES]
    errors = sum(i.severity == "error" for i in issues)
    warnings = sum(i.severity == "warning" for i in issues)
    with st.container(border=True):
        if errors or warnings:
            st.markdown(f"**Profile check:** {errors} item(s) to fix and {warnings} to review. Each says which step "
                        "to go back to:")
            show_issues(issues)
        else:
            st.markdown("**Profile check:** ✅ the study profile is complete so far.")
        st.caption("Next: plan what you'll measure in Module 2, then check and export everything in Module 3.")
        c1, c2 = st.columns(2)
        c1.button("Go to 2. Theory and Measures", key="module1_to_m2", on_click=navigate_to_module,
                  args=("2. Theory and Measures",), use_container_width=True)
        c2.button("Go to 3. Check, Register & Export", key="module1_to_m3", on_click=navigate_to_module,
                  args=("3. Check, Register & Export",), use_container_width=True)
    render_project_download(key="module1_project_download")

    with st.expander("Optional: propose a change to the HuMeta profile itself"):
        st.caption("Suggest a new question, an answer option, or a clearer definition. Your proposal opens as an issue "
                   "in the [HuMeta profile's repository](https://github.com/stemedplus/humeta-profile), where it stays "
                   "open for comment for at least 14 days; do not include confidential study details.")
        public_submission_warning()
        target = st.text_input("Question or answer list", placeholder="e.g., learning_environment: add 'makerspace'",
                               key="module1_proposal_target")
        details = st.text_area("Proposed change and why", key="module1_proposal_text")
        if target and details:
            payload = (
                "**HuMeta profile change proposal**\n\n"
                f"**Profile version:** {p.version}\n\n**Element / vocabulary:** {target}\n\n"
                f"### Proposed change and rationale\n```text\n{details}\n```\n\n"
                "---\n*Submitted from HuMeta Portal Module 1.*"
            )
            if st.button("Submit proposal", key="module1_proposal_submit",
                         disabled=publish_disabled, help=publish_hint):
                with st.spinner("Opening the proposal for comment..."):
                    result = open_profile_proposal(f"Proposal: {target}", payload)
                (st.error if "❌" in result else st.success)(result)
