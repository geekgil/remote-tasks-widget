"""Testes de payload.py: teto 48 KiB em bytes UTF-8, stale, INV-1 e push offline."""

from __future__ import annotations

import http.client
import json
import urllib.error

import pytest

from phonebox_tasks.config import NotificationsConfig, PhoneBoxConfig
from phonebox_tasks.connectors.base import FetchedTask
from phonebox_tasks.payload import (
    MAX_GROUP_CHARS,
    MAX_PAYLOAD_BYTES,
    PushError,
    build_push_payload,
    push_payload,
    resolve_category_labels,
    send_notification,
)
from phonebox_tasks.state import empty_state, reconcile_source


class _FakeOkResp:
    def read(self) -> bytes:
        return b'{"ok":true}'

    def __enter__(self) -> "_FakeOkResp":
        return self

    def __exit__(self, *args) -> None:
        return None


def test_payload_respects_48kib_utf8_byte_budget_with_multibyte_emojis() -> None:
    st = empty_state()
    emoji_title = "🚀🔥" * 250  # 500 chars, 2000 bytes UTF-8
    tasks = [
        FetchedTask(
            source="google",
            source_scope="L1",
            real_id=f"t{i}",
            title=emoji_title,
            subtitle="📌" * 100,
            url="https://tasks.google.com/",
            group="Estudos 📚",
            list_title="Estudos 📚",
            tasklist_id="L1",
        )
        for i in range(120)
    ]
    reconcile_source(st, "google", tasks, "ok", now=2000.0)

    payload, raw_bytes = build_push_payload(st, sync_interval_s=120, max_items=50, now=2000.0)

    assert payload["schema_version"] == 1
    assert len(raw_bytes) <= MAX_PAYLOAD_BYTES
    assert payload["truncated"] is True
    assert payload["omitted_count"] >= 70
    assert len(payload["items"]) <= 50
    # INV-1: nunca expõe url, tasklist_id ou real_id no payload do WebView
    for item in payload["items"]:
        assert "url" not in item
        assert "tasklist_id" not in item
        assert "real_id" not in item
        assert item["group"] == "Estudos 📚"
        assert item["list_title"] == "Estudos 📚"


def test_payload_drops_items_to_fit_tight_utf8_byte_budget() -> None:
    st = empty_state()
    tasks = [
        FetchedTask(
            source="azure",
            source_scope="proj",
            real_id=str(i),
            title="🚀" * 60,  # 240 bytes UTF-8
            subtitle="Azure #" + str(i),
            url="https://dev.azure.com/org/proj/_workitems/edit/" + str(i),
        )
        for i in range(20)
    ]
    reconcile_source(st, "azure", tasks, "ok", now=1000.0)

    payload, raw_bytes = build_push_payload(
        st, sync_interval_s=120, max_items=50, now=1000.0, max_bytes=1200
    )

    assert len(raw_bytes) <= 1200
    assert payload["truncated"] is True
    assert payload["omitted_count"] == 20 - len(payload["items"])
    assert len(payload["items"]) < 20


def test_payload_marks_source_stale_after_3x_interval() -> None:
    st = empty_state()
    reconcile_source(st, "azure", [], "ok", now=1000.0)

    payload, _ = build_push_payload(st, sync_interval_s=120, max_items=50, now=1000.0 + 361.0)
    assert payload["sources"]["azure"]["status"] == "stale"


def test_push_payload_offline_raises_push_error_without_auth_header() -> None:
    seen_headers: dict[str, str] = {}

    def fake_refused(req, timeout=None):
        assert timeout == 5
        seen_headers.update(dict(req.header_items()))
        raise urllib.error.URLError(ConnectionRefusedError("Connection refused"))

    pb = PhoneBoxConfig(host="127.0.0.1", port=8765, push_key="minhas_tarefas")
    with pytest.raises(PushError):
        push_payload(pb, b'{"items":[]}', opener=fake_refused)

    assert "Authorization" not in seen_headers


def test_send_notification_sends_flashy_fields_and_respects_enabled_flag() -> None:
    sent_bodies: list[dict] = []

    def fake_opener(req, timeout=None):
        sent_bodies.append(json.loads(req.data.decode("utf-8")))
        return _FakeOkResp()

    pb = PhoneBoxConfig()
    assert send_notification(
        pb, NotificationsConfig(enabled=False), title="T", text="X", opener=fake_opener
    ) is False
    assert sent_bodies == []

    assert send_notification(
        pb,
        NotificationsConfig(enabled=True, wake=True, sound=True, vibrate=True, seconds=12),
        title="Erro",
        text="Falha com Bearer tok123",
        opener=fake_opener,
    ) is True
    assert len(sent_bodies) == 1
    body = sent_bodies[0]
    assert body["level"] == "error"
    assert body["wake"] is True
    assert body["sound"] is True
    assert body["vibrate"] is True
    assert body["seconds"] == 12
    assert "tok123" not in body["text"]


def test_payload_interleaves_sources_so_max_items_never_starves_second_source() -> None:
    st = empty_state()
    google_tasks = [
        FetchedTask("google", "L1", f"g{i}", f"Google {i}", "Pessoal", "https://tasks.google.com/", "Pessoal", "Pessoal", "L1")
        for i in range(50)
    ]
    azure_tasks = [
        FetchedTask("azure", "Proj", f"a{i}", f"Azure {i}", f"Azure #a{i}", f"https://sua-org.visualstudio.com/Proj/_workitems/edit/a{i}")
        for i in range(5)
    ]
    reconcile_source(st, "google", google_tasks, "ok", now=1000.0)
    reconcile_source(st, "azure", azure_tasks, "ok", now=1000.0)

    payload, _ = build_push_payload(st, sync_interval_s=120, max_items=10, now=1000.0)
    sources_in_payload = {it["source"] for it in payload["items"]}
    assert sources_in_payload == {"google", "azure"}
    assert sum(1 for it in payload["items"] if it["source"] == "azure") == 5


def test_push_handles_http_exception_and_ipv6_host() -> None:
    seen_urls: list[str] = []

    def fake_bad_status(req, timeout=None):
        seen_urls.append(req.full_url)
        raise http.client.BadStatusLine("aborted")

    pb = PhoneBoxConfig(host="::1", port=8765, push_key="minhas_tarefas")
    with pytest.raises(PushError):
        push_payload(pb, b'{"items":[]}', opener=fake_bad_status)
    assert seen_urls == ["http://[::1]:8765/api/push/minhas_tarefas"]


def test_payload_includes_truncated_category_order_and_resolves_labels() -> None:
    st = empty_state()
    long_name = "Categoria " + ("X" * 80)
    reconcile_source(
        st,
        "google",
        [
            FetchedTask("google", "L1", "g1", "T1", "A", "https://tasks.google.com/", "A", "A", "L1"),
            FetchedTask("google", "L2", "g2", "T2", "B", "https://tasks.google.com/", "B", "B", "L2"),
            FetchedTask("google", "L3", "g3", "T3", long_name, "https://tasks.google.com/", long_name, long_name, "L3"),
        ],
        "ok",
        now=1000.0,
    )
    reconcile_source(
        st,
        "azure",
        [
            FetchedTask("azure", "P", "a1", "A1", "Active", "https://dev.azure.com/org/P/_workitems/edit/1", "Deliverable 1"),
        ],
        "ok",
        now=1000.0,
    )

    cat_order = {"google": ["B", long_name, "Inexistente"]}
    payload, _ = build_push_payload(
        st, sync_interval_s=120, max_items=50, category_order=cat_order, now=1000.0
    )

    assert "category_order" in payload
    assert len(payload["category_order"]["google"][1]) <= MAX_GROUP_CHARS
    assert payload["category_order"]["google"][1].endswith("…")

    resolved = resolve_category_labels(st, "google", 50, cat_order)
    assert resolved == ["B", payload["category_order"]["google"][1], "A"]
    assert resolve_category_labels(st, "azure", 50, cat_order) == ["Deliverable 1"]


def test_payload_includes_truncated_project_and_omits_when_none() -> None:
    st = empty_state()
    long_proj = "Projeto " + ("Z" * 60)
    reconcile_source(
        st,
        "azure",
        [
            FetchedTask(
                "azure",
                "Equipe",
                "a1",
                "Task 1",
                "Azure #a1 · Active",
                "https://dev.azure.com/org/Equipe/_workitems/edit/1",
                group="Fase 1",
                list_title="Fase 1",
                project=long_proj,
            ),
        ],
        "ok",
        now=1000.0,
    )
    reconcile_source(
        st,
        "google",
        [
            FetchedTask("google", "L1", "g1", "G1", "Pessoal", "https://tasks.google.com/", "Pessoal", "Pessoal", "L1"),
        ],
        "ok",
        now=1000.0,
    )

    payload, _ = build_push_payload(st, sync_interval_s=120, max_items=50, now=1000.0)
    by_src = {it["source"]: it for it in payload["items"]}
    assert "project" in by_src["azure"]
    assert len(by_src["azure"]["project"]) <= MAX_GROUP_CHARS
    assert by_src["azure"]["project"].endswith("…")
    assert "project" not in by_src["google"]
    assert payload["truncated"] is True
