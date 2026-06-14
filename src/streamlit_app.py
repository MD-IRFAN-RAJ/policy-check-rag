import json
import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from google import genai

from rag_compliance_checker import analyze_with_rag


def ensure_api_key() -> str:
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        st.error("GEMINI_API_KEY is not set. Copy .env.example to .env and add your key.")
        st.stop()
    return api_key


def save_uploaded_pdf(uploaded_file) -> Path:
    out_dir = Path("tmp")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "uploaded_policy.pdf"
    out_path.write_bytes(uploaded_file.getbuffer())
    return out_path


def main() -> None:
    st.set_page_config(page_title="Policy RAG Checker", page_icon="📄", layout="wide")
    st.title("Policy Compliance Checker (Gemini RAG)")
    st.caption("Upload a policy PDF and evaluate text against it using retrieval-augmented generation.")

    with st.sidebar:
        st.header("Model Settings")
        embedding_model = st.text_input("Embedding model", value="gemini-embedding-001")
        generation_model = st.text_input("Generation model", value="gemini-2.5-flash")
        use_embedding_cache = st.checkbox(
            "Use local embedding cache",
            value=True,
            help="Caches embeddings on disk in .cache to reduce quota usage on repeated runs.",
        )
        max_embedding_candidates = st.slider(
            "Max embedding candidates",
            min_value=10,
            max_value=100,
            value=60,
            step=5,
            help="Lower values reduce quota usage and speed up retrieval.",
        )

    col1, col2 = st.columns([1, 1])

    with col1:
        st.subheader("1) Upload Policy PDF")
        uploaded_pdf = st.file_uploader("Policy PDF", type=["pdf"])

    with col2:
        st.subheader("2) Provide Submission Text")
        uploaded_text_file = st.file_uploader("Optional text file", type=["txt"], key="txt_upload")
        submission_text = st.text_area("Or paste text here", height=220)

    run_clicked = st.button("Check Compliance", type="primary")

    if not run_clicked:
        return

    if not uploaded_pdf:
        st.warning("Please upload a policy PDF.")
        return

    if uploaded_text_file is not None and not submission_text.strip():
        submission_text = uploaded_text_file.getvalue().decode("utf-8", errors="ignore")

    if not submission_text.strip():
        st.warning("Please provide submission text (paste or upload .txt).")
        return

    api_key = ensure_api_key()
    client = genai.Client(api_key=api_key)

    policy_pdf_path = save_uploaded_pdf(uploaded_pdf)

    with st.spinner("Running RAG retrieval and compliance analysis..."):
        result = analyze_with_rag(
            client,
            policy_pdf_path,
            submission_text,
            embedding_model=embedding_model,
            generation_model=generation_model,
            max_embedding_candidates=max_embedding_candidates,
            use_embedding_cache=use_embedding_cache,
        )

    st.subheader("Result")
    compliant = bool(result.get("compliant", False))
    if compliant:
        st.success("Compliant")
    else:
        st.error("Not compliant")

    col_a, col_b, col_c = st.columns(3)
    col_a.metric("Risk Level", str(result.get("risk_level", "unknown")).upper())
    col_b.metric("Violations", len(result.get("violations", [])))
    col_c.metric("Retrieved Chunks", int(result.get("retrieved_chunks_count", 0)))

    retrieval_method = str(result.get("retrieval_method", "unknown"))
    if retrieval_method == "keyword_fallback":
        st.warning(
            "Embedding quota/model issue detected. Used keyword fallback retrieval for this run."
        )

    if bool(result.get("embedding_cache_enabled", False)):
        st.info("Local embedding cache is enabled (.cache folder).")

    st.subheader("JSON Output")
    st.code(json.dumps(result, indent=2), language="json")


if __name__ == "__main__":
    main()
