#!/usr/bin/env bash
set -euo pipefail

TIMER_MODE="auto"
MANAGE_SHORTCUTS=1

usage() {
  cat <<'EOF'
Uso: ./scripts/install.sh [opções]

Instala ou atualiza o backend do Remote Tasks Widget para PhoneBox (Linux).

Opções:
  --enable        Força ativar/reiniciar o timer systemd --user
  --no-enable     Não ativa o timer systemd --user
  --no-shortcuts  Não altera ~/.config/PhoneBox/config.json
  -h, --help      Mostra esta ajuda e sai

O que este script faz (de forma idempotente):
  1. Cria/atualiza o ambiente virtual .venv (via uv sync ou python3 -m venv + pip)
  2. Garante ~/.config/phonebox-tasks e ~/.local/state/phonebox-tasks com modo 0700
  3. Copia config.example.json para config.json (0600) apenas se ainda não existir
  4. Instala as units systemd --user em ~/.config/systemd/user/
  5. Configura os 3 shortcuts no PhoneBox/config.json (.bak + 0600), salvo --no-shortcuts
  6. Ativa/reinicia o timer se config.json já estiver configurado (ou com --enable)
  7. Executa o diagnóstico `phonebox-tasks doctor`
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --enable)
      if [ "$TIMER_MODE" = "no-enable" ]; then
        echo "Erro: não use --enable e --no-enable ao mesmo tempo." >&2
        exit 2
      fi
      TIMER_MODE="enable"
      ;;
    --no-enable)
      if [ "$TIMER_MODE" = "enable" ]; then
        echo "Erro: não use --enable e --no-enable ao mesmo tempo." >&2
        exit 2
      fi
      TIMER_MODE="no-enable"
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

if ! command -v python3 >/dev/null 2>&1; then
  echo "Erro: python3 não encontrado no PATH. Instale Python >= 3.10 antes de continuar." >&2
  exit 1
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/phonebox-tasks"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/phonebox-tasks"
SYSTEMD_USER_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
PHONEBOX_CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/PhoneBox/config.json"
VENV_PYTHON="$REPO_ROOT/.venv/bin/python"

run_helper() {
  PYTHONPATH="$REPO_ROOT/src" python3 -m phonebox_tasks.setup_helpers "$@"
}

has_systemd_user() {
  command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1
}

echo "==> Instalando phonebox-tasks a partir de: $REPO_ROOT"

if command -v uv >/dev/null 2>&1; then
  (cd "$REPO_ROOT" && uv sync)
else
  if [ ! -d "$REPO_ROOT/.venv" ]; then
    python3 -m venv "$REPO_ROOT/.venv"
  fi
  "$VENV_PYTHON" -m pip install -e "$REPO_ROOT"
fi

mkdir -p "$CONFIG_DIR" "$STATE_DIR" "$SYSTEMD_USER_DIR"
chmod 700 "$CONFIG_DIR" "$STATE_DIR"

CONFIG_CREATED=0
if [ ! -f "$CONFIG_DIR/config.json" ]; then
  install -m 600 "$REPO_ROOT/config/config.example.json" "$CONFIG_DIR/config.json"
  CONFIG_CREATED=1
  echo "==> Criado $CONFIG_DIR/config.json (0600)."
else
  echo "==> Mantido $CONFIG_DIR/config.json existente (não sobrescrito)."
fi

run_helper render-service \
  "$REPO_ROOT/systemd/phonebox-tasks-sync.service" \
  "$VENV_PYTHON" \
  "$SYSTEMD_USER_DIR/phonebox-tasks-sync.service"
install -m 644 "$REPO_ROOT/systemd/phonebox-tasks-sync.timer" \
  "$SYSTEMD_USER_DIR/phonebox-tasks-sync.timer"
echo "==> Units systemd instaladas em $SYSTEMD_USER_DIR"

if [ "$MANAGE_SHORTCUTS" -eq 1 ]; then
  if SHORTCUT_STATUS="$(run_helper shortcuts-install "$PHONEBOX_CONFIG" "$REPO_ROOT/config/phonebox-shortcuts.example.json" "$VENV_PYTHON")"; then
    case "$SHORTCUT_STATUS" in
      changed)
        echo "==> Shortcuts atualizados em $PHONEBOX_CONFIG (0600; backup em config.json.bak)."
        if has_systemd_user && systemctl --user is-active --quiet phonebox.service; then
          if systemctl --user restart phonebox.service; then
            echo "==> phonebox.service reiniciado para carregar os shortcuts."
          else
            echo "==> Aviso: não foi possível reiniciar phonebox.service. Reinicie manualmente." >&2
          fi
        else
          echo "    Reinicie o PhoneBox para carregar os novos shortcuts."
        fi
        ;;
      unchanged)
        echo "==> Shortcuts no PhoneBox já estão configurados (sem alterações)."
        ;;
      missing)
        echo "==> Config do PhoneBox não encontrada em $PHONEBOX_CONFIG (shortcuts não alterados)."
        echo "    Quando instalar o PhoneBox, configure:"
        echo "      cmd    : $VENV_PYTHON"
        echo "      open   : -m phonebox_tasks.cli action open {value}"
        echo "      done   : -m phonebox_tasks.cli action done {value}"
        echo "      reorder: -m phonebox_tasks.cli action reorder {value}"
        ;;
    esac
  else
    echo "==> Aviso: não foi possível atualizar os shortcuts em $PHONEBOX_CONFIG; seguindo instalação." >&2
  fi
else
  echo "==> Shortcuts ignorados (--no-shortcuts)."
fi

CONFIG_STATUS="placeholder"
if [ "$CONFIG_CREATED" -eq 0 ]; then
  CONFIG_STATUS="$(run_helper config-status "$CONFIG_DIR/config.json" || echo "placeholder")"
fi

TIMER_ENABLED=0
if has_systemd_user; then
  systemctl --user daemon-reload || echo "==> Aviso: falha ao executar systemctl --user daemon-reload." >&2

  SHOULD_ENABLE=0
  case "$TIMER_MODE" in
    enable)
      SHOULD_ENABLE=1
      ;;
    no-enable)
      SHOULD_ENABLE=0
      ;;
    auto)
      if [ "$CONFIG_CREATED" -eq 0 ] && [ "$CONFIG_STATUS" = "configured" ]; then
        SHOULD_ENABLE=1
      fi
      ;;
  esac

  if [ "$SHOULD_ENABLE" -eq 1 ]; then
    if systemctl --user is-active --quiet phonebox-tasks-sync.timer; then
      systemctl --user enable phonebox-tasks-sync.timer
      systemctl --user restart phonebox-tasks-sync.timer
      echo "==> Timer phonebox-tasks-sync.timer reiniciado."
    else
      systemctl --user enable --now phonebox-tasks-sync.timer
      echo "==> Timer phonebox-tasks-sync.timer ativado."
    fi
    TIMER_ENABLED=1
  else
    if [ "$TIMER_MODE" = "no-enable" ]; then
      echo "==> Timer não ativado (--no-enable)."
    else
      echo "==> Timer ainda não ativado porque $CONFIG_DIR/config.json parece usar valores de exemplo."
    fi
    echo "    Para ativar depois: systemctl --user enable --now phonebox-tasks-sync.timer"
  fi
else
  echo "==> systemd --user indisponível nesta sessão. Veja o fallback via cron no README.md."
fi

echo "==> Executando doctor..."
"$VENV_PYTHON" -m phonebox_tasks.cli doctor || true

echo ""
echo "==> Resumo:"
if [ "$CONFIG_CREATED" -eq 1 ] || [ "$CONFIG_STATUS" != "configured" ]; then
  echo "    Próximos passos:"
  echo "    1. Edite $CONFIG_DIR/config.json (ex.: azure.org_url ou google.enabled)"
  echo "    2. Autentique suas fontes: az login e/ou $REPO_ROOT/.venv/bin/phonebox-tasks auth google"
  if [ "$TIMER_ENABLED" -eq 1 ]; then
    echo "    3. Após editar, rode ./scripts/install.sh (o timer já está ativo via --enable)"
  else
    echo "    3. Rode ./scripts/install.sh novamente (ou: systemctl --user enable --now phonebox-tasks-sync.timer)"
  fi
  echo "    4. Cole o fragmento HTML de widget/ em http://127.0.0.1:8765/ -> Layout -> Custom HTML"
elif [ "$TIMER_ENABLED" -eq 1 ]; then
  echo "    Backend instalado e sincronização automática ativa."
else
  echo "    Backend instalado."
fi
