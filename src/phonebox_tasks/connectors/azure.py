"""Conector Azure DevOps via CLI `az boards` sem shell."""

from __future__ import annotations

import json
import re
import subprocess
from typing import Any, Callable
import urllib.parse

from phonebox_tasks.config import AzureConfig
from phonebox_tasks.connectors.base import (
    ConnectorAuthError,
    ConnectorError,
    FetchedTask,
    StoredTask,
)

QUERY_TIMEOUT_S = 20
UPDATE_TIMEOUT_S = 15
_AUTH_MARKERS = ("az login", "aadsts", "tf400813", "unauthorized")
_HTTP_401_RE = re.compile(r"\b401\b")
_WORK_ITEM_ID_RE = re.compile(r"\A[0-9]+\Z")


def _wiql_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _is_auth_error(text: str) -> bool:
    low = text.lower()
    return any(marker in low for marker in _AUTH_MARKERS) or bool(_HTTP_401_RE.search(low))


class AzureConnector:
    """Consulta work items atribuídos a @me via `az boards query` (--detect false)."""

    def __init__(
        self,
        config: AzureConfig,
        *,
        runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    ) -> None:
        self._config = config
        self._runner = runner

    def _build_wiql(self) -> str:
        clauses = ["[System.AssignedTo] = @me"]
        if self._config.projects:
            vals = ", ".join(_wiql_quote(p) for p in self._config.projects)
            clauses.append(f"[System.TeamProject] IN ({vals})")
        if self._config.include_work_item_types:
            vals = ", ".join(_wiql_quote(t) for t in self._config.include_work_item_types)
            clauses.append(f"[System.WorkItemType] IN ({vals})")
        if self._config.exclude_states:
            vals = ", ".join(_wiql_quote(s) for s in self._config.exclude_states)
            clauses.append(f"[System.State] NOT IN ({vals})")
        where = " AND ".join(clauses)
        return (
            "SELECT [System.Id], [System.Title], [System.State], "
            "[System.WorkItemType], [System.TeamProject], [System.Parent] "
            f"FROM WorkItems WHERE {where} "
            "ORDER BY [System.ChangedDate] DESC"
        )

    def _build_command(self, wiql: str) -> list[str]:
        cmd = [
            self._config.cli_path,
            "boards",
            "query",
            "--detect",
            "false",
            "--wiql",
            wiql,
            "--output",
            "json",
        ]
        if self._config.org_url:
            cmd.extend(["--org", self._config.org_url])
        if len(self._config.projects) == 1:
            cmd.extend(["--project", self._config.projects[0]])
        else:
            cmd.extend(["--project", ""])
        return cmd

    def _is_terminal(self, work_item_type: str, state: str) -> bool:
        st_norm = state.strip().lower()
        excluded = {s.strip().lower() for s in self._config.exclude_states}
        if st_norm in excluded:
            return True
        complete_target = self._config.complete_state_by_type.get(
            work_item_type, self._config.default_complete_state
        )
        return st_norm == complete_target.strip().lower()

    def _build_item_url(self, project: str, wi_id: str, raw_item: dict[str, Any]) -> str:
        org_base = self._config.org_url.rstrip("/")
        if not org_base:
            api_url = str(raw_item.get("url") or "")
            parsed = urllib.parse.urlsplit(api_url)
            if parsed.scheme and parsed.netloc:
                if parsed.netloc.lower() == "dev.azure.com":
                    org = next((s for s in parsed.path.split("/") if s and s != "_apis"), "")
                    org_base = f"{parsed.scheme}://{parsed.netloc}/{org}" if org else ""
                else:
                    org_base = f"{parsed.scheme}://{parsed.netloc}"
        if not org_base:
            return ""
        encoded_project = urllib.parse.quote(project, safe="")
        if encoded_project:
            return f"{org_base}/{encoded_project}/_workitems/edit/{wi_id}"
        return f"{org_base}/_workitems/edit/{wi_id}"

    def _query_work_item_nodes(self, item_ids: set[int]) -> dict[int, tuple[str, int | None]]:
        """Consulta título e System.Parent de um lote de work items (best-effort)."""
        if not item_ids:
            return {}
        ids_csv = ", ".join(str(wid) for wid in sorted(item_ids))
        wiql = (
            "SELECT [System.Id], [System.Title], [System.Parent] "
            f"FROM WorkItems WHERE [System.Id] IN ({ids_csv})"
        )
        cmd = self._build_command(wiql)
        try:
            res = self._runner(
                cmd,
                shell=False,
                capture_output=True,
                text=True,
                timeout=QUERY_TIMEOUT_S,
            )
            if res.returncode != 0:
                return {}
            raw = json.loads(res.stdout or "[]")
        except (subprocess.TimeoutExpired, OSError, json.JSONDecodeError):
            return {}
        if not isinstance(raw, list):
            return {}
        nodes: dict[int, tuple[str, int | None]] = {}
        for item in raw:
            if not isinstance(item, dict):
                continue
            fields = item.get("fields") or {}
            if not isinstance(fields, dict):
                continue
            wid = item.get("id") or fields.get("System.Id")
            title = str(fields.get("System.Title") or "").strip()
            raw_parent = fields.get("System.Parent")
            parent_id: int | None = (
                raw_parent
                if isinstance(raw_parent, int) and not isinstance(raw_parent, bool) and raw_parent > 0
                else None
            )
            if isinstance(wid, int) and not isinstance(wid, bool):
                nodes[wid] = (title, parent_id)
        return nodes

    def _resolve_ancestors(self, parent_ids: set[int]) -> tuple[dict[int, str], dict[int, str]]:
        """Resolve títulos dos pais (fase) e avós (projeto/iniciativa) em até 2 lotes."""
        parent_nodes = self._query_work_item_nodes(parent_ids)
        parent_titles: dict[int, str] = {
            pid: title for pid, (title, _) in parent_nodes.items() if title
        }
        grandparent_ids: set[int] = {
            gpid for _, (_, gpid) in parent_nodes.items() if gpid is not None
        }
        grandparent_nodes = self._query_work_item_nodes(grandparent_ids)
        project_by_parent: dict[int, str] = {}
        for pid, (_, gpid) in parent_nodes.items():
            if gpid is not None and gpid in grandparent_nodes:
                gp_title = grandparent_nodes[gpid][0]
                if gp_title:
                    project_by_parent[pid] = gp_title
        return parent_titles, project_by_parent

    def fetch(self) -> list[FetchedTask]:
        cmd = self._build_command(self._build_wiql())
        try:
            res = self._runner(
                cmd,
                shell=False,
                capture_output=True,
                text=True,
                timeout=QUERY_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired as exc:
            raise ConnectorError("timeout", f"Timeout ({QUERY_TIMEOUT_S}s) em az boards query") from exc
        except OSError as exc:
            raise ConnectorError("cli_error", f"Falha ao executar {self._config.cli_path}: {exc}") from exc

        if res.returncode != 0:
            err_text = (res.stderr or res.stdout or f"exit {res.returncode}").strip()
            if _is_auth_error(err_text):
                raise ConnectorAuthError(f"Sessão Azure expirada: {err_text}")
            raise ConnectorError("cli_error", f"Erro az boards query: {err_text}")

        try:
            raw_items = json.loads(res.stdout or "[]")
        except json.JSONDecodeError as exc:
            raise ConnectorError("invalid_payload", f"JSON inválido do az boards: {exc.msg}") from exc

        if not isinstance(raw_items, list):
            raise ConnectorError("invalid_payload", "Resposta inesperada do az boards (não é lista)")

        allowed_types = {t.strip().lower() for t in self._config.include_work_item_types}
        filtered: list[tuple[dict[str, Any], dict[str, Any], str, str, str, int | None]] = []
        parent_ids: set[int] = set()
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            fields = item.get("fields") or {}
            if not isinstance(fields, dict):
                continue
            wi_id = item.get("id") or fields.get("System.Id")
            if wi_id is None:
                continue
            wi_id_str = str(wi_id)
            wit = str(fields.get("System.WorkItemType") or "")
            state = str(fields.get("System.State") or "")
            if allowed_types and wit.strip().lower() not in allowed_types:
                continue
            if self._is_terminal(wit, state):
                continue

            raw_parent = fields.get("System.Parent")
            parent_id: int | None = None
            if isinstance(raw_parent, int) and not isinstance(raw_parent, bool) and raw_parent > 0:
                parent_id = raw_parent
                parent_ids.add(parent_id)
            filtered.append((item, fields, wi_id_str, wit, state, parent_id))

        parent_titles, project_by_parent = self._resolve_ancestors(parent_ids)
        tasks: list[FetchedTask] = []
        for item, fields, wi_id_str, wit, state, parent_id in filtered:
            team_project = str(fields.get("System.TeamProject") or "")
            title = str(fields.get("System.Title") or "Sem título")
            subtitle = f"Azure #{wi_id_str} · {state}" if state else f"Azure #{wi_id_str}"
            parent_title = parent_titles.get(parent_id) if parent_id is not None else None
            project_label = (
                project_by_parent.get(parent_id) if parent_id is not None else None
            ) or (team_project or None)
            tasks.append(
                FetchedTask(
                    source="azure",
                    source_scope=team_project or "default",
                    real_id=wi_id_str,
                    title=title,
                    subtitle=subtitle,
                    url=self._build_item_url(team_project, wi_id_str, item),
                    group=parent_title or wit or None,
                    list_title=parent_title,
                    project=project_label,
                    work_item_type=wit or None,
                    state=state or None,
                )
            )
        return tasks

    def _resolve_complete_state(self, work_item_type: str | None) -> str:
        if work_item_type:
            mapped = self._config.complete_state_by_type.get(work_item_type)
            if mapped:
                return mapped
        return self._config.default_complete_state

    def complete(self, task: StoredTask) -> None:
        real_id = str(task.real_id).strip()
        if not _WORK_ITEM_ID_RE.fullmatch(real_id):
            raise ConnectorError(
                "invalid_payload",
                f"ID de work item Azure inválido: {task.real_id!r}",
            )

        target_state = self._resolve_complete_state(task.work_item_type)
        cmd = [
            self._config.cli_path,
            "boards",
            "work-item",
            "update",
            "--detect",
            "false",
            "--id",
            real_id,
            "--state",
            target_state,
            "--output",
            "json",
        ]
        if self._config.org_url:
            cmd.extend(["--org", self._config.org_url])

        try:
            res = self._runner(
                cmd,
                shell=False,
                capture_output=True,
                text=True,
                timeout=UPDATE_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired as exc:
            raise ConnectorError(
                "timeout",
                f"Timeout ({UPDATE_TIMEOUT_S}s) em az boards work-item update",
            ) from exc
        except OSError as exc:
            raise ConnectorError(
                "cli_error",
                f"Falha ao executar {self._config.cli_path}: {exc}",
            ) from exc

        if res.returncode != 0:
            err_text = (res.stderr or res.stdout or f"exit {res.returncode}").strip()
            if _is_auth_error(err_text):
                raise ConnectorAuthError(f"Sessão Azure expirada: {err_text}")
            raise ConnectorError("cli_error", f"Erro az boards work-item update: {err_text}")
