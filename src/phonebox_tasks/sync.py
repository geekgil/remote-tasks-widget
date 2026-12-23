"""Orquestração isolada de sincronização (Azure + Google -> state.json -> PhoneBox)."""

from __future__ import annotations

import logging
import time
from typing import Any, Callable
import urllib.request

from phonebox_tasks.config import AppConfig, ConfigError, load_config
from phonebox_tasks.connectors.azure import AzureConnector
from phonebox_tasks.connectors.base import (
    ConnectorError,
    FetchedTask,
    TaskConnector,
    sanitize_summary,
)
from phonebox_tasks.connectors.google_tasks import GoogleTasksConnector
from phonebox_tasks.log_utils import get_logger
from phonebox_tasks.payload import PushError, build_push_payload, push_payload, send_notification
from phonebox_tasks.state import StateStore, reconcile_source


def _fetch_isolated(
    source: str, connector: TaskConnector
) -> tuple[list[FetchedTask], str, str | None, str | None]:
    """Executa fetch() de um único conector sem propagar falhas para a outra fonte."""
    try:
        tasks = connector.fetch()
        return tasks, "ok", None, None
    except ConnectorError as exc:
        status = "auth_expired" if exc.code == "auth_expired" else "error"
        return [], status, exc.code, exc.summary
    except Exception as exc:
        return [], "error", "cli_error" if source == "azure" else "http_error", sanitize_summary(str(exc))


def _fresh_category_order(config: AppConfig) -> dict[str, tuple[str, ...]]:
    """Recarrega category_order de config.json sob lock, com fallback para config em memória."""
    if not config.config_path.is_file():
        return config.category_order
    try:
        return load_config(config.config_path).category_order
    except (ConfigError, OSError):
        return config.category_order


def _auth_notify_message(source: str) -> tuple[str, str]:
    if source == "azure":
        return (
            "Azure DevOps: sessão expirada",
            "Rode 'az login' no Linux para retomar a sincronização.",
        )
    return (
        "Google Tarefas: login expirado",
        "Rode 'phonebox-tasks auth google' no Linux para reconectar.",
    )


def run_sync(
    config: AppConfig,
    *,
    azure_connector: TaskConnector | None = None,
    google_connector: TaskConnector | None = None,
    opener: Callable[..., Any] = urllib.request.urlopen,
    logger: logging.Logger | None = None,
    now_fn: Callable[[], float] = time.time,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Executa um ciclo completo de sync com isolamento de falhas, estado atômico e push."""
    t0 = time.monotonic()
    log = logger or get_logger("phonebox_tasks.sync", config.state_dir / "sync.log")

    connectors: list[tuple[str, TaskConnector]] = []
    if config.azure.enabled:
        connectors.append(("azure", azure_connector or AzureConnector(config.azure)))
    if config.google.enabled:
        connectors.append(("google", google_connector or GoogleTasksConnector(config.google)))

    results: dict[str, tuple[list[FetchedTask], str, str | None, str | None]] = {}
    for source, connector in connectors:
        results[source] = _fetch_isolated(source, connector)

    now = now_fn()
    store = StateStore(config.state_dir)
    pending_auth_notifies: list[str] = []
    preserved_counts: dict[str, int] = {}

    with store.locked():
        state = store.load()
        for source, (tasks, status, error_code, error_summary) in results.items():
            reconcile_source(
                state,
                source,
                tasks,
                status,
                error_code=error_code,
                error_summary=error_summary,
                now=now,
            )
            if status != "ok":
                preserved_counts[source] = sum(
                    1 for it in state.get("items", {}).values() if it.get("source") == source
                )
            if status == "auth_expired" and config.notifications.enabled:
                src_meta = state["sources"][source]
                last_sent = src_meta.get("last_auth_notify_at")
                if last_sent is None or (now - float(last_sent)) >= config.notifications.auth_cooldown_s:
                    pending_auth_notifies.append(source)

        if not dry_run:
            store.save(state)
        fresh_category_order = _fresh_category_order(config)
        payload, raw_bytes = build_push_payload(
            state,
            sync_interval_s=config.sync.interval_s,
            max_items=config.sync.max_items,
            category_order=fresh_category_order,
            now=now,
        )

    push_ok = False
    push_error: str | None = None
    if not dry_run:
        try:
            push_payload(config.phonebox, raw_bytes, opener=opener)
            push_ok = True
        except PushError as exc:
            push_error = sanitize_summary(str(exc))
            log.error(
                "Falha no push para o PhoneBox: %s",
                push_error,
                extra={"fields": {"event": "push_error", "payload_bytes": len(raw_bytes)}},
            )

        sent_sources: list[str] = []
        for source in pending_auth_notifies:
            title, text = _auth_notify_message(source)
            if send_notification(
                config.phonebox,
                config.notifications,
                title=title,
                text=text,
                level="error",
                opener=opener,
            ):
                sent_sources.append(source)

        if sent_sources:
            with store.locked():
                state = store.load()
                for source in sent_sources:
                    src_meta = state.get("sources", {}).get(source)
                    if src_meta is not None and src_meta.get("status") == "auth_expired":
                        src_meta["last_auth_notify_at"] = now
                store.save(state)

    duration_ms = int((time.monotonic() - t0) * 1000)

    for source, (_, status, error_code, _) in results.items():
        if status != "ok":
            log.warning(
                "Falha parcial no conector %s (%s)",
                source,
                error_code,
                extra={
                    "fields": {
                        "event": "source_failure",
                        "source": source,
                        "status": status,
                        "error_code": error_code,
                        "payload_bytes": len(raw_bytes),
                        "preserved_items": preserved_counts.get(source, 0),
                    }
                },
            )

    last_ok_by_source = {
        src: meta.get("last_ok_at") for src, meta in payload["sources"].items()
    }
    log.info(
        "Sincronização concluída",
        extra={
            "fields": {
                "event": "sync_complete",
                "generated_at_ms": payload["generated_at_ms"],
                "duration_ms": duration_ms,
                "payload_bytes": len(raw_bytes),
                "items_count": len(payload["items"]),
                "push_ok": push_ok,
                "last_ok_at": last_ok_by_source,
            }
        },
    )

    return {
        "payload": payload,
        "payload_bytes": len(raw_bytes),
        "push_ok": push_ok,
        "push_error": push_error,
        "duration_ms": duration_ms,
    }
