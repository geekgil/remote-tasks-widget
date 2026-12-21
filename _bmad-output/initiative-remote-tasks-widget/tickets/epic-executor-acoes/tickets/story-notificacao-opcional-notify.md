---
id: 4
type: story
title: "Notificações vistosas `POST /api/notify` (enabled por padrão)"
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

# Notificações vistosas `POST /api/notify` (enabled por padrão)

## Description

Esta história adiciona o cliente `POST http://127.0.0.1:<port>/api/notify` em `payload.py` com **`notifications.enabled = true` por padrão** (`OQ-4`), usando todas as propriedades de destaque suportadas por `handleNotify()` (`level: "error"`, `sound: true`, `vibrate: true`, `wake: true`, `seconds: 12`). Dispara imediatamente em falhas de ação (`action.py` `done`/`open`) e com cooldown anti-spam de `6 h` em `sync.py` para `auth_expired`.

## Requirements

- **E03-REQ-09 — Ativado por padrão (`FR-17`, `AD-8`, `OQ-4`):** `notifications.enabled` shall ter valor padrão `true` no `config.json`; quando explicitamente `false`, `payload.py` nunca envia requisições a `/api/notify`.
- **E03-REQ-09 — Payload vistoso sanitizado com timeout (`FR-17`, `NFR-2`, `INV-7`, `AD-8`):** IF qualquer ação (`done`/`open`) falhar em `action.py` (imediato) OR uma fonte estiver em `auth_expired` em `sync.py` (cooldown de `6 h` = `21600 s` persistido em `state.json` via `last_auth_notify_at`, resetado ao recuperar), THEN `payload.py` shall enviar `POST http://127.0.0.1:<port>/api/notify` (`timeout=5 s`) com `{"title", "text", "level": "error", "sound": true, "vibrate": true, "wake": true, "seconds": 12}` e zero credenciais.
- **E03-REQ-09 — Falha não bloqueante (`AD-8`):** IF `/api/notify` estiver inacessível, THEN o script shall registrar o aviso em log sem mascarar o resultado original nem travar o processo.

## Invariants & Boundaries

- Binding invariants: `INV-7` (Proteção de arquivos sensíveis — zero segredos no corpo enviado ao `/api/notify`).
- Must not change: Não notificar repetidamente a cada ciclo de 2 min enquanto a fonte permanecer em `auth_expired` (respeitar cooldown de `6 h`, resetando quando a fonte voltar a `ok`).

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E03-REQ-09 (off) | `notifications.enabled = false` + erro em `done` | Zero chamadas HTTP a `/api/notify` | `pytest tests/test_action.py` |
| E03-REQ-09 (action) | Default `enabled = true` + erro em `done`/`open` | 1 chamada imediata `POST /api/notify` com `level:"error"`, `sound:true`, `vibrate:true`, `wake:true`, `seconds:12` | `pytest tests/test_action.py` |
| E03-REQ-09 (cooldown) | `auth_expired` contínuo por 2 ciclos (e depois 6 h + recuperação) | Não repete antes de 6 h; reseta `last_auth_notify_at` ao voltar para `ok` | `pytest tests/test_payload.py` |

Verify: Executar `uv run pytest tests/test_payload.py tests/test_action.py` confirmando ativação padrão, propriedades de destaque e cooldown de 6 h.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-executor-acoes/epic-executor-acoes.md`, seção Requirements
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-8
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, FR-17, NFR-2

## Notes

- Decision: 2026-12-21 — **`OQ-4` resolvida:** `notifications.enabled = true` por padrão com toast vermelho 12 s, som forçado, vibração dupla intensa, `wake: true` e cooldown anti-spam de `6 h` para `auth_expired`.
