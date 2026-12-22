"""Testes de notificações vistosas POST /api/notify (Story 3.4)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from typing import Any
import urllib.error

import pytest

from phonebox_tasks.action import run_action
from phonebox_tasks.config import (
    AppConfig,
    AzureConfig,
    GoogleConfig,
    NotificationsConfig,
    PhoneBoxConfig,
    SecurityConfig,
    SyncConfig,
)
from phonebox_tasks.connectors.base import ConnectorAuthError, ConnectorError, FetchedTask, StoredTask
from phonebox_tasks.payload import PUSH_TIMEOUT_S, send_notification
from phonebox_tasks.state import StateStore, empty_state, reconcile_source
from phonebox_tasks.sync import run_sync


class _FakeOkResp:
    def read(self) -> bytes:
        return b'{"ok":true}'

    def __enter__(self) -> "_FakeOkResp":
        return self

    def __exit__(self, *args: Any) -> None:
        return None


class _FakeConnector:
    def __init__(self, *, error: Exception | None = None) -> None:
        self._error = error

    def fetch(self) -> list[FetchedTask]:
        if self._error is not None:
            raise self._error
        return []

    def complete(self, task: StoredTask) -> None:
        if self._error is not None:
            raise self._error


@pytest.fixture()
def safe_dir() -> Path:
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or (Path.home() / ".cache"))
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pb-notify-test-", dir=base) as tmp:
        d = Path(tmp)
        os.chmod(d, 0o700)
        yield d


def test_notifications_enabled_by_default_and_sends_flashy_sanitized_payload() -> None:
    cfg = NotificationsConfig()
    assert cfg.enabled is True
    assert cfg.wake is True
    assert cfg.sound is True
    assert cfg.vibrate is True
    assert cfg.seconds == 12
    assert cfg.auth_cooldown_s == 21600

    seen: list[tuple[Any, Any]] = []

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        seen.append((req, timeout))
        return _FakeOkResp()

    ok = send_notification(
        PhoneBoxConfig(host="127.0.0.1", port=8765),
        cfg,
        title="Erro token=abc123",
        text="Falha Authorization: Bearer super-secret-token",
        opener=fake_opener,
    )

    assert ok is True
    assert len(seen) == 1
    req, timeout = seen[0]
    assert req.full_url == "http://127.0.0.1:8765/api/notify"
    assert req.get_method() == "POST"
    assert timeout == PUSH_TIMEOUT_S
    body = json.loads(req.data.decode("utf-8"))
    assert body["level"] == "error"
    assert body["sound"] is True
    assert body["vibrate"] is True
    assert body["wake"] is True
    assert body["seconds"] == 12
    assert "abc123" not in body["title"]
    assert "super-secret-token" not in body["text"]


def test_notifications_disabled_never_calls_http_in_action_failure(safe_dir: Path) -> None:
    cfg = AppConfig(
        config_path=safe_dir / "config.json",
        state_dir=safe_dir / "state",
        phonebox=PhoneBoxConfig(),
        sync=SyncConfig(),
        azure=AzureConfig(enabled=True),
        google=GoogleConfig(
            enabled=False,
            credentials_path=safe_dir / "credentials.json",
            token_path=safe_dir / "token.json",
        ),
        notifications=NotificationsConfig(enabled=False),
        security=SecurityConfig(),
    )
    store = StateStore(cfg.state_dir)
    st = empty_state()
    reconcile_source(
        st,
        "azure",
        [FetchedTask("azure", "Proj", "1", "T", "Azure #1", "https://dev.azure.com/org/Proj/_workitems/edit/1")],
        "ok",
        now=1000.0,
    )
    store.save(st)
    seq_id = int(st["items"]["azure:Proj:1"]["seq_id"])

    notify_calls: list[str] = []

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        if "/api/notify" in req.full_url:
            notify_calls.append(req.full_url)
        return _FakeOkResp()

    rc = run_action(
        cfg,
        "done",
        str(seq_id),
        azure_connector=_FakeConnector(error=ConnectorError("cli_error", "erro")),
        opener=fake_opener,
    )

    assert rc != 0
    assert notify_calls == []


def test_notify_unreachable_is_non_blocking_and_does_not_mask_action_result(safe_dir: Path) -> None:
    def offline_opener(req: Any, timeout: Any = None) -> Any:
        raise urllib.error.URLError(ConnectionRefusedError("Connection refused"))

    # Direto em send_notification -> retorna False sem levantar exceção
    assert (
        send_notification(
            PhoneBoxConfig(),
            NotificationsConfig(enabled=True),
            title="Falha",
            text="Sem conexão",
            opener=offline_opener,
        )
        is False
    )

    # Em run_action -> loga aviso de notify mas mantém exit code da ação
    cfg = AppConfig(
        config_path=safe_dir / "config.json",
        state_dir=safe_dir / "state",
        phonebox=PhoneBoxConfig(),
        sync=SyncConfig(),
        azure=AzureConfig(enabled=True),
        google=GoogleConfig(
            enabled=False,
            credentials_path=safe_dir / "credentials.json",
            token_path=safe_dir / "token.json",
        ),
        notifications=NotificationsConfig(enabled=True),
        security=SecurityConfig(),
    )
    rc = run_action(cfg, "open", "999", opener=offline_opener)
    assert rc == 1
    log_text = (cfg.state_dir / "action.log").read_text(encoding="utf-8")
    assert "notify_error" in log_text


def test_sync_auth_expired_cooldown_6h_and_reset_on_recovery(safe_dir: Path) -> None:
    cfg = AppConfig(
        config_path=safe_dir / "config.json",
        state_dir=safe_dir / "state",
        phonebox=PhoneBoxConfig(),
        sync=SyncConfig(),
        azure=AzureConfig(enabled=True),
        google=GoogleConfig(
            enabled=False,
            credentials_path=safe_dir / "credentials.json",
            token_path=safe_dir / "token.json",
        ),
        notifications=NotificationsConfig(enabled=True, auth_cooldown_s=21600),
        security=SecurityConfig(),
    )

    notify_bodies: list[dict[str, Any]] = []

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        if "/api/notify" in req.full_url:
            notify_bodies.append(json.loads(req.data.decode("utf-8")))
        return _FakeOkResp()

    # 1) Primeiro auth_expired -> notifica
    run_sync(
        cfg,
        azure_connector=_FakeConnector(error=ConnectorAuthError("az login")),
        opener=fake_opener,
        now_fn=lambda: 10_000.0,
    )
    assert len(notify_bodies) == 1
    assert notify_bodies[0]["level"] == "error"
    assert notify_bodies[0]["seconds"] == 12

    # 2) Dentro das 6h -> não repete
    run_sync(
        cfg,
        azure_connector=_FakeConnector(error=ConnectorAuthError("az login")),
        opener=fake_opener,
        now_fn=lambda: 10_000.0 + 3600.0,
    )
    assert len(notify_bodies) == 1

    # 3) Após 6h -> notifica novamente
    run_sync(
        cfg,
        azure_connector=_FakeConnector(error=ConnectorAuthError("az login")),
        opener=fake_opener,
        now_fn=lambda: 10_000.0 + 21_600.0,
    )
    assert len(notify_bodies) == 2

    # 4) Recupera para ok -> reseta last_auth_notify_at
    run_sync(
        cfg,
        azure_connector=_FakeConnector(error=None),
        opener=fake_opener,
        now_fn=lambda: 10_000.0 + 22_000.0,
    )
    st = StateStore(cfg.state_dir).load()
    assert st["sources"]["azure"]["last_auth_notify_at"] is None

    # 5) Novo auth_expired logo após recuperar -> notifica imediatamente
    run_sync(
        cfg,
        azure_connector=_FakeConnector(error=ConnectorAuthError("az login")),
        opener=fake_opener,
        now_fn=lambda: 10_000.0 + 22_120.0,
    )
    assert len(notify_bodies) == 3
