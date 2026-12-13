# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Module 6, Find variables across studies: pick variables, get a data request list. Skipped without Streamlit."""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

ROOT = str(Path(__file__).resolve().parent.parent)


def _tab(root):
    import sys

    sys.path.insert(0, root)
    sys.path.insert(0, root + "/tests")
    from oem import catalog as C
    from oem.app.pages import published_viewer as V
    from oem.library import Library
    from test_catalog import index

    cat = C.build_catalog(index(), Library.load())
    V._catalog = lambda: cat
    V._find_variables()


def test_pick_all_makes_a_request_list():
    at = AppTest.from_function(_tab, args=(ROOT,), default_timeout=60)
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    at.button(key="m6v_all").click()
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert any(s.value.startswith("Your data request") for s in at.subheader)
    assert any("different instruments" in w.value for w in at.warning)
