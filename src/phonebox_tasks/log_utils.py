"""Logging JSON-line rotacionado (0600/0700) e sanitização de segredos."""

from __future__ import annotations

import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
from datetime import datetime, timezone
from typing import Any

LOG_MAX_BYTES = 1_048_576  # 1 MiB
LOG_BACKUP_COUNT = 3
REDACTED = "[REDACTED]"

_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*")
_AUTH_HEADER_RE = re.compile(
    r"""(?i)(["']?\bAuthorization["']?\s*[:=]\s*)(?:(["'])[^"']+\2|(?:(?:Bearer|Basic|Token)\s+)?[^\s,;}"'\]]+)"""
)
_KV_SECRET_RE = re.compile(
    r"""(?i)(["']?(?:access_token|refresh_token|client_secret|webhookToken|token)["']?\s*[:=]\s*)(?:(["'])[^"']+\2|[^\s,&;}"'\]]+)"""
)


def _replace_secret_value(match: re.Match[str]) -> str:
    prefix, quote = match.group(1), match.group(2)
    if quote:
        return f"{prefix}{quote}{REDACTED}{quote}"
    return f"{prefix}{REDACTED}"


def redact_secrets(text: str) -> str:
    """Mascara tokens e credenciais comuns antes de gravar em log ou resumo."""
    if not text:
        return text
    out = _AUTH_HEADER_RE.sub(_replace_secret_value, text)
    out = _BEARER_RE.sub(f"Bearer {REDACTED}", out)
    out = _KV_SECRET_RE.sub(_replace_secret_value, out)
    return out


def ensure_private_dir(directory: Path) -> None:
    """Cria o diretório (se necessário) e garante permissão 0700."""
    directory.mkdir(parents=True, exist_ok=True)
    os.chmod(directory, 0o700)


class PrivateRotatingFileHandler(RotatingFileHandler):
    """RotatingFileHandler que mantém diretório 0700 e arquivos de log 0600."""

    def __init__(
        self,
        filename: str | os.PathLike[str],
        maxBytes: int = LOG_MAX_BYTES,
        backupCount: int = LOG_BACKUP_COUNT,
        encoding: str = "utf-8",
    ) -> None:
        path = Path(filename)
        ensure_private_dir(path.parent)
        super().__init__(
            filename=os.fspath(path),
            mode="a",
            maxBytes=maxBytes,
            backupCount=backupCount,
            encoding=encoding,
        )

    def _open(self):  # type: ignore[override]
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        fd = os.open(self.baseFilename, flags, 0o600)
        os.fchmod(fd, 0o600)
        return os.fdopen(fd, self.mode, encoding=self.encoding)

    def doRollover(self) -> None:
        super().doRollover()
        for idx in range(1, self.backupCount + 1):
            backup = Path(f"{self.baseFilename}.{idx}")
            if backup.exists():
                os.chmod(backup, 0o600)


_SENSITIVE_FIELD_KEYS = frozenset(
    {"token", "access_token", "refresh_token", "client_secret", "authorization", "webhooktoken"}
)


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, dict):
        return {
            k: (REDACTED if str(k).lower() in _SENSITIVE_FIELD_KEYS else _redact_value(v))
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact_value(item) for item in value]
    return value


class JsonLineFormatter(logging.Formatter):
    """Formata registros de log em JSON-line UTF-8 com sanitização."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            ),
            "level": record.levelname,
            "logger": record.name,
            "msg": redact_secrets(record.getMessage()),
        }
        if record.exc_info:
            payload["exc"] = redact_secrets(self.formatException(record.exc_info))
        extra_fields = getattr(record, "fields", None)
        if isinstance(extra_fields, dict):
            for k, v in extra_fields.items():
                if k not in payload:
                    payload[k] = (
                        REDACTED
                        if str(k).lower() in _SENSITIVE_FIELD_KEYS
                        else _redact_value(v)
                    )
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def get_logger(name: str, log_path: Path) -> logging.Logger:
    """Retorna um logger configurado com saída JSON-line 0600 em `log_path`."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    target = os.path.abspath(os.fspath(log_path))
    for handler in list(logger.handlers):
        if isinstance(handler, PrivateRotatingFileHandler) and handler.baseFilename == target:
            return logger
        logger.removeHandler(handler)
        handler.close()

    handler = PrivateRotatingFileHandler(
        filename=target,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setFormatter(JsonLineFormatter())
    logger.addHandler(handler)
    return logger
