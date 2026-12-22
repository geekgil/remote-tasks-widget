"""Conector Google Tarefas via google-auth + REST API v1 em urllib.request."""

from __future__ import annotations

import http.client
import json
import socket
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request

from google.auth.exceptions import RefreshError, TransportError
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials

from phonebox_tasks.config import GoogleConfig
from phonebox_tasks.connectors.base import (
    ConnectorAuthError,
    ConnectorError,
    FetchedTask,
    StoredTask,
)
from phonebox_tasks.state import write_text_atomic

GOOGLE_TASKS_SCOPES = ("https://www.googleapis.com/auth/tasks",)
TASKS_API_BASE = "https://tasks.googleapis.com/tasks/v1"
GOOGLE_TASKS_WEB_URL = "https://tasks.google.com/"
HTTP_TIMEOUT_S = 15


class GoogleTasksConnector:
    """Consulta listas e tarefas pendentes do Google Tarefas sem google-auth-httplib2."""

    def __init__(
        self,
        config: GoogleConfig,
        *,
        opener: Callable[..., Any] = urllib.request.urlopen,
        auth_request_factory: Callable[[], Any] = GoogleAuthRequest,
    ) -> None:
        self._config = config
        self._opener = opener
        self._auth_request_factory = auth_request_factory

    def _load_valid_token(self) -> str:
        token_path = self._config.token_path
        if not token_path.is_file():
            raise ConnectorAuthError("token.json ausente; execute 'phonebox-tasks auth google'")
        try:
            creds = Credentials.from_authorized_user_file(
                str(token_path), scopes=list(GOOGLE_TASKS_SCOPES)
            )
        except Exception as exc:
            raise ConnectorAuthError(f"token.json inválido: {exc}") from exc

        if not creds.valid:
            if creds.expired and creds.refresh_token:
                try:
                    creds.refresh(self._auth_request_factory())
                except RefreshError as exc:
                    raise ConnectorAuthError(f"Refresh OAuth recusado: {exc}") from exc
                except (TimeoutError, socket.timeout) as exc:
                    raise ConnectorError("timeout", f"Timeout ao renovar token Google: {exc}") from exc
                except (TransportError, OSError) as exc:
                    raise ConnectorError("http_error", f"Erro de rede ao renovar token Google: {exc}") from exc
                except Exception as exc:
                    raise ConnectorAuthError(f"Falha ao renovar token Google: {exc}") from exc
                write_text_atomic(token_path, creds.to_json())
            else:
                raise ConnectorAuthError("Token Google expirado sem refresh_token")

        if not creds.token:
            raise ConnectorAuthError("Token de acesso Google vazio")
        return str(creds.token)

    def _api_request(
        self,
        method: str,
        path_and_query: str,
        access_token: str,
        *,
        body: bytes | None = None,
    ) -> bytes:
        url = f"{TASKS_API_BASE}{path_and_query}"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }
        if body is not None:
            headers["Content-Type"] = "application/json; charset=utf-8"
        req = urllib.request.Request(
            url,
            data=body,
            headers=headers,
            method=method,
        )
        try:
            with self._opener(req, timeout=HTTP_TIMEOUT_S) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            if exc.code == 401 or "invalid_grant" in err_body.lower():
                raise ConnectorAuthError(
                    f"Google Tasks HTTP {exc.code}: {err_body or exc.reason}"
                ) from exc
            raise ConnectorError(
                "http_error", f"Google Tasks HTTP {exc.code}: {err_body or exc.reason}"
            ) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise ConnectorError(
                "timeout", f"Timeout ({HTTP_TIMEOUT_S}s) em Google Tasks API"
            ) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise ConnectorError(
                    "timeout", f"Timeout ({HTTP_TIMEOUT_S}s) em Google Tasks API"
                ) from exc
            raise ConnectorError(
                "http_error", f"Erro de rede Google Tasks: {exc.reason}"
            ) from exc
        except (http.client.HTTPException, OSError) as exc:
            raise ConnectorError(
                "http_error", f"Erro de rede Google Tasks: {exc}"
            ) from exc

    def _api_get(self, path_and_query: str, access_token: str) -> dict[str, Any]:
        raw_bytes = self._api_request("GET", path_and_query, access_token)
        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ConnectorError("invalid_payload", f"JSON inválido da Google Tasks API: {exc}") from exc

        if not isinstance(parsed, dict):
            raise ConnectorError("invalid_payload", "Payload inesperado da Google Tasks API")
        return parsed

    def _paginate_items(self, path: str, base_query: str, access_token: str) -> list[dict[str, Any]]:
        collected: list[dict[str, Any]] = []
        seen_tokens: set[str] = set()
        page_token: str | None = None
        while True:
            query = base_query
            if page_token is not None:
                query += f"&pageToken={urllib.parse.quote(page_token, safe='')}"
            data = self._api_get(f"{path}?{query}", access_token)
            for item in data.get("items") or []:
                if isinstance(item, dict):
                    collected.append(item)
            raw_next = data.get("nextPageToken")
            if raw_next is None or raw_next == "":
                break
            if not isinstance(raw_next, str):
                raise ConnectorError("invalid_payload", "nextPageToken inválido da Google Tasks API")
            if raw_next in seen_tokens:
                raise ConnectorError("invalid_payload", "Ciclo de paginação na Google Tasks API")
            seen_tokens.add(raw_next)
            page_token = raw_next
        return collected

    def _list_tasklists(self, access_token: str) -> list[dict[str, str]]:
        raw_items = self._paginate_items("/users/@me/lists", "maxResults=100", access_token)
        return [
            {"id": str(item["id"]), "title": str(item.get("title") or "Google Tarefas")}
            for item in raw_items
            if item.get("id")
        ]

    def _select_lists(self, discovered: list[dict[str, str]]) -> list[dict[str, str]]:
        configured = self._config.lists
        if not configured or "*" in configured:
            return discovered
        wanted = {entry.strip().lower() for entry in configured}
        selected = [
            lst
            for lst in discovered
            if lst["id"].lower() in wanted or lst["title"].strip().lower() in wanted
        ]
        if "@default" in wanted and discovered and discovered[0] not in selected:
            selected.insert(0, discovered[0])
        return selected

    def _fetch_list_tasks(
        self, tasklist_id: str, list_title: str, access_token: str
    ) -> list[FetchedTask]:
        encoded_id = urllib.parse.quote(tasklist_id, safe="")
        raw_items = self._paginate_items(
            f"/lists/{encoded_id}/tasks",
            "showCompleted=false&showHidden=false&maxResults=100",
            access_token,
        )
        results: list[FetchedTask] = []
        for item in raw_items:
            if not item.get("id"):
                continue
            if item.get("status") == "completed" or item.get("deleted") or item.get("hidden"):
                continue
            title = str(item.get("title") or "").strip() or "Sem título"
            results.append(
                FetchedTask(
                    source="google",
                    source_scope=tasklist_id,
                    real_id=str(item["id"]),
                    title=title,
                    subtitle=list_title,
                    url=GOOGLE_TASKS_WEB_URL,
                    group=list_title,
                    list_title=list_title,
                    tasklist_id=tasklist_id,
                )
            )
        return results

    def fetch(self) -> list[FetchedTask]:
        access_token = self._load_valid_token()
        discovered = self._list_tasklists(access_token)
        selected = self._select_lists(discovered)
        tasks: list[FetchedTask] = []
        for lst in selected:
            tasks.extend(self._fetch_list_tasks(lst["id"], lst["title"], access_token))
        return tasks

    def _api_patch(self, path: str, body: dict[str, Any], access_token: str) -> None:
        data = json.dumps(body, separators=(",", ":")).encode("utf-8")
        self._api_request("PATCH", path, access_token, body=data)

    def complete(self, task: StoredTask) -> None:
        tasklist_id = (task.tasklist_id or "").strip()
        if not tasklist_id:
            raise ConnectorError(
                "invalid_payload",
                "tasklist_id ausente para concluir tarefa no Google Tasks",
            )
        real_id = (task.real_id or "").strip()
        if not real_id:
            raise ConnectorError(
                "invalid_payload",
                "real_id ausente para concluir tarefa no Google Tasks",
            )
        access_token = self._load_valid_token()
        encoded_list = urllib.parse.quote(tasklist_id, safe="")
        encoded_task = urllib.parse.quote(real_id, safe="")
        self._api_patch(
            f"/lists/{encoded_list}/tasks/{encoded_task}",
            {"status": "completed"},
            access_token,
        )
