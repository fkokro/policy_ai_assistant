"""Workflow 3 – Draft update: propose a revised section in the style of approved past models,
while legal text is inserted VERBATIM by code (the LLM never writes or paraphrases it),
then re-check the draft. Nothing is saved until a named analyst approves it."""
import difflib
import re
from datetime import datetime

from config import VERSIONS_DIR
from rag.audit import log_event
from rag.compliance import check_section, norm
from rag.llm import generate, parse_json

PLACEHOLDER = re.compile(r"\{\{\s*LEGAL_(\d+)\s*\}\}")

SYSTEM_PROMPT = """You help analysts update a section of a company management document.
Rewrite the CURRENT SECTION according to the analyst's instruction, following the structure, tone and
practices of the APPROVED PAST MANAGEMENT MODELS.
LEGAL TEXT RULES (strict):
- Never write, paraphrase, shorten or summarise legal requirements yourself.
- Wherever a legal requirement applies, put its placeholder (for example {{LEGAL_1}}) on its own line.
  The system will insert the exact approved wording.
- Never weaken a legal requirement (fewer steps, shorter periods, removed approvals).
Return JSON only: {"draft": "the full revised section in Markdown", "changes": ["short description of each change"]}"""


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 40]


def _unique_sections(hits, retriever, category, limit):
    ids = []
    for h in hits:
        if h["category"] == category and h["section_id"] not in ids:
            ids.append(h["section_id"])
    return [retriever.section(i) for i in ids[:limit]]


def propose_update(section: dict, instruction: str, retriever, k: int = 8, user=None) -> dict:
    if section["protected"]:
        return {"blocked": True, "message": "This section is protected legal text. Changes must come from "
                                            "Legal, not from AI-generated drafts."}

    query = f"{section['heading']}\n{instruction}\n{section['text'][:1000]}"
    hits = retriever.search(query, k=k, categories=["legal", "models"], exclude_source=section.get("source"))
    legal = _unique_sections(hits, retriever, "legal", 4)
    models = _unique_sections(hits, retriever, "models", 3)

    legal_block = "\n\n".join(f"{{{{LEGAL_{n}}}}} = {s['heading']} ({s['source']}):\n{s['text']}"
                              for n, s in enumerate(legal, 1)) or "(no legal text retrieved)"
    model_block = "\n\n".join(f"{s['heading']} ({s['source']}):\n{s['text']}" for s in models) or "(none)"
    prompt = (f"ANALYST INSTRUCTION: {instruction}\n\nCURRENT SECTION: {section['heading']}\n{section['text']}\n\n"
              f"APPROVED PAST MANAGEMENT MODELS:\n{model_block}\n\n"
              f"BINDING LEGAL TEXT (reference only by placeholder):\n{legal_block}\n\nReturn JSON only.")
    data = parse_json(generate(prompt, system=SYSTEM_PROMPT, temperature=0.2, json_mode=True)) or {}
    draft = str(data.get("draft", "")).strip()
    if not draft:
        return {"blocked": False, "error": "The model did not return a draft. Try again or rephrase the instruction."}

    warnings, used = [], []

    def insert_legal(match):
        n = int(match.group(1))
        if 1 <= n <= len(legal):
            used.append(legal[n - 1]["id"])
            s = legal[n - 1]
            return f"> **Legal requirement – {s['heading']} (verbatim):** " + s["text"].replace("\n", "\n> ")
        warnings.append(f"The model referenced LEGAL_{n}, which does not exist; it was removed.")
        return ""

    final = PLACEHOLDER.sub(insert_legal, draft)

    # Guardrail: legal wording that was in the original section must still be there.
    for s in legal:
        for sentence in _sentences(s["text"]):
            if norm(sentence) in norm(section["text"]) and norm(sentence) not in norm(final):
                warnings.append(f"Legal wording from '{s['heading']}' was removed: \"{sentence}\"")

    alignment = check_section({**section, "text": final}, retriever)
    log_event("draft_proposed", user, section=section["id"], instruction=instruction,
              legal_inserted=used, warnings=warnings, alignment=alignment["status"])
    return {"blocked": False, "draft": final, "changes": data.get("changes") or [], "warnings": warnings,
            "alignment": alignment, "legal_inserted": used}


def diff_text(original: str, draft: str) -> str:
    return "\n".join(difflib.unified_diff(original.splitlines(), draft.splitlines(),
                                          "current", "proposed", lineterm=""))


def save_version(section: dict, draft: str, reviewer: str, note: str = "") -> str:
    """Save an APPROVED draft as a new version file. The source document is never overwritten."""
    VERSIONS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^a-z0-9]+", "-", section["heading"].lower()).strip("-")[:50]
    path = VERSIONS_DIR / f"{stamp}_{slug}.md"
    path.write_text(
        f"---\nsource: {section['source']}\nsection: {section['heading']}\napproved_by: {reviewer}\n"
        f"approved_at: {stamp}\nnote: {note}\n---\n\n# {section['heading']}\n\n{draft}\n\n"
        f"## Change log (diff)\n\n```diff\n{diff_text(section['text'], draft)}\n```\n", encoding="utf-8")
    log_event("version_approved", reviewer, section=section["id"], file=str(path), note=note)
    return str(path)
