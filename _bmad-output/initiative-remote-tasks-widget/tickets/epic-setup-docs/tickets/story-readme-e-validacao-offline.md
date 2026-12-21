---
id: 2
type: story
title: "`README.md` fiel ao PhoneBox e validação integrada offline"
parent: "epic-setup-docs"
covers:
  - E04-REQ-04
  - E04-REQ-05
okrs:
  - OKR-3
  - OKR-5
invariants:
  - INV-1
  - INV-7
  - INV-10
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-setup-docs/epic-setup-docs.md"
  - "_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
  - "_bmad-output/research/phonebox-integracao.md"
after:
  - 1
refined: true
hitl: false
risk: low
---

# `README.md` fiel ao PhoneBox e validação integrada offline

## Description

Esta história publica o `README.md` completo e fiel ao PhoneBox real (`e6f28406`) — cobrindo instalação, setup Azure/Google OAuth2 (`OQ-6`), snippet `config.json`, troubleshooting de sessão gráfica e fallback `cron` — e confirma a execução integrada offline de `pytest` e `node --test`.

## Requirements

- **E04-REQ-04 — Avisos reais do PhoneBox (`FR-28`, `INV-10`):** `README.md` shall advertir explicitamente que o widget **Custom HTML** não tem opção *Push key* na UI, que o campo `Id` do shortcut é somente leitura (slugificado com `-`) e que `cmd` e `args` devem ficar separados sem shell.
- **E04-REQ-04 — Setup completo, múltiplas variantes e OAuth2 (`OKR-5`, `OQ-3`, `OQ-6`):** `README.md` shall referenciar o guia completo [docs/google-oauth-setup.md](../../../../docs/google-oauth-setup.md) (incluindo alerta de 7 dias *Testing* vs *In production*), documentar `config.json` com exemplos genéricos (sem dados reais da org/projetos!), ativação do `systemd --user` timer, licença `MITNC-1.0` e colagem das 3 variantes (`widget_tasks.html`, `widget_azure.html`, `widget_google.html`).
- **E04-REQ-04 — Troubleshooting e fallback (`NFR-9`, `AD-3`, `AD-8`):** `README.md` shall listar `DISPLAY`, `WAYLAND_DISPLAY`, `DBUS_SESSION_BUS_ADDRESS` e `PATH` para `xdg-open`/`az`, fallback `crontab` e o ajuste `touch-action: pan-x pan-y` caso o usuário habilite `swipe: true`.
- **E04-REQ-05 (OKR-3) — Suíte integrada offline (`NFR-7`):** A execução conjunta `uv run pytest && node --test tests/widget_check.test.mjs` shall passar integralmente sem internet nem PhoneBox ativo, cobrindo falha parcial e segurança.

## Invariants & Boundaries

- Binding invariants: `INV-1` (Zero instruções para guardar segredos no widget ou no repo), `INV-7` (Permissões `0600`/`0700`), `INV-10` (IDs `abrir-tarefa`/`concluir-tarefa`).
- Must not change: Não citar o evento inexistente `phonebox:data`, IDs com underscore (`abrir_tarefa`) ou `google-auth-httplib2`.

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E04-REQ-04 (doc) | Revisão de `README.md` | Contém avisos de *Push key*, `Id` read-only, OAuth2 GCP, `cron`, `DISPLAY`/`WAYLAND_DISPLAY` e `swipe: true` | Inspeção |
| E04-REQ-05 (suíte) | `uv run pytest && node --test tests/widget_check.test.mjs` | Exit code 0 sem acesso à rede nem PhoneBox ativo | CLI |

Verify: Executar `uv run pytest && node --test tests/widget_check.test.mjs` e revisar o checklist do `README.md` contra `phonebox-integracao.md`.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-setup-docs/epic-setup-docs.md`, seção Requirements
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, Operação e Decisões AD-2/AD-3/AD-8
- research — `_bmad-output/research/phonebox-integracao.md`, seções 2–6

## Notes

- Decision: 2026-12-21 — **`OQ-6` resolvida:** guia completo já criado em `docs/google-oauth-setup.md` (o `README.md` deve linkar diretamente para ele).
- Decision: 2026-12-21 — Privacidade do repo público: usar apenas exemplos genéricos (`https://sua-org.visualstudio.com`, `https://dev.azure.com/sua-org`, `Meu Projeto`).
