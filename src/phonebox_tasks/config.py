"""Carregamento e validação de config.json com proteções de caminho e permissão."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import os
from pathlib import Path
import re
import stat
from typing import Any, Sequence

from phonebox_tasks.state import write_json_atomic

PUSH_KEY_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
ENV_CONFIG_VAR = "PHONEBOX_TASKS_CONFIG"
DEFAULT_APP_DIR = "phonebox-tasks"
VALID_CATEGORY_SOURCES = frozenset({"all", "azure", "google"})

DEFAULT_AZURE_TYPES = ("Task", "Deliverable", "Bug")
DEFAULT_AZURE_EXCLUDE_STATES = ("Closed", "Done", "Removed")
DEFAULT_ALLOWED_URL_HOSTS = ("dev.azure.com", "*.visualstudio.com", "tasks.google.com")


class ConfigError(ValueError):
    """Erro de carregamento ou validação de config.json."""


@dataclass(frozen=True)
class PhoneBoxConfig:
    host: str = "127.0.0.1"
    port: int = 8765
    push_key: str = "minhas_tarefas"


@dataclass(frozen=True)
class SyncConfig:
    interval_s: int = 120
    max_items: int = 50


@dataclass(frozen=True)
class AzureConfig:
    enabled: bool = True
    org_url: str = ""
    projects: tuple[str, ...] = ()
    include_work_item_types: tuple[str, ...] = DEFAULT_AZURE_TYPES
    exclude_states: tuple[str, ...] = DEFAULT_AZURE_EXCLUDE_STATES
    default_complete_state: str = "Closed"
    complete_state_by_type: dict[str, str] = field(default_factory=dict)
    cli_path: str = "az"


@dataclass(frozen=True)
class GoogleConfig:
    enabled: bool = True
    lists: tuple[str, ...] = ("*",)
    credentials_path: Path = field(default_factory=lambda: _default_config_dir() / "credentials.json")
    token_path: Path = field(default_factory=lambda: _default_config_dir() / "token.json")


@dataclass(frozen=True)
class NotificationsConfig:
    enabled: bool = True
    auth_cooldown_s: int = 21600
    wake: bool = True
    sound: bool = True
    vibrate: bool = True
    seconds: int = 12


@dataclass(frozen=True)
class SecurityConfig:
    allowed_url_hosts: tuple[str, ...] = DEFAULT_ALLOWED_URL_HOSTS


@dataclass(frozen=True)
class AppConfig:
    config_path: Path
    state_dir: Path
    phonebox: PhoneBoxConfig
    sync: SyncConfig
    azure: AzureConfig
    google: GoogleConfig
    notifications: NotificationsConfig
    security: SecurityConfig
    category_order: dict[str, tuple[str, ...]] = field(default_factory=dict)


def _default_config_dir() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / DEFAULT_APP_DIR


def _default_state_dir() -> Path:
    xdg = os.environ.get("XDG_STATE_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "state"
    return base / DEFAULT_APP_DIR


def resolve_config_path(explicit_path: str | os.PathLike[str] | None = None) -> Path:
    """Resolve o caminho de config.json: flag --config > env > $XDG_CONFIG_HOME."""
    if explicit_path is not None and str(explicit_path).strip():
        return Path(explicit_path).expanduser()
    env_val = os.environ.get(ENV_CONFIG_VAR, "").strip()
    if env_val:
        return Path(env_val).expanduser()
    return _default_config_dir() / "config.json"


def _reject_tmp_path(path: Path, label: str) -> Path:
    """Recusa caminhos sob /tmp (incluindo symlinks que resolvam para /tmp)."""
    expanded = path.expanduser()
    raw_abs = Path(os.path.abspath(os.fspath(expanded)))
    resolved = expanded.resolve(strict=False)
    tmp_real = Path("/tmp").resolve()

    for candidate in (raw_abs, resolved):
        if candidate == Path("/tmp") or candidate == tmp_real or Path("/tmp") in candidate.parents or tmp_real in candidate.parents:
            raise ConfigError(
                f"Caminho inseguro em /tmp recusado para {label}: {expanded}"
            )
    return expanded


def _check_private_permissions(path: Path, label: str, logger: logging.Logger) -> None:
    """Emite alerta se arquivo sensível existente expuser permissão a grupo/outros."""
    if not path.exists():
        return
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        logger.warning(
            "Permissão insegura (%04o) em %s (%s); esperado 0600.",
            mode,
            label,
            path,
        )


def _require_int(value: Any, name: str, *, min_value: int | None = None, max_value: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{name} deve ser um número inteiro.")
    if min_value is not None and value < min_value:
        raise ConfigError(f"{name} deve ser >= {min_value} (recebido: {value}).")
    if max_value is not None and value > max_value:
        raise ConfigError(f"{name} deve ser <= {max_value} (recebido: {value}).")
    return value


def _require_bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise ConfigError(f"{name} deve ser booleano.")
    return value


def _require_str(value: Any, name: str, *, non_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ConfigError(f"{name} deve ser string.")
    if non_empty and not value.strip():
        raise ConfigError(f"{name} não pode ser vazio.")
    return value


def _require_str_tuple(value: Any, name: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"{name} deve ser uma lista de strings.")
    return tuple(value)


def _require_section(data: dict[str, Any], key: str) -> dict[str, Any]:
    val = data.get(key, {})
    if not isinstance(val, dict):
        raise ConfigError(f"Seção '{key}' deve ser um objeto JSON.")
    return val


def load_config(
    config_path: str | os.PathLike[str] | None = None,
    *,
    logger: logging.Logger | None = None,
) -> AppConfig:
    """Carrega, valida e verifica permissões do config.json e arquivos OAuth."""
    log = logger or logging.getLogger("phonebox_tasks.config")
    cfg_path = _reject_tmp_path(resolve_config_path(config_path), "config.json")

    if not cfg_path.is_file():
        raise ConfigError(f"Arquivo de configuração não encontrado: {cfg_path}")

    _check_private_permissions(cfg_path, "config.json", log)

    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"JSON inválido em {cfg_path}: {exc.msg}") from exc

    if not isinstance(raw, dict):
        raise ConfigError("A raiz de config.json deve ser um objeto JSON.")

    cfg_dir = cfg_path.parent
    raw_state_dir = raw.get("state_dir")
    if raw_state_dir is not None:
        state_dir = _reject_tmp_path(
            Path(_require_str(raw_state_dir, "state_dir", non_empty=True)), "state_dir"
        )
    else:
        state_dir = _reject_tmp_path(_default_state_dir(), "state_dir")

    pb_raw = _require_section(raw, "phonebox")
    push_key = _require_str(pb_raw.get("push_key", "minhas_tarefas"), "phonebox.push_key")
    if not PUSH_KEY_RE.fullmatch(push_key):
        raise ConfigError(
            "phonebox.push_key inválida: deve corresponder a ^[A-Za-z0-9_.\\-]{1,64}$."
        )
    phonebox = PhoneBoxConfig(
        host=_require_str(pb_raw.get("host", "127.0.0.1"), "phonebox.host", non_empty=True),
        port=_require_int(pb_raw.get("port", 8765), "phonebox.port", min_value=1, max_value=65535),
        push_key=push_key,
    )

    sync_raw = _require_section(raw, "sync")
    sync = SyncConfig(
        interval_s=_require_int(sync_raw.get("interval_s", 120), "sync.interval_s", min_value=60),
        max_items=_require_int(sync_raw.get("max_items", 50), "sync.max_items", min_value=1, max_value=200),
    )

    az_raw = _require_section(raw, "azure")
    complete_map_raw = az_raw.get("complete_state_by_type", {})
    if not isinstance(complete_map_raw, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in complete_map_raw.items()
    ):
        raise ConfigError("azure.complete_state_by_type deve ser um mapa string -> string.")
    azure = AzureConfig(
        enabled=_require_bool(az_raw.get("enabled", True), "azure.enabled"),
        org_url=_require_str(az_raw.get("org_url", ""), "azure.org_url").rstrip("/"),
        projects=_require_str_tuple(az_raw.get("projects", []), "azure.projects"),
        include_work_item_types=_require_str_tuple(
            az_raw.get("include_work_item_types", list(DEFAULT_AZURE_TYPES)),
            "azure.include_work_item_types",
        ),
        exclude_states=_require_str_tuple(
            az_raw.get("exclude_states", list(DEFAULT_AZURE_EXCLUDE_STATES)),
            "azure.exclude_states",
        ),
        default_complete_state=_require_str(
            az_raw.get("default_complete_state", "Closed"),
            "azure.default_complete_state",
            non_empty=True,
        ),
        complete_state_by_type=dict(complete_map_raw),
        cli_path=_require_str(az_raw.get("cli_path", "az"), "azure.cli_path", non_empty=True),
    )

    gg_raw = _require_section(raw, "google")
    cred_raw = gg_raw.get("credentials_path")
    tok_raw = gg_raw.get("token_path")
    credentials_path = _reject_tmp_path(
        Path(_require_str(cred_raw, "google.credentials_path", non_empty=True))
        if cred_raw is not None
        else cfg_dir / "credentials.json",
        "google.credentials_path",
    )
    token_path = _reject_tmp_path(
        Path(_require_str(tok_raw, "google.token_path", non_empty=True))
        if tok_raw is not None
        else cfg_dir / "token.json",
        "google.token_path",
    )
    _check_private_permissions(credentials_path, "credentials.json", log)
    _check_private_permissions(token_path, "token.json", log)
    google = GoogleConfig(
        enabled=_require_bool(gg_raw.get("enabled", True), "google.enabled"),
        lists=_require_str_tuple(gg_raw.get("lists", ["*"]), "google.lists"),
        credentials_path=credentials_path,
        token_path=token_path,
    )

    nt_raw = _require_section(raw, "notifications")
    notifications = NotificationsConfig(
        enabled=_require_bool(nt_raw.get("enabled", True), "notifications.enabled"),
        auth_cooldown_s=_require_int(
            nt_raw.get("auth_cooldown_s", 21600), "notifications.auth_cooldown_s", min_value=0
        ),
        wake=_require_bool(nt_raw.get("wake", True), "notifications.wake"),
        sound=_require_bool(nt_raw.get("sound", True), "notifications.sound"),
        vibrate=_require_bool(nt_raw.get("vibrate", True), "notifications.vibrate"),
        seconds=_require_int(nt_raw.get("seconds", 12), "notifications.seconds", min_value=1, max_value=60),
    )

    sec_raw = _require_section(raw, "security")
    security = SecurityConfig(
        allowed_url_hosts=_require_str_tuple(
            sec_raw.get("allowed_url_hosts", list(DEFAULT_ALLOWED_URL_HOSTS)),
            "security.allowed_url_hosts",
        )
    )

    cat_raw = _require_section(raw, "category_order")
    category_order: dict[str, tuple[str, ...]] = {}
    for src_key, labels in cat_raw.items():
        if src_key not in VALID_CATEGORY_SOURCES:
            raise ConfigError(
                f"Chave inválida em category_order: {src_key!r} (esperado: all, azure ou google)."
            )
        category_order[src_key] = _require_str_tuple(labels, f"category_order.{src_key}")

    return AppConfig(
        config_path=cfg_path,
        state_dir=state_dir,
        phonebox=phonebox,
        sync=sync,
        azure=azure,
        google=google,
        notifications=notifications,
        security=security,
        category_order=category_order,
    )


def save_category_order(
    config_path: str | os.PathLike[str],
    source: str,
    order: Sequence[str],
) -> Path:
    """Atualiza category_order.<source> em config.json atomicamente (0600) preservando demais chaves."""
    if source not in VALID_CATEGORY_SOURCES:
        raise ConfigError(
            f"Fonte inválida para category_order: {source!r} (esperado: all, azure ou google)."
        )
    if not all(isinstance(item, str) for item in order):
        raise ConfigError(f"category_order.{source} deve ser uma lista de strings.")

    cfg_path = _reject_tmp_path(Path(config_path), "config.json")
    if not cfg_path.is_file():
        raise ConfigError(f"Arquivo de configuração não encontrado: {cfg_path}")

    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"JSON inválido em {cfg_path}: {exc.msg}") from exc

    if not isinstance(raw, dict):
        raise ConfigError("A raiz de config.json deve ser um objeto JSON.")

    cat_raw = raw.get("category_order")
    if cat_raw is None:
        cat_raw = {}
    elif not isinstance(cat_raw, dict):
        raise ConfigError("Seção 'category_order' deve ser um objeto JSON.")

    updated_cat = dict(cat_raw)
    updated_cat[source] = list(order)
    raw["category_order"] = updated_cat
    write_json_atomic(cfg_path, raw)
    return cfg_path
