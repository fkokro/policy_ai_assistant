"""Workflow 1 – Ask: answer questions from the management documents, with citations.

Quick test:  python -m rag.pipeline "How many warnings before a termination?"
"""
import sys

from rag.audit import log_event
from rag.llm import generate
from rag.retriever import Retriever

SYSTEM_PROMPT = (
    "You answer questions for internal analysts using ONLY the numbered passages from company management "
    "documents. Cite passages inline like [1]. Passages marked LEGAL are binding: quote them exactly "
    "instead of paraphrasing. If the passages do not answer the question, say: \"I don't know based on "
    "these documents.\" Never invent policy. You do not make decisions about individual employees: for "
    "questions about disciplining or terminating a specific person, state that the decision belongs to "
    "HR and Legal."
)
MIN_SCORE = 0.25


def build_prompt(question: str, hits: list[dict]) -> str:
    context = "\n\n".join(
        f"[{i}] ({'LEGAL – binding' if h['category'] == 'legal' else h['category']}; "
        f"{h['source']} › {h['section']})\n{h['text']}" for i, h in enumerate(hits, 1))
    return f"Passages:\n{context}\n\nQuestion: {question}\nAnswer:"


def answer(question: str, retriever: Retriever, k: int = 5, categories=None, user=None) -> dict:
    hits = retriever.search(question, k=k, categories=categories)
    if not hits or hits[0]["score"] < MIN_SCORE:
        result = "I don't know based on these documents."
    else:
        result = generate(build_prompt(question, hits), system=SYSTEM_PROMPT)
    log_event("ask", user, question=question, answer=result, sources=[h["id"] for h in hits])
    return {"answer": result, "sources": hits}


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "How many warnings are required before a termination?"
    out = answer(q, Retriever())
    print(out["answer"], "\n\nSources:")
    for i, s in enumerate(out["sources"], 1):
        print(f"  [{i}] {s['category']:8} {s['source']} › {s['section']}  score={s['score']:.2f}")
