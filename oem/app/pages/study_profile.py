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
from oem.app.common import (navigate_to_module, open_profile_proposal, parse_project_file, public_submission_warning,
                             render_project_download)
from oem.app import example as EX
from oem.app.profile_form import ISSUES_URL, SPEC_URL, current_record, record_form, show_issues, store_record
from oem.app.steps import Step, StepFlow, glossary_sidebar

CONSTRUCT_RULES = {"R1"}  # constructs are completed in Module 3


STEPS = [
    Step("Your field", "Field", "Your research field decides which questions come later. Choose all that apply.",
         "Choose your field to go on."),
    Step("The study", "The study", "What people see first when they find your study: its title, the team, and a "
         "short summary."),
    Step("Study design", "Design", "How the study works: its design, research questions, and how data are collected. "
         "Your theory comes later, in Module 2."),
    Step("People and place", "People", "Who takes part, or what you study if no people take part, and where."),
    Step("About your field", "Details", "A few questions for your field, so studies like yours can find "
         "each other."),
    Step("Ethics, consent, and access", "Ethics", "What was approved, what people agreed to, and who may see the "
         "data. Plan this before you collect data."),
    Step("Check and save", "Check", "What's still missing, your project file, and where to go next."),
]


def render(*, signed_in: bool, publish_disabled: bool, publish_hint: str | None) -> None:
    st.header("1. Describe Your Study")
    st.markdown(":blue-badge[:material/format_list_numbered: 7 short steps] "
                ":blue-badge[:material/check: Only questions marked * are required]")
    st.markdown("Describe your study once, in the shared HuMeta profile, so others can find it and compare it with "
                "theirs. Your answers are kept as you go; download the project file in Step 7 to keep them.")
    p = profile.load()
    record = current_record()
    flow = StepFlow("m1_", STEPS, example_key=EX.FLAG)
    with st.container(key=flow.intro_key):  # shown with Step 1 only
        _ways_to_start(p)
    glossary_sidebar()

    new = record_form(record or profile.empty_record(p), flow)
    if new is not None and record is not None and new != record:
        store_record(new)  # kept as you go (Step 1 makes the record, when a field is chosen)
        record = new
    if new is not None and record is not None:
        with flow.step(7):
            _check_and_save(record, p, publish_disabled, publish_hint)
    flow.finish()
    _notes(p)


def _ways_to_start(p) -> None:
    """One row of choices in place of separate notes: start new (you're already there), try the made-up example,
    continue from a saved file, or go to Module 7 for data you already have. Hidden during the example."""
    if EX.active():
        return
    st.markdown("**How do you want to start?**")
    new, example, saved, data = st.columns(4)
    with new.container(border=True):
        st.markdown("✏️ **Start a new study**")
        st.caption("Begin with Step 1 just below: your field.")
        st.markdown(":green-badge[:material/arrow_downward: You're here]")
    with example.container(border=True):
        st.markdown("🍦 **Try the example**")
        st.caption("A made-up study, *Love for Ice Cream*, filled in. Your own work is put aside until you stop.")
        st.button("Try the example", key="example_start_m1", on_click=EX.start, use_container_width=True)
    with saved.container(border=True):
        st.markdown("📂 **Continue saved work**")
        st.caption("Open a project file or a study profile (.humeta.json) you downloaded before.")
        with st.popover("Open a file", use_container_width=True):
            _open_saved(p)
    with data.container(border=True):
        st.markdown("📚 **Already have data?**")
        st.caption("Published or not: upload the data file in Module 7, and HuMeta describes every variable.")
        st.button("Go to Module 7 →", key="module1_to_module7", on_click=navigate_to_module,
                  args=("7. Describe Existing Data",), use_container_width=True)


def _open_saved(p) -> None:
    """A project file (.humeta-project.json, the one the sidebar also opens) or a study profile (.humeta.json)."""
    uploaded = st.file_uploader("Project file or study profile", type=["json"], key="module1_import")
    if uploaded is None or not st.button("Open it", key="module1_import_go", type="primary"):
        return
    try:
        loaded = json.loads(uploaded.getvalue().decode("utf-8"))
        if isinstance(loaded, dict) and loaded.get("profile") == profile.PROFILE_ID:
            store_record(profile.migrate(loaded, p), reset_widgets=True)
        else:
            project = parse_project_file(uploaded.getvalue())
            st.session_state["project"] = project
            st.session_state.pop("profile_record", None)
            if project.get("profile_record"):
                store_record(profile.migrate(project["profile_record"], p), reset_widgets=True)
            else:
                st.session_state["profile_form_version"] = st.session_state.get("profile_form_version", 0) + 1
        st.rerun()
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as error:
        st.error(f"Could not open the file: {error}")


def _notes(p) -> None:
    """Background that used to sit above the first question: here for anyone who wants it."""
    with st.expander("Notes: the HuMeta profile, its words, and the standards it matches", expanded=False):
        st.markdown(f"These steps describe your study in the [HuMeta profile]({SPEC_URL}) (version {p.version}), the "
                    "shared description that makes studies findable and comparable. Questions that aren't required "
                    "are folded under **More details** in each step.")
        st.markdown("**New to metadata?** *📖 Words HuMeta uses*, in the sidebar, explains every term in plain "
                    "language. For a short note on any box, hover over the :material/help: icon beside it.")
        st.markdown("**Field questions.** The questions for each field (Step 5) are starting points, to be developed "
                    f"with researchers in each field. [Suggest changes on GitHub]({ISSUES_URL}).")
        st.markdown("**Matching other standards.** Hover over the **?** next to any question to see its definition and "
                    "the standards it matches (exact, close, or related match), so records stay compatible with tools "
                    "that already use them. Questions with no match are defined by the HuMeta profile. Some matches "
                    "are marked as seeking expert input; if you know the standard, please comment on "
                    f"[GitHub]({ISSUES_URL}).")
        st.markdown("\n".join(f"- **{std['short']}**: [{std['name']}]({std['url']})"
                               for std in p.definition["standards"].values()))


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
