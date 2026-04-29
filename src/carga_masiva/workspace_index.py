"""Renderizado de `docs/workspace-index.md`: estado del trabajo local.

Complementa a `docs/backlog.md` (que es todo Jira) listando solo las HUs
que hemos descargado y/o procesado en este repo. Es una fuente de verdad
dinámica: crece con cada `cm fetch` y cada generación de `tests.md`.

Las skills lo consultan para:
- Saber qué HUs están disponibles en disco sin globbear el workspace entero.
- Identificar HUs hermanas ya procesadas cuyo `tests.md` puede servir de
  referencia de patrones y estilo del proyecto.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path


WORKSPACE_DIR = Path("workspace")
DOCS_DIR = Path("docs")
INDEX_FILENAME = "workspace-index.md"

HU_TITLE_RE = re.compile(r"^#\s+(\S+)\s*—\s*(.+)$")
CP_HEADER_RE = re.compile(r"^\[CP-[A-Za-z0-9_\-]+\]\s*$")


def _hu_title(hu_md: Path) -> str:
    try:
        for line in hu_md.read_text(encoding="utf-8").splitlines():
            m = HU_TITLE_RE.match(line.strip())
            if m:
                return m.group(2).strip()
            if line.strip().startswith("# "):
                return line.strip()[2:].strip()
            if line.strip():
                break
    except Exception:
        pass
    return ""


def _count_cps(tests_md: Path) -> int:
    try:
        return sum(
            1 for line in tests_md.read_text(encoding="utf-8").splitlines()
            if CP_HEADER_RE.match(line.strip())
        )
    except Exception:
        return 0


def _count_tests_json(tests_json: Path) -> int:
    try:
        data = json.loads(tests_json.read_text(encoding="utf-8"))
        return len(data) if isinstance(data, list) else 0
    except Exception:
        return 0


def _last_mod(paths: list[Path]) -> str:
    best = 0.0
    for p in paths:
        if p.exists():
            best = max(best, p.stat().st_mtime)
    if best == 0:
        return ""
    return datetime.fromtimestamp(best, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")


def _sort_key(name: str) -> tuple[str, int]:
    if "-" in name:
        left, right = name.split("-", 1)
        return (left, int(right) if right.isdigit() else 0)
    return (name, 0)


def collect_workspace_state() -> list[dict]:
    if not WORKSPACE_DIR.exists():
        return []
    rows: list[dict] = []
    for d in sorted(WORKSPACE_DIR.iterdir(), key=lambda p: _sort_key(p.name)):
        if not d.is_dir():
            continue
        hu_md = d / "HU.md"
        tests_md = d / "tests.md"
        tests_json = d / "tests.json"
        import_result = d / "import_result.json"
        if not hu_md.exists() and not tests_md.exists():
            continue
        attachments = sorted(
            p.name for p in d.iterdir()
            if p.suffix.lower() in {".md", ".pdf", ".txt"}
            and p.name not in {"HU.md", "tests.md", "tests.json", "import_result.json"}
        )
        rows.append({
            "key": d.name,
            "title": _hu_title(hu_md) if hu_md.exists() else "",
            "has_hu": hu_md.exists(),
            "has_tests_md": tests_md.exists(),
            "has_tests_json": tests_json.exists(),
            "has_imported": import_result.exists(),
            "cp_count": _count_cps(tests_md) if tests_md.exists() else 0,
            "json_test_count": _count_tests_json(tests_json) if tests_json.exists() else 0,
            "attachments": attachments,
            "last_mod": _last_mod([hu_md, tests_md, tests_json, import_result]),
        })
    return rows


def render_index(rows: list[dict]) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    total = len(rows)
    with_hu = sum(1 for r in rows if r["has_hu"])
    with_tests_md = sum(1 for r in rows if r["has_tests_md"])
    with_tests_json = sum(1 for r in rows if r["has_tests_json"])
    with_imported = sum(1 for r in rows if r["has_imported"])
    total_cps = sum(r["cp_count"] for r in rows)

    lines: list[str] = []
    lines.append("# Índice del workspace")
    lines.append("")
    lines.append(f"_Última actualización: {timestamp}_")
    lines.append(f"_HUs en workspace: {total}_")
    lines.append("")
    lines.append("> Complementa a `docs/backlog.md` (índice de Jira) mostrando solo lo")
    lines.append("> que hemos descargado y/o procesado en este repo. Este archivo crece")
    lines.append("> con cada `cm fetch` y cada generación de `tests.md`. Refresca con")
    lines.append("> `cm workspace-index`.")
    lines.append("")
    lines.append("## Resumen")
    lines.append("")
    lines.append(f"- Con HU.md descargada: **{with_hu}**")
    lines.append(f"- Con tests.md generado: **{with_tests_md}** (total {total_cps} casos)")
    lines.append(f"- Con tests.json listo: **{with_tests_json}**")
    lines.append(f"- Con import ejecutado (import_result.json): **{with_imported}**")
    lines.append("")
    lines.append("## Estado por HU")
    lines.append("")
    lines.append("| HU | Título | HU | tests.md | tests.json | Adjuntos | Última mod |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for r in rows:
        hu_mark = "✓" if r["has_hu"] else "—"
        tests_md_mark = f"✓ ({r['cp_count']} CP)" if r["has_tests_md"] else "—"
        tests_json_mark = f"✓ ({r['json_test_count']})" if r["has_tests_json"] else "—"
        attachments = ", ".join(r["attachments"]) if r["attachments"] else "—"
        title = r["title"] or "—"
        if len(title) > 80:
            title = title[:77] + "…"
        lines.append(
            f"| {r['key']} | {title} | {hu_mark} | {tests_md_mark} | {tests_json_mark} | {attachments} | {r['last_mod']} |"
        )
    lines.append("")

    pendientes = [r["key"] for r in rows if r["has_hu"] and not r["has_tests_md"]]
    if pendientes:
        lines.append("## Pendientes de generar tests.md")
        lines.append("")
        lines.append(", ".join(pendientes))
        lines.append("")

    return "\n".join(lines) + "\n"


def write_index() -> tuple[Path, int]:
    rows = collect_workspace_state()
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = DOCS_DIR / INDEX_FILENAME
    out_path.write_text(render_index(rows), encoding="utf-8")
    return out_path, len(rows)
