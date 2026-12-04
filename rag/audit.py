"""Append-only audit trail: who asked/checked/drafted/approved what, with which model and sources."""
import getpass
import json
from datetime import datetime, timezone

from config import AUDIT_LOG
from rag.llm import provider_label


def log_event(action: str, user: str | None = None, **details) -> None:
    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "user": user or getpass.getuser(), "action": action, "model": provider_label(), **details}
    with AUDIT_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_log() -> list[dict]:
    if not AUDIT_LOG.exists():
        return []
    return [json.loads(line) for line in AUDIT_LOG.read_text(encoding="utf-8").splitlines() if line.strip()]
