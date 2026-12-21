---
type: epic
title: "Setup Linux, testes ponta a ponta e documentação"
parent: "initiative-remote-tasks-widget"
covers:
  - CAP-6
  - E04
okrs:
  - OKR-3
  - OKR-4
  - OKR-5
invariants:
  - INV-1
  - INV-7
  - INV-10
sources:
  - "_bmad-output/initiative-remote-tasks-widget/initiative-remote-tasks-widget.md"
  - "_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md"
  - "_bmad-output/research/phonebox-integracao.md"
companions:
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
  - "_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md"
after:
  - epic-coletor-estado
  - epic-widget-html
  - epic-executor-acoes
refined: true
risk: medium
---

# Setup Linux, testes ponta a ponta e documentação

## Description

Este épico consolida a experiência de instalação e operação no Linux: subcomandos `cli.py auth google` e `cli.py doctor`, unidades `systemd --user` (`.service`/`.timer`), templates `config/config.example.json` e `config/phonebox-shortcuts.example.json`, script `scripts/install.sh`, documentação `README.md` fiel ao PhoneBox real e checklist de validação ponta a ponta (`hitl: true`).

## Outcome

Um usuário Linux com PhoneBox, `az` e `credentials.json` instala, diagnostica e valida o widget ponta a ponta em `<= 30 min` (`<= 15 min` com `doctor`, `OKR-5`), sem esbarrar nos 6 erros do plano original.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| OKR-3 | Disponibilidade da fonte saudável em falha parcial | 0% | 100% visível | Idem + motivo | Idem + notify | Suíte offline integrada + teste real | S2, S3 |
| OKR-4 | Dias consecutivos usando o widget no desk panel | 0 dias | >= 7 dias úteis | >= 14 dias | >= 30 dias | Uso real pós-validação E2E | S3 |
| OKR-5 | Tempo de instalação limpa no Linux | Quebrado (6 bugs) | <= 30 min | <= 15 min com `doctor` | <= 10 min | Walkthrough limpo seguindo `README.md` | S1, S2, S3 |

## Invariants

- **INV-1 — Isolamento de credenciais:** Templates, `README.md` e `doctor` nunca devem instruir colocar tokens ou segredos no widget ou no repositório Git.
- **INV-7 — Proteção de arquivos sensíveis:** `install.sh` e `doctor` devem garantir diretórios `0700` e arquivos sensíveis `0600` fora do repo e de `/tmp`.
- **INV-10 — Compatibilidade estrita de shortcut IDs:** O snippet de referência em `config/phonebox-shortcuts.example.json` deve usar apenas `abrir-tarefa` e `concluir-tarefa` com `cmd` e `args` separados.

## Requirements

- **E04-REQ-01 — Templates `systemd --user` (`FR-26`, `NFR-4`, `AD-8`):** O repositório shall fornecer `systemd/phonebox-tasks-sync.service` (`oneshot`, `PATH` explícito, `TimeoutStartSec=45s`) e `.timer` (`OnBootSec=30s`, `OnUnitActiveSec=2min`, `Persistent=true`, `AccuracySec=15s`).
- **E04-REQ-02 — Exemplos de config e shortcuts (`FR-27`, `INV-10`, `AD-2`):** O repositório shall fornecer `config/config.example.json` e `config/phonebox-shortcuts.example.json` com `abrir-tarefa`/`concluir-tarefa`, `cmd`/`args` separados, `{value}` isolado e `min: 0, max: 999999, step: 1`.
- **E04-REQ-03 — CLI `auth google`, `doctor` e `install.sh` (`AD-7`, `AD-8`, `NFR-1`, `NFR-9`, `OKR-5`):** `cli.py` shall expor `sync`, `action`, `auth google` (token `0600` interativo) e `doctor` (checa Python, `0600`/`0700`, `127.0.0.1:<port>`, `az`, `token.json`, vars gráficas e shortcuts), acompanhado de `scripts/install.sh` idempotente.
- **E04-REQ-04 — README fiel ao PhoneBox (`FR-28`, `NFR-9`, `OKR-5`):** `README.md` shall documentar passo a passo sem *Push key* no `Custom HTML`, `Id` read-only na UI web, múltiplas instâncias (`widget_tasks.html`, `widget_azure.html`, `widget_google.html`), link para `docs/google-oauth-setup.md` (`OQ-6`), licença `MITNC-1.0`, fallback `cron`, troubleshooting `DISPLAY`/`WAYLAND_DISPLAY`/`DBUS_SESSION_BUS_ADDRESS`/`PATH` (`COSMIC Wayland`) e nota sobre `swipe: true`.
- **E04-REQ-05 — Suíte integrada offline (`NFR-7`, `OKR-3`):** A execução conjunta de `uv run pytest` e `node --test tests/widget_check.test.mjs` shall passar sem internet nem PhoneBox ativo, cobrindo falha parcial e segurança.
- **E04-REQ-06 (OKR-4, OKR-5) — Validação E2E em Linux real (`hitl: true`):** Uma pessoa shall executar o checklist completo em estação Linux com PhoneBox ativo, confirmando `open`, `done` com *tombstone*, falha parcial e tempo de setup `<= 30 min`.

## Story Coverage Matrix

| Story | Chunky Vertical Slice | Requirements Covered | Binding Invariants | OKRs Moved |
| --- | --- | --- | --- | --- |
| **S1** | CLI `auth google` + `doctor`, templates `systemd --user`, `config/*.example.json` e `scripts/install.sh` | E04-REQ-01, E04-REQ-02, E04-REQ-03 | INV-1, INV-7, INV-10 | OKR-5 |
| **S2** | `README.md` fiel ao PhoneBox + validação integrada offline (`pytest` + `node --test`) | E04-REQ-04, E04-REQ-05 | INV-1, INV-7, INV-10 | OKR-3, OKR-5 |
| **S3** | Walkthrough manual ponta a ponta em Linux real com PhoneBox (`hitl: true`) | E04-REQ-06 | INV-1, INV-7, INV-10 | OKR-3, OKR-4, OKR-5 |

## Done when

- `scripts/install.sh` cria venv e diretórios `0700` sem sobrescrever `config.json` existente e invoca `doctor`.
- `README.md` cobre setup Azure, Google OAuth2 (`OQ-6`), shortcuts com hífen, ausência de *Push key* e troubleshooting gráfico.
- `uv run pytest` e `node --test tests/widget_check.test.mjs` executam verdes 100% offline.
- Checklist E2E (`4.3`) executado pelo Gil confirma abertura, conclusão, falha parcial e setup `<= 30 min`.

## Boundaries

- Non-goal: Empacotamento `.deb`/`.rpm` ou suporte a Windows/macOS na v1.
- Non-goal: Alterar o código-fonte do PhoneBox em `.research/phonebox`.
- Touch point: `systemctl --user`, `crontab` (fallback documentado) e `~/.config/PhoneBox/config.json`.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/initiative-remote-tasks-widget.md`, seções Capabilities e Invariants
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, seções FR-26..FR-28, NFR-4, NFR-7, NFR-9
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-2, AD-3, AD-5, AD-8 e seção Operação
- research — `_bmad-output/research/phonebox-integracao.md`, seção 5 (Suporte a Linux do PhoneBox Agent)

## Notes

- Decision: 2026-12-21 — **`OQ-5` resolvida (mapeamento local):** `PhoneBoxAgent 0.11.8` em `~/.local/share/PhoneBox/app/PhoneBoxAgent`, `systemd --user` (`phonebox.service`, `After=graphical-session.target`), porta `8765` (`lan.enabled: true`), **COSMIC Wayland** (`WAYLAND_DISPLAY=wayland-1`, `DISPLAY=:1`, `DBUS_SESSION_BUS_ADDRESS`, `PATH`), `az` CLI `2.94.1` + `azure-devops 1.0.11`.
- Decision: 2026-12-21 — **`OQ-6` resolvida:** guia completo já criado em `docs/google-oauth-setup.md` (incluindo alerta de 7 dias *Testing* vs *In production*).
