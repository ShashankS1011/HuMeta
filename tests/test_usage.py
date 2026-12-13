# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Anonymous usage counts: what is sent, and that nothing is sent without a token."""
from oem import usage


def test_paths_are_fixed_words_only():
    assert usage.path("7. Describe Existing Data") == "/app/7-describe-existing-data"
    assert usage.path("7. Describe Existing Data", "download", "⬇️ Download the metadata (.zip)") == \
        "/app/7-describe-existing-data/download/download-the-metadata-zip"


def test_payload_holds_only_paths_and_a_session_id():
    body = usage.payload(["/app/x"], "abc123", event=True)
    assert body == {"no_sessions": False, "hits": [{"path": "/app/x", "event": True, "session": "abc123"}]}


def test_off_without_a_token(monkeypatch):
    sent = []
    monkeypatch.setattr(usage, "send", lambda *a: sent.append(a))
    monkeypatch.setattr(usage, "_settings", lambda: None)
    usage.count("/app/x")
    assert sent == []
