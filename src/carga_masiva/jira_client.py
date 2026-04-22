from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import httpx


ALLOWED_ATTACHMENT_EXTS = {".md", ".pdf", ".txt"}
RESERVED_WORKSPACE_NAMES = {"HU.md", "tests.md", "tests.json", "import_result.json"}


@dataclass
class JiraAttachment:
    filename: str
    size: int
    mime_type: str
    content_url: str

    @property
    def extension(self) -> str:
        return Path(self.filename).suffix.lower()

    @property
    def is_allowed(self) -> bool:
        return self.extension in ALLOWED_ATTACHMENT_EXTS


@dataclass
class JiraIssue:
    key: str
    summary: str
    description: str
    issue_type: str
    status: str
    project_key: str
    sprint: str | None
    labels: list[str]
    raw: dict
    attachments: list[JiraAttachment] = field(default_factory=list)


class JiraClient:
    def __init__(
        self,
        base_url: str | None = None,
        email: str | None = None,
        api_token: str | None = None,
    ) -> None:
        base_url = base_url or os.environ.get("JIRA_BASE_URL")
        email = email or os.environ.get("JIRA_EMAIL")
        api_token = api_token or os.environ.get("JIRA_API_TOKEN")
        if not (base_url and email and api_token):
            raise RuntimeError(
                "Faltan credenciales de Jira. Define JIRA_BASE_URL, JIRA_EMAIL y JIRA_API_TOKEN "
                "(puedes copiarlos desde .env.example)."
            )
        self._base_url = base_url.rstrip("/")
        self._client = httpx.Client(
            auth=(email, api_token),
            headers={"Accept": "application/json"},
            timeout=30.0,
        )

    def get_issue(self, key: str) -> JiraIssue:
        r = self._client.get(
            f"{self._base_url}/rest/api/3/issue/{key}",
            params={"fields": "*all"},
        )
        r.raise_for_status()
        data = r.json()
        fields = data.get("fields", {})

        return JiraIssue(
            key=data["key"],
            summary=fields.get("summary", ""),
            description=_adf_to_text(fields.get("description")).strip(),
            issue_type=(fields.get("issuetype") or {}).get("name", ""),
            status=(fields.get("status") or {}).get("name", ""),
            project_key=(fields.get("project") or {}).get("key", ""),
            sprint=_find_active_sprint(fields),
            labels=fields.get("labels", []) or [],
            raw=data,
            attachments=_parse_attachments(fields.get("attachment") or []),
        )

    def download_attachments(self, issue: JiraIssue, output_dir: Path) -> tuple[list[str], list[str]]:
        """Descarga sólo adjuntos .md/.pdf/.txt a `output_dir` (sin subcarpeta).
        Devuelve (guardados, saltados) con los nombres originales.
        """
        output_dir.mkdir(parents=True, exist_ok=True)
        saved: list[str] = []
        skipped: list[str] = []
        for att in issue.attachments:
            if not att.is_allowed:
                skipped.append(att.filename)
                continue
            target_name = att.filename
            if target_name in RESERVED_WORKSPACE_NAMES:
                target_name = f"attachment_{target_name}"
            dest = output_dir / target_name
            with self._client.stream(
                "GET",
                att.content_url,
                headers={"Accept": "*/*"},
                follow_redirects=True,
            ) as resp:
                resp.raise_for_status()
                with dest.open("wb") as fh:
                    for chunk in resp.iter_bytes():
                        fh.write(chunk)
            saved.append(target_name)
        return saved, skipped

    def fetch_backlog(self, project_key: str, max_results: int = 5000) -> list[dict]:
        """Descarga metadata ligera (sin descripción) de todas las HUs del proyecto.
        Devuelve los issues raw de Jira paginados."""
        jql = f"project = {project_key} ORDER BY key ASC"
        issues: list[dict] = []
        token: str | None = None
        while len(issues) < max_results:
            body: dict = {
                "jql": jql,
                "fields": [
                    "summary",
                    "status",
                    "issuetype",
                    "labels",
                    "issuelinks",
                    "parent",
                    "customfield_10020",
                    "customfield_10014",
                ],
                "maxResults": min(100, max_results - len(issues)),
            }
            if token:
                body["nextPageToken"] = token
            r = self._client.post(f"{self._base_url}/rest/api/3/search/jql", json=body)
            r.raise_for_status()
            data = r.json()
            batch = data.get("issues", [])
            issues.extend(batch)
            token = data.get("nextPageToken")
            if not token or not batch:
                break
        return issues

    def search_keys(self, jql: str, max_results: int = 500) -> list[str]:
        keys: list[str] = []
        token: str | None = None
        while len(keys) < max_results:
            body: dict = {
                "jql": jql,
                "fields": ["summary"],
                "maxResults": min(100, max_results - len(keys)),
            }
            if token:
                body["nextPageToken"] = token
            r = self._client.post(f"{self._base_url}/rest/api/3/search/jql", json=body)
            r.raise_for_status()
            data = r.json()
            batch = data.get("issues", [])
            keys.extend(i["key"] for i in batch)
            token = data.get("nextPageToken")
            if not token or not batch:
                break
        return keys

    def close(self) -> None:
        self._client.close()


def has_linked_tests(issue: JiraIssue) -> bool:
    links = (issue.raw.get("fields") or {}).get("issuelinks", []) or []
    for link in links:
        for side_key in ("inwardIssue", "outwardIssue"):
            side = link.get(side_key)
            if not side:
                continue
            itype = ((side.get("fields") or {}).get("issuetype") or {}).get("name", "")
            if itype.lower() == "test":
                return True
    return False


def issue_to_markdown(issue: JiraIssue) -> str:
    labels = ", ".join(issue.labels) if issue.labels else "—"
    body = (
        f"# {issue.key} — {issue.summary}\n\n"
        f"- **Proyecto:** {issue.project_key}\n"
        f"- **Tipo:** {issue.issue_type}\n"
        f"- **Estado:** {issue.status}\n"
        f"- **Sprint:** {issue.sprint or '—'}\n"
        f"- **Labels:** {labels}\n\n"
        f"## Descripción\n\n{issue.description or '_(vacía)_'}\n"
    )
    if issue.attachments:
        allowed = [a for a in issue.attachments if a.is_allowed]
        skipped = [a for a in issue.attachments if not a.is_allowed]
        body += "\n## Adjuntos\n\n"
        if allowed:
            body += "Descargados al lado del `HU.md`:\n"
            for a in allowed:
                body += f"- `{a.filename}` ({_human_size(a.size)}, {a.mime_type})\n"
        if skipped:
            body += "\nOmitidos (no md/pdf/txt):\n"
            for a in skipped:
                body += f"- `{a.filename}` ({a.mime_type})\n"
    return body


def _human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def _parse_attachments(items: list) -> list[JiraAttachment]:
    out: list[JiraAttachment] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        url = it.get("content") or ""
        if not url:
            continue
        out.append(
            JiraAttachment(
                filename=it.get("filename", "attachment"),
                size=int(it.get("size") or 0),
                mime_type=it.get("mimeType") or "application/octet-stream",
                content_url=url,
            )
        )
    return out


def _adf_to_text(node) -> str:
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(_adf_to_text(n) for n in node)
    if not isinstance(node, dict):
        return ""

    node_type = node.get("type")
    children = node.get("content", [])

    if node_type == "text":
        text = node.get("text", "")
        for mark in node.get("marks", []) or []:
            mt = mark.get("type")
            if mt == "strong":
                text = f"**{text}**"
            elif mt == "em":
                text = f"*{text}*"
            elif mt == "code":
                text = f"`{text}`"
            elif mt == "strike":
                text = f"~~{text}~~"
            elif mt == "link":
                href = (mark.get("attrs") or {}).get("href", "")
                text = f"[{text}]({href})"
        return text
    if node_type == "hardBreak":
        return "\n"
    if node_type == "paragraph":
        return _adf_to_text(children) + "\n\n"
    if node_type == "heading":
        level = (node.get("attrs") or {}).get("level", 1)
        return f"{'#' * level} {_adf_to_text(children)}\n\n"
    if node_type == "bulletList":
        return "".join(
            f"- {_adf_to_text(c.get('content', [])).strip()}\n"
            for c in children if isinstance(c, dict)
        ) + "\n"
    if node_type == "orderedList":
        items = [
            _adf_to_text(c.get("content", [])).strip()
            for c in children if isinstance(c, dict)
        ]
        return "\n".join(f"{i + 1}. {it}" for i, it in enumerate(items)) + "\n\n"
    if node_type == "listItem":
        return _adf_to_text(children).strip()
    if node_type == "codeBlock":
        lang = (node.get("attrs") or {}).get("language", "")
        return f"```{lang}\n{_adf_to_text(children)}\n```\n\n"
    if node_type == "rule":
        return "\n---\n\n"
    if node_type == "blockquote":
        inner = _adf_to_text(children).strip()
        return "\n".join(f"> {ln}" for ln in inner.splitlines()) + "\n\n"
    if node_type == "table":
        return _render_adf_table(children) + "\n"
    if node_type in {"tableRow", "tableHeader", "tableCell"}:
        return _adf_to_text(children)
    return _adf_to_text(children)


def _render_adf_table(rows: list) -> str:
    parsed: list[list[str]] = []
    for row in rows:
        if not isinstance(row, dict) or row.get("type") != "tableRow":
            continue
        cells = []
        for cell in row.get("content", []):
            text = _adf_to_text(cell.get("content", [])).strip().replace("\n", " ")
            cells.append(text or " ")
        parsed.append(cells)
    if not parsed:
        return ""
    width = max(len(r) for r in parsed)
    parsed = [r + [" "] * (width - len(r)) for r in parsed]
    lines = ["| " + " | ".join(parsed[0]) + " |",
             "| " + " | ".join("---" for _ in range(width)) + " |"]
    for row in parsed[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines) + "\n"


def _find_active_sprint(fields: dict) -> str | None:
    for key, value in fields.items():
        if not key.startswith("customfield_"):
            continue
        if not isinstance(value, list):
            continue
        for entry in value:
            if isinstance(entry, dict) and entry.get("name") and "state" in entry:
                if entry.get("state") == "active":
                    return entry["name"]
    return None
