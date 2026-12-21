"""Testes offline do GoogleTasksConnector.fetch() sem google-auth-httplib2."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import stat
import urllib.error

import pytest
from google.auth.exceptions import RefreshError, TransportError
from google.oauth2.credentials import Credentials

from phonebox_tasks.config import GoogleConfig
from phonebox_tasks.connectors.base import ConnectorAuthError, ConnectorError
from phonebox_tasks.connectors.google_tasks import GOOGLE_TASKS_SCOPES, GoogleTasksConnector


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args) -> None:
        return None


def _write_token(path: Path, *, expired: bool = False, refresh_token: str | None = "ref-1") -> Path:
    expiry = (
        datetime.now(timezone.utc) - timedelta(hours=1)
        if expired
        else datetime.now(timezone.utc) + timedelta(hours=1)
    )
    data = {
        "token": "acc-old" if expired else "acc-valid",
        "refresh_token": refresh_token,
        "token_uri": "https://oauth2.googleapis.com/token",
        "client_id": "cid.apps.googleusercontent.com",
        "client_secret": "csec",
        "scopes": list(GOOGLE_TASKS_SCOPES),
        "expiry": expiry.replace(tzinfo=None).isoformat() + "Z",
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    os.chmod(path, 0o600)
    return path


def test_google_fetch_multiple_lists_preserves_tasklist_id(tmp_path: Path) -> None:
    token_path = _write_token(tmp_path / "token.json")

    def fake_opener(req, timeout=None):
        assert timeout == 15
        assert req.headers["Authorization"] == "Bearer acc-valid"
        url = req.full_url
        if "/users/@me/lists" in url:
            return _FakeResponse(
                {
                    "items": [
                        {"id": "L1", "title": "Pessoal"},
                        {"id": "L2", "title": "Estudos"},
                    ]
                }
            )
        if "/lists/L1/tasks" in url:
            return _FakeResponse(
                {
                    "items": [
                        {"id": "t1", "title": "Comprar café", "status": "needsAction"},
                        {"id": "t2", "title": "Já feita", "status": "completed"},
                    ]
                }
            )
        if "/lists/L2/tasks" in url:
            return _FakeResponse(
                {"items": [{"id": "t3", "title": "Ler docs PhoneBox", "status": "needsAction"}]}
            )
        raise AssertionError(f"URL inesperada: {url}")

    cfg = GoogleConfig(lists=("*",), credentials_path=tmp_path / "credentials.json", token_path=token_path)
    tasks = GoogleTasksConnector(cfg, opener=fake_opener).fetch()

    assert len(tasks) == 2
    assert tasks[0].tasklist_id == "L1"
    assert tasks[0].list_title == "Pessoal"
    assert tasks[0].source_scope == "L1"
    assert tasks[1].tasklist_id == "L2"
    assert tasks[1].group == "Estudos"


def test_google_fetch_refreshes_expired_token_atomically_0600(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token_path = _write_token(tmp_path / "token.json", expired=True)
    os.chmod(token_path, 0o644)  # garante que refresh aperta para 0600

    def fake_refresh(self, request) -> None:
        self.token = "acc-refreshed"
        self.expiry = (datetime.now(timezone.utc) + timedelta(hours=1)).replace(tzinfo=None)

    monkeypatch.setattr(Credentials, "refresh", fake_refresh)

    def fake_opener(req, timeout=None):
        assert req.headers["Authorization"] == "Bearer acc-refreshed"
        if "/users/@me/lists" in req.full_url:
            return _FakeResponse({"items": [{"id": "L1", "title": "Pessoal"}]})
        return _FakeResponse({"items": [{"id": "t1", "title": "Ok", "status": "needsAction"}]})

    cfg = GoogleConfig(lists=("*",), credentials_path=tmp_path / "credentials.json", token_path=token_path)
    tasks = GoogleTasksConnector(cfg, opener=fake_opener).fetch()

    assert len(tasks) == 1
    assert stat.S_IMODE(token_path.stat().st_mode) == 0o600
    saved = json.loads(token_path.read_text(encoding="utf-8"))
    assert saved["token"] == "acc-refreshed"


def test_google_fetch_invalid_grant_and_http_401_raise_auth_expired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token_path = _write_token(tmp_path / "token.json", expired=True)

    def fail_refresh(self, request) -> None:
        raise RefreshError("invalid_grant: Token has been expired or revoked.")

    monkeypatch.setattr(Credentials, "refresh", fail_refresh)
    cfg = GoogleConfig(lists=("*",), credentials_path=tmp_path / "credentials.json", token_path=token_path)

    with pytest.raises(ConnectorAuthError) as exc_refresh:
        GoogleTasksConnector(cfg).fetch()
    assert exc_refresh.value.code == "auth_expired"

    # Agora testa HTTP 401 com token aparentemente válido
    _write_token(token_path, expired=False)

    def opener_401(req, timeout=None):
        raise urllib.error.HTTPError(
            req.full_url, 401, "Unauthorized", hdrs={}, fp=io.BytesIO(b'{"error":"invalid_token"}')
        )

    with pytest.raises(ConnectorAuthError) as exc_401:
        GoogleTasksConnector(cfg, opener=opener_401).fetch()
    assert exc_401.value.code == "auth_expired"


def test_google_fetch_missing_token_raises_auth_expired_headless(tmp_path: Path) -> None:
    cfg = GoogleConfig(
        lists=("*",),
        credentials_path=tmp_path / "credentials.json",
        token_path=tmp_path / "nao_existe.json",
    )
    with pytest.raises(ConnectorAuthError) as exc_info:
        GoogleTasksConnector(cfg).fetch()
    assert exc_info.value.code == "auth_expired"


def test_google_fetch_timeout_maps_to_timeout_code(tmp_path: Path) -> None:
    token_path = _write_token(tmp_path / "token.json", expired=False)

    def opener_timeout(req, timeout=None):
        raise TimeoutError("timed out")

    cfg = GoogleConfig(lists=("*",), credentials_path=tmp_path / "credentials.json", token_path=token_path)
    with pytest.raises(ConnectorError) as exc_info:
        GoogleTasksConnector(cfg, opener=opener_timeout).fetch()
    assert exc_info.value.code == "timeout"


def test_google_refresh_transport_error_is_not_auth_expired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token_path = _write_token(tmp_path / "token.json", expired=True)

    def fail_transport(self, request) -> None:
        raise TransportError("DNS failure")

    monkeypatch.setattr(Credentials, "refresh", fail_transport)
    cfg = GoogleConfig(lists=("*",), credentials_path=tmp_path / "credentials.json", token_path=token_path)
    with pytest.raises(ConnectorError) as exc_info:
        GoogleTasksConnector(cfg).fetch()
    assert not isinstance(exc_info.value, ConnectorAuthError)
    assert exc_info.value.code == "http_error"


def test_google_select_lists_keeps_default_alongside_named_list_and_paginates(tmp_path: Path) -> None:
    token_path = _write_token(tmp_path / "token.json")

    def fake_opener(req, timeout=None):
        url = req.full_url
        if "/users/@me/lists" in url and "pageToken=p2" not in url:
            return _FakeResponse({"items": [{"id": "L0", "title": "Principal"}], "nextPageToken": "p2"})
        if "/users/@me/lists" in url and "pageToken=p2" in url:
            return _FakeResponse({"items": [{"id": "L2", "title": "Estudos"}]})
        if "/lists/L0/tasks" in url:
            return _FakeResponse({"items": [{"id": "t0", "title": "Padrão", "status": "needsAction"}]})
        if "/lists/L2/tasks" in url:
            return _FakeResponse({"items": [{"id": "t2", "title": "Estudo", "status": "needsAction"}]})
        raise AssertionError(f"URL inesperada: {url}")

    cfg = GoogleConfig(
        lists=("@default", "Estudos"),
        credentials_path=tmp_path / "credentials.json",
        token_path=token_path,
    )
    tasks = GoogleTasksConnector(cfg, opener=fake_opener).fetch()
    assert [t.real_id for t in tasks] == ["t0", "t2"]


def test_google_pagination_cycle_raises_invalid_payload(tmp_path: Path) -> None:
    token_path = _write_token(tmp_path / "token.json")

    def fake_cycle(req, timeout=None):
        return _FakeResponse({"items": [{"id": "L1", "title": "Loop"}], "nextPageToken": "same-tok"})

    cfg = GoogleConfig(lists=("*",), credentials_path=tmp_path / "credentials.json", token_path=token_path)
    with pytest.raises(ConnectorError) as exc_info:
        GoogleTasksConnector(cfg, opener=fake_cycle).fetch()
    assert exc_info.value.code == "invalid_payload"
