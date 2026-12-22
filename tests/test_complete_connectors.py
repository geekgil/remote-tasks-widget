"""Testes de AzureConnector.complete() e GoogleTasksConnector.complete() (Story 3.2)."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import tempfile
from typing import Any
import urllib.error

import pytest

from phonebox_tasks.config import AzureConfig, GoogleConfig
from phonebox_tasks.connectors.azure import UPDATE_TIMEOUT_S, AzureConnector
from phonebox_tasks.connectors.base import ConnectorAuthError, ConnectorError, StoredTask
from phonebox_tasks.connectors.google_tasks import HTTP_TIMEOUT_S, GoogleTasksConnector


class _FakeOkResp:
    def read(self) -> bytes:
        return b'{"id":"T9","status":"completed"}'

    def __enter__(self) -> "_FakeOkResp":
        return self

    def __exit__(self, *args: Any) -> None:
        return None


@pytest.fixture()
def safe_dir() -> Path:
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or (Path.home() / ".cache"))
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pb-complete-test-", dir=base) as tmp:
        d = Path(tmp)
        os.chmod(d, 0o700)
        yield d


def test_azure_complete_uses_type_map_detect_false_and_15s_timeout() -> None:
    calls: list[tuple[list[str], dict[str, Any]]] = []

    def fake_runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0, '{"id":42}', "")

    cfg = AzureConfig(
        org_url="https://sua-org.visualstudio.com",
        default_complete_state="Closed",
        complete_state_by_type={"Bug": "Resolved"},
        cli_path="/usr/bin/az",
    )
    conn = AzureConnector(cfg, runner=fake_runner)
    task = StoredTask(
        seq_id=7,
        source="azure",
        source_scope="Meu Projeto",
        real_id="42",
        url="https://sua-org.visualstudio.com/Meu%20Projeto/_workitems/edit/42",
        work_item_type="Bug",
    )

    conn.complete(task)

    assert len(calls) == 1
    cmd, kwargs = calls[0]
    assert cmd == [
        "/usr/bin/az",
        "boards",
        "work-item",
        "update",
        "--detect",
        "false",
        "--id",
        "42",
        "--state",
        "Resolved",
        "--output",
        "json",
        "--org",
        "https://sua-org.visualstudio.com",
    ]
    assert kwargs["shell"] is False
    assert kwargs["timeout"] == UPDATE_TIMEOUT_S


def test_azure_complete_falls_back_to_default_closed_state() -> None:
    seen_cmds: list[list[str]] = []

    def fake_runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen_cmds.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, '{"id":99}', "")

    conn = AzureConnector(AzureConfig(complete_state_by_type={"Bug": "Resolved"}), runner=fake_runner)
    task = StoredTask(
        seq_id=8,
        source="azure",
        source_scope="Proj",
        real_id="99",
        url="https://dev.azure.com/org/Proj/_workitems/edit/99",
        work_item_type="Task",
    )

    conn.complete(task)
    assert "--state" in seen_cmds[0]
    state_idx = seen_cmds[0].index("--state")
    assert seen_cmds[0][state_idx + 1] == "Closed"


@pytest.mark.parametrize("bad_id", ["--help", "-1", "42; rm -rf /", "abc", ""])
def test_azure_complete_rejects_non_numeric_work_item_id(bad_id: str) -> None:
    def fail_runner(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise AssertionError("az não deve ser chamado com real_id inválido")

    conn = AzureConnector(AzureConfig(), runner=fail_runner)
    task = StoredTask(
        seq_id=1,
        source="azure",
        source_scope="Proj",
        real_id=bad_id,
        url="https://dev.azure.com/org/Proj/_workitems/edit/1",
    )
    with pytest.raises(ConnectorError) as exc_info:
        conn.complete(task)
    assert exc_info.value.code == "invalid_payload"


def test_azure_complete_classifies_auth_timeout_and_cli_errors() -> None:
    task = StoredTask(
        seq_id=1,
        source="azure",
        source_scope="Proj",
        real_id="10",
        url="https://dev.azure.com/org/Proj/_workitems/edit/10",
    )

    # auth_expired
    conn_auth = AzureConnector(
        AzureConfig(),
        runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "ERROR: AADSTS700082 Please run az login"),
    )
    with pytest.raises(ConnectorAuthError) as exc_auth:
        conn_auth.complete(task)
    assert exc_auth.value.code == "auth_expired"

    # timeout
    def raise_timeout(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd, UPDATE_TIMEOUT_S)

    conn_timeout = AzureConnector(AzureConfig(), runner=raise_timeout)
    with pytest.raises(ConnectorError) as exc_timeout:
        conn_timeout.complete(task)
    assert exc_timeout.value.code == "timeout"

    # cli_error
    conn_cli = AzureConnector(
        AzureConfig(),
        runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "TF401232 Work item not found"),
    )
    with pytest.raises(ConnectorError) as exc_cli:
        conn_cli.complete(task)
    assert exc_cli.value.code == "cli_error"


def _write_valid_token(token_path: Path, *, expiry: str = "2099-01-01T00:00:00Z") -> None:
    token_path.write_text(
        json.dumps(
            {
                "token": "fake-access-token",
                "refresh_token": "fake-refresh-token",
                "token_uri": "https://oauth2.googleapis.com/token",
                "client_id": "fake-client-id",
                "client_secret": "fake-client-secret",
                "scopes": ["https://www.googleapis.com/auth/tasks"],
                "expiry": expiry,
            }
        ),
        encoding="utf-8",
    )
    os.chmod(token_path, 0o600)


def test_google_complete_sends_patch_to_real_tasklist_id_with_15s_timeout(safe_dir: Path) -> None:
    token_path = safe_dir / "token.json"
    _write_valid_token(token_path)

    seen_reqs: list[tuple[Any, Any]] = []

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        seen_reqs.append((req, timeout))
        return _FakeOkResp()

    cfg = GoogleConfig(
        credentials_path=safe_dir / "credentials.json",
        token_path=token_path,
    )
    conn = GoogleTasksConnector(cfg, opener=fake_opener)
    task = StoredTask(
        seq_id=3,
        source="google",
        source_scope="L1/sub",
        real_id="T9",
        url="https://tasks.google.com/",
        tasklist_id="L1/sub",
    )

    conn.complete(task)

    assert len(seen_reqs) == 1
    req, timeout = seen_reqs[0]
    assert req.get_method() == "PATCH"
    assert req.full_url == "https://tasks.googleapis.com/tasks/v1/lists/L1%2Fsub/tasks/T9"
    assert json.loads(req.data.decode("utf-8")) == {"status": "completed"}
    assert timeout == HTTP_TIMEOUT_S
    assert req.get_header("Authorization") == "Bearer fake-access-token"


@pytest.mark.parametrize("bad_list_id", [None, "", "   "])
def test_google_complete_rejects_missing_tasklist_id_never_uses_default(
    safe_dir: Path, bad_list_id: str | None
) -> None:
    token_path = safe_dir / "token.json"
    _write_valid_token(token_path)

    def fail_opener(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("HTTP não deve ser chamado sem tasklist_id")

    cfg = GoogleConfig(
        credentials_path=safe_dir / "credentials.json",
        token_path=token_path,
    )
    conn = GoogleTasksConnector(cfg, opener=fail_opener)
    task = StoredTask(
        seq_id=4,
        source="google",
        source_scope="L1",
        real_id="T9",
        url="https://tasks.google.com/",
        tasklist_id=bad_list_id,
    )

    with pytest.raises(ConnectorError) as exc_info:
        conn.complete(task)
    assert exc_info.value.code == "invalid_payload"


def test_google_complete_classifies_401_invalid_grant_timeout_and_http_error(safe_dir: Path) -> None:
    token_path = safe_dir / "token.json"
    _write_valid_token(token_path)
    cfg = GoogleConfig(
        credentials_path=safe_dir / "credentials.json",
        token_path=token_path,
    )
    task = StoredTask(
        seq_id=5,
        source="google",
        source_scope="L1",
        real_id="T9",
        url="https://tasks.google.com/",
        tasklist_id="L1",
    )

    # 401 -> auth_expired
    def raise_401(req: Any, timeout: Any = None) -> Any:
        raise urllib.error.HTTPError(
            req.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error":"invalid_grant"}')
        )

    with pytest.raises(ConnectorAuthError) as exc_401:
        GoogleTasksConnector(cfg, opener=raise_401).complete(task)
    assert exc_401.value.code == "auth_expired"

    # timeout
    def raise_timeout(req: Any, timeout: Any = None) -> Any:
        raise socket.timeout("timed out")

    with pytest.raises(ConnectorError) as exc_to:
        GoogleTasksConnector(cfg, opener=raise_timeout).complete(task)
    assert exc_to.value.code == "timeout"

    # http 500 -> http_error
    def raise_500(req: Any, timeout: Any = None) -> Any:
        raise urllib.error.HTTPError(
            req.full_url, 500, "Internal Server Error", {}, io.BytesIO(b"boom")
        )

    with pytest.raises(ConnectorError) as exc_500:
        GoogleTasksConnector(cfg, opener=raise_500).complete(task)
    assert exc_500.value.code == "http_error"


def test_google_complete_refreshes_expired_token_atomically_0600(
    safe_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token_path = safe_dir / "token.json"
    _write_valid_token(token_path, expiry="2020-01-01T00:00:00Z")

    from google.oauth2.credentials import Credentials

    def fake_refresh(self: Credentials, request: Any) -> None:
        self.token = "refreshed-access-token"
        self.expiry = None

    monkeypatch.setattr(Credentials, "refresh", fake_refresh)

    seen_auth: list[str] = []

    def fake_opener(req: Any, timeout: Any = None) -> _FakeOkResp:
        seen_auth.append(req.get_header("Authorization"))
        return _FakeOkResp()

    cfg = GoogleConfig(
        credentials_path=safe_dir / "credentials.json",
        token_path=token_path,
    )
    task = StoredTask(
        seq_id=6,
        source="google",
        source_scope="L1",
        real_id="T9",
        url="https://tasks.google.com/",
        tasklist_id="L1",
    )

    GoogleTasksConnector(cfg, opener=fake_opener).complete(task)

    assert seen_auth == ["Bearer refreshed-access-token"]
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600
    saved = json.loads(token_path.read_text(encoding="utf-8"))
    assert saved["token"] == "refreshed-access-token"


def test_google_complete_and_fetch_handle_http_exception(safe_dir: Path) -> None:
    import http.client

    token_path = safe_dir / "token.json"
    _write_valid_token(token_path)
    cfg = GoogleConfig(
        credentials_path=safe_dir / "credentials.json",
        token_path=token_path,
    )
    task = StoredTask(
        seq_id=7,
        source="google",
        source_scope="L1",
        real_id="T9",
        url="https://tasks.google.com/",
        tasklist_id="L1",
    )

    def raise_incomplete(req: Any, timeout: Any = None) -> Any:
        raise http.client.IncompleteRead(b"partial")

    with pytest.raises(ConnectorError) as exc_patch:
        GoogleTasksConnector(cfg, opener=raise_incomplete).complete(task)
    assert exc_patch.value.code == "http_error"

    with pytest.raises(ConnectorError) as exc_get:
        GoogleTasksConnector(cfg, opener=raise_incomplete).fetch()
    assert exc_get.value.code == "http_error"
