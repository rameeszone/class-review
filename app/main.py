"""Streamlit entry point. Thin: builds things once per server process and renders the page."""

import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # `streamlit run app/main.py` from the repo root

import streamlit as st  # noqa: E402

from app.bootstrap import build_assess_recording, build_link_downloader, build_workspace  # noqa: E402
from app.config import Settings  # noqa: E402
from app.ui.streamlit_view import render_page  # noqa: E402

st.set_page_config(page_title="Class quality review", layout="centered")


@st.cache_resource
def _settings() -> Settings:
    return Settings.from_env()


@st.cache_resource
def _pipeline():
    return build_assess_recording(_settings())  # built on first use, not when the page loads


@st.cache_resource
def _downloader():
    return build_link_downloader(_settings())


@st.cache_resource
def _lock() -> threading.Lock:
    return threading.Lock()  # one analysis at a time on the 2-CPU server


render_page(_pipeline, _downloader, build_workspace(_settings()), _lock())
