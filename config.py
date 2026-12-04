"""All settings in one place. Secrets and model choices come from .env, never from code."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DOCS_DIR = Path("docs")              # docs/legal, docs/models, docs/current
INDEX_DIR = Path("index")            # embeddings + chunk metadata (stays on your machine)
VERSIONS_DIR = Path("versions")      # approved drafts are saved here; originals are never overwritten
AUDIT_LOG = Path("audit/audit_log.jsonl")

# Folder name -> what it means. A file's folder decides its category.
CATEGORIES = {
    "legal": "Legal & compliance requirements (binding, never rewritten by AI)",
    "models": "Approved past management models",
    "current": "Current management documents being reviewed or updated",
}

# Sections whose HEADING contains one of these words are treated as protected legal text,
# even inside a combined document that is not in docs/legal.
PROTECTED_HEADING_KEYWORDS = [
    "legal", "compliance", "termination", "disciplin", "retaliation", "harassment",
    "discrimination", "protected leave", "privacy", "regulat",
]

EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"  # runs locally: document text never leaves the machine
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150

# LLM: "ollama" = a model running on your own machine/server (private).
#      "gemini" = Google's API: fine for the FICTIONAL sample docs, never for proprietary documents.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama").lower()
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
