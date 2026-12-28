"""Contrato base para conectores de tarefas (Azure DevOps e Google Tarefas)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from phonebox_tasks.log_utils import redact_secrets

MAX_ERROR_SUMMARY_LEN = 90
VALID_ERROR_CODES = frozenset(
    {"auth_expired", "timeout", "http_error", "cli_error", "invalid_payload"}
)


def sanitize_summary(text: str, max_len: int = MAX_ERROR_SUMMARY_LEN) -> str:
    """Higieniza segredos, compacta espaços e limita o resumo ao teto de caracteres."""
    clean = " ".join(redact_secrets(text or "").split())
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"


class ConnectorError(Exception):
    """Erro estruturado e sanitizado retornado por um conector."""

    def __init__(self, code: str, summary: str) -> None:
        if code not in VALID_ERROR_CODES:
            raise ValueError(f"Código de erro inválido: {code!r}")
        self.code = code
        self.summary = sanitize_summary(summary)
        super().__init__(f"{self.code}: {self.summary}")


class ConnectorAuthError(ConnectorError):
    """Erro de autenticação/token expirado no conector."""

    def __init__(self, summary: str) -> None:
        super().__init__("auth_expired", summary)


@dataclass(frozen=True)
class FetchedTask:
    """Tarefa normalizada devolvida por um conector durante o sync."""

    source: str
    source_scope: str
    real_id: str
    title: str
    subtitle: str
    url: str
    group: str | None = None
    list_title: str | None = None
    tasklist_id: str | None = None
    work_item_type: str | None = None
    state: str | None = None
    project: str | None = None


@dataclass(frozen=True)
class StoredTask:
    """Referência mínima persistida no state.json para executar open/done."""

    seq_id: int
    source: str
    source_scope: str
    real_id: str
    url: str
    tasklist_id: str | None = None
    work_item_type: str | None = None


class TaskConnector(Protocol):
    """Protocolo mínimo implementado por AzureConnector e GoogleTasksConnector."""

    def fetch(self) -> list[FetchedTask]: ...

    def complete(self, task: StoredTask) -> None: ...
