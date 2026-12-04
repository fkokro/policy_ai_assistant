"""Internal analyst UI.  Run:  streamlit run app.py"""
import io
import json

import streamlit as st

from config import DOCS_DIR
from rag.audit import read_log
from rag.compliance import check_document, report_markdown
from rag.drafting import diff_text, propose_update, save_version
from rag.ingest import SUPPORTED, build_index, load_sections, read_text, sections_from_text
from rag.llm import provider_label
from rag.pipeline import answer
from rag.retriever import Retriever

ICONS = {"Aligned": "✅", "Conflict": "❌", "Missing requirement": "⚠️", "Needs review": "🔍"}

st.set_page_config(page_title="Management Policy Assistant", page_icon="📘", layout="wide")


@st.cache_resource
def get_retriever():
    return Retriever()


# ---------- sidebar ----------
st.sidebar.markdown(f"**Model:** `{provider_label()}`")
analyst = st.sidebar.text_input("Your name (recorded in the audit log)")
if st.sidebar.button("Rebuild index from docs/"):
    with st.spinner("Indexing documents..."):
        stats = build_index()
    get_retriever.clear()
    st.sidebar.success(f"Indexed {stats['sections']} sections ({stats['protected_sections']} protected).")

st.title("📘 Management Policy Assistant")
st.info("Advisory tool for analysts. It reviews documents, not people. Any finding that could affect an "
        "employee must be confirmed by HR and Legal before action is taken.")

try:
    retriever = get_retriever()
except FileNotFoundError as e:
    st.error(f"{e}  (or click 'Rebuild index' in the sidebar)")
    st.stop()

current_files = sorted(p for p in (DOCS_DIR / "current").glob("*") if p.suffix.lower() in SUPPORTED)
ask_tab, check_tab, draft_tab, audit_tab = st.tabs(["Ask", "Check alignment", "Draft update", "Audit log"])

# ---------- 1. Ask ----------
with ask_tab:
    cats = st.multiselect("Search in", ["legal", "models", "current"], default=["legal", "models", "current"])
    question = st.text_input("Question", placeholder="How many warnings are required before a termination?")
    if st.button("Ask", type="primary") and question:
        with st.spinner("Searching and answering..."):
            try:
                result = answer(question, retriever, categories=cats or None, user=analyst or None)
            except RuntimeError as e:
                st.error(str(e))
                st.stop()
        st.markdown(result["answer"])
        with st.expander("Sources"):
            for i, s in enumerate(result["sources"], 1):
                lock = " 🔒" if s["protected"] else ""
                st.markdown(f"**[{i}] {s['category']} · {s['source']} › {s['section']}{lock}** "
                            f"(similarity {s['score']:.2f})")
                st.caption(s["text"][:600])

# ---------- 2. Check alignment ----------
with check_tab:
    mode = st.radio("Document to check", ["From docs/current", "Upload a file"], horizontal=True)
    sections, doc_name = [], ""
    if mode == "From docs/current" and current_files:
        path = st.selectbox("Document", current_files, format_func=lambda p: p.name)
        sections, doc_name = load_sections(path), path.name
    elif mode == "Upload a file":
        upload = st.file_uploader("Management document", type=[s.strip(".") for s in SUPPORTED])
        if upload:
            text = read_text(io.BytesIO(upload.getvalue()), upload.name)
            sections, doc_name = sections_from_text(text, upload.name, "current"), upload.name
    if sections:
        st.caption(f"{len(sections)} sections found.")
        if st.button("Run alignment check", type="primary"):
            with st.spinner(f"Checking {len(sections)} sections against legal requirements and past models..."):
                try:
                    st.session_state["check"] = (doc_name, check_document(sections, retriever, doc_name,
                                                                          analyst or None))
                except RuntimeError as e:
                    st.error(str(e))
    if "check" in st.session_state:
        doc_name, results = st.session_state["check"]
        cols = st.columns(4)
        for col, status in zip(cols, ICONS):
            col.metric(f"{ICONS[status]} {status}", sum(r["status"] == status for r in results))
        for r in results:
            with st.expander(f"{ICONS[r['status']]} {r['heading']} — {r['status']}",
                             expanded=r["status"] != "Aligned"):
                st.write(r["summary"])
                for issue in r["issues"]:
                    st.markdown(f"- **{issue['problem']}**  \n  Source: {issue['source']}")
                    st.markdown(f"  > {issue['quote']}")
                    if issue["quote_verified"]:
                        st.caption("Quote verified in source document.")
                    else:
                        st.warning("Quote not found in the source passage. Check manually.")
        st.download_button("Download report (Markdown)", report_markdown(results, doc_name),
                           file_name=f"alignment_report_{doc_name}.md")

# ---------- 3. Draft update ----------
with draft_tab:
    if not current_files:
        st.write("Add a document to docs/current to draft updates.")
    else:
        path = st.selectbox("Document", current_files, format_func=lambda p: p.name, key="draft_doc")
        doc_sections = load_sections(path)
        idx = st.selectbox("Section", range(len(doc_sections)),
                           format_func=lambda i: ("🔒 " if doc_sections[i]["protected"] else "")
                           + doc_sections[i]["heading"])
        section = doc_sections[idx]
        st.text_area("Current text", section["text"], height=180, disabled=True)
        instruction = st.text_area("What should change?",
                                   placeholder="Align this section with the 2024 management model and legal "
                                               "requirements; keep it short and practical for managers.")
        if st.button("Propose update", type="primary") and instruction:
            with st.spinner("Drafting and re-checking..."):
                try:
                    st.session_state["draft"] = (section["id"], propose_update(section, instruction, retriever,
                                                                               user=analyst or None))
                except RuntimeError as e:
                    st.error(str(e))
        if st.session_state.get("draft", (None,))[0] == section["id"]:
            result = st.session_state["draft"][1]
            if result.get("blocked"):
                st.warning(result["message"])
            elif result.get("error"):
                st.error(result["error"])
            else:
                left, right = st.columns(2)
                left.markdown("**Current**")
                left.markdown(section["text"])
                right.markdown("**Proposed** (legal text inserted verbatim)")
                right.markdown(result["draft"])
                for w in result["warnings"]:
                    st.error(w)
                a = result["alignment"]
                st.markdown(f"**Re-check of the draft:** {ICONS[a['status']]} {a['status']} — {a['summary']}")
                if result["changes"]:
                    st.markdown("**Changes:**\n" + "\n".join(f"- {c}" for c in result["changes"]))
                with st.expander("Line-by-line diff"):
                    st.code(diff_text(section["text"], result["draft"]), language="diff")
                st.divider()
                confirmed = st.checkbox("I reviewed this draft, including the verbatim legal text.")
                note = st.text_input("Approval note (optional)")
                if st.button("Approve and save as new version",
                             disabled=not (confirmed and analyst and not result["warnings"])):
                    st.success(f"Saved {save_version(section, result['draft'], analyst, note)}. "
                               "The original document was not changed.")
                if not analyst:
                    st.caption("Enter your name in the sidebar to approve.")
                if result["warnings"]:
                    st.caption("Resolve the warnings above (re-run with a clearer instruction) before approving.")

# ---------- 4. Audit log ----------
with audit_tab:
    log = read_log()[::-1]
    st.caption(f"{len(log)} events, newest first.")
    st.dataframe([{k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in e.items()} for e in log],
                 use_container_width=True)
