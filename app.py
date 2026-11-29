"""Streamlit interface: search, answer and show sources."""
import os
import sys
from pathlib import Path

import streamlit as st

# Lets the app import ragdemo where the package is not installed (Streamlit Community Cloud).
sys.path.insert(0, str(Path(__file__).parent / "src"))

from ragdemo.answer import answer
from ragdemo.llm import BACKENDS, make_generate
from ragdemo.retrieve import Retriever

st.title("UK health guidance search")
st.caption("Demo on public guidance. Not medical advice.")

default_backend = os.environ.get("LLM_BACKEND", "ollama").lower()
if os.environ.get("PUBLIC_DEMO") == "1":
    backend = "openrouter"
    st.info("Personal project, not affiliated with or endorsed by UKHSA. Questions are sent "
            "to a third-party AI service, so don't enter personal information.")
else:
    backend = st.sidebar.selectbox(
        "LLM backend",
        BACKENDS,
        index=BACKENDS.index(default_backend) if default_backend in BACKENDS else 0,
        help="ollama runs locally. openrouter and hf send the question and passages to a third party.",
    )


@st.cache_resource
def get_retriever() -> Retriever:
    return Retriever()


question = st.text_input("Ask a question about the guidance", max_chars=500)
if question:
    hits = get_retriever().search(question, k=3)
    st.subheader("Answer")
    try:
        cap = 1500 if backend == "openrouter" else 400  # OpenRouter reasoning tokens count towards the cap; all 24 checked replies finished at 1500
        st.write(answer(question, hits, make_generate(backend, max_tokens=cap)))
    except Exception as exc:  # noqa: BLE001 - show any backend failure in the UI
        st.error(f"Could not get an answer from the LLM: {exc}")
    st.subheader("Sources")
    for i, h in enumerate(hits, start=1):
        with st.expander(f"[{i}] {h['source']} (score {h['score']:.2f})"):
            st.write(h["text"])
