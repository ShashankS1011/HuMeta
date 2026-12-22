# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""One step at a time, for any module: a progress bar and step buttons at the top, Back and Next at the bottom of each
step, and a line under each heading on why the step matters.

Every step is drawn on every run and the steps not shown are hidden with a style rule (each step is a container keyed
``<prefix>step_<n>``), because Streamlit forgets widgets that aren't drawn: uploads and typed answers survive moving
between steps. A module's introduction, in a container keyed ``<prefix>intro``, shows with Step 1 only. You can't go
past the first step that isn't done, and if an earlier step comes undone the module goes back to it.

Usage::

    flow = StepFlow("m2_", STEPS)          # where the progress bar goes
    with st.container(key=flow.intro_key):  # optional: shown with Step 1 only
        ...
    with flow.step(1):
        ...
        if not ready:
            return-or-skip                  # a step that isn't done ends the run; later steps aren't reached
    with flow.step(2):
        ...
    flow.finish()                           # progress, Back/Next, hiding; not reached after an error

A module in "example" mode (``st.session_state[example_key]``, by default ``prefix + "example"``) says so under every step's heading and in the
progress bar.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass

import streamlit as st

from oem import glossary as W
from oem import usage


@dataclass(frozen=True)
class Step:
    title: str
    short: str  # for the step buttons: one word or two
    why: str  # one line under the heading: why the step matters
    waiting: str = ""  # what's needed to go on, shown when the step isn't done


class StepFlow:
    def __init__(self, prefix: str, steps: list[Step], example_key: str | None = None):
        self.prefix, self.steps = prefix, steps
        self.example_key = example_key or prefix + "example"  # the session flag that says it's the made-up example
        self.reached, self.slots = 0, {}
        self.top = st.container(key=prefix + "where")  # filled in by finish(), once it's known how far you can go

    # ------------------------------------------------------------------ state
    @property
    def intro_key(self) -> str:
        return self.prefix + "intro"

    @property
    def example(self) -> bool:
        return bool(st.session_state.get(self.example_key))

    @property
    def wanted(self) -> int:
        """The step the researcher asked for (finish() may move it back to the first step that isn't done)."""
        return int(st.session_state.get(self.prefix + "step", 1))

    def go(self, n: int) -> None:
        st.session_state[self.prefix + "step"] = n
        st.session_state[self.prefix + "scroll"] = True

    # ------------------------------------------------------------------ drawing
    @contextmanager
    def step(self, n: int):
        """One step's section: its heading, an example note when it's the example, why it matters, and (at the
        bottom) Back and Next."""
        self.reached = max(self.reached, n)
        s = self.steps[n - 1]
        with st.container(key=f"{self.prefix}step_{n}"):
            st.header(f"Step {n} · {s.title}")
            if self.example:  # on every step, not only at the top of the page
                st.markdown(f":orange-background[🍦 **Example walkthrough** with made-up data: step {n} of "
                            f"{len(self.steps)}.] Nothing here is real or sent anywhere.")
            st.caption(s.why)
            try:
                yield
            finally:
                self.slots[n] = st.container()

    def finish(self) -> int:
        """Progress bar and step buttons at the top, Back and Next under each step, and the rule that hides the other
        steps. Returns the step shown."""
        ss, p, n_steps = st.session_state, self.prefix, len(self.steps)
        if not self.reached:
            return 0
        current = max(1, min(self.wanted, self.reached))
        ss[p + "step"] = current
        visited = ss.setdefault(p + "visited", set())
        visited.add(current)
        here = self.steps[current - 1]
        with self.top:
            # The step buttons already say which step this is; the bar says so only for the example
            st.progress(current / n_steps, text="🍦 **Example** (made-up data)" if self.example else None)
            cols = st.columns(n_steps)
            for n, s in enumerate(self.steps, 1):
                done = n in visited and n < self.reached and n != current  # seen, and finished enough to go on
                cols[n - 1].button(("✅ " if done else "") + f"{n}. {s.short}", key=f"{p}go_{n}",
                                   disabled=n > self.reached, type="primary" if n == current else "secondary",
                                   use_container_width=True, on_click=self.go, args=(n,))
        for n, slot in self.slots.items():
            with slot:
                st.divider()
                c1, c2 = st.columns(2)
                if n > 1:
                    c1.button(f"← Back to Step {n - 1}", key=f"{p}back_{n}", on_click=self.go, args=(n - 1,))
                if n < n_steps:
                    if self.reached > n:
                        c2.button(f"Next: Step {n + 1} · {self.steps[n].short} →", key=f"{p}next_{n}",
                                  type="primary", on_click=self.go, args=(n + 1,))
                    elif self.steps[n - 1].waiting:
                        c2.caption(self.steps[n - 1].waiting)
        hide = [f".st-key-{p}step_{n}" for n in range(1, n_steps + 1) if n != current]
        hide += [f".st-key-{self.intro_key}"] if current > 1 else []
        st.html("<style>" + ", ".join(hide) + " {display: none !important;}</style>")
        counted = ss.setdefault(p + "counted", set())
        if current not in counted:  # how far people get: anonymous, only when counting is on (oem/usage.py)
            counted.add(current)
            usage.count(usage.path(ss.get("app_mode", ""), "example-step" if self.example else "step",
                                   f"{current}-{here.short}"), event=True)
        if ss.pop(p + "scroll", False):
            from oem.app.common import scroll_to_top
            scroll_to_top(f".st-key-{p}where")
        return current


def glossary_sidebar() -> None:
    """📖 Words HuMeta uses, in the sidebar."""
    with st.sidebar:
        with st.expander("📖 Words HuMeta uses", expanded=False):
            st.markdown(W.markdown())


def glossary_hint() -> None:
    # Normal-size text and the same question-mark icon Streamlit puts beside boxes (an emoji ❔ was too faint to read)
    st.markdown("**New to metadata?** *📖 Words HuMeta uses*, in the sidebar, explains every term in plain language. "
                "For a short note on any box, hover over the :material/help: icon beside it.")
