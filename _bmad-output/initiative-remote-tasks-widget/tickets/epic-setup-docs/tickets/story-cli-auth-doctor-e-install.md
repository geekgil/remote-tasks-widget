---
id: 1
type: story
title: "CLI `auth google` + `doctor`, templates `systemd --user` e `install.sh`"
parent: "epic-setup-docs"
covers:
  - E04-REQ-01
  - E04-REQ-02
  - E04-REQ-03
okrs:
  - OKR-5
invariants:
  - INV-1
  - INV-7
  - INV-10
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-setup-docs/epic-setup-docs.md"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
  - "_bmad-output/research/phonebox-integracao.md"
after:
  - "1.5"
  - "2.4"
  - "3.4"
refined: true
hitl: false
risk: medium
---

# CLI `auth google` + `doctor`, templates `systemd --user` e `install.sh`

## Description

Esta história consolida o entrypoint único `src/phonebox_tasks/cli.py` (`sync`, `action`, `auth google`, `doctor`), cria os templates `systemd --user` e `config/*.example.json` (incluindo o snippet pronto de shortcuts com hífen e `cmd`/`args` separados) e entrega `scripts/install.sh` idempotente.

## Requirements

- **E04-REQ-01 — Templates `systemd --user` (`FR-26`, `NFR-4`, `AD-8`):** O repositório shall fornecer `systemd/phonebox-tasks-sync.service` (`Type=oneshot`, `PATH` explícito, `TimeoutStartSec=45s`) e `systemd/phonebox-tasks-sync.timer` (`OnBootSec=30s`, `OnUnitActiveSec=2min`, `Persistent=true`, `AccuracySec=15s`).
- **E04-REQ-02 — Exemplos de config e shortcuts (`FR-27`, `INV-10`, `AD-2`):** O repositório shall fornecer `config/config.example.json` (sem segredos nem orgs/projetos reais, com defaults `projects: []`, `include_work_item_types: ["Task", "Deliverable", "Bug"]`, `default_complete_state: "Closed"`, `lists: ["*"]` e `notifications.enabled: true`) e `config/phonebox-shortcuts.example.json` definindo `abrir-tarefa` e `concluir-tarefa` com `cmd` e `args` separados, `{value}` isolado sem aspas e `value: { "min": 0, "max": 999999, "step": 1 }`.
- **E04-REQ-03 — Subcomando `auth google` (`AD-7`, `INV-7`):** `cli.py auth google` shall ser o único ponto que executa `InstalledAppFlow`, gravando `token.json` fora do repo de forma atômica com modo `0600`.
- **E04-REQ-03 (OKR-5) — Subcomando `doctor` (`NFR-1`, `NFR-9`, `AD-8`):** `cli.py doctor` shall checar Python `>= 3.10`, permissões `0700`/`0600`, alcance de `127.0.0.1:<port>/api/push`, presença de `az`, `token.json`, `DISPLAY`/`WAYLAND_DISPLAY`/`DBUS_SESSION_BUS_ADDRESS`/`PATH` e presença de `abrir-tarefa`/`concluir-tarefa` em `~/.config/PhoneBox/config.json`.
- **E04-REQ-03 — Instalador idempotente (`INV-1`, `INV-7`):** `scripts/install.sh` shall criar `.venv`, diretórios `0700`, copiar `config.example.json` apenas se `config.json` não existir (`0600`), renderizar units systemd com caminho absoluto e executar `doctor`.

## Invariants & Boundaries

- Binding invariants: `INV-1` (Zero segredos nos templates/repo), `INV-7` (`0700`/`0600` fora do repo e `/tmp`), `INV-10` (IDs `abrir-tarefa`/`concluir-tarefa`).
- Must not change: `scripts/install.sh` nunca sobrescreve `config.json` ou `token.json` existentes do usuário.

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E04-REQ-01 (systemd) | Inspeção de `systemd/phonebox-tasks-sync.{service,timer}` | `PATH` explícito, `TimeoutStartSec=45s`, `OnUnitActiveSec=2min`, `Persistent=true` | Teste / inspeção |
| E04-REQ-02 (shortcuts) | Parse JSON de `config/phonebox-shortcuts.example.json` | IDs em `[a-z0-9-]+`, `cmd` e `args` separados, `{value}` isolado, `min: 0` | `pytest tests/test_cli_doctor.py` |
| E04-REQ-03 (`doctor`) | Ambiente simulado com permissão `0644` e sem `DISPLAY` | `doctor` reporta exatamente os itens falhos sem imprimir tokens | `pytest tests/test_cli_doctor.py` |
| E04-REQ-03 (install) | Checagem sintática de `scripts/install.sh` | `bash -n scripts/install.sh` retorna 0 | CLI |

Verify: Executar `uv run pytest tests/test_cli_doctor.py && bash -n scripts/install.sh` com aprovação integral.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-setup-docs/epic-setup-docs.md`, seção Requirements
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-2, AD-5, AD-7, AD-8 e Operação
- research — `_bmad-output/research/phonebox-integracao.md`, seções 4–5 (Shortcuts e systemd/sessão gráfica Linux)

## Notes

- Decision: 2026-12-21 — **`OQ-5` resolvida:** ambiente local `PhoneBoxAgent 0.11.8`, `systemd --user` (`phonebox.service`), porta `8765`, `COSMIC Wayland` (`WAYLAND_DISPLAY=wayland-1`, `DISPLAY=:1`, `DBUS_SESSION_BUS_ADDRESS`, `PATH`), `az 2.94.1` + `azure-devops 1.0.11`.
- Assumption: `scripts/install.sh` usa `uv` quando disponível com fallback automático para `python3 -m venv` + `pip`.
