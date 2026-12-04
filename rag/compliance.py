"""Workflow 2 – Alignment check: compare each section of a current document with the legal
requirements and approved past models, and flag conflicts with exact, verified quotes."""
from rag.audit import log_event
from rag.llm import generate, parse_json

STATUSES = ["Aligned", "Conflict", "Missing requirement", "Needs review"]

SYSTEM_PROMPT = """You are a careful policy-compliance reviewer for internal analysts.
Compare ONE section of the CURRENT management document with the numbered REFERENCE passages.
LEGAL passages are binding requirements. Past management model passages show approved practice but are not binding.
Choose exactly one status:
- "Aligned": consistent with every relevant legal passage.
- "Conflict": contradicts a legal passage (skips a required step, shortens a required period, removes a required approval, etc.).
- "Missing requirement": does not contradict, but leaves out a legal requirement that clearly applies to this topic.
- "Needs review": the references are not clearly relevant, or you are unsure.
For every issue give the reference number and an EXACT quote copied word for word from that reference passage.
You review documents only. Never judge or mention any individual employee.
Return JSON only: {"status": "...", "summary": "one or two sentences", "issues": [{"problem": "...", "reference": 1, "quote": "..."}]}"""


def norm(text: str) -> str:
    return " ".join(str(text).lower().split())


def check_section(section: dict, retriever, k: int = 5) -> dict:
    query = f"{section['heading']}\n{section['text'][:1500]}"
    refs = retriever.search(query, k=k, categories=["legal", "models"], exclude_source=section.get("source"))
    base = {"heading": section["heading"], "section_id": section.get("id"), "references": refs}
    if not refs:
        return {**base, "status": "Needs review", "summary": "No reference passages found.", "issues": []}

    ref_block = "\n\n".join(
        f"[{i}] ({'LEGAL – binding' if r['category'] == 'legal' else 'Past management model'}; "
        f"{r['source']} › {r['section']})\n{r['text']}" for i, r in enumerate(refs, 1))
    prompt = (f"REFERENCE PASSAGES:\n{ref_block}\n\nCURRENT DOCUMENT SECTION: {section['heading']}\n"
              f"{section['text']}\n\nReturn JSON only.")
    data = parse_json(generate(prompt, system=SYSTEM_PROMPT, temperature=0, json_mode=True)) or {}

    status = data.get("status") if data.get("status") in STATUSES else "Needs review"
    issues = []
    for issue in data.get("issues") or []:
        if not isinstance(issue, dict):
            continue
        try:
            ref = int(issue.get("reference"))
        except (TypeError, ValueError):
            ref = None
        valid = ref is not None and 1 <= ref <= len(refs)
        quote = str(issue.get("quote", "")).strip()
        issues.append({
            "problem": str(issue.get("problem", "")).strip(),
            "source": f"{refs[ref - 1]['source']} › {refs[ref - 1]['section']}" if valid else "unknown",
            "quote": quote,
            # Guardrail: the quote must really exist in the cited passage, or it is flagged for a human.
            "quote_verified": bool(valid and quote and norm(quote) in norm(refs[ref - 1]["text"])),
        })
    if status == "Aligned" and issues:
        status = "Needs review"  # contradictory output: escalate rather than trust it
    return {**base, "status": status, "summary": str(data.get("summary", "")).strip(), "issues": issues}


def check_document(sections: list[dict], retriever, document: str = "", user=None) -> list[dict]:
    results = [check_section(s, retriever) for s in sections]
    counts = {s: sum(r["status"] == s for r in results) for s in STATUSES}
    log_event("alignment_check", user, document=document, sections=len(results), counts=counts)
    return results


def report_markdown(results: list[dict], document: str) -> str:
    lines = [f"# Alignment report: {document}", "",
             "_Advisory output. Every Conflict / Missing requirement must be confirmed by HR and Legal._", ""]
    for r in results:
        lines += [f"## {r['heading']} — {r['status']}", r["summary"], ""]
        for i in r["issues"]:
            flag = "verified quote" if i["quote_verified"] else "QUOTE NOT FOUND IN SOURCE – check manually"
            lines.append(f"- {i['problem']}  \n  Source: {i['source']} ({flag})  \n  > {i['quote']}")
        lines.append("")
    return "\n".join(lines)
