from __future__ import annotations

import os
import time

import httpx


class XrayClient:
    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        base_url: str | None = None,
    ) -> None:
        client_id = client_id or os.environ.get("XRAY_CLIENT_ID")
        client_secret = client_secret or os.environ.get("XRAY_CLIENT_SECRET")
        base_url = base_url or os.environ.get("XRAY_BASE_URL", "https://xray.cloud.getxray.app")
        if not (client_id and client_secret):
            raise RuntimeError(
                "Faltan credenciales de Xray. Define XRAY_CLIENT_ID y XRAY_CLIENT_SECRET."
            )
        self._base_url = base_url.rstrip("/")
        self._client = httpx.Client(timeout=60.0)
        self._token = self._authenticate(client_id, client_secret)
        self._client.headers["Authorization"] = f"Bearer {self._token}"
        self._client.headers["Content-Type"] = "application/json"

    def _authenticate(self, client_id: str, client_secret: str) -> str:
        r = self._client.post(
            f"{self._base_url}/api/v2/authenticate",
            json={"client_id": client_id, "client_secret": client_secret},
        )
        r.raise_for_status()
        return r.json().strip('"') if isinstance(r.json(), str) else r.json()

    def import_tests_bulk(
        self,
        tests: list[dict],
        project_key: str,
        poll_interval: float = 2.0,
        poll_timeout: float = 300.0,
    ) -> dict:
        for t in tests:
            t.setdefault("fields", {}).setdefault("project", {"key": project_key})
            t["fields"].setdefault("issuetype", {"name": "Test"})

        r = self._client.post(
            f"{self._base_url}/api/v2/import/test/bulk",
            json=tests,
        )
        r.raise_for_status()
        job_id = r.json()["jobId"]

        deadline = time.time() + poll_timeout
        while time.time() < deadline:
            status = self._client.get(
                f"{self._base_url}/api/v2/import/test/bulk/{job_id}/status"
            )
            status.raise_for_status()
            payload = status.json()
            state = payload.get("status")
            if state in {"successful", "partially_successful", "failed", "unsuccessful"}:
                return payload
            time.sleep(poll_interval)
        raise TimeoutError(f"Xray import job {job_id} no terminó en {poll_timeout}s")

    def add_tests_to_execution(self, exec_issue_id: str, test_issue_ids: list[str]) -> dict:
        """Añade tests (por issue ID de Jira) a un Test Execution vía GraphQL de Xray Cloud."""
        ids_literal = ", ".join(f'"{tid}"' for tid in test_issue_ids)
        query = (
            "mutation {\n"
            f'  addTestsToTestExecution(issueId: "{exec_issue_id}", testIssueIds: [{ids_literal}]) {{\n'
            "    addedTests\n"
            "    warning\n"
            "  }\n"
            "}"
        )
        r = self._client.post(
            f"{self._base_url}/api/v2/graphql",
            json={"query": query},
        )
        r.raise_for_status()
        data = r.json()
        if data.get("errors"):
            raise RuntimeError(f"Xray GraphQL error: {data['errors']}")
        return data.get("data", {}).get("addTestsToTestExecution", {})

    def close(self) -> None:
        self._client.close()


class JiraLinker:
    def __init__(
        self,
        base_url: str | None = None,
        email: str | None = None,
        api_token: str | None = None,
    ) -> None:
        base_url = base_url or os.environ.get("JIRA_BASE_URL")
        email = email or os.environ.get("JIRA_EMAIL")
        api_token = api_token or os.environ.get("JIRA_API_TOKEN")
        self._base_url = base_url.rstrip("/")
        self._client = httpx.Client(
            auth=(email, api_token),
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            timeout=30.0,
        )

    def link_test_to_requirement(
        self, test_key: str, requirement_key: str, link_type: str = "Test"
    ) -> None:
        r = self._client.post(
            f"{self._base_url}/rest/api/3/issueLink",
            json={
                "type": {"name": link_type},
                "inwardIssue": {"key": requirement_key},
                "outwardIssue": {"key": test_key},
            },
        )
        r.raise_for_status()

    def create_issue(
        self,
        project_key: str,
        issuetype_name: str,
        summary: str,
    ) -> dict:
        r = self._client.post(
            f"{self._base_url}/rest/api/3/issue",
            json={
                "fields": {
                    "project": {"key": project_key},
                    "issuetype": {"name": issuetype_name},
                    "summary": summary,
                }
            },
        )
        r.raise_for_status()
        return r.json()

    def close(self) -> None:
        self._client.close()
