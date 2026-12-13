# Copyright (C) 2026 Julie C. Libarkin
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Anonymous usage counts with GoatCounter (https://www.goatcounter.com): which modules are opened and which
actions are taken, so HuMeta can report how it is used without asking people.

What is sent, and only this: an event name such as ``/app/7-describe-existing-data`` or
``/app/7-describe-existing-data/download/download-the-metadata-zip``, and a random id made fresh for each browser
session (so a session that opens a module twice counts as one visitor). Never data, file names, study titles,
email addresses, sign-in details, IP addresses, or browser details. No cookies.

Counting is off unless the app's Streamlit secrets hold ``GOATCOUNTER_TOKEN`` (an API key from GoatCounter with
permission to record pageviews); ``GOATCOUNTER_SITE`` names the site (default ``humeta``, i.e.
humeta.goatcounter.com). Sending happens in a background thread with a short timeout, so a slow or failed send
never slows the app or shows an error.
"""

from __future__ import annotations

import json
import re
import threading
import urllib.request
import uuid

DEFAULT_SITE = "humeta"
PREFIX = "/app"


def slug(text: str) -> str:
    """'7. Describe Existing Data' -> '7-describe-existing-data'; '⬇️ Download the metadata (.zip)' -> 'download-the-metadata-zip'."""
    return re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")[:60] or "unnamed"


def path(*parts: str) -> str:
    return PREFIX + "".join("/" + slug(p) for p in parts if p)


def payload(paths: list[str], session: str, event: bool = False) -> dict:
    """The GoatCounter /api/v0/count request body: the paths and the session id, nothing else."""
    return {"no_sessions": False,
            "hits": [{"path": p, "event": bool(event), "session": session} for p in paths]}


def send(site: str, token: str, body: dict, timeout: float = 4) -> None:
    req = urllib.request.Request(
        f"https://{site}.goatcounter.com/api/v0/count", data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}", "User-Agent": "HuMeta-Portal"})
    try:
        urllib.request.urlopen(req, timeout=timeout).close()  # noqa: S310 (fixed https host)
    except Exception:  # noqa: BLE001 - counting must never affect the app
        pass


# ------------------------------------------------------------------ Streamlit side
def _settings() -> tuple[str, str] | None:
    try:
        import streamlit as st
        token = str(st.secrets.get("GOATCOUNTER_TOKEN", "")).strip()
        site = str(st.secrets.get("GOATCOUNTER_SITE", DEFAULT_SITE)).strip() or DEFAULT_SITE
    except Exception:  # noqa: BLE001 - no secrets file: counting is off
        return None
    return (site, token) if token and re.fullmatch(r"[a-z0-9-]+", site) else None


def _session() -> str:
    import streamlit as st
    if "_usage_session" not in st.session_state:
        st.session_state["_usage_session"] = uuid.uuid4().hex
    return st.session_state["_usage_session"]


def count(event_path: str, *, event: bool = False) -> None:
    """Count one page view or event, in the background. Does nothing when counting is off."""
    settings = _settings()
    if not settings:
        return
    body = payload([event_path], _session(), event)
    threading.Thread(target=send, args=(*settings, body), daemon=True).start()


def count_module(module: str) -> None:
    """Count a module opening once each time the visitor moves to it."""
    import streamlit as st
    if st.session_state.get("_usage_module") != module:
        st.session_state["_usage_module"] = module
        count(path(module))


_PATCHED = False


def count_downloads() -> None:
    """Count every download button click as an event named after the module and the button's label.

    Labels are fixed wording ('Download humeta.json'), never a user's file name or title. Buttons that already have
    their own on_click are left alone."""
    global _PATCHED
    if _PATCHED:
        return
    import streamlit as st
    from streamlit.delta_generator import DeltaGenerator

    original = DeltaGenerator.download_button
    main = getattr(st.download_button, "__self__", None)  # st.download_button is bound to the main area

    def download_button(self, label, *args, **kwargs):
        if kwargs.get("on_click") is None:
            kwargs["on_click"] = lambda: count(path(st.session_state.get("app_mode", ""), "download", label), event=True)
        return original(self, label, *args, **kwargs)

    DeltaGenerator.download_button = download_button
    if main is not None:
        st.download_button = lambda *a, **k: download_button(main, *a, **k)
    _PATCHED = True
