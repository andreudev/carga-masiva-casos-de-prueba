"""Renderizado del backlog del proyecto (índice ligero) a `docs/backlog.md`.

Se consume desde el CLI con `cm backlog-sync`. El archivo resultante es una
de las fuentes de verdad para las skills: les permite descubrir HUs
relacionadas (por épica / sprint / issuelinks) sin tener que descargar la
descripción completa de cada HU.

Convive en `docs/` con cualquier otro material de contexto manual (glosarios,
notas por HU, decisiones de producto, PDFs de arquitectura) que el usuario
adjunte al repo. Todo el contenido de `docs/` es contexto del proyecto.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path


DOCS_DIR = Path("docs")
BACKLOG_FILENAME = "backlog.md"


def _find_epic(fields: dict) -> dict | None:
    parent = fields.get("parent") or {}
    parent_type = ((parent.get("fields") or {}).get("issuetype") or {}).get("name", "")
    if parent and parent_type.lower() == "epic":
        return {
            "key": parent.get("key", ""),
            "summary": (parent.get("fields") or {}).get("summary", ""),
        }
    epic_link = fields.get("customfield_10014")
    if isinstance(epic_link, str) and epic_link:
        return {"key": epic_link, "summary": ""}
    return None


def _find_sprints(fields: dict) -> list[str]:
    names: list[str] = []
    for key, value in fields.items():
        if not key.startswith("customfield_") or not isinstance(value, list):
            continue
        for entry in value:
            if isinstance(entry, dict) and entry.get("name") and "state" in entry:
                names.append(entry["name"])
    return names


def _extract_links(fields: dict) -> list[dict]:
    out: list[dict] = []
    for link in fields.get("issuelinks", []) or []:
        direction, other = None, None
        if link.get("outwardIssue"):
            direction = (link.get("type") or {}).get("outward", "relates to")
            other = link["outwardIssue"]
        elif link.get("inwardIssue"):
            direction = (link.get("type") or {}).get("inward", "relates to")
            other = link["inwardIssue"]
        if not other:
            continue
        out.append(
            {
                "direction": direction,
                "key": other.get("key", ""),
                "summary": (other.get("fields") or {}).get("summary", ""),
            }
        )
    return out


def summarize_issues(issues: list[dict]) -> list[dict]:
    """Normaliza los issues crudos de Jira a un dict simple por HU."""
    out: list[dict] = []
    for raw in issues:
        f = raw.get("fields", {})
        out.append(
            {
                "key": raw.get("key", ""),
                "summary": f.get("summary", ""),
                "type": (f.get("issuetype") or {}).get("name", ""),
                "status": (f.get("status") or {}).get("name", ""),
                "labels": f.get("labels", []) or [],
                "sprints": _find_sprints(f),
                "epic": _find_epic(f),
                "links": _extract_links(f),
            }
        )
    return out


def render_backlog_md(project_key: str, summaries: list[dict]) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    by_epic: dict[str, list[dict]] = {}
    no_epic: list[dict] = []
    by_sprint: dict[str, list[dict]] = {}
    no_sprint: list[dict] = []

    for s in summaries:
        if s["epic"]:
            k = f"{s['epic']['key']} — {s['epic']['summary']}".strip(" —")
            by_epic.setdefault(k, []).append(s)
        else:
            no_epic.append(s)
        if s["sprints"]:
            for sp in s["sprints"]:
                by_sprint.setdefault(sp, []).append(s)
        else:
            no_sprint.append(s)

    lines: list[str] = []
    lines.append(f"# Backlog {project_key}")
    lines.append("")
    lines.append(f"_Última sincronización: {timestamp}_")
    lines.append(f"_Total: {len(summaries)} HUs_")
    lines.append("")
    lines.append("> Fuente de verdad para las skills del proyecto. Actualiza con `cm backlog-sync`.")
    lines.append("> Las HUs descargadas en detalle viven en `workspace/<KEY>/HU.md` (+ adjuntos).")
    lines.append("")

    lines.append("## Índice completo")
    lines.append("")
    for s in summaries:
        labels = ", ".join(s["labels"]) if s["labels"] else "—"
        sprint = ", ".join(s["sprints"]) if s["sprints"] else "—"
        epic = f"{s['epic']['key']} — {s['epic']['summary']}" if s["epic"] else "—"
        lines.append(f"- **{s['key']}** — {s['summary']}")
        lines.append(f"  - Tipo: {s['type']} · Estado: {s['status']} · Sprint: {sprint} · Épica: {epic}")
        if s["labels"]:
            lines.append(f"  - Labels: {labels}")
        if s["links"]:
            grouped: dict[str, list[str]] = {}
            for link in s["links"]:
                grouped.setdefault(link["direction"], []).append(link["key"])
            parts = [f"{direction} → {', '.join(keys)}" for direction, keys in grouped.items()]
            lines.append(f"  - Links: {'; '.join(parts)}")
    lines.append("")

    lines.append("## Por épica")
    lines.append("")
    for epic_key, items in sorted(by_epic.items()):
        lines.append(f"### {epic_key}")
        for s in items:
            lines.append(f"- {s['key']} — {s['summary']}")
        lines.append("")
    if no_epic:
        lines.append("### (sin épica)")
        for s in no_epic:
            lines.append(f"- {s['key']} — {s['summary']}")
        lines.append("")

    lines.append("## Por sprint")
    lines.append("")
    for sprint_name, items in sorted(by_sprint.items()):
        lines.append(f"### {sprint_name}")
        keys_line = ", ".join(s["key"] for s in items)
        lines.append(keys_line)
        lines.append("")
    if no_sprint:
        lines.append("### (sin sprint asignado)")
        keys_line = ", ".join(s["key"] for s in no_sprint)
        lines.append(keys_line)
        lines.append("")

    return "\n".join(lines) + "\n"


def write_backlog(project_key: str, summaries: list[dict]) -> Path:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = DOCS_DIR / BACKLOG_FILENAME
    out_path.write_text(render_backlog_md(project_key, summaries), encoding="utf-8")
    return out_path
