"""Bitácora acumulativa de sesiones en `docs/session-log.md`.

Cada entrada registra decisiones no triviales, excepciones notables y
aprendizajes transversales. La idea es rescatar el reasoning que se pierde
sesión a sesión (normalmente vive solo en el chat).

Las skills de generación escriben una entrada al final de su flujo. El
usuario también puede añadir notas manuales con `cm session-note`.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path


DOCS_DIR = Path("docs")
SESSION_LOG_FILENAME = "session-log.md"

HEADER = """# Session log del proyecto

_Bitácora acumulativa de decisiones, excepciones y aprendizajes. Se va_
_creciendo sesión a sesión — cada entrada es un snapshot del reasoning_
_del momento. Las skills de generación y el comando `cm session-note`_
_agregan entradas aquí._

"""


def _ensure_file() -> Path:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    out = DOCS_DIR / SESSION_LOG_FILENAME
    if not out.exists():
        out.write_text(HEADER, encoding="utf-8")
    return out


def append_entry(title: str, body: str) -> Path:
    """Agrega una entrada al session-log con timestamp UTC."""
    out = _ensure_file()
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    entry = f"\n## {timestamp} — {title.strip()}\n\n{body.strip()}\n"
    with out.open("a", encoding="utf-8") as f:
        f.write(entry)
    return out
