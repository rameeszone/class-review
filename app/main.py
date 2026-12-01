"""Streamlit entry point. Thin: builds the page and delegates to app.ui (ARCHITECTURE.md)."""

import streamlit as st

st.set_page_config(page_title="Class quality review")

st.title("Class quality review")
st.write(
    "Work in progress. This app will rate an online class recording as Poor, Average, Good or "
    "Excellent, and explain the rating with specific, timestamped observations."
)
