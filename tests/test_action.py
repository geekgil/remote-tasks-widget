"""Testes de action.py: argv/seq_id, flock fora de rede, tombstone, open/done e action.log."""

from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from typing import Any

import pytest

from phonebox_tasks.action import parse_reorder_code, parse_seq_id, run_action, run_action_argv
from phonebox_tasks.config import (
    AppConfig,
    AzureConfig,
    GoogleConfig,
    NotificationsConfig,
    PhoneBoxConfig,
    SecurityConfig,
    SyncConfig,
)
from phonebox_tasks.connectors.base import ConnectorError, FetchedTask, StoredTask
from phonebox_tasks.state import StateStore, empty_state, mark_done, reconcile_source


class _FakeOkResp:
    def read(self) -> bytes:
        return b'{"ok":true}'

    def __enter__(self) -> "_FakeOkResp":
        return self

    def __exit__(self, *args: Any) -> None:
        return None


class _FakeConnector:
    def __init__(
        self,
        *,
        tasks: list[FetchedTask] | None = None,
        complete_error: Exception | None = None,
        on_complete: Any = None,
    ) -> None:
        self._tasks = tasks or []
        self._complete_error = complete_error
        self._on_complete = on_complete
        self.completed: list[StoredTask] = []
        self.fetch_calls = 0

    def fetch(self) -> list[FetchedTask]:
        self.fetch_calls += 1
        return list(self._tasks)

    def complete(self, task: StoredTask) -> None:
        self.completed.append(task)
        if self._on_complete is not None:
            self._on_complete(task)
        if self._complete_error is not None:
            raise self._complete_error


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
        notifications=NotificationsConfig(enabled=notif_enabled),
        security=SecurityConfig(),
    )


@pytest.fixture()
def safe_dir() -> Path:
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or (Path.home() / ".cache"))
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pb-action-test-", dir=base) as tmp:
        d = Path(tmp)
        os.chmod(d, 0o700)
        yield d


def _seed_state(cfg: AppConfig) -> int:
    store = StateStore(cfg.state_dir)
    st = empty_state()
    reconcile_source(
        st,
        "azure",
        [
            FetchedTask(
                source="azure",
                source_scope="Proj",
                real_id="42",
                title="Revisar PR",
                subtitle="Azure #42 · Active",
                url="https://sua-org.visualstudio.com/Proj/_workitems/edit/42",
                work_item_type="Bug",
            )
        ],
        "ok",
        now=1000.0,
    )
    store.save(st)
    return int(st["items"]["azure:Proj:42"]["seq_id"])


@pytest.mark.parametrize("raw", ["0", "42", "999999", "000042"])
def test_parse_seq_id_accepts_valid_numeric_range(raw: str) -> None:
    val = parse_seq_id(raw)
    assert 0 <= val <= 999999


@pytest.mark.parametrize("bad", ["-1", "1000000", "abc", "", "42\n", "42 ", "12345678"])
def test_parse_seq_id_rejects_invalid_inputs(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_seq_id(bad)


@pytest.mark.parametrize(
    "argv",
    [
        ["delete", "1"],
        ["done", "-1"],
        ["done", "1000000"],
        ["done", "abc"],
        ["done"],
        ["done", "1", "extra"],
    ],
)
def test_action_rejects_invalid_argv_without_calling_connectors_or_xdg_open(
    safe_dir: Path, argv: list[str]
) -> None:
    cfg = _make_config(safe_dir)
    az = _FakeConnector()
    gg = _FakeConnector()
    url_called = False

    def fail_url(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        nonlocal url_called
        url_called = True
        raise AssertionError("xdg-open não deve ser chamado")

    rc = run_action_argv(argv, cfg, azure_connector=az, google_connector=gg, url_runner=fail_url)

    assert rc != 0
    assert az.completed == []
    assert gg.completed == []
    assert url_called is False


def test_action_open_valid_task_runs_xdg_open_and_writes_0600_action_log(safe_dir: Path) -> None:
    cfg = _make_config(safe_dir)
    seq_id = _seed_state(cfg)
    opened: list[list[str]] = []

    def fake_runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        assert kwargs["timeout"] == 10
        opened.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    rc = run_action(cfg, "open", str(seq_id), url_runner=fake_runner, now_fn=lambda: 1100.0)

    assert rc == 0
    assert opened == [["xdg-open", "https://sua-org.visualstudio.com/Proj/_workitems/edit/42"]]
    log_path = cfg.state_dir / "action.log"
    assert stat.S_IMODE(log_path.stat().st_mode) == 0o600
    entries = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert entries[-1]["action"] == "open"
    assert entries[-1]["seq_id"] == seq_id
    assert entries[-1]["source"] == "azure"
    assert entries[-1]["status"] == "ok"
    assert isinstance(entries[-1]["duration_ms"], int)


def test_action_open_blocked_url_notifies_and_returns_nonzero(safe_dir: Path) -> None:
    cfg = _make_config(safe_dir, notif_enabled=True)
    store = StateStore(cfg.state_dir)
    st = empty_state()
    reconcile_source(
        st,
        "azure",
        [
            FetchedTask(
                source="azure",
                source_scope="Proj",
                real_id="77",
                title="Maliciosa",
                subtitle="Azure #77",
                url="javascript:alert(1)",
            )
        ],
        "ok",
        now=1000.0,
    )
    store.save(st)
    seq_id = int(st["items"]["azure:Proj:77"]["seq_id"])

    http_calls: list[tuple[str, dict[str, Any]]] = []

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        http_calls.append((req.full_url, json.loads(req.data.decode("utf-8"))))
        return _FakeOkResp()

    rc = run_action(
        cfg,
        "open",
        str(seq_id),
        opener=fake_opener,
        url_runner=lambda *a, **kw: (_ for _ in ()).throw(AssertionError("não deve chamar xdg-open")),
    )

    assert rc != 0
    notify_calls = [c for c in http_calls if "/api/notify" in c[0]]
    assert len(notify_calls) == 1
    assert notify_calls[0][1]["level"] == "error"
    assert notify_calls[0][1]["wake"] is True


def test_action_done_tombstoned_is_idempotent_triggers_resync_and_does_not_touch_other_tasks(
    safe_dir: Path,
) -> None:
    cfg = _make_config(safe_dir)
    seq_id = _seed_state(cfg)
    store = StateStore(cfg.state_dir)
    st = store.load()
    assert mark_done(st, seq_id, now=1050.0) is True
    store.save(st)

    az = _FakeConnector(tasks=[])
    gg = _FakeConnector(tasks=[])
    http_calls: list[str] = []

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        http_calls.append(req.full_url)
        return _FakeOkResp()

    rc = run_action(
        cfg,
        "done",
        str(seq_id),
        azure_connector=az,
        google_connector=gg,
        opener=fake_opener,
        now_fn=lambda: 1100.0,
    )

    assert rc == 0
    assert az.completed == []
    assert gg.completed == []
    assert az.fetch_calls == 1
    assert any("/api/push/" in url for url in http_calls)


def test_action_done_releases_flock_before_complete_writes_tombstone_publishes_and_resyncs(
    safe_dir: Path,
) -> None:
    cfg = _make_config(safe_dir)
    seq_id = _seed_state(cfg)
    lock_was_free_during_complete = False

    def verify_lock_free(task: StoredTask) -> None:
        nonlocal lock_was_free_during_complete
        fd = os.open(cfg.state_dir / "state.lock", os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            lock_was_free_during_complete = True
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    az = _FakeConnector(tasks=[], on_complete=verify_lock_free)
    gg = _FakeConnector(tasks=[])
    push_payloads: list[dict[str, Any]] = []

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        if "/api/push/" in req.full_url:
            push_payloads.append(json.loads(req.data.decode("utf-8")))
        return _FakeOkResp()

    rc = run_action(
        cfg,
        "done",
        str(seq_id),
        azure_connector=az,
        google_connector=gg,
        opener=fake_opener,
        now_fn=lambda: 1200.0,
    )

    assert rc == 0
    assert lock_was_free_during_complete is True
    assert len(az.completed) == 1
    assert az.completed[0].real_id == "42"
    # Verifica tombstone salvo em state.json
    saved = StateStore(cfg.state_dir).load()
    assert str(seq_id) in saved["tombstones"]
    assert "azure:Proj:42" not in saved["items"]
    # Primeiro push imediato (sem o item concluído) + segundo push do run_sync
    assert len(push_payloads) == 2
    assert push_payloads[0]["items"] == []
    assert az.fetch_calls == 1


def test_action_done_connector_failure_notifies_reverts_widget_and_keeps_item(
    safe_dir: Path,
) -> None:
    cfg = _make_config(safe_dir, notif_enabled=True)
    seq_id = _seed_state(cfg)
    az = _FakeConnector(
        complete_error=ConnectorError("cli_error", "Falha com Bearer segredo-xyz-999")
    )
    gg = _FakeConnector()
    http_calls: list[tuple[str, dict[str, Any]]] = []

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        http_calls.append((req.full_url, json.loads(req.data.decode("utf-8"))))
        return _FakeOkResp()

    rc = run_action(
        cfg,
        "done",
        str(seq_id),
        azure_connector=az,
        google_connector=gg,
        opener=fake_opener,
        now_fn=lambda: 1300.0,
    )

    assert rc != 0
    # Item NÃO foi movido para tombstone
    saved = StateStore(cfg.state_dir).load()
    assert "azure:Proj:42" in saved["items"]
    assert str(seq_id) not in saved["tombstones"]

    # Notificação vistosa disparada sem segredo
    notify_calls = [body for url, body in http_calls if "/api/notify" in url]
    assert len(notify_calls) == 1
    assert notify_calls[0]["level"] == "error"
    assert notify_calls[0]["wake"] is True
    assert notify_calls[0]["sound"] is True
    assert notify_calls[0]["vibrate"] is True
    assert notify_calls[0]["seconds"] == 12
    assert "segredo-xyz-999" not in notify_calls[0]["text"]

    # Push de reversão mantém item na tela
    push_calls = [body for url, body in http_calls if "/api/push/" in url]
    assert len(push_calls) == 1
    assert len(push_calls[0]["items"]) == 1

    # Log sanitizado
    log_text = (cfg.state_dir / "action.log").read_text(encoding="utf-8")
    assert "segredo-xyz-999" not in log_text


def test_done_returns_zero_even_when_post_done_push_and_resync_fail(safe_dir: Path) -> None:
    cfg = _make_config(safe_dir, notif_enabled=True)
    seq_id = _seed_state(cfg)
    az = _FakeConnector()
    gg = _FakeConnector()

    def fail_opener(req: Any, timeout: Any = None) -> Any:
        raise ConnectionRefusedError("phonebox offline")

    rc = run_action(
        cfg,
        "done",
        str(seq_id),
        azure_connector=az,
        google_connector=gg,
        opener=fail_opener,
        now_fn=lambda: 1400.0,
    )

    assert rc == 0
    saved = StateStore(cfg.state_dir).load()
    assert str(seq_id) in saved["tombstones"]
    assert "azure:Proj:42" not in saved["items"]


def test_open_on_tombstoned_seq_id_skips_xdg_open_notifies_and_returns_1(safe_dir: Path) -> None:
    cfg = _make_config(safe_dir, notif_enabled=True)
    seq_id = _seed_state(cfg)
    store = StateStore(cfg.state_dir)
    st = store.load()
    from phonebox_tasks.state import mark_done

    mark_done(st, seq_id, now=1100.0)
    store.save(st)

    url_called = False
    notified: list[str] = []

    def fail_runner(*args: Any, **kwargs: Any) -> Any:
        nonlocal url_called
        url_called = True
        raise AssertionError("xdg-open não deve ser chamado em tombstone")

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        if "/api/notify" in req.full_url:
            notified.append(req.full_url)
        return _FakeOkResp()

    rc = run_action(
        cfg,
        "open",
        str(seq_id),
        azure_connector=_FakeConnector(),
        google_connector=_FakeConnector(),
        opener=fake_opener,
        url_runner=fail_runner,
        now_fn=lambda: 1200.0,
    )
    assert rc == 1
    assert url_called is False
    assert len(notified) == 1


def test_done_on_missing_seq_id_notifies_and_returns_1(safe_dir: Path) -> None:
    cfg = _make_config(safe_dir, notif_enabled=True)
    _seed_state(cfg)
    notified: list[str] = []

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        if "/api/notify" in req.full_url:
            notified.append(req.full_url)
        return _FakeOkResp()

    rc = run_action(
        cfg,
        "done",
        "99999",
        azure_connector=_FakeConnector(),
        google_connector=_FakeConnector(),
        opener=fake_opener,
        now_fn=lambda: 1200.0,
    )
    assert rc == 1
    assert len(notified) == 1


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0", ("all", 0, 0)),
        ("102", ("all", 1, 2)),
        ("10102", ("azure", 1, 2)),
        ("20200", ("google", 2, 0)),
        ("00200", ("all", 2, 0)),
    ],
)
def test_parse_reorder_code_valid(raw: str, expected: tuple[str, int, int]) -> None:
    assert parse_reorder_code(raw) == expected


@pytest.mark.parametrize("bad", ["abc", "-1", "30000", "39999", "1000000", "", "20200 "])
def test_parse_reorder_code_rejects_invalid(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_reorder_code(bad)


def _seed_reorder_env(safe_dir: Path) -> AppConfig:
    cfg_file = safe_dir / "config.json"
    cfg_file.write_text(
        json.dumps(
            {
                "state_dir": str(safe_dir / "state"),
                "phonebox": {"port": 8765, "push_key": "minhas_tarefas"},
                "sync": {"interval_s": 120, "max_items": 50},
            }
        ),
        encoding="utf-8",
    )
    os.chmod(cfg_file, 0o600)
    cfg = _make_config(safe_dir)
    store = StateStore(cfg.state_dir)
    st = empty_state()
    reconcile_source(
        st,
        "google",
        [
            FetchedTask("google", "L1", "g1", "T1", "Estudos", "https://tasks.google.com/", "Estudos", "Estudos", "L1"),
            FetchedTask("google", "L2", "g2", "T2", "Pessoal", "https://tasks.google.com/", "Pessoal", "Pessoal", "L2"),
            FetchedTask("google", "L3", "g3", "T3", "Casa", "https://tasks.google.com/", "Casa", "Casa", "L3"),
        ],
        "ok",
        now=1000.0,
    )
    store.save(st)
    return cfg


def test_action_reorder_persists_0600_config_and_publishes_updated_order(safe_dir: Path) -> None:
    cfg = _seed_reorder_env(safe_dir)
    pushed: list[dict[str, Any]] = []

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        if "/api/push/" in req.full_url:
            pushed.append(json.loads(req.data.decode("utf-8")))
        return _FakeOkResp()

    # google (2), fromIdx=2 ("Casa") -> toIdx=0 => 20200
    rc = run_action_argv(["reorder", "20200"], cfg, opener=fake_opener, now_fn=lambda: 1500.0)

    assert rc == 0
    assert stat.S_IMODE(cfg.config_path.stat().st_mode) == 0o600
    saved_cfg = json.loads(cfg.config_path.read_text(encoding="utf-8"))
    assert saved_cfg["phonebox"] == {"port": 8765, "push_key": "minhas_tarefas"}
    assert saved_cfg["category_order"] == {"google": ["Casa", "Estudos", "Pessoal"]}
    assert len(pushed) == 1
    assert pushed[0]["category_order"] == {"google": ["Casa", "Estudos", "Pessoal"]}


def test_action_reorder_invalid_code_returns_2_without_touching_config(safe_dir: Path) -> None:
    cfg = _seed_reorder_env(safe_dir)
    before = cfg.config_path.read_text(encoding="utf-8")

    for bad in ("abc", "-1", "39999"):
        rc = run_action(cfg, "reorder", bad)
        assert rc == 2

    assert cfg.config_path.read_text(encoding="utf-8") == before


def test_action_reorder_out_of_range_returns_1_and_publishes_rollback(safe_dir: Path) -> None:
    cfg = _seed_reorder_env(safe_dir)
    before = cfg.config_path.read_text(encoding="utf-8")
    pushed: list[dict[str, Any]] = []

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        if "/api/push/" in req.full_url:
            pushed.append(json.loads(req.data.decode("utf-8")))
        return _FakeOkResp()

    # google (2), fromIdx=5 -> toIdx=0 (only 3 categories exist)
    rc = run_action(cfg, "reorder", "20500", opener=fake_opener, now_fn=lambda: 1600.0)

    assert rc == 1
    assert cfg.config_path.read_text(encoding="utf-8") == before
    assert len(pushed) == 1
    assert pushed[0]["category_order"] == {}


def test_action_reorder_preserves_dormant_saved_categories(safe_dir: Path) -> None:
    cfg = _seed_reorder_env(safe_dir)
    # Pre-popula config.json com duas categorias dormentes (sem tarefas ativas no state.json)
    raw_cfg = json.loads(cfg.config_path.read_text(encoding="utf-8"))
    raw_cfg["category_order"] = {"google": ["Dormente1", "Estudos", "Dormente2", "Pessoal", "Casa"]}
    cfg.config_path.write_text(json.dumps(raw_cfg), encoding="utf-8")
    os.chmod(cfg.config_path, 0o600)

    pushed: list[dict[str, Any]] = []

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        if "/api/push/" in req.full_url:
            pushed.append(json.loads(req.data.decode("utf-8")))
        return _FakeOkResp()

    # Visíveis na ordem atual: ["Estudos", "Pessoal", "Casa"]; move idx=2 ("Casa") -> idx=0
    rc = run_action(cfg, "reorder", "20200", opener=fake_opener, now_fn=lambda: 1700.0)

    assert rc == 0
    saved_cfg = json.loads(cfg.config_path.read_text(encoding="utf-8"))
    assert saved_cfg["category_order"] == {
        "google": ["Casa", "Estudos", "Pessoal", "Dormente1", "Dormente2"]
    }
    assert len(pushed) == 1
    assert pushed[0]["category_order"] == {
        "google": ["Casa", "Estudos", "Pessoal", "Dormente1", "Dormente2"]
    }
