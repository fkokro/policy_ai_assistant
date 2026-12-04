"""Load management documents, split them by SECTION (headings), tag each section with its category
and whether it is protected legal text, embed the chunks locally, and save an index.

Run:  python -m rag.ingest
"""
import json
import re
from datetime import date
from pathlib import Path

import numpy as np

from config import (CATEGORIES, CHUNK_OVERLAP, CHUNK_SIZE, DOCS_DIR, EMBED_MODEL, INDEX_DIR,
                    PROTECTED_HEADING_KEYWORDS)

SUPPORTED = {".pdf", ".docx", ".md", ".txt"}

MARKDOWN_HEADING = re.compile(r"^#{1,6}\s+(.+)$")
OTHER_HEADINGS = [
    re.compile(r"^((?:section|article|policy|part)\s+[\w.\-]+.*)$", re.I),  # "Section 4.2 Discipline"
    re.compile(r"^(\d+(?:\.\d+)*[.)]?\s+\S.*)$"),                            # "4.2 Discipline"
    re.compile(r"^([A-Z][A-Z0-9 &/,\-]{3,80})$"),                           # "PERFORMANCE MANAGEMENT"
]


def read_text(source, name: str | None = None) -> str:
    """Read a Path or an uploaded file object (.pdf, .docx, .md, .txt) into plain text.
    Word headings become '# Heading' lines so sections can be detected."""
    name = (name or str(source)).lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader
        return "\n".join(page.extract_text() or "" for page in PdfReader(source).pages)
    if name.endswith(".docx"):
        from docx import Document
        doc = Document(source)
        lines = []
        for p in doc.paragraphs:
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name or "").lower() if p.style is not None else ""
            lines.append(f"# {text}" if style.startswith(("heading", "title")) else text)
        for table in doc.tables:  # tables are appended after the body text
            for row in table.rows:
                lines.append(" | ".join(cell.text.strip() for cell in row.cells))
        return "\n".join(lines)
    if hasattr(source, "read"):
        data = source.read()
        return data.decode("utf-8", errors="ignore") if isinstance(data, bytes) else data
    return Path(source).read_text(encoding="utf-8", errors="ignore")


def _heading(line: str) -> str | None:
    s = line.strip()
    if not s or len(s) > 100:
        return None
    m = MARKDOWN_HEADING.match(s)
    if m:
        return m.group(1).strip()
    for pattern in OTHER_HEADINGS:
        m = pattern.match(s)
        if m and not s.endswith((".", ",", ";", ":")):  # a sentence or list item, not a heading
            return m.group(1).strip()
    return None


def is_protected(category: str, heading: str) -> bool:
    return category == "legal" or any(k in heading.lower() for k in PROTECTED_HEADING_KEYWORDS)


def sections_from_text(text: str, source: str, category: str, version: str = "") -> list[dict]:
    """Split text into sections at headings. Text before the first heading becomes 'Introduction'."""
    raw, heading, body = [], "Introduction", []
    for line in text.splitlines():
        h = _heading(line)
        if h:
            raw.append((heading, body))
            heading, body = h, []
        elif line.strip():
            body.append(line.strip())
    raw.append((heading, body))

    stem = Path(source).stem
    sections = []
    for heading, body in raw:
        content = "\n".join(body).strip()
        if not content:  # e.g. a document title with nothing under it
            continue
        sections.append({
            "id": f"{stem}::{len(sections):02d}",
            "source": Path(source).name,
            "category": category,
            "heading": heading,
            "text": content,
            "protected": is_protected(category, heading),
            "version": version,
        })
    return sections


def load_sections(path: Path) -> list[dict]:
    path = Path(path)
    category = path.parent.name if path.parent.name in CATEGORIES else "current"
    version = date.fromtimestamp(path.stat().st_mtime).isoformat()
    return sections_from_text(read_text(path), path.name, category, version)


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Long sections are split into overlapping windows; short sections stay whole."""
    text = " ".join(text.split())
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            space = text.rfind(" ", start, end)
            if space > start + size // 2:
                end = space
        chunks.append(text[start:end].strip())
        if end == len(text):
            break
        start = end - overlap
    return [c for c in chunks if c]


def document_paths() -> list[Path]:
    return sorted(p for p in DOCS_DIR.rglob("*") if p.suffix.lower() in SUPPORTED)


def build_index() -> dict:
    from sentence_transformers import SentenceTransformer

    sections, chunks = {}, []
    for path in document_paths():
        for s in load_sections(path):
            sections[s["id"]] = s
            for j, piece in enumerate(chunk_text(s["text"])):
                chunks.append({"id": f"{s['id']}-c{j}", "section_id": s["id"], "source": s["source"],
                               "category": s["category"], "section": s["heading"],
                               "protected": s["protected"], "text": piece})
    if not chunks:
        raise RuntimeError(f"No {sorted(SUPPORTED)} files found under {DOCS_DIR.resolve()}")

    model = SentenceTransformer(EMBED_MODEL)
    # The heading is embedded with the text so "Remote Work" chunks match remote-work questions.
    vectors = model.encode([f"{c['section']}\n{c['text']}" for c in chunks],
                           normalize_embeddings=True, show_progress_bar=True, batch_size=32)

    INDEX_DIR.mkdir(exist_ok=True)
    np.save(INDEX_DIR / "vectors.npy", vectors.astype("float32"))
    (INDEX_DIR / "chunks.json").write_text(json.dumps(chunks, indent=1), encoding="utf-8")
    (INDEX_DIR / "sections.json").write_text(json.dumps(sections, indent=1), encoding="utf-8")
    stats = {"files": len(document_paths()), "sections": len(sections), "chunks": len(chunks),
             "protected_sections": sum(s["protected"] for s in sections.values())}
    print(f"Index built: {stats}")
    return stats


if __name__ == "__main__":
    build_index()
