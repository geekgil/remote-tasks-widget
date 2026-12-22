"""Testes de url_guard.py: allowlist https://, rejeição de vetores hostis e xdg-open sem shell."""

from __future__ import annotations

import subprocess
from typing import Any

import pytest

from phonebox_tasks.config import DEFAULT_ALLOWED_URL_HOSTS
from phonebox_tasks.url_guard import UrlValidationError, XDG_OPEN_TIMEOUT_S, open_url, validate_url


@pytest.mark.parametrize(
    ("raw_url", "expected"),
    [
        (
            "https://dev.azure.com/org/proj/_workitems/edit/12",
            "https://dev.azure.com/org/proj/_workitems/edit/12",
        ),
        (
            "HTTPS://dev.azure.com/org/proj/_workitems/edit/12",
            "https://dev.azure.com/org/proj/_workitems/edit/12",
        ),
        (
            "https://foo.visualstudio.com/Proj/_workitems/edit/99",
            "https://foo.visualstudio.com/Proj/_workitems/edit/99",
        ),
        (
            "https://a.b.visualstudio.com/Proj/_workitems/edit/99",
            "https://a.b.visualstudio.com/Proj/_workitems/edit/99",
        ),
        (
            "https://tasks.google.com/",
            "https://tasks.google.com/",
        ),
    ],
)
def test_validate_url_accepts_allowed_https_hosts(raw_url: str, expected: str) -> None:
    assert validate_url(raw_url, DEFAULT_ALLOWED_URL_HOSTS) == expected


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "http://dev.azure.com/org/proj/_workitems/edit/12",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "https://user:pass@dev.azure.com/org/proj",
        "https://@dev.azure.com/org/proj",
        "https://dev.azure.com.evil.com/org/proj",
        "https://evilvisualstudio.com/Proj/_workitems/edit/1",
        "https://visualstudio.com/Proj/_workitems/edit/1",
        "https://.visualstudio.com/Proj/_workitems/edit/1",
        "https://sub.dev.azure.com/org/proj",
        "https://dev.azure.com./org/proj",
        "https://dev.azure.com/org/proj with space",
        "https://dev.azure.com/org/proj\r\nInjected: 1",
        "https://dev.azure.com/org/\x00proj",
        "https://dev.azure.com/org/\x7fproj",
        "https://dev.azure.com:notaport/org",
        "https:///no-host",
    ],
)
def test_validate_url_and_open_url_reject_unsafe_urls_without_invoking_xdg_open(
    bad_url: str,
) -> None:
    called = False

    def fail_runner(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        nonlocal called
        called = True
        raise AssertionError("xdg-open não deveria ser chamado para URL rejeitada")

    with pytest.raises(UrlValidationError):
        validate_url(bad_url, DEFAULT_ALLOWED_URL_HOSTS)

    with pytest.raises(UrlValidationError):
        open_url(bad_url, DEFAULT_ALLOWED_URL_HOSTS, runner=fail_runner)

    assert called is False


def test_open_url_invokes_xdg_open_without_shell_and_with_10s_timeout() -> None:
    seen: list[tuple[list[str], dict[str, Any]]] = []

    def fake_runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    url = "https://dev.azure.com/org/proj/_workitems/edit/42"
    result = open_url(url, DEFAULT_ALLOWED_URL_HOSTS, runner=fake_runner)

    assert result == url
    assert len(seen) == 1
    cmd, kwargs = seen[0]
    assert cmd == ["xdg-open", url]
    assert kwargs["shell"] is False
    assert kwargs["timeout"] == XDG_OPEN_TIMEOUT_S
    assert kwargs["check"] is True


@pytest.mark.parametrize(
    "hostile_url",
    [
        "https://evil.com\\.visualstudio.com/foo",
        "https://evil.com%2f.visualstudio.com/foo",
        "https://dev.azure.com:0/org/proj",
        "https://dev.azure.com:/org/proj",
    ],
)
def test_validate_url_blocks_backslash_bypass_and_malformed_ports(hostile_url: str) -> None:
    with pytest.raises(UrlValidationError):
        validate_url(hostile_url, DEFAULT_ALLOWED_URL_HOSTS)
