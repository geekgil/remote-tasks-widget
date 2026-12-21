---
id: 4
type: story
title: "Gancho opcional `POST /api/notify` (desligado por padrão)"
parent: "epic-executor-acoes"
covers:
  - E03-REQ-09
okrs:
  - OKR-4
invariants:
  - INV-7
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-executor-acoes/epic-executor-acoes.md"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
after:
  - 3
  - "1.5"
refined: true
hitl: false
risk: low
---

# Gancho opcional `POST /api/notify` (desligado por padrão)

## Description

Esta história adiciona o cliente opcional `POST http://127.0.0.1:<port>/api/notify` em `payload.py` (desligado por padrão via `notifications.enabled = false` até resposta da `OQ-4`) e o integra apenas em falhas reais de `done` ou na transição `ok -> auth_expired`.

## Requirements

- **E03-REQ-09 — Feature flag desligada por padrão (`FR-17`, `AD-8`):** WHILE `notifications.enabled` for `false` (padrão), `payload.py` shall nunca enviar requisições a `/api/notify`.
- **E03-REQ-09 — Notificação sanitizada com timeout (`FR-17`, `NFR-2`, `INV-7`, `AD-8`):** WHERE `notifications.enabled` for `true`, IF uma ação `done` falhar ou uma fonte transicionar de `ok` para `auth_expired`, THEN `payload.py` shall enviar `POST http://127.0.0.1:<port>/api/notify` com timeout `5 s` contendo apenas título e resumo higienizado (zero tokens).
- **E03-REQ-09 — Falha não bloqueante (`AD-8`):** IF `/api/notify` estiver inacessível, THEN o script shall registrar o aviso em log sem mascarar o resultado original nem travar o processo.

## Invariants & Boundaries

- Binding invariants: `INV-7` (Proteção de arquivos sensíveis — zero segredos no corpo enviado ao `/api/notify`).
- Must not change: Não notificar repetidamente a cada ciclo de 2 min enquanto a fonte já estiver em `auth_expired` (apenas na transição).

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E03-REQ-09 (off) | `notifications.enabled = false` + erro em `done` | Zero chamadas HTTP a `/api/notify` | `pytest tests/test_action.py` |
| E03-REQ-09 (on) | `notifications.enabled = true` + transição `ok -> auth_expired` | 1 chamada `POST /api/notify` (`timeout=5`, resumo sem segredos); ciclo seguinte não repete | `pytest tests/test_payload.py` |

Verify: Executar `uv run pytest tests/test_payload.py tests/test_action.py` confirmando comportamento desligado por padrão e ativação controlada por flag.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-executor-acoes/epic-executor-acoes.md`, seção Requirements
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-8
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, FR-17, NFR-2

## Notes

- Open question: **OQ-4 (Gil)** — Decidir se `notifications.enabled` deve permanecer `false` ou ser ligado em produção após testes iniciais.
- Assumption: Default seguro `false` segue `PRD-PRE-4`.
