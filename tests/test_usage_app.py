# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Usage counts in the running app: module openings and links, with a token; nothing without one."""
import time
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from oem import usage  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "openscience.py")


def _run(monkeypatch, token):
    sent = []
    monkeypatch.setattr(usage, "send", lambda site, tok, body, timeout=4: sent.append((site, body)))
    at = AppTest.from_file(APP, default_timeout=60)
    if token:
        at.secrets["GOATCOUNTER_TOKEN"] = token
    at.query_params["module"] = "7"
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    at.run()  # same module again: not counted twice
    time.sleep(0.5)
    return [h["path"] for _, body in sent for h in body["hits"]], {s for s, _ in sent}


def test_counts_with_a_token(monkeypatch):
    paths, sites = _run(monkeypatch, "test-token")
    assert "/app/link/module-7" in paths
    assert paths.count("/app/7-describe-existing-data") == 1
    assert sites == {"humeta"}


def test_nothing_without_a_token(monkeypatch):
    assert _run(monkeypatch, None)[0] == []
