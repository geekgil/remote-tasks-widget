"""Testes para log_utils (rotação 0600/0700 + redact_secrets) e connectors/base.py."""

from __future__ import annotations

import json
import os
from pathlib import Path
import stat

import pytest

from phonebox_tasks.connectors.base import (
    ConnectorAuthError,
    ConnectorError,
    FetchedTask,
    MAX_ERROR_SUMMARY_LEN,
    StoredTask,
)
from phonebox_tasks.log_utils import (
    JsonLineFormatter,
    PrivateRotatingFileHandler,
    REDACTED,
    get_logger,
    redact_secrets,
)


def test_redact_secrets_masks_all_sensitive_patterns() -> None:
    raw = (
        'Authorization: Bearer secret123 '
        'Authorization: Token mysecret123 '
        '{"Authorization": "Basic dXNlcjpwYXNz", '
        '"access_token":"acc_456","refresh_token":"ref_789",'
        '"client_secret":"my secret with space","webhookToken":"tok,with,comma","token":"tok_ghi"}'
    )
    cleaned = redact_secrets(raw)

    for forbidden in (
        "secret123",
        "mysecret123",
        "dXNlcjpwYXNz",
        "acc_456",
        "ref_789",
        "my secret with space",
        "tok,with,comma",
        "tok_ghi",
    ):
        assert forbidden not in cleaned
    assert "[REDACTED]]" not in cleaned
    assert REDACTED in cleaned


def test_get_logger_creates_private_dir_and_0600_jsonl(tmp_path: Path) -> None:
    log_dir = tmp_path / "private_logs"
    log_file = log_dir / "sync.log"

    logger = get_logger("phonebox_tasks.test.sync", log_file)
    logger.info('Falha com Bearer secret123 e "refresh_token":"abc"')

    for h in list(logger.handlers):
        h.flush()
        h.close()
        logger.removeHandler(h)

    assert stat.S_IMODE(log_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(log_file.stat().st_mode) == 0o600

    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["level"] == "INFO"
    assert "secret123" not in entry["msg"]
    assert '"abc"' not in entry["msg"]
    assert REDACTED in entry["msg"]


def test_connector_error_redacts_and_truncates_to_90_chars() -> None:
    long_msg = "Falha Authorization: Bearer supersecret999 " + ("x" * 150)
    err = ConnectorError("http_error", long_msg)
    assert err.code == "http_error"
    assert len(err.summary) <= MAX_ERROR_SUMMARY_LEN
    assert "supersecret999" not in err.summary

    auth_err = ConnectorAuthError("Token expirado")
    assert auth_err.code == "auth_expired"

    with pytest.raises(ValueError):
        ConnectorError("unknown_code", "boom")


def test_fetched_and_stored_task_dataclasses() -> None:
    fetched = FetchedTask(
        source="google",
        source_scope="list-1",
        real_id="t-1",
        title="Estudar",
        subtitle="Estudos",
        url="https://tasks.google.com/",
        group="Estudos",
        list_title="Estudos",
        tasklist_id="list-1",
    )
    stored = StoredTask(
        seq_id=7,
        source="google",
        source_scope="list-1",
        real_id="t-1",
        url="https://tasks.google.com/",
        tasklist_id="list-1",
    )
    assert fetched.tasklist_id == stored.tasklist_id == "list-1"


def test_rotating_handler_tightens_existing_0644_and_preserves_0600_on_rollover(tmp_path: Path) -> None:
    import logging

    log_file = tmp_path / "rot" / "action.log"
    log_file.parent.mkdir(parents=True)
    log_file.write_text("old line\n", encoding="utf-8")
    os.chmod(log_file, 0o644)

    handler = PrivateRotatingFileHandler(log_file, maxBytes=150, backupCount=2)
    handler.setFormatter(JsonLineFormatter())
    logger = logging.getLogger("phonebox_tasks.test.rollover")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(handler)
    try:
        for i in range(6):
            logger.info("evento %d com payload de teste suficientemente grande para rotacionar", i)
    finally:
        handler.close()
        logger.removeHandler(handler)

    assert stat.S_IMODE(log_file.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(log_file.stat().st_mode) == 0o600
    assert (tmp_path / "rot" / "action.log.1").exists()
    assert (tmp_path / "rot" / "action.log.2").exists()
    assert stat.S_IMODE((tmp_path / "rot" / "action.log.1").stat().st_mode) == 0o600
    assert stat.S_IMODE((tmp_path / "rot" / "action.log.2").stat().st_mode) == 0o600
    assert not (tmp_path / "rot" / "action.log.3").exists()


def test_json_line_formatter_redacts_nested_extra_fields(tmp_path: Path) -> None:
    log_file = tmp_path / "nested" / "sync.log"
    logger = get_logger("phonebox_tasks.test.nested", log_file)
    logger.info(
        "evento com extra",
        extra={
            "fields": {
                "token": "top_secret",
                "nested": {"Authorization": "Basic abc123", "msg": "Bearer xyz789"},
                "items": ["ok", "client_secret=my_pass"],
            }
        },
    )
    for h in list(logger.handlers):
        h.flush()
        h.close()
        logger.removeHandler(h)

    raw = log_file.read_text(encoding="utf-8").strip()
    for secret in ("top_secret", "abc123", "xyz789", "my_pass"):
        assert secret not in raw
    entry = json.loads(raw)
    assert entry["token"] == REDACTED
    assert entry["nested"]["Authorization"] == REDACTED
