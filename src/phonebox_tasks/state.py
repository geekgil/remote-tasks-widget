"""Persistência atômica 0600 de state.json, flock em state.lock e alocador seq_id."""

from __future__ import annotations

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Any, Iterator

from phonebox_tasks.connectors.base import FetchedTask, StoredTask
from phonebox_tasks.log_utils import ensure_private_dir

SCHEMA_VERSION = 1
MAX_SEQ_ID = 999_999
SEQ_ID_SPACE = MAX_SEQ_ID + 1
TOMBSTONE_TTL_S = 86_400
LOCK_TIMEOUT_S = 5.0
LOCK_POLL_S = 0.05


class StateLockError(TimeoutError):
    """Falha ao adquirir exclusão mútua em state.lock dentro do timeout."""


class SeqIdExhaustedError(RuntimeError):
    """Todos os 1.000.000 slots de seq_id estão ocupados por ativos/tombstones."""


def logical_key(source: str, source_scope: str, real_id: str) -> str:
    """Retorna a chave lógica estável de deduplicação."""
    return f"{source}:{source_scope}:{real_id}"


def write_text_atomic(path: Path, content: str) -> None:
    """Grava arquivo texto atomicamente com diretório 0700, modo 0600 e fsync."""
    ensure_private_dir(path.parent)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = tmp.name
            os.fchmod(tmp.fileno(), 0o600)
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    """Serializa dict em JSON UTF-8 e grava atomicamente com modo 0600."""
    write_text_atomic(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def empty_state() -> dict[str, Any]:
    """Cria estrutura inicial vazia do state.json (schema_version = 1)."""
    return {
        "schema_version": SCHEMA_VERSION,
        "next_seq_id": 0,
        "items": {},
        "tombstones": {},
        "sources": {},
    }


def purge_expired_tombstones(state: dict[str, Any], now: float) -> int:
    """Remove tombstones com idade >= 86400 s e retorna a quantidade removida."""
    tombstones = state.setdefault("tombstones", {})
    expired = [
        seq_str
        for seq_str, meta in tombstones.items()
        if now - float(meta.get("deleted_at", 0.0)) >= TOMBSTONE_TTL_S
    ]
    for seq_str in expired:
        del tombstones[seq_str]
    return len(expired)


def allocate_seq_id(state: dict[str, Any], now: float | None = None) -> int:
    """Aloca próximo seq_id livre (0..999999) pulando ativos e tombstones < 24 h."""
    ts = time.time() if now is None else now
    purge_expired_tombstones(state, ts)

    used: set[int] = {int(item["seq_id"]) for item in state.get("items", {}).values()}
    used.update(int(seq_str) for seq_str in state.get("tombstones", {}).keys())

    if len(used) >= SEQ_ID_SPACE:
        raise SeqIdExhaustedError("Todos os 1000000 slots de seq_id estão ocupados.")

    candidate = int(state.get("next_seq_id", 0)) % SEQ_ID_SPACE
    while candidate in used:
        candidate = (candidate + 1) % SEQ_ID_SPACE

    state["next_seq_id"] = (candidate + 1) % SEQ_ID_SPACE
    return candidate


def reconcile_source(
    state: dict[str, Any],
    source: str,
    tasks: list[FetchedTask],
    status: str,
    *,
    error_code: str | None = None,
    error_summary: str | None = None,
    now: float | None = None,
) -> None:
    """Atualiza itens e metadados de uma fonte preservando ativos em falha parcial."""
    ts = time.time() if now is None else now
    sources = state.setdefault("sources", {})
    prev_meta = sources.get(source, {})

    if status != "ok":
        sources[source] = {
            "status": status,
            "last_ok_at": prev_meta.get("last_ok_at"),
            "error_code": error_code,
            "error_summary": error_summary,
            "last_auth_notify_at": prev_meta.get("last_auth_notify_at"),
        }
        return

    purge_expired_tombstones(state, ts)
    items = state.setdefault("items", {})
    tombstones = state.setdefault("tombstones", {})

    new_keys = {
        logical_key(t.source, t.source_scope, t.real_id)
        for t in tasks
        if logical_key(t.source, t.source_scope, t.real_id) not in items
    }
    used_count = len(
        {int(item["seq_id"]) for item in items.values()}
        | {int(seq_str) for seq_str in tombstones.keys()}
    )
    if used_count + len(new_keys) > SEQ_ID_SPACE:
        raise SeqIdExhaustedError("Slots de seq_id insuficientes para reconciliar o lote.")

    seen_keys: set[str] = set()
    for task in tasks:
        key = logical_key(task.source, task.source_scope, task.real_id)
        seen_keys.add(key)
        existing = items.get(key)
        seq_id = int(existing["seq_id"]) if existing is not None else allocate_seq_id(state, ts)
        items[key] = {
            "seq_id": seq_id,
            "source": task.source,
            "source_scope": task.source_scope,
            "real_id": task.real_id,
            "title": task.title,
            "subtitle": task.subtitle,
            "url": task.url,
            "group": task.group,
            "list_title": task.list_title,
            "project": task.project,
            "tasklist_id": task.tasklist_id,
            "work_item_type": task.work_item_type,
            "state": task.state,
        }

    removed_keys = [
        key
        for key, item in items.items()
        if item.get("source") == source and key not in seen_keys
    ]
    for key in removed_keys:
        removed = items.pop(key)
        tombstones[str(removed["seq_id"])] = {
            "logical_key": key,
            "deleted_at": ts,
        }

    sources[source] = {
        "status": "ok",
        "last_ok_at": ts,
        "error_code": None,
        "error_summary": None,
        "last_auth_notify_at": None,
    }


def mark_done(state: dict[str, Any], seq_id: int, *, now: float | None = None) -> bool:
    """Move item ativo com `seq_id` para tombstone após conclusão confirmada."""
    ts = time.time() if now is None else now
    items = state.setdefault("items", {})
    tombstones = state.setdefault("tombstones", {})

    for key, item in list(items.items()):
        if int(item["seq_id"]) == seq_id:
            items.pop(key)
            tombstones[str(seq_id)] = {
                "logical_key": key,
                "deleted_at": ts,
            }
            return True
    return False


def get_by_seq_id(state: dict[str, Any], seq_id: int) -> StoredTask | None:
    """Busca tarefa ativa pelo seq_id inteiro."""
    for item in state.get("items", {}).values():
        if int(item["seq_id"]) == seq_id:
            return StoredTask(
                seq_id=int(item["seq_id"]),
                source=str(item["source"]),
                source_scope=str(item["source_scope"]),
                real_id=str(item["real_id"]),
                url=str(item["url"]),
                tasklist_id=item.get("tasklist_id"),
                work_item_type=item.get("work_item_type"),
            )
    return None


def is_tombstoned(state: dict[str, Any], seq_id: int) -> bool:
    """Retorna True se o seq_id estiver registrado em tombstones."""
    return str(seq_id) in state.get("tombstones", {})


class StateStore:
    """Gerencia acesso concorrente seguro a state.json usando state.lock separado."""

    def __init__(
        self,
        state_dir: Path,
        *,
        lock_timeout_s: float = LOCK_TIMEOUT_S,
        lock_poll_s: float = LOCK_POLL_S,
    ) -> None:
        self.state_dir = state_dir
        self.state_path = state_dir / "state.json"
        self.lock_path = state_dir / "state.lock"
        self.lock_timeout_s = lock_timeout_s
        self.lock_poll_s = lock_poll_s

    @contextmanager
    def locked(self) -> Iterator[None]:
        """Adquire fcntl.flock(LOCK_EX) em state.lock (0600) com polling e timeout."""
        ensure_private_dir(self.state_dir)
        fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            os.fchmod(fd, 0o600)
            deadline = time.monotonic() + self.lock_timeout_s
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise StateLockError(
                            f"Timeout ({self.lock_timeout_s}s) ao aguardar {self.lock_path}"
                        )
                    time.sleep(self.lock_poll_s)
            try:
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def load(self) -> dict[str, Any]:
        """Lê state.json (ou cria estrutura vazia se ainda não existir)."""
        if not self.state_path.exists():
            return empty_state()
        raw = json.loads(self.state_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("state.json inválido: raiz não é um objeto JSON.")
        raw.setdefault("schema_version", SCHEMA_VERSION)
        raw.setdefault("next_seq_id", 0)
        raw.setdefault("items", {})
        raw.setdefault("tombstones", {})
        raw.setdefault("sources", {})
        return raw

    def save(self, state: dict[str, Any]) -> None:
        """Persiste state.json atomicamente com modo 0600."""
        state["schema_version"] = SCHEMA_VERSION
        write_json_atomic(self.state_path, state)
