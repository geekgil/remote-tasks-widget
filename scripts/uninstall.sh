#!/usr/bin/env bash
set -euo pipefail

PURGE=0
ASSUME_YES=0
MANAGE_SHORTCUTS=1

usage() {
  cat <<'EOF'
Uso: ./scripts/uninstall.sh [opções]

Remove o backend do Remote Tasks Widget para PhoneBox (Linux).

Opções:
  --purge         Remove também ~/.config/phonebox-tasks e .venv
  -y, --yes       Executa sem perguntas interativas
  --no-shortcuts  Não altera ~/.config/PhoneBox/config.json
  -h, --help      Mostra esta ajuda e sai

Por padrão remove:
  - units systemd --user (desabilita e para timer/serviço)
  - os 3 shortcuts no PhoneBox/config.json (salvo --no-shortcuts)
  - estado e logs em ~/.local/state/phonebox-tasks

Em terminal interativo (sem --yes/--purge), pergunta se também deseja
remover ~/.config/phonebox-tasks (config/credenciais) e .venv.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --purge)
      PURGE=1
      ;;
    -y|--yes)
      ASSUME_YES=1
      ;;
    --no-shortcuts)
      MANAGE_SHORTCUTS=0
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Erro: opção desconhecida '$1'. Use --help para ver as opções." >&2
      exit 2
      ;;
  esac
  shift
done

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/phonebox-tasks"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/phonebox-tasks"
SYSTEMD_USER_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
PHONEBOX_CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/PhoneBox/config.json"
VENV_DIR="$REPO_ROOT/.venv"

REMOVED=()
PRESERVED=()

has_systemd_user() {
  command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1
}

safe_rm_dir() {
  local target="$1"
  local expected_suffix="$2"
  if [ -z "$target" ] || [ "$target" = "/" ] || [ "$target" = "$HOME" ]; then
    echo "Erro de segurança: caminho recusado para remoção: '$target'" >&2
    exit 1
  fi
  case "$target" in
    *"$expected_suffix") ;;
    *)
      echo "Erro de segurança: caminho inesperado para remoção: '$target' (esperado sufixo '$expected_suffix')." >&2
      exit 1
      ;;
  esac
  rm -rf -- "$target"
}

confirm_yn() {
  local prompt="$1"
  local reply=""
  read -r -p "$prompt [s/N] " reply
  case "$reply" in
    s|S|y|Y|sim|SIM|yes|YES) return 0 ;;
    *) return 1 ;;
  esac
}

echo "==> Desinstalando phonebox-tasks..."

if has_systemd_user; then
  systemctl --user disable --now phonebox-tasks-sync.timer >/dev/null 2>&1 || true
  systemctl --user stop phonebox-tasks-sync.service >/dev/null 2>&1 || true
fi

for unit in phonebox-tasks-sync.timer phonebox-tasks-sync.service; do
  if [ -f "$SYSTEMD_USER_DIR/$unit" ]; then
    rm -f -- "$SYSTEMD_USER_DIR/$unit"
    REMOVED+=("$SYSTEMD_USER_DIR/$unit")
  fi
done

if has_systemd_user; then
  systemctl --user daemon-reload >/dev/null 2>&1 || true
  systemctl --user reset-failed phonebox-tasks-sync.service phonebox-tasks-sync.timer >/dev/null 2>&1 || true
fi

if [ "$MANAGE_SHORTCUTS" -eq 1 ]; then
  if command -v python3 >/dev/null 2>&1; then
    if SHORTCUT_STATUS="$(PYTHONPATH="$REPO_ROOT/src" python3 -m phonebox_tasks.setup_helpers shortcuts-remove "$PHONEBOX_CONFIG")"; then
      case "$SHORTCUT_STATUS" in
        changed)
          REMOVED+=("shortcuts em $PHONEBOX_CONFIG (backup em config.json.bak)")
          if has_systemd_user && systemctl --user is-active --quiet phonebox.service; then
            if systemctl --user restart phonebox.service; then
              echo "==> phonebox.service reiniciado."
            else
              echo "==> Aviso: não foi possível reiniciar phonebox.service. Reinicie manualmente." >&2
            fi
          else
            echo "    Reinicie o PhoneBox para refletir a remoção dos shortcuts."
          fi
          ;;
        unchanged)
          echo "==> Nenhum shortcut gerenciado encontrado em $PHONEBOX_CONFIG."
          ;;
        missing)
          echo "==> Config do PhoneBox não encontrada em $PHONEBOX_CONFIG."
          ;;
      esac
    else
      echo "==> Aviso: não foi possível atualizar $PHONEBOX_CONFIG; seguindo desinstalação." >&2
    fi
  else
    echo "==> Aviso: python3 não encontrado; shortcuts em $PHONEBOX_CONFIG não foram alterados." >&2
  fi
else
  echo "==> Shortcuts mantidos (--no-shortcuts)."
fi

if [ -d "$STATE_DIR" ]; then
  safe_rm_dir "$STATE_DIR" "/phonebox-tasks"
  REMOVED+=("$STATE_DIR")
fi

REMOVE_CONFIG=0
REMOVE_VENV=0

if [ "$PURGE" -eq 1 ]; then
  if [ "$ASSUME_YES" -eq 0 ] && [ -t 0 ] && { [ -d "$CONFIG_DIR" ] || [ -d "$VENV_DIR" ]; }; then
    echo ""
    echo "Aviso: --purge vai remover permanentemente:"
    [ -d "$CONFIG_DIR" ] && echo "  - $CONFIG_DIR (inclui config.json, credentials.json e token.json)"
    [ -d "$VENV_DIR" ] && echo "  - $VENV_DIR"
    if confirm_yn "Confirma a remoção definitiva desses diretórios?"; then
      REMOVE_CONFIG=1
      REMOVE_VENV=1
    fi
  else
    REMOVE_CONFIG=1
    REMOVE_VENV=1
  fi
elif [ "$ASSUME_YES" -eq 0 ] && [ -t 0 ]; then
  if [ -d "$CONFIG_DIR" ] && confirm_yn "Remover também configurações e credenciais em $CONFIG_DIR?"; then
    REMOVE_CONFIG=1
  fi
  if [ -d "$VENV_DIR" ] && confirm_yn "Remover também o ambiente virtual em $VENV_DIR?"; then
    REMOVE_VENV=1
  fi
fi

if [ -d "$CONFIG_DIR" ]; then
  if [ "$REMOVE_CONFIG" -eq 1 ]; then
    safe_rm_dir "$CONFIG_DIR" "/phonebox-tasks"
    REMOVED+=("$CONFIG_DIR")
  else
    PRESERVED+=("$CONFIG_DIR")
  fi
fi

if [ -d "$VENV_DIR" ]; then
  if [ "$REMOVE_VENV" -eq 1 ]; then
    safe_rm_dir "$VENV_DIR" "/.venv"
    REMOVED+=("$VENV_DIR")
  else
    PRESERVED+=("$VENV_DIR")
  fi
fi

echo ""
echo "==> Resumo da desinstalação:"
if [ ${#REMOVED[@]} -gt 0 ]; then
  echo "    Removido:"
  for item in "${REMOVED[@]}"; do
    echo "      - $item"
  done
else
  echo "    Nenhum item precisou ser removido."
fi

if [ ${#PRESERVED[@]} -gt 0 ]; then
  echo "    Preservado:"
  for item in "${PRESERVED[@]}"; do
    echo "      - $item"
  done
  echo "    (Para remover tudo depois: ./scripts/uninstall.sh --purge)"
fi

echo "    Lembrete: remova o card Custom HTML manualmente em http://127.0.0.1:8765/ -> Layout."
