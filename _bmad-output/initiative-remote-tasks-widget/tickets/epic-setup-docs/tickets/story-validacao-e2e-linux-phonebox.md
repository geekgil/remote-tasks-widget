---
id: 3
type: story
title: "Validação ponta a ponta em Linux real com PhoneBox"
parent: "epic-setup-docs"
covers:
  - E04-REQ-06
okrs:
  - OKR-3
  - OKR-4
  - OKR-5
invariants:
  - INV-1
  - INV-7
  - INV-10
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-setup-docs/epic-setup-docs.md"
  - "_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md"
  - "_bmad-output/research/phonebox-integracao.md"
after:
  - 2
refined: true
hitl: true
risk: medium
---

# Validação ponta a ponta em Linux real com PhoneBox

## Description

Gil executa o walkthrough real em sua estação Linux com PhoneBox ativo seguindo o `README.md`: configura `az` e OAuth2 Google, aplica os shortcuts `abrir-tarefa`/`concluir-tarefa`, ativa o `systemd --user` timer e valida abertura, conclusão com *tombstone*, falha parcial e tempo de setup `<= 30 min`.

## Requirements

- **E04-REQ-06 (OKR-5) — Instalação guiada em `<= 30 min`:** Uma pessoa (Gil) shall executar `scripts/install.sh`, configurar `config.json`, `auth google` e shortcuts no PhoneBox e registrar `phonebox-tasks doctor` verde em `<= 30 min`.
- **E04-REQ-06 — Abertura e conclusão reais (`OKR-2`, `INV-10`):** Gil shall tocar em uma tarefa no celular confirmando abertura da URL `https://` no navegador Linux e tocar em concluir confirmando baixa na origem, *tombstone* em `state.json` e remoção no widget em `<= 10 s`.
- **E04-REQ-06 (OKR-3) — Falha parcial no dispositivo:** Gil shall simular falha em uma fonte (ex.: `token.json` temporariamente renomeado) e confirmar que a outra fonte continua visível no widget com banner claro.
- **E04-REQ-06 (OKR-4) — Permissões e ausência de vazamento (`INV-1`, `INV-7`):** Gil shall confirmar modo `0600` em `config.json`, `state.json`, `token.json` e logs via `stat -c '%a'`, e ausência de credenciais no HTML colado no PhoneBox.

## Invariants & Boundaries

- Binding invariants: `INV-1` (Isolamento de credenciais), `INV-7` (`0600`/`0700`), `INV-10` (IDs `abrir-tarefa`/`concluir-tarefa`).
- Must not change: Testar primeiro com uma tarefa de teste descartável em cada origem para evitar fechar itens reais acidentalmente.

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E04-REQ-06 (setup) | Walkthrough seguindo `README.md` | `phonebox-tasks doctor` verde em `<= 30 min` | Manual (`hitl`) |
| E04-REQ-06 (open/done) | Toque em tarefa de teste no Android | Navegador abre URL `https://`; concluir baixa tarefa na origem e some do painel | Manual (`hitl`) |
| E04-REQ-06 (parcial) | Falha simulada em 1 fonte | Fonte saudável permanece 100% visível + banner de erro da outra fonte | Manual (`hitl`) |

Verify: Checklist concluído pelo Gil com `doctor` verde, evidência de `sync.log`/`action.log` sanitizados e permissões `0600` confirmadas.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-setup-docs/epic-setup-docs.md`, seção Requirements
- design — `_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md`, Fluxos 1–3
- research — `_bmad-output/research/phonebox-integracao.md`, seções 4–5

## Notes

- Open question: **OQ-1 (Gil)** — Preencher estados terminais reais do Azure DevOps no `config.json` antes desta validação.
- Open question: **OQ-5 (Gil)** — Confirmar versão instalada e método de inicialização do `PhoneBox.Agent` no desktop.
- Open question: **OQ-6 (Gil)** — Utilizar `credentials.json` OAuth2 Desktop criado no Google Cloud Console.
- Assumption: Story marcada `hitl: true` porque requer interação física no Android/desktop e credenciais reais do Gil.
