"""Measure the alignment checker against sections with known answers (a labelled test set).

Because a missed conflict could lead to an unlawful decision about an employee, RECALL on problems
(how many real problems we flag) matters more than precision (how many flags are real).

Run:  python -m eval.evaluate
"""
import json
from pathlib import Path

from rag.compliance import check_section
from rag.ingest import load_sections
from rag.retriever import Retriever


def main() -> None:
    spec = json.loads(Path("eval/alignment_cases.json").read_text(encoding="utf-8"))
    sections = load_sections(Path(spec["document"]))
    retriever = Retriever()
    tp = fp = fn = tn = exact = 0
    quotes = verified = 0

    for case in spec["cases"]:
        section = next((s for s in sections if case["heading_contains"].lower() in s["heading"].lower()), None)
        if section is None:
            print(f"[skip] no section matching '{case['heading_contains']}'")
            continue
        result = check_section(section, retriever)
        predicted_problem = result["status"] != "Aligned"   # Needs review also counts as a flag for a human
        actual_problem = case["expected"] != "Aligned"
        tp += predicted_problem and actual_problem
        fp += predicted_problem and not actual_problem
        fn += actual_problem and not predicted_problem
        tn += not predicted_problem and not actual_problem
        exact += result["status"] == case["expected"]
        quotes += len(result["issues"])
        verified += sum(i["quote_verified"] for i in result["issues"])
        print(f"{section['heading']:35} expected={case['expected']:20} got={result['status']}")

    n = tp + fp + fn + tn
    print("\n=== Summary ===")
    print(f"Exact status accuracy : {exact}/{n}")
    print(f"Problem recall        : {tp}/{tp + fn}  (real problems that were flagged)")
    print(f"Problem precision     : {tp}/{tp + fp}  (flags that were real problems)")
    print(f"Citation verification : {verified}/{quotes} quotes found word-for-word in the source")


if __name__ == "__main__":
    main()
