"""Testes para state.py: estabilidade de seq_id, wrap 24h, flock real e escrita atômica."""

from __future__ import annotations

import json
import multiprocessing
import os
from pathlib import Path
import stat

import pytest

from phonebox_tasks.connectors.base import FetchedTask
from phonebox_tasks.state import (
    MAX_SEQ_ID,
    SEQ_ID_SPACE,
    SeqIdExhaustedError,
    StateLockError,
    StateStore,
    TOMBSTONE_TTL_S,
    allocate_seq_id,
    empty_state,
    get_by_seq_id,
    is_tombstoned,
    mark_done,
    reconcile_source,
)


def _task(real_id: str, title: str = "T", source: str = "azure") -> FetchedTask:
    return FetchedTask(
        source=source,
        source_scope="proj",
        real_id=real_id,
        title=title,
        subtitle=f"#{real_id}",
        url=f"https://dev.azure.com/org/proj/_workitems/edit/{real_id}",
    )


def _worker_increment(state_dir_str: str, worker_id: int, count: int) -> None:
    store = StateStore(Path(state_dir_str))
    for i in range(count):
        with store.locked():
            st = store.load()
            key = f"w{worker_id}-{i}"
            seq = allocate_seq_id(st, now=1000.0)
            st["items"][f"azure:proj:{key}"] = {
                "seq_id": seq,
                "source": "azure",
                "source_scope": "proj",
                "real_id": key,
                "title": key,
                "subtitle": key,
                "url": "https://dev.azure.com/org/proj/_workitems/edit/1",
            }
            store.save(st)


def test_seq_id_stability_across_resync_and_reorder() -> None:
    st = empty_state()
    reconcile_source(st, "azure", [_task("10", "A"), _task("20", "B"), _task("30", "C")], "ok", now=1000.0)
    seq_b = st["items"]["azure:proj:20"]["seq_id"]
    seq_c = st["items"]["azure:proj:30"]["seq_id"]

    # Remove item 10 e inverte ordem de 20 e 30
    reconcile_source(st, "azure", [_task("30", "C2"), _task("20", "B2")], "ok", now=1060.0)

    assert st["items"]["azure:proj:20"]["seq_id"] == seq_b
    assert st["items"]["azure:proj:30"]["seq_id"] == seq_c
    assert is_tombstoned(st, 0)
    assert get_by_seq_id(st, seq_b) is not None


def test_wrap_around_skips_active_and_recent_tombstone_and_reuses_expired() -> None:
    st = empty_state()
    st["next_seq_id"] = MAX_SEQ_ID
    st["items"]["azure:proj:active"] = {"seq_id": 2}
    st["tombstones"] = {
        "0": {"logical_key": "azure:proj:old0", "deleted_at": 1000.0},
        "1": {"logical_key": "azure:proj:expired1", "deleted_at": 100.0},
    }

    now = 100.0 + TOMBSTONE_TTL_S  # 1 expirou (>= 86400s), 0 ainda recente (< 86400s)
    first = allocate_seq_id(st, now=now)
    second = allocate_seq_id(st, now=now)
    third = allocate_seq_id(st, now=now)

    assert first == MAX_SEQ_ID
    assert second == 1  # pulou 0 (tombstone recente), reutilizou 1 (expirado)
    assert third == 3   # pulou 2 (ativo)


def test_exhausted_seq_id_raises_without_overwriting(monkeypatch: pytest.MonkeyPatch) -> None:
    import phonebox_tasks.state as state_mod

    monkeypatch.setattr(state_mod, "SEQ_ID_SPACE", 2)
    st = empty_state()
    st["items"]["azure:proj:a"] = {"seq_id": 0}
    st["tombstones"]["1"] = {"logical_key": "azure:proj:b", "deleted_at": 1000.0}

    with pytest.raises(SeqIdExhaustedError):
        allocate_seq_id(st, now=1010.0)
    assert st["items"]["azure:proj:a"]["seq_id"] == 0


def test_partial_failure_does_not_tombstone_existing_items() -> None:
    st = empty_state()
    reconcile_source(st, "azure", [_task("10")], "ok", now=1000.0)
    reconcile_source(st, "azure", [], "error", error_code="timeout", error_summary="timeout", now=1120.0)

    assert "azure:proj:10" in st["items"]
    assert st["tombstones"] == {}
    assert st["sources"]["azure"]["status"] == "error"
    assert st["sources"]["azure"]["last_ok_at"] == 1000.0


def test_mark_done_moves_item_to_tombstone() -> None:
    st = empty_state()
    reconcile_source(st, "azure", [_task("10")], "ok", now=1000.0)
    assert mark_done(st, 0, now=1050.0) is True
    assert mark_done(st, 0, now=1051.0) is False
    assert "azure:proj:10" not in st["items"]
    assert is_tombstoned(st, 0)


def test_multiprocessing_flock_and_0600_permissions(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    p1 = multiprocessing.Process(target=_worker_increment, args=(str(state_dir), 1, 15))
    p2 = multiprocessing.Process(target=_worker_increment, args=(str(state_dir), 2, 15))
    p1.start()
    p2.start()
    p1.join(timeout=15)
    p2.join(timeout=15)

    assert p1.exitcode == 0
    assert p2.exitcode == 0

    store = StateStore(state_dir)
    st = store.load()
    assert st["schema_version"] == 1
    assert len(st["items"]) == 30
    seq_ids = [item["seq_id"] for item in st["items"].values()]
    assert len(set(seq_ids)) == 30
    assert stat.S_IMODE(state_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(store.state_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(store.lock_path.stat().st_mode) == 0o600


def test_lock_timeout_raises_state_lock_error(tmp_path: Path) -> None:
    store1 = StateStore(tmp_path / "state")
    store2 = StateStore(tmp_path / "state", lock_timeout_s=0.15, lock_poll_s=0.02)

    with store1.locked():
        with pytest.raises(StateLockError):
            with store2.locked():
                pass


def test_reconcile_source_does_not_partially_mutate_on_exhaustion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import phonebox_tasks.state as state_mod

    monkeypatch.setattr(state_mod, "SEQ_ID_SPACE", 2)
    st = empty_state()
    st["items"]["azure:proj:existing"] = {"seq_id": 0, "source": "azure"}
    st["next_seq_id"] = 1

    with pytest.raises(SeqIdExhaustedError):
        reconcile_source(st, "azure", [_task("new1"), _task("new2")], "ok", now=1000.0)

    assert list(st["items"].keys()) == ["azure:proj:existing"]
    assert st["next_seq_id"] == 1
    assert st["tombstones"] == {}


def test_simulated_mid_write_failure_preserves_previous_state_and_no_tmp_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = StateStore(tmp_path / "state")
    initial = empty_state()
    initial["next_seq_id"] = 7
    with store.locked():
        store.save(initial)
    lock_inode_before = store.lock_path.stat().st_ino

    def boom_replace(src: str, dst: Path) -> None:
        raise OSError("disk full simulated")

    monkeypatch.setattr(os, "replace", boom_replace)

    corrupted = empty_state()
    corrupted["next_seq_id"] = 999
    with pytest.raises(OSError, match="disk full"):
        store.save(corrupted)

    # state.json anterior preservado, nenhum .tmp órfão e inode do lock inalterado
    assert json.loads(store.state_path.read_text(encoding="utf-8"))["next_seq_id"] == 7
    assert not list((tmp_path / "state").glob("*.tmp"))
    assert store.lock_path.stat().st_ino == lock_inode_before
