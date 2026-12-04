# Context for Claude Code

- I'm an experienced data scientist building my first LLM/RAG system, for an AI Engineer interview.
  Explain changes in plain terms and connect them to data science ideas I know (evaluation ≈ back-testing,
  recall vs precision, labelled test sets).
- Windows + Git Bash in VS Code. Venv activates with `source .venv/Scripts/activate`.
- This is a PRIVATE internal tool for management/legal documents:
  - Never send document text to external services unless LLM_PROVIDER=gemini is explicitly set (fictional samples only).
  - Legal text (category "legal" or protected headings) must never be paraphrased by the LLM; drafting.py
    inserts it verbatim via {{LEGAL_n}} placeholders. Keep that guarantee in any change.
  - The tool reviews documents, not employees. Keep the human-approval step and the audit log.
- Never commit real documents, .env, index/, audit/ or versions/ (see .gitignore).
- Keep code simple; I must be able to explain every line.
- Entry points: `python -m rag.ingest`, `streamlit run app.py`, `python -m eval.evaluate`,
  `python -m rag.pipeline "question"`.




## What changed from the public "doc Q&A" version, and why

| Concern | Public demo | Internal version |
|---|---|---|
| Data privacy | Text sent to a cloud API | Local LLM (Ollama) + local embeddings: proprietary text never leaves the machine/server |
| Document structure | Blind 800-character windows | Split by section headings; each chunk knows its section, file and category |
| Legal text | Treated like any text | Tagged 🔒; the LLM may only reference it by placeholder, code inserts the exact wording; 🔒 sections can't be AI-rewritten |
| Trust in output | Citations | Citations **plus** quote verification: every quoted requirement must exist word-for-word in the source |
| Decisions | n/a | Advisory only; named human approval; changes saved as new versions, originals never overwritten |
| Accountability | none | Append-only audit log (who, when, what, which model, which sources) |
| Evaluation | Retrieval hit@k | Labelled alignment test set: recall on real problems prioritised (a missed conflict is the costly error) |