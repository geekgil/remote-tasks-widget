"""Validação estrita de URLs https:// contra allowlist e abertura via xdg-open sem shell."""

from __future__ import annotations

import re
import subprocess
from typing import Any, Callable, Sequence
import urllib.parse

from phonebox_tasks.connectors.base import sanitize_summary

XDG_OPEN_TIMEOUT_S = 10
_DNS_HOSTNAME_RE = re.compile(
    r"\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\Z"
)


class UrlValidationError(ValueError):
    """URL rejeitada pela política de allowlist https:// (INV-6)."""


def _has_forbidden_chars(raw_url: str) -> bool:
    for ch in raw_url:
        code = ord(ch)
        if code < 32 or code == 127 or ch.isspace() or ch == "\\":
            return True
    return False


def _host_matches_pattern(hostname: str, pattern: str) -> bool:
    pat = pattern.strip().lower()
    if not pat:
        return False
    if pat.startswith("*."):
        suffix = pat[1:]  # mantém o ponto inicial, ex.: ".visualstudio.com"
        if not hostname.endswith(suffix):
            return False
        prefix = hostname[: -len(suffix)]
        return bool(prefix) and not prefix.startswith(".") and not prefix.endswith(".")
    return hostname == pat


def validate_url(raw_url: str, allowed_hosts: Sequence[str]) -> str:
    """Valida URL https:// contra allowlist de hosts sem userinfo, espaços, barras invertidas ou controles."""
    if not isinstance(raw_url, str) or not raw_url:
        raise UrlValidationError("URL ausente ou inválida.")

    if _has_forbidden_chars(raw_url):
        raise UrlValidationError("URL contém caracteres de controle, espaços ou '\\' proibidos.")

    try:
        parsed = urllib.parse.urlsplit(raw_url)
        port = parsed.port
    except ValueError as exc:
        raise UrlValidationError(
            f"URL malformada: {sanitize_summary(str(exc))}"
        ) from exc

    if parsed.scheme.lower() != "https":
        raise UrlValidationError(
            f"Esquema de URL proibido ({sanitize_summary(parsed.scheme or 'vazio')}); apenas https é permitido."
        )

    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise UrlValidationError("URL com credenciais/userinfo não é permitida.")

    if "\\" in parsed.netloc:
        raise UrlValidationError("URL com barra invertida no host não é permitida.")

    if port == 0 or (":" in parsed.netloc and port is None):
        raise UrlValidationError("Porta inválida na URL.")

    hostname = (parsed.hostname or "").lower()
    if not hostname or len(hostname) > 253 or not _DNS_HOSTNAME_RE.fullmatch(hostname):
        raise UrlValidationError("URL sem hostname DNS válido.")

    if not any(_host_matches_pattern(hostname, pattern) for pattern in allowed_hosts):
        raise UrlValidationError(
            f"Host não autorizado na allowlist: {sanitize_summary(hostname)}"
        )

    netloc = f"{hostname}:{port}" if port is not None else hostname
    return urllib.parse.urlunsplit(
        ("https", netloc, parsed.path, parsed.query, parsed.fragment)
    )


def open_url(
    raw_url: str,
    allowed_hosts: Sequence[str],
    *,
    runner: Callable[..., subprocess.CompletedProcess[Any]] = subprocess.run,
) -> str:
    """Valida a URL e abre no navegador padrão via xdg-open sem shell (timeout 10 s)."""
    validated = validate_url(raw_url, allowed_hosts)
    runner(
        ["xdg-open", validated],
        shell=False,
        timeout=XDG_OPEN_TIMEOUT_S,
        check=True,
    )
    return validated
