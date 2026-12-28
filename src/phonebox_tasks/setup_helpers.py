"""Helpers 100% stdlib para scripts de instalação e desinstalação (sem depender de .venv)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Sequence

MANAGED_SHORTCUT_IDS = ("abrir-tarefa", "concluir-tarefa", "reordenar-categoria")
PLACEHOLDER_ORG_SUFFIX = "sua-org.visualstudio.com"


def _write_atomic(path: Path, content: str, mode: int = 0o600) -> None:
    """Grava arquivo atomicamente com permissão explícita sem alterar o diretório pai."""
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = tmp.name
            os.fchmod(tmp.fileno(), mode)
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def _write_backup(path: Path) -> None:
    backup_path = path.parent / f"{path.name}.bak"
    _write_atomic(backup_path, path.read_text(encoding="utf-8"), 0o600)


def _read_json_dict(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Raiz JSON inválida em {path}: esperado objeto.")
    return raw


def render_service(template_path: Path, venv_python: str, output_path: Path) -> None:
    """Renderiza template systemd substituindo __VENV_PYTHON__ literalmente (modo 0644)."""
    rendered = template_path.read_text(encoding="utf-8").replace("__VENV_PYTHON__", venv_python)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    _write_atomic(output_path, rendered, 0o644)


def is_config_configured(config_path: Path) -> bool:
    """Retorna False se config.json não existe, é inválido ou ainda contém apenas placeholders."""
    if not config_path.is_file():
        return False
    try:
        raw = _read_json_dict(config_path)
    except (OSError, json.JSONDecodeError, ValueError):
        return False

    azure = raw.get("azure") if isinstance(raw.get("azure"), dict) else {}
    azure_enabled = azure.get("enabled", True) is not False
    org_url = str(azure.get("org_url", "")).strip().rstrip("/")
    azure_is_placeholder = azure_enabled and (
        not org_url or org_url.lower().endswith(PLACEHOLDER_ORG_SUFFIX)
    )

    google = raw.get("google") if isinstance(raw.get("google"), dict) else {}
    google_enabled = google.get("enabled", True) is not False
    token_raw = google.get("token_path")
    token_path = (
        Path(str(token_raw)).expanduser()
        if isinstance(token_raw, str) and token_raw.strip()
        else config_path.parent / "token.json"
    )
    google_ready = google_enabled and token_path.is_file()

    if azure_is_placeholder and not google_ready:
        return False
    return True


def install_shortcuts(pb_config_path: Path, example_path: Path, venv_python: str) -> str:
    """Faz upsert idempotente dos 3 shortcuts no PhoneBox/config.json (0600 + .bak)."""
    if not pb_config_path.is_file():
        return "missing"

    pb_raw = _read_json_dict(pb_config_path)
    templates = json.loads(example_path.read_text(encoding="utf-8"))
    if not isinstance(templates, list):
        raise ValueError(f"Template inválido em {example_path}: esperado array JSON.")

    existing = pb_raw.get("shortcuts")
    if existing is None:
        shortcuts: list[Any] = []
    elif isinstance(existing, list):
        shortcuts = [dict(item) if isinstance(item, dict) else item for item in existing]
    else:
        raise ValueError(f"Campo 'shortcuts' inválido em {pb_config_path}: esperado lista.")

    original = pb_raw.get("shortcuts")
    index_by_id: dict[str, int] = {}
    for idx, item in enumerate(shortcuts):
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            index_by_id[item["id"]] = idx

    for tpl in templates:
        if not isinstance(tpl, dict) or not isinstance(tpl.get("id"), str):
            raise ValueError(f"Entrada de shortcut inválida em {example_path}.")
        sid = tpl["id"]
        if sid in index_by_id:
            current = shortcuts[index_by_id[sid]]
            updated = dict(current)
            updated["cmd"] = venv_python
            updated["args"] = tpl["args"]
            updated["toggle"] = tpl["toggle"]
            updated["value"] = tpl["value"]
            shortcuts[index_by_id[sid]] = updated
        else:
            entry = dict(tpl)
            entry["cmd"] = venv_python
            index_by_id[sid] = len(shortcuts)
            shortcuts.append(entry)

    if original is not None and shortcuts == original:
        return "unchanged"

    _write_backup(pb_config_path)
    pb_raw["shortcuts"] = shortcuts
    _write_atomic(pb_config_path, json.dumps(pb_raw, ensure_ascii=False, indent=2) + "\n", 0o600)
    return "changed"


def remove_shortcuts(pb_config_path: Path) -> str:
    """Remove somente os 3 shortcuts gerenciados do PhoneBox/config.json (0600 + .bak)."""
    if not pb_config_path.is_file():
        return "missing"

    pb_raw = _read_json_dict(pb_config_path)
    existing = pb_raw.get("shortcuts")
    if existing is None:
        return "unchanged"
    if not isinstance(existing, list):
        raise ValueError(f"Campo 'shortcuts' inválido em {pb_config_path}: esperado lista.")

    filtered = [
        item
        for item in existing
        if not (isinstance(item, dict) and item.get("id") in MANAGED_SHORTCUT_IDS)
    ]
    if len(filtered) == len(existing):
        return "unchanged"

    _write_backup(pb_config_path)
    pb_raw["shortcuts"] = filtered
    _write_atomic(pb_config_path, json.dumps(pb_raw, ensure_ascii=False, indent=2) + "\n", 0o600)
    return "changed"


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(args) == 4 and args[0] == "render-service":
            render_service(Path(args[1]), args[2], Path(args[3]))
            return 0
        if len(args) == 2 and args[0] == "config-status":
            print("configured" if is_config_configured(Path(args[1])) else "placeholder")
            return 0
        if len(args) == 4 and args[0] == "shortcuts-install":
            print(install_shortcuts(Path(args[1]), Path(args[2]), args[3]))
            return 0
        if len(args) == 2 and args[0] == "shortcuts-remove":
            print(remove_shortcuts(Path(args[1])))
            return 0
    except Exception as exc:
        print(f"Erro em setup_helpers ({args[0] if args else 'none'}): {exc}", file=sys.stderr)
        return 1

    print(
        "Uso: python3 -m phonebox_tasks.setup_helpers "
        "<render-service|config-status|shortcuts-install|shortcuts-remove> ...",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
