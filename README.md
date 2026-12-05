# Management Policy Assistant (private RAG for internal analysts)

The Business Problem

Organizations maintain management models, HR policies, job aids, procedural guidance, and legal employment requirements. Analysts are responsible for updating and creating new management documents while ensuring they remain aligned with legal obligations and previously approved organizational standards. As the document repository grows, manually finding relevant requirements and verifying compliance becomes time-consuming and error-prone.

Instead of searching through:
* PTO policies
* Vacation policies
* Code of conduct
* Attendance policies
* Job aids
* Management model templates
* Legal requirements

an analyst can query the knowledge base.


> The documents in `docs/` are **fictional samples** (Acme Corp) so the project can be shared publicly.
> Real company documents go in the same folders and are blocked from Git by `.gitignore`.

## Architecture

![Architecture Image](images/Architecture.png)


## Setup (Git Bash, Windows)

```bash
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
cp .env.example .env
```

**Private LLM (default):** install Ollama from https://ollama.com, open it, then:
```bash
ollama pull llama3.2        # small and fast; a larger model (e.g. 8B) reasons better if your PC can run it
```
**For a quick demo on the fictional samples only**, you can instead set `LLM_PROVIDER=gemini` and a
`GEMINI_API_KEY` in `.env`.

## Run

```bash
python -m rag.ingest                    # index everything in docs/
streamlit run app.py                    # open the analyst UI
python -m eval.evaluate                 # score the alignment checker
python -m rag.pipeline "How many warnings are required before a termination?"
```

## How an analyst uses it

1. **Load documents.** Put legal requirements in `docs/legal`, approved past models in `docs/models`, and the
   document under review in `docs/current` (Word, PDF or Markdown). One combined file works too: sections
   whose headings mention legal topics (see `PROTECTED_HEADING_KEYWORDS` in `config.py`) are locked 🔒.
   Click **Rebuild index**.
2. **Ask:** "What has to happen before someone is terminated?" Answers cite sections; legal text is quoted.
3. **Check alignment:** pick (or upload) the current document → each section gets ✅ Aligned, ❌ Conflict,
   ⚠️ Missing requirement or 🔍 Needs review, with the exact legal quote. Download the report for HR/Legal.
4. **Draft update:** pick a section, say what should change. Review the side-by-side draft, the diff and the
   automatic re-check, then approve with your name. The approved version is saved in `versions/`.
5. **Audit log:** every step above is recorded.

## Deploying it inside a company (next steps)
- Run on an internal server or VM, behind company single sign-on; never expose it to the internet.
- Serve the LLM internally (Ollama/vLLM on a GPU server) or use an enterprise cloud contract that
  guarantees no training on your data and keeps data in-region.
- Replace the NumPy index with a vector database that supports access control per document.
- Move the audit log to a database; restrict who can approve versions; have Legal own `docs/legal`.
- Grow the labelled test set with real past reviews and re-run it whenever prompts, models or documents change.
