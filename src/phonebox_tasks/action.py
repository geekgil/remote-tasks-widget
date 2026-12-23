"""Executor de ações (open | done) acionado pelos shortcuts do PhoneBox."""

from __future__ import annotations

from dataclasses import replace
import logging
import re
import subprocess
import time
from typing import Any, Callable, Sequence
import urllib.request

from phonebox_tasks.config import AppConfig, ConfigError, load_config, save_category_order
from phonebox_tasks.connectors.azure import AzureConnector
from phonebox_tasks.connectors.base import (
    ConnectorError,
    StoredTask,
    TaskConnector,
    sanitize_summary,
)
from phonebox_tasks.connectors.google_tasks import GoogleTasksConnector
from phonebox_tasks.log_utils import get_logger
from phonebox_tasks.payload import (
    MAX_GROUP_CHARS,
    PushError,
    _truncate_text,
    build_push_payload,
    push_payload,
    resolve_category_labels,
    send_notification,
)
from phonebox_tasks.state import (
    MAX_SEQ_ID,
    StateLockError,
    StateStore,
    get_by_seq_id,
    is_tombstoned,
    mark_done,
)
from phonebox_tasks.sync import run_sync
from phonebox_tasks.url_guard import UrlValidationError, open_url

VALID_ACTIONS = frozenset({"open", "done", "reorder"})
REORDER_SOURCES = {0: "all", 1: "azure", 2: "google"}
SEQ_ID_RE = re.compile(r"\A[0-9]{1,7}\Z")


def parse_reorder_code(raw: str) -> tuple[str, int, int]:
    """Decodifica código numérico `source*10000 + from_idx*100 + to_idx` (0..29999)."""
    if not isinstance(raw, str) or not SEQ_ID_RE.fullmatch(raw):
        raise ValueError(f"código de reorder inválido: {raw!r}")
    value = int(raw)
    source_code = value // 10000
    if value < 0 or source_code not in REORDER_SOURCES:
        raise ValueError(f"código de reorder fora da faixa permitida (0..29999): {value}")
    rem = value % 10000
    from_idx = rem // 100
    to_idx = rem % 100
    return REORDER_SOURCES[source_code], from_idx, to_idx


def parse_seq_id(raw: str) -> int:
    """Valida estritamente seq_id numérico (^[0-9]{1,7}$ e 0 <= seq_id <= 999999)."""
    if not isinstance(raw, str) or not SEQ_ID_RE.fullmatch(raw):
        raise ValueError(f"seq_id inválido: {raw!r}")
    value = int(raw)
    if value < 0 or value > MAX_SEQ_ID:
        raise ValueError(f"seq_id fora da faixa permitida (0..{MAX_SEQ_ID}): {value}")
    return value


def publish_state(
    config: AppConfig,
    state: dict[str, Any],
    *,
    opener: Callable[..., Any] = urllib.request.urlopen,
    now: float | None = None,
) -> tuple[bool, str | None]:
    """Constrói e envia push imediato (< 50 ms) do estado atual ao PhoneBox local."""
    _, raw_bytes = build_push_payload(
        state,
        sync_interval_s=config.sync.interval_s,
        max_items=config.sync.max_items,
        category_order=config.category_order,
        now=now,
    )
    try:
        push_payload(config.phonebox, raw_bytes, opener=opener)
        return True, None
    except PushError as exc:
        return False, sanitize_summary(str(exc))


def _resolve_connector(
    config: AppConfig,
    source: str,
    *,
    azure_connector: TaskConnector | None,
    google_connector: TaskConnector | None,
) -> TaskConnector | None:
    if source == "azure":
        return azure_connector or AzureConnector(config.azure)
    if source == "google":
        return google_connector or GoogleTasksConnector(config.google)
    return None


def _fresh_category_order(config: AppConfig) -> dict[str, tuple[str, ...]]:
    """Recarrega category_order de config.json sob lock, com fallback para config em memória."""
    if not config.config_path.is_file():
        return config.category_order
    try:
        return load_config(config.config_path).category_order
    except (ConfigError, OSError):
        return config.category_order


def _publish_rollback(
    config: AppConfig,
    store: StateStore,
    fallback_state: dict[str, Any] | None,
    *,
    opener: Callable[..., Any],
    now: float,
) -> None:
    """Relê state.json fresco sob lock (com fallback) e publica reversão fora do lock."""
    fresh_state: dict[str, Any] | None = None
    fresh_cat_order = config.category_order
    try:
        with store.locked():
            fresh_state = store.load()
            fresh_cat_order = _fresh_category_order(config)
    except (StateLockError, ValueError, OSError):
        fresh_state = fallback_state
    if fresh_state is not None:
        publish_state(
            replace(config, category_order=fresh_cat_order),
            fresh_state,
            opener=opener,
            now=now,
        )


def _safe_resync(
    config: AppConfig,
    log: logging.Logger,
    *,
    azure_connector: TaskConnector | None,
    google_connector: TaskConnector | None,
    opener: Callable[..., Any],
    now_fn: Callable[[], float],
) -> None:
    try:
        run_sync(
            config,
            azure_connector=azure_connector,
            google_connector=google_connector,
            opener=opener,
            now_fn=now_fn,
        )
    except Exception as exc:
        log.warning(
            "Falha no re-sync pós-ação: %s",
            sanitize_summary(str(exc)),
            extra={"fields": {"event": "resync_error"}},
        )


def run_action(
    config: AppConfig,
    action: str,
    raw_seq_id: str,
    *,
    azure_connector: TaskConnector | None = None,
    google_connector: TaskConnector | None = None,
    opener: Callable[..., Any] = urllib.request.urlopen,
    url_runner: Callable[..., subprocess.CompletedProcess[Any]] = subprocess.run,
    logger: logging.Logger | None = None,
    now_fn: Callable[[], float] = time.time,
) -> int:
    """Executa ação `open` ou `done` para `seq_id`, retornando exit code (0 ou != 0)."""
    t0 = time.monotonic()
    log = logger or get_logger("phonebox_tasks.action", config.state_dir / "action.log")

    def log_entry(
        level: int,
        message: str,
        *,
        status: str,
        seq_id: int | None = None,
        source: str | None = None,
        error: str | None = None,
        error_code: str | None = None,
    ) -> None:
        fields: dict[str, Any] = {
            "event": "action",
            "action": action,
            "seq_id": seq_id,
            "source": source,
            "status": status,
            "duration_ms": int((time.monotonic() - t0) * 1000),
        }
        if error is not None:
            fields["error"] = sanitize_summary(error)
        if error_code is not None:
            fields["error_code"] = error_code
        log.log(level, message, extra={"fields": fields})

    def notify_failure(title: str, text: str) -> None:
        if not config.notifications.enabled:
            return
        sent = send_notification(
            config.phonebox,
            config.notifications,
            title=title,
            text=text,
            level="error",
            opener=opener,
        )
        if not sent:
            log.warning(
                "Não foi possível enviar notificação via /api/notify",
                extra={"fields": {"event": "notify_error", "action": action}},
            )

    if action not in VALID_ACTIONS:
        log_entry(
            logging.ERROR,
            "Ação inválida recebida",
            status="invalid_args",
            error=f"ação inválida: {action!r}",
        )
        return 2

    if action == "reorder":
        try:
            reorder_source, from_idx, to_idx = parse_reorder_code(raw_seq_id)
        except ValueError as exc:
            log_entry(
                logging.ERROR,
                "Parâmetro de reorder inválido",
                status="invalid_args",
                error=str(exc),
            )
            return 2

        store = StateStore(config.state_dir)
        out_of_range = False
        labels_count = 0
        try:
            with store.locked():
                state_snapshot = store.load()
                fresh_cfg = load_config(config.config_path)
                labels = resolve_category_labels(
                    state_snapshot,
                    reorder_source,
                    fresh_cfg.sync.max_items,
                    fresh_cfg.category_order,
                )
                labels_count = len(labels)
                if from_idx >= labels_count or to_idx >= labels_count:
                    out_of_range = True
                    updated_cfg = fresh_cfg
                elif from_idx != to_idx:
                    moved = labels.pop(from_idx)
                    labels.insert(to_idx, moved)
                    visible_set = set(labels)
                    extras: list[str] = []
                    for prev_lbl in fresh_cfg.category_order.get(reorder_source, ()):
                        trunc_lbl, _ = _truncate_text(str(prev_lbl), MAX_GROUP_CHARS)
                        if prev_lbl not in visible_set and trunc_lbl not in visible_set:
                            extras.append(prev_lbl)
                            visible_set.add(prev_lbl)
                    merged_order = labels + extras
                    save_category_order(fresh_cfg.config_path, reorder_source, merged_order)
                    updated_cfg = replace(
                        fresh_cfg,
                        category_order={
                            **fresh_cfg.category_order,
                            reorder_source: tuple(merged_order),
                        },
                    )
                else:
                    updated_cfg = fresh_cfg
        except (StateLockError, ConfigError, ValueError, OSError) as exc:
            err = sanitize_summary(str(exc))
            log_entry(
                logging.ERROR,
                "Falha ao reordenar categorias",
                status="state_error",
                source=reorder_source,
                error=err,
            )
            notify_failure("Erro ao reordenar categorias", err)
            return 1

        now = now_fn()
        if out_of_range:
            msg = (
                f"Índice fora da faixa para {reorder_source}: "
                f"from={from_idx}, to={to_idx}, categorias={labels_count}"
            )
            publish_state(updated_cfg, state_snapshot, opener=opener, now=now)
            log_entry(
                logging.WARNING,
                msg,
                status="out_of_range",
                source=reorder_source,
                error=msg,
            )
            return 1

        push_ok, push_err = publish_state(updated_cfg, state_snapshot, opener=opener, now=now)
        if not push_ok:
            log.warning(
                "Falha no publish imediato pós-reorder: %s",
                push_err,
                extra={"fields": {"event": "publish_error", "source": reorder_source}},
            )

        log_entry(
            logging.INFO,
            "Ordem de categorias atualizada",
            status="ok",
            source=reorder_source,
        )
        return 0

    try:
        seq_id = parse_seq_id(raw_seq_id)
    except ValueError as exc:
        log_entry(
            logging.ERROR,
            "Parâmetro seq_id inválido",
            status="invalid_args",
            error=str(exc),
        )
        return 2

    store = StateStore(config.state_dir)
    task: StoredTask | None = None
    tombstoned = False
    state_snapshot: dict[str, Any] | None = None

    try:
        with store.locked():
            state_snapshot = store.load()
            task = get_by_seq_id(state_snapshot, seq_id)
            tombstoned = is_tombstoned(state_snapshot, seq_id)
    except (StateLockError, ValueError, OSError) as exc:
        err = sanitize_summary(str(exc))
        log_entry(
            logging.ERROR,
            "Falha ao ler estado local",
            status="state_error",
            seq_id=seq_id,
            error=err,
        )
        notify_failure("Erro ao ler tarefas locais", err)
        return 1

    if action == "open":
        if task is None:
            reason = "tombstoned" if tombstoned else "not_found"
            msg = (
                f"Tarefa #{seq_id} já foi concluída ou removida."
                if tombstoned
                else f"Tarefa #{seq_id} não encontrada no estado local."
            )
            log_entry(
                logging.WARNING,
                msg,
                status=reason,
                seq_id=seq_id,
                error=msg,
            )
            notify_failure("Não foi possível abrir a tarefa", msg)
            _safe_resync(
                config,
                log,
                azure_connector=azure_connector,
                google_connector=google_connector,
                opener=opener,
                now_fn=now_fn,
            )
            return 1

        try:
            open_url(task.url, config.security.allowed_url_hosts, runner=url_runner)
        except (UrlValidationError, subprocess.SubprocessError, OSError) as exc:
            err = sanitize_summary(str(exc))
            log_entry(
                logging.ERROR,
                "Falha ao abrir URL da tarefa",
                status="error",
                seq_id=seq_id,
                source=task.source,
                error=err,
            )
            notify_failure("Erro ao abrir tarefa", err)
            return 1

        log_entry(
            logging.INFO,
            "Tarefa aberta no navegador",
            status="ok",
            seq_id=seq_id,
            source=task.source,
        )
        return 0

    # action == "done"
    if task is None:
        if tombstoned:
            log_entry(
                logging.INFO,
                f"Tarefa #{seq_id} já está em tombstone (idempotente)",
                status="tombstoned",
                seq_id=seq_id,
            )
            _safe_resync(
                config,
                log,
                azure_connector=azure_connector,
                google_connector=google_connector,
                opener=opener,
                now_fn=now_fn,
            )
            return 0

        msg = f"Tarefa #{seq_id} não encontrada no estado local."
        log_entry(
            logging.ERROR,
            msg,
            status="not_found",
            seq_id=seq_id,
            error=msg,
        )
        notify_failure("Não foi possível concluir a tarefa", msg)
        _safe_resync(
            config,
            log,
            azure_connector=azure_connector,
            google_connector=google_connector,
            opener=opener,
            now_fn=now_fn,
        )
        return 1

    connector = _resolve_connector(
        config,
        task.source,
        azure_connector=azure_connector,
        google_connector=google_connector,
    )
    if connector is None:
        msg = f"Fonte desconhecida para tarefa #{seq_id}: {task.source}"
        log_entry(
            logging.ERROR,
            msg,
            status="error",
            seq_id=seq_id,
            source=task.source,
            error=msg,
        )
        notify_failure("Erro ao concluir tarefa", msg)
        return 1

    # Executa conclusão na origem FORA do state.lock (evita deadlock com sync concorrente).
    try:
        connector.complete(task)
    except ConnectorError as exc:
        log_entry(
            logging.ERROR,
            "Falha ao concluir tarefa na origem",
            status="error",
            seq_id=seq_id,
            source=task.source,
            error=exc.summary,
            error_code=exc.code,
        )
        notify_failure("Erro ao concluir tarefa", exc.summary)
        _publish_rollback(config, store, state_snapshot, opener=opener, now=now_fn())
        return 1
    except Exception as exc:
        err = sanitize_summary(str(exc))
        log_entry(
            logging.ERROR,
            "Erro inesperado ao concluir tarefa",
            status="error",
            seq_id=seq_id,
            source=task.source,
            error=err,
            error_code="action_error",
        )
        notify_failure("Erro ao concluir tarefa", err)
        _publish_rollback(config, store, state_snapshot, opener=opener, now=now_fn())
        return 1

    # Sucesso na origem: readquire lock, grava tombstone, salva e libera lock.
    now = now_fn()
    fresh_cat_order = config.category_order
    try:
        with store.locked():
            updated_state = store.load()
            mark_done(updated_state, seq_id, now=now)
            store.save(updated_state)
            fresh_cat_order = _fresh_category_order(config)
    except (StateLockError, ValueError, OSError) as exc:
        err = sanitize_summary(str(exc))
        log_entry(
            logging.ERROR,
            "Tarefa concluída na origem, mas falhou ao salvar tombstone",
            status="state_error",
            seq_id=seq_id,
            source=task.source,
            error=err,
        )
        notify_failure("Erro ao atualizar estado local", err)
        return 1

    # Publicação rápida (< 50 ms) fora do lock + re-sync com a origem.
    push_ok, push_err = publish_state(
        replace(config, category_order=fresh_cat_order),
        updated_state,
        opener=opener,
        now=now,
    )
    if not push_ok:
        log.warning(
            "Falha no publish imediato pós-tombstone: %s",
            push_err,
            extra={"fields": {"event": "publish_error", "seq_id": seq_id}},
        )

    _safe_resync(
        config,
        log,
        azure_connector=azure_connector,
        google_connector=google_connector,
        opener=opener,
        now_fn=now_fn,
    )

    log_entry(
        logging.INFO,
        "Tarefa concluída com sucesso",
        status="ok",
        seq_id=seq_id,
        source=task.source,
    )
    return 0


def run_action_argv(
    argv: Sequence[str],
    config: AppConfig,
    **kwargs: Any,
) -> int:
    """Valida exatamente dois argumentos posicionais (open|done|reorder e valor) e executa run_action."""
    if len(argv) != 2:
        log = kwargs.get("logger") or get_logger(
            "phonebox_tasks.action", config.state_dir / "action.log"
        )
        log.error(
            "Quantidade inválida de argumentos para action (esperado: <open|done|reorder> <valor>)",
            extra={
                "fields": {
                    "event": "action",
                    "action": argv[0] if argv else None,
                    "seq_id": None,
                    "source": None,
                    "status": "invalid_args",
                    "duration_ms": 0,
                }
            },
        )
        return 2
    return run_action(config, argv[0], argv[1], **kwargs)
