#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/phonebox-tasks"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/phonebox-tasks"
SYSTEMD_USER_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
VENV_PYTHON="$REPO_ROOT/.venv/bin/python"

echo "==> Instalando phonebox-tasks a partir de: $REPO_ROOT"

if command -v uv >/dev/null 2>&1; then
  (cd "$REPO_ROOT" && uv sync)
else
  if [ ! -d "$REPO_ROOT/.venv" ]; then
    python3 -m venv "$REPO_ROOT/.venv"
  fi
  "$VENV_PYTHON" -m pip install --upgrade pip
  "$VENV_PYTHON" -m pip install -e "$REPO_ROOT"
fi

mkdir -p "$CONFIG_DIR" "$STATE_DIR" "$SYSTEMD_USER_DIR"
chmod 700 "$CONFIG_DIR" "$STATE_DIR"

if [ ! -f "$CONFIG_DIR/config.json" ]; then
  install -m 600 "$REPO_ROOT/config/config.example.json" "$CONFIG_DIR/config.json"
  echo "==> Criado $CONFIG_DIR/config.json (0600). Edite 'azure.org_url' antes de usar."
else
  echo "==> Mantido $CONFIG_DIR/config.json existente (não sobrescrito)."
fi

sed "s|__VENV_PYTHON__|$VENV_PYTHON|g" \
  "$REPO_ROOT/systemd/phonebox-tasks-sync.service" \
  > "$SYSTEMD_USER_DIR/phonebox-tasks-sync.service"
cp "$REPO_ROOT/systemd/phonebox-tasks-sync.timer" \
  "$SYSTEMD_USER_DIR/phonebox-tasks-sync.timer"

if command -v systemctl >/dev/null 2>&1; then
  systemctl --user daemon-reload || true
  echo "==> Units systemd instaladas em $SYSTEMD_USER_DIR"
  echo "    Para ativar: systemctl --user enable --now phonebox-tasks-sync.timer"
fi

echo "==> Caminho do Python para os shortcuts do PhoneBox:"
echo "    cmd    : $VENV_PYTHON"
echo "    open   : -m phonebox_tasks.cli action open {value}"
echo "    done   : -m phonebox_tasks.cli action done {value}"
echo "    reorder: -m phonebox_tasks.cli action reorder {value}"

echo "==> Executando doctor..."
"$VENV_PYTHON" -m phonebox_tasks.cli doctor || true
