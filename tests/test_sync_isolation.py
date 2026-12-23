"""Testes de sync.py: isolamento de falha parcial, offline, telemetria e cooldown."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import urllib.error

import pytest

from phonebox_tasks.config import (
    AppConfig,
    AzureConfig,
    GoogleConfig,
    NotificationsConfig,
    PhoneBoxConfig,
    SecurityConfig,
    SyncConfig,
)
from phonebox_tasks.connectors.base import ConnectorAuthError, FetchedTask, StoredTask
from phonebox_tasks.state import StateStore, empty_state, reconcile_source
from phonebox_tasks.sync import run_sync


class _FakeConnector:
    def __init__(self, tasks: list[FetchedTask] | None = None, error: Exception | None = None) -> None:
        self._tasks = tasks or []
        self._error = error

    def fetch(self) -> list[FetchedTask]:
        if self._error is not None:
            raise self._error
        return list(self._tasks)

    def complete(self, task: StoredTask) -> None:
        raise NotImplementedError


class _FakeOkResp:
    def read(self) -> bytes:
        return b'{"ok":true}'

    def __enter__(self) -> "_FakeOkResp":
        return self

    def __exit__(self, *args) -> None:
        return None


def _make_config(base_dir: Path, *, notif_enabled: bool = True) -> AppConfig:
    return AppConfig(
        config_path=base_dir / "config.json",
        state_dir=base_dir / "state",
        phonebox=PhoneBoxConfig(),
        sync=SyncConfig(interval_s=120, max_items=50),
        azure=AzureConfig(enabled=True, org_url="https://sua-org.visualstudio.com"),
        google=GoogleConfig(
            enabled=True,
            lists=("*",),
            credentials_path=base_dir / "credentials.json",
            token_path=base_dir / "token.json",
        ),
        notifications=NotificationsConfig(enabled=notif_enabled, auth_cooldown_s=21600),
        security=SecurityConfig(),
    )


@pytest.fixture()
def safe_dir() -> Path:
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or (Path.home() / ".cache"))
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pb-sync-test-", dir=base) as tmp:
        d = Path(tmp)
        os.chmod(d, 0o700)
        yield d


def test_partial_failure_preserves_google_cache_logs_metrics_and_respects_6h_cooldown(
    safe_dir: Path,
) -> None:
    cfg = _make_config(safe_dir)
    store = StateStore(cfg.state_dir)
    initial = empty_state()
    google_cached = [
        FetchedTask("google", "L1", f"g{i}", f"Google {i}", "Pessoal", "https://tasks.google.com/", "Pessoal", "Pessoal", "L1")
        for i in range(3)
    ]
    reconcile_source(initial, "google", google_cached, "ok", now=1000.0)
    store.save(initial)

    azure_items = [
        FetchedTask("azure", "Proj", f"a{i}", f"Azure {i}", f"Azure #a{i}", f"https://sua-org.visualstudio.com/Proj/_workitems/edit/a{i}")
        for i in range(2)
    ]

    calls: list[tuple[str, dict]] = []

    def fake_opener(req, timeout=None):
        calls.append((req.full_url, json.loads(req.data.decode("utf-8"))))
        return _FakeOkResp()

    # 1º sync: Azure ok (2), Google auth_expired (mantém 3) -> dispara notify
    res1 = run_sync(
        cfg,
        azure_connector=_FakeConnector(tasks=azure_items),
        google_connector=_FakeConnector(error=ConnectorAuthError("invalid_grant")),
        opener=fake_opener,
        now_fn=lambda: 2000.0,
    )

    assert res1["push_ok"] is True
    assert len(res1["payload"]["items"]) == 5
    assert res1["payload"]["sources"]["azure"]["status"] == "ok"
    assert res1["payload"]["sources"]["google"]["status"] == "auth_expired"
    assert res1["payload"]["sources"]["google"]["count"] == 3
    notify_calls_1 = [c for c in calls if "/api/notify" in c[0]]
    assert len(notify_calls_1) == 1

    # 2º sync 10 min depois: ainda em auth_expired -> NÃO reenvia notify (cooldown 6h)
    run_sync(
        cfg,
        azure_connector=_FakeConnector(tasks=azure_items),
        google_connector=_FakeConnector(error=ConnectorAuthError("invalid_grant")),
        opener=fake_opener,
        now_fn=lambda: 2600.0,
    )
    notify_calls_2 = [c for c in calls if "/api/notify" in c[0]]
    assert len(notify_calls_2) == 1

    # 3º sync 6h depois: cooldown venceu -> dispara notify novamente
    run_sync(
        cfg,
        azure_connector=_FakeConnector(tasks=azure_items),
        google_connector=_FakeConnector(error=ConnectorAuthError("invalid_grant")),
        opener=fake_opener,
        now_fn=lambda: 2000.0 + 21600.0,
    )
    notify_calls_3 = [c for c in calls if "/api/notify" in c[0]]
    assert len(notify_calls_3) == 2

    # Verifica telemetria JSON-line em sync.log (OKR-1 e OKR-3)
    log_lines = [
        json.loads(line)
        for line in (cfg.state_dir / "sync.log").read_text(encoding="utf-8").strip().splitlines()
    ]
    failure_logs = [e for e in log_lines if e.get("event") == "source_failure"]
    complete_logs = [e for e in log_lines if e.get("event") == "sync_complete"]
    assert failure_logs and failure_logs[0]["error_code"] == "auth_expired"
    assert failure_logs[0]["preserved_items"] == 3
    assert complete_logs and "duration_ms" in complete_logs[0]
    assert "generated_at_ms" in complete_logs[0]
    assert "last_ok_at" in complete_logs[0]


def test_sync_keeps_state_updated_when_phonebox_is_offline(safe_dir: Path) -> None:
    cfg = _make_config(safe_dir, notif_enabled=False)
    azure_items = [
        FetchedTask("azure", "Proj", "99", "Offline test", "Azure #99", "https://sua-org.visualstudio.com/Proj/_workitems/edit/99")
    ]

    def fake_offline(req, timeout=None):
        raise urllib.error.URLError(ConnectionRefusedError("Connection refused"))

    res = run_sync(
        cfg,
        azure_connector=_FakeConnector(tasks=azure_items),
        google_connector=_FakeConnector(tasks=[]),
        opener=fake_offline,
        now_fn=lambda: 3000.0,
    )

    assert res["push_ok"] is False
    saved = StateStore(cfg.state_dir).load()
    assert "azure:Proj:99" in saved["items"]
    log_text = (cfg.state_dir / "sync.log").read_text(encoding="utf-8")
    assert "push_error" in log_text


def test_auth_cooldown_resets_after_recovery_and_handles_generic_exception(safe_dir: Path) -> None:
    cfg = _make_config(safe_dir)
    notify_count = 0

    def fake_opener(req, timeout=None):
        nonlocal notify_count
        if "/api/notify" in req.full_url:
            notify_count += 1
        return _FakeOkResp()

    # 1) Falha auth -> notifica (1)
    run_sync(
        cfg,
        azure_connector=_FakeConnector(error=RuntimeError("boom inesperado")),
        google_connector=_FakeConnector(error=ConnectorAuthError("expired")),
        opener=fake_opener,
        now_fn=lambda: 1000.0,
    )
    assert notify_count == 1

    # 2) Recupera para ok -> reseta cooldown
    run_sync(
        cfg,
        azure_connector=_FakeConnector(tasks=[]),
        google_connector=_FakeConnector(tasks=[]),
        opener=fake_opener,
        now_fn=lambda: 1120.0,
    )

    # 3) Expira de novo 2 min depois -> notifica imediatamente (2)
    run_sync(
        cfg,
        azure_connector=_FakeConnector(tasks=[]),
        google_connector=_FakeConnector(error=ConnectorAuthError("expired again")),
        opener=fake_opener,
        now_fn=lambda: 1240.0,
    )
    assert notify_count == 2


def test_dry_run_does_not_mutate_state_or_call_http(safe_dir: Path) -> None:
    cfg = _make_config(safe_dir)
    azure_items = [
        FetchedTask("azure", "Proj", "1", "Dry", "Azure #1", "https://sua-org.visualstudio.com/Proj/_workitems/edit/1")
    ]

    def fail_if_called(req, timeout=None):
        raise AssertionError("HTTP não deve ser chamado em dry_run=True")

    res = run_sync(
        cfg,
        azure_connector=_FakeConnector(tasks=azure_items),
        google_connector=_FakeConnector(tasks=[]),
        opener=fail_if_called,
        now_fn=lambda: 5000.0,
        dry_run=True,
    )

    assert res["push_ok"] is False
    assert len(res["payload"]["items"]) == 1
    assert not (cfg.state_dir / "state.json").exists()


def test_run_sync_reloads_category_order_written_during_connector_fetch(safe_dir: Path) -> None:
    from phonebox_tasks.config import load_config, save_category_order

    cfg_file = safe_dir / "config.json"
    cfg_file.write_text(
        json.dumps(
            {
                "state_dir": str(safe_dir / "state"),
                "category_order": {"google": ["Estudos", "Casa"]},
            }
        ),
        encoding="utf-8",
    )
    os.chmod(cfg_file, 0o600)
    cfg = load_config(cfg_file)

    class _MutatingConnector(_FakeConnector):
        def fetch(self) -> list[FetchedTask]:
            # Simula `action reorder` gravando nova ordem enquanto o conector está em I/O
            save_category_order(cfg_file, "google", ["Casa", "Estudos"])
            return super().fetch()

    pushed: list[dict] = []

    def fake_opener(req, timeout=None):
        if "/api/push/" in req.full_url:
            pushed.append(json.loads(req.data.decode("utf-8")))
        return _FakeOkResp()

    res = run_sync(
        cfg,
        azure_connector=_FakeConnector(tasks=[]),
        google_connector=_MutatingConnector(
            tasks=[
                FetchedTask("google", "L1", "g1", "T1", "Estudos", "https://tasks.google.com/", "Estudos", "Estudos", "L1"),
                FetchedTask("google", "L2", "g2", "T2", "Casa", "https://tasks.google.com/", "Casa", "Casa", "L2"),
            ]
        ),
        opener=fake_opener,
        now_fn=lambda: 6000.0,
    )

    assert res["push_ok"] is True
    assert res["payload"]["category_order"] == {"google": ["Casa", "Estudos"]}
    assert len(pushed) == 1
    assert pushed[0]["category_order"] == {"google": ["Casa", "Estudos"]}
