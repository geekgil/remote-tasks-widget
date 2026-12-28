"""Montagem compacta (<= 48 KiB), push local ao PhoneBox e /api/notify."""

from __future__ import annotations

from datetime import datetime, timezone
import http.client
from itertools import zip_longest
import json
import time
from typing import Any, Callable, Mapping, Sequence
import urllib.error
import urllib.request

from phonebox_tasks.config import NotificationsConfig, PhoneBoxConfig
from phonebox_tasks.connectors.base import sanitize_summary

SCHEMA_VERSION = 1
MAX_PAYLOAD_BYTES = 49_152  # 48 KiB (margem sobre 64 KiB do PushStore)
MAX_TITLE_CHARS = 120
MAX_SUBTITLE_CHARS = 80
MAX_GROUP_CHARS = 48
MAX_PROJECT_CHARS = 48
PUSH_TIMEOUT_S = 5


class PushError(RuntimeError):
    """Falha ao publicar payload ou notificação no PhoneBox Agent local."""


def _base_url(phonebox: PhoneBoxConfig) -> str:
    host = phonebox.host
    if ":" in host and not (host.startswith("[") and host.endswith("]")):
        host = f"[{host}]"
    return f"http://{host}:{phonebox.port}"


def _truncate_text(value: str, max_chars: int) -> tuple[str, bool]:
    if len(value) <= max_chars:
        return value, False
    return value[: max_chars - 1].rstrip() + "…", True


def _serialize_compact(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _interleave_by_source(raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Intercala itens em round-robin por fonte para que cortes nunca ocultem uma fonte inteira."""
    buckets: dict[str, list[dict[str, Any]]] = {}
    for item in raw_items:
        src = str(item.get("source") or "")
        buckets.setdefault(src, []).append(item)
    if len(buckets) <= 1:
        return raw_items
    interleaved: list[dict[str, Any]] = []
    for group in zip_longest(*buckets.values()):
        for item in group:
            if item is not None:
                interleaved.append(item)
    return interleaved


def _item_category_label(item: dict[str, Any]) -> str:
    """Resolve o rótulo de categoria de um item com a mesma precedência e truncamento do widget."""
    raw_list_title = item.get("list_title")
    if raw_list_title:
        label, _ = _truncate_text(str(raw_list_title), MAX_GROUP_CHARS)
        return label
    raw_group = item.get("group")
    if raw_group:
        label, _ = _truncate_text(str(raw_group), MAX_GROUP_CHARS)
        return label
    return "Azure DevOps" if str(item.get("source") or "") == "azure" else "Sem lista"


def resolve_category_labels(
    state: dict[str, Any],
    source: str,
    max_items: int,
    category_order: Mapping[str, Sequence[str]] | None = None,
) -> list[str]:
    """Calcula a ordem visível das categorias para `source`, alinhada com build_push_payload e o widget."""
    raw_items = _interleave_by_source(list(state.get("items", {}).values()))[:max_items]
    if source != "all":
        raw_items = [it for it in raw_items if str(it.get("source") or "") == source]

    default_order: list[str] = []
    present: set[str] = set()
    for item in raw_items:
        label = _item_category_label(item)
        if label not in present:
            present.add(label)
            default_order.append(label)

    saved_raw = (category_order or {}).get(source)
    if not saved_raw:
        return default_order

    ordered: list[str] = []
    seen: set[str] = set()
    for lbl in saved_raw:
        t_lbl, _ = _truncate_text(str(lbl), MAX_GROUP_CHARS)
        if t_lbl in present and t_lbl not in seen:
            ordered.append(t_lbl)
            seen.add(t_lbl)
    for lbl in default_order:
        if lbl not in seen:
            ordered.append(lbl)
            seen.add(lbl)
    return ordered


def build_push_payload(
    state: dict[str, Any],
    *,
    sync_interval_s: int,
    max_items: int,
    category_order: Mapping[str, Sequence[str]] | None = None,
    now: float | None = None,
    max_bytes: int = MAX_PAYLOAD_BYTES,
) -> tuple[dict[str, Any], bytes]:
    """Constrói payload seguro (sem segredos/URLs) respeitando teto de itens e bytes UTF-8."""
    ts = time.time() if now is None else now
    generated_at = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    generated_at_ms = int(ts * 1000)

    raw_items = _interleave_by_source(list(state.get("items", {}).values()))
    counts_by_source: dict[str, int] = {}
    for item in raw_items:
        src = str(item.get("source") or "")
        counts_by_source[src] = counts_by_source.get(src, 0) + 1

    stale_threshold_s = 3 * sync_interval_s
    sources_out: dict[str, dict[str, Any]] = {}
    for src, meta in state.get("sources", {}).items():
        status = str(meta.get("status") or "error")
        last_ok_at = meta.get("last_ok_at")
        if (
            status == "ok"
            and last_ok_at is not None
            and (ts - float(last_ok_at)) > stale_threshold_s
        ):
            status = "stale"
        err_summary = meta.get("error_summary")
        sources_out[src] = {
            "status": status,
            "last_ok_at": last_ok_at,
            "error_code": meta.get("error_code"),
            "error_summary": sanitize_summary(str(err_summary)) if err_summary else None,
            "count": counts_by_source.get(src, 0),
        }

    truncated = False
    omitted_count = 0
    if len(raw_items) > max_items:
        omitted_count = len(raw_items) - max_items
        raw_items = raw_items[:max_items]
        truncated = True

    public_items: list[dict[str, Any]] = []
    for item in raw_items:
        title, t_cut = _truncate_text(str(item.get("title") or "Sem título"), MAX_TITLE_CHARS)
        subtitle, s_cut = _truncate_text(str(item.get("subtitle") or ""), MAX_SUBTITLE_CHARS)
        raw_group = item.get("group")
        raw_list_title = item.get("list_title")
        raw_project = item.get("project")
        group = None
        list_title = None
        project = None
        g_cut = False
        l_cut = False
        p_cut = False
        if raw_group is not None:
            group, g_cut = _truncate_text(str(raw_group), MAX_GROUP_CHARS)
        if raw_list_title is not None:
            list_title, l_cut = _truncate_text(str(raw_list_title), MAX_GROUP_CHARS)
        if raw_project is not None:
            project, p_cut = _truncate_text(str(raw_project), MAX_PROJECT_CHARS)
        if t_cut or s_cut or g_cut or l_cut or p_cut:
            truncated = True

        entry: dict[str, Any] = {
            "seq_id": int(item["seq_id"]),
            "source": str(item["source"]),
            "title": title,
            "subtitle": subtitle,
        }
        if group is not None:
            entry["group"] = group
        if list_title is not None:
            entry["list_title"] = list_title
        if project is not None:
            entry["project"] = project
        public_items.append(entry)

    category_order_out: dict[str, list[str]] = {}
    if category_order:
        for src, labels in category_order.items():
            category_order_out[str(src)] = [
                _truncate_text(str(lbl), MAX_GROUP_CHARS)[0] for lbl in labels
            ]

    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "generated_at_ms": generated_at_ms,
        "sync_interval_s": sync_interval_s,
        "sources": sources_out,
        "truncated": truncated,
        "omitted_count": omitted_count,
        "category_order": category_order_out,
        "items": public_items,
    }

    raw_bytes = _serialize_compact(payload)
    while len(raw_bytes) > max_bytes and payload["items"]:
        payload["items"].pop()
        payload["truncated"] = True
        payload["omitted_count"] += 1
        raw_bytes = _serialize_compact(payload)

    return payload, raw_bytes


def push_payload(
    phonebox: PhoneBoxConfig,
    raw_bytes: bytes,
    *,
    opener: Callable[..., Any] = urllib.request.urlopen,
) -> None:
    """Envia POST http://127.0.0.1:<port>/api/push/<push_key> sem header de autenticação."""
    url = f"{_base_url(phonebox)}/api/push/{phonebox.push_key}"
    req = urllib.request.Request(
        url,
        data=raw_bytes,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with opener(req, timeout=PUSH_TIMEOUT_S) as resp:
            resp.read()
    except urllib.error.HTTPError as exc:
        raise PushError(f"PhoneBox push HTTP {exc.code}: {exc.reason}") from exc
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as exc:
        raise PushError(f"Falha ao conectar no PhoneBox ({url}): {exc}") from exc


def send_notification(
    phonebox: PhoneBoxConfig,
    notifications: NotificationsConfig,
    *,
    title: str,
    text: str,
    level: str = "error",
    opener: Callable[..., Any] = urllib.request.urlopen,
) -> bool:
    """Envia notificação vistosa via POST /api/notify quando notifications.enabled=True."""
    if not notifications.enabled:
        return False

    body = _serialize_compact(
        {
            "title": sanitize_summary(title),
            "text": sanitize_summary(text),
            "level": level,
            "sound": notifications.sound,
            "vibrate": notifications.vibrate,
            "wake": notifications.wake,
            "seconds": notifications.seconds,
        }
    )
    url = f"{_base_url(phonebox)}/api/notify"
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with opener(req, timeout=PUSH_TIMEOUT_S) as resp:
            resp.read()
        return True
    except (
        urllib.error.HTTPError,
        urllib.error.URLError,
        http.client.HTTPException,
        TimeoutError,
        OSError,
    ):
        return False
