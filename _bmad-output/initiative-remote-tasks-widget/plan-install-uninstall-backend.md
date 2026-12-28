---
title: 'Scripts intuitivos de instalação e desinstalação do backend'
type: feature
ticket: ''
created: '2026-12-28'
status: built
baseline_revision: '7d661969882815729a83d3b8afdc58a5caba1c16'
route: full
route_source: auto
risk: medium
review: quick
review_source: pinned
lenses_ran: [ponytail-review]
review_loop_iteration: 0
context:
  - _bmad-output/research/phonebox-integracao.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** O repositório possui apenas um `scripts/install.sh` básico (sem `scripts/uninstall.sh`, sem flags, sem upsert automático dos 3 shortcuts no PhoneBox, sem ativação inteligente do timer `systemd --user`, e usando `sed` sensível a caracteres especiais no caminho do Python).

**Approach:** Criar `src/phonebox_tasks/setup_helpers.py` (100% stdlib, sem exigir `.venv`), aperfeiçoar `scripts/install.sh` e adicionar `scripts/uninstall.sh` com operação intuitiva, segura, idempotente e testável offline.

**Success signal:** `./scripts/install.sh` configura venv, diretórios `0700`, `config.json` (`0600`), units `systemd --user`, shortcuts do PhoneBox (`.bak` + `0600`) e ativa o timer apenas quando configurado (salvo `--enable`/`--no-enable`); `./scripts/uninstall.sh` desativa e remove units, shortcuts e `$STATE_DIR`, perguntando em TTY (ou respeitando `--purge`/`--yes`) sobre `$CONFIG_DIR` e `.venv`, mesmo sem `.venv` ou `systemd --user` disponíveis.

## Boundaries & Constraints

**Always:**
- `INV-1`: nunca incluir credenciais, tokens, URLs reais de empresa ou dados pessoais em código, docs, plano ou testes.
- `INV-7`: manter `config.json`, `state.json`, `state.lock`, `credentials.json`, `token.json`, `*.log` e backups `.bak` em modo `0600` e diretórios privados (`$CONFIG_DIR`, `$STATE_DIR`) em `0700`, fora do repo e nunca sob `/tmp`.
- `INV-10`: usar apenas os IDs com hífen `abrir-tarefa`, `concluir-tarefa` e `reordenar-categoria`, com `cmd` e `args` separados e `{value}` isolado sem aspas.
- Preservar integralmente outras chaves de `~/.config/PhoneBox/config.json` e demais shortcuts do usuário ao fazer upsert/remoção; nunca alterar permissão do diretório `~/.config/PhoneBox`.
- `scripts/uninstall.sh` e `src/phonebox_tasks/setup_helpers.py` devem funcionar com `python3` puro (100% stdlib), mesmo quando `.venv` já não existe.
- Validar sintaxe com `bash -n` e cobrir fluxos offline em `tests/test_install_uninstall.py` (sem `/tmp`).

**Never:**
- Não alterar `systemd/phonebox-tasks-sync.service`, `systemd/phonebox-tasks-sync.timer`, `config/phonebox-shortcuts.example.json` nem `src/phonebox_tasks/cli.py`.
- Não sobrescrever `config.json` ou `token.json` existentes no `install.sh`.
- Não corromper `~/.config/PhoneBox/config.json` se o JSON existente for inválido ou se `shortcuts` não for uma lista.
- Não fazer `git commit`.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| R1 | Instalação limpa com config placeholder | `config.json` ausente; `PhoneBox/config.json` presente | Cria `.venv`, dirs `0700`, `config.json` (`0600`), units systemd, faz upsert dos 3 shortcuts (`.bak` + `0600`), reinicia `phonebox.service` se ativo, **não** ativa timer e mostra próximos passos | `doctor` pode retornar falha esperada sem abortar script |
| R2 | Reinstalação com config configurado | `config.json` com `org_url` real (ou Google-only / `token.json` presente); timer ativo ou inativo; shortcuts já em dia | Preserva `config.json`, não regrava `PhoneBox/config.json` nem `.bak`, não reinicia `phonebox.service`, ativa ou reinicia timer | Avisa e segue se `systemctl` falhar |
| R3 | Caminho do Python com caracteres especiais | `VENV_PYTHON` contendo `|`, `&`, `\` e espaço | `render-service` substitui `__VENV_PYTHON__` literalmente via `str.replace` e grava unit `0644` | Erro claro se template ausente |
| R4 | Upsert/remoção de shortcuts com JSON inválido ou ausente | `PhoneBox/config.json` ausente ou inválido ou `shortcuts` não-lista | Ausente retorna `missing`; inválido retorna erro sem tocar no arquivo | `install.sh`/`uninstall.sh` exibem aviso sem abortar |
| R5 | Flags CLI dos scripts | `--help`, `--enable`, `--no-enable`, `--no-shortcuts`, `--enable --no-enable`, `--flag-invalida`, `--purge`, `--yes` | `--help` sai `0`; conflito ou flag desconhecida sai `2`; flags válidas alteram exatamente o passo alvo | Mensagem clara em `stderr` |
| R6 | Desinstalação padrão não interativa | Sem TTY ou `--yes` sem `--purge` | Desabilita/para/remove units, remove os 3 shortcuts preservando outros, reinicia `phonebox.service` se mudou e está ativo, remove `$STATE_DIR`, preserva `$CONFIG_DIR` e `.venv` | Exit `0` mesmo sem `.venv` ou sem `systemctl --user` |
| R7 | Desinstalação `--purge --yes` | `--purge --yes` | Além da desinstalação padrão, remove `$CONFIG_DIR` e `.venv` com guarda de sufixo seguro (`safe_rm_dir`) | Recusa apagar caminhos inesperados |

</frozen-after-approval>

## Code Map

- `src/phonebox_tasks/setup_helpers.py` -- Novo módulo 100% stdlib: `render_service`, `is_config_configured`, `install_shortcuts`, `remove_shortcuts`, escrita atômica `0600`, backup `.bak` e CLI (`render-service`, `config-status`, `shortcuts-install`, `shortcuts-remove`).
- `scripts/install.sh` -- Instalador idempotente aprimorado: flags `--help`/`--enable`/`--no-enable`/`--no-shortcuts`, checagem de `python3`, renderização segura da unit, upsert automático dos 3 shortcuts com restart condicional de `phonebox.service`, ativação inteligente do timer, `doctor` e resumo de próximos passos.
- `scripts/uninstall.sh` -- Novo desinstalador seguro: flags `--help`/`--purge`/`--yes`/`--no-shortcuts`, `safe_rm_dir`, remoção de units systemd, remoção dos 3 shortcuts, remoção de `$STATE_DIR`, remoção interativa ou via `--purge` de `$CONFIG_DIR` e `.venv`, resumo final.
- `README.md` -- Atualizar **Instalação rápida**, seção **3. Configurar os shortcuts no PhoneBox** e adicionar seção **Desinstalação**.
- `tests/test_install_uninstall.py` -- Testes unitários de `setup_helpers.py` e testes E2E offline de `install.sh`/`uninstall.sh` usando `safe_dir` fora de `/tmp`.

## Tasks & Acceptance

**Execution:**
- [x] `src/phonebox_tasks/setup_helpers.py` -- Implementar helpers stdlib de renderização, status de configuração e upsert/remoção atômica `0600` dos 3 shortcuts -- permite `install.sh` e `uninstall.sh` funcionarem sem `sed` frágil e sem depender de `.venv`.
- [x] `scripts/install.sh` -- Adicionar flags, validação de `python3`, upsert automático de shortcuts, ativação inteligente do timer e resumo final -- entrega instalação limpa e reinstalação idempotente em um comando.
- [x] `scripts/uninstall.sh` -- Criar desinstalador interativo seguro com suporte a `--purge`, `--yes` e `--no-shortcuts` e guarda `safe_rm_dir` -- fecha o ciclo de vida do backend.
- [x] `README.md` -- Atualizar documentação de instalação, shortcuts automáticos e desinstalação -- mantém guia fiel aos scripts reais.
- [x] `tests/test_install_uninstall.py` -- Cobrir matriz R1–R7 com testes unitários e E2E isolados fora de `/tmp` -- prova comportamento sem depender de rede ou systemd real.

**Acceptance Criteria:**
- R1: WHEN `./scripts/install.sh` roda em ambiente limpo com `config.json` ausente, the system shall criar `.venv`, diretórios `0700`, `config.json` (`0600`), instalar units, inserir os 3 shortcuts em `PhoneBox/config.json` (`.bak` + `0600`) e manter o timer desabilitado informando os próximos passos.
- R2: WHEN `./scripts/install.sh` roda novamente com `config.json` já configurado, the system shall preservar `config.json`, não regravar `PhoneBox/config.json` se os shortcuts já coincidirem e ativar ou reiniciar o timer `systemd --user`.
- R3: WHEN `render-service` recebe um caminho com `|`, `&`, `\` ou espaço, the system shall gravar o caminho literalmente em `ExecStart` sem corrupção.
- R4: WHEN `PhoneBox/config.json` está ausente ou inválido, the system shall retornar `missing` ou erro sem modificar o arquivo e sem abortar a execução dos scripts.
- R5: WHEN flags conflitantes ou desconhecidas são passadas a `install.sh` ou `uninstall.sh`, the system shall imprimir erro em `stderr` e sair com código `2`.
- R6: WHEN `./scripts/uninstall.sh` roda sem TTY (ou com `--yes`), the system shall remover units, os 3 shortcuts e `$STATE_DIR` preservando `$CONFIG_DIR` e `.venv`, mesmo sem `.venv` ou `systemctl --user`.
- R7: WHEN `./scripts/uninstall.sh --purge --yes` roda, the system shall remover também `$CONFIG_DIR` e `.venv` usando verificação de sufixo seguro.

## Implementation Notes

- Criado `src/phonebox_tasks/setup_helpers.py` (100% stdlib), aperfeiçoado `scripts/install.sh` (`0755`), criado `scripts/uninstall.sh` (`0755`), atualizado `README.md` e adicionada suíte offline `tests/test_install_uninstall.py`.
- Nenhum arquivo em `systemd/`, `config/*.example.json` ou `src/phonebox_tasks/cli.py` foi alterado; nenhum commit realizado.
- `bash -n scripts/install.sh scripts/uninstall.sh`, `uv run --extra dev pytest` (`183 passed`) e `node --test tests/test_widget.mjs` (`16 pass`) executados verdes após a revisão.

## Plan Change Log

## Review Triage Log

### Pass 1 (`ponytail-review`) — counts: high=0, medium=0, low=2, false=0, maybe-false=0
| Finding | Verdict | Route | Evidence |
|---|---|---|---|
| `src/phonebox_tasks/setup_helpers.py`: `_write_private_atomic` e `render_service` duplicam o bloco de escrita atômica (`NamedTemporaryFile` + `fchmod` + `fsync` + `os.replace`) | `low` (lean) | `patch` | Unificados em `_write_atomic(path, content, mode=0o600)` (-22 linhas líquidas). |
| `scripts/install.sh`: resumo final sugeria habilitar o timer mesmo quando `--enable` já o ativou com `config.json` placeholder | `low` (UX) | `patch` | Condicionado em `TIMER_ENABLED=1` para informar que o timer já está ativo via `--enable`. |

## Design Notes

- **Isolamento stdlib em `setup_helpers.py`:** `src/phonebox_tasks/cli.py` importa `google.auth` via conector Google; manter `setup_helpers.py` 100% stdlib garante que `uninstall.sh` remova shortcuts mesmo quando `.venv` não existe ou foi removido.
- **Reaproveitamento da escrita atômica local:** `_write_private_atomic` segue o padrão de `src/phonebox_tasks/state.py`, mas sem chamar `ensure_private_dir(path.parent)` para não alterar permissões de `~/.config/PhoneBox` (que pertence ao PhoneBox Agent).
- **Upsert preservando customizações:** se o usuário já editou `label`, `icon` ou `color` de `abrir-tarefa`, `concluir-tarefa` ou `reordenar-categoria`, apenas `cmd`, `args`, `toggle` e `value` são atualizados.
- **Heurística de placeholder:** `is_config_configured` retorna `False` apenas quando `azure.enabled` é `True` com `org_url` vazio ou terminando em `sua-org.visualstudio.com`, **e** Google está desabilitado ou sem `token.json` — evitando disparar syncs falhos logo após a primeira cópia do exemplo, mas reconhecendo setups Google-only ou já autenticados.

## Verification

**Commands:**
- `bash -n scripts/install.sh scripts/uninstall.sh` -- expected: exit 0 sem erros de sintaxe.
- `uv run --extra dev pytest` -- expected: toda a suíte passando (incluindo `tests/test_install_uninstall.py`).
- `node --test tests/test_widget.mjs` -- expected: todos os testes dos widgets passando.
