---
id: 4
type: story
title: "Conector Google Tarefas (`fetch` via `google-auth` + REST `urllib`)"
parent: "epic-coletor-estado"
covers:
  - E01-REQ-06
okrs:
  - OKR-1
  - OKR-3
invariants:
  - INV-7
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-coletor-estado/epic-coletor-estado.md"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
after:
  - 1
refined: true
hitl: false
risk: medium
---

# Conector Google Tarefas (`fetch` via `google-auth` + REST `urllib`)

## Description

Esta história implementa `GoogleTasksConnector.fetch()` em `src/phonebox_tasks/connectors/google_tasks.py`, consultando a Google Tasks REST API v1 diretamente via `urllib.request` e `google-auth` (sem `google-auth-httplib2`), com suporte a `@default` ou múltiplas listas, refresh atômico `0600` e tratamento headless de `auth_expired`.

## Requirements

- **E01-REQ-06 — Coleta REST sem pacote depreciado (`FR-2`, `NFR-2`, `NFR-8`, `AD-7`):** `GoogleTasksConnector.fetch` shall chamar `GET /tasks/v1/lists/{list_id}/tasks?showCompleted=false` via `urllib.request` com timeout de `15 s` usando `google-auth`.
- **E01-REQ-06 — Descoberta de múltiplas listas (`FR-2`, `FR-3`, `AD-7`, `OQ-2`):** `GoogleTasksConnector.fetch` shall consultar `GET /tasks/v1/users/@me/lists`, filtrar conforme `google.lists` (padrão `["*"]` = todas as listas do usuário, ou nomes/IDs explícitos), e persistir `tasklist_id` e `list_title` em cada `FetchedTask` (além de expor `group`/`list_title` para o payload de push).
- **E01-REQ-06 — Refresh atômico `0600` (`INV-7`, `AD-7`):** QUANDO o token expirado for renovado automaticamente via `refresh_token`, `GoogleTasksConnector` shall gravar o novo `token.json` de forma atômica com modo `0600`.
- **E01-REQ-06 — Falha headless sem abrir navegador (`FR-8`, `AD-7`):** IF `token.json` estiver ausente, corrompido ou retornar `RefreshError`/`invalid_grant`/`401`, THEN `GoogleTasksConnector.fetch` shall levantar `ConnectorError("auth_expired", resumo_higienizado)` sem invocar fluxo OAuth interativo.

## Invariants & Boundaries

- Binding invariants: `INV-7` (Proteção de arquivos sensíveis — `token.json` `0600` fora do repo e de `/tmp`).
- Must not change: Nunca importar ou declarar `google-auth-httplib2` nem `google-api-python-client`; método `complete()` pertence à story `3.2` e `auth google` interativo à story `4.1`.

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E01-REQ-06 (listas) | Mock REST retorna tarefas em 2 listas configuradas | Retorna `FetchedTask` normalizados preservando `tasklist_id` e `source_scope` | `pytest tests/test_google_connector.py` |
| E01-REQ-06 (refresh) | Token expirado com `refresh_token` válido | Atualiza `token.json` atomicamente com permissão `0600` e retorna tarefas | `pytest tests/test_google_connector.py` |
| E01-REQ-06 (expired) | Mock retorna `invalid_grant` ou HTTP `401` | Levanta `ConnectorError("auth_expired", ...)` sem abrir navegador | `pytest tests/test_google_connector.py` |

Verify: Executar `uv run pytest tests/test_google_connector.py` com 100% de aprovação offline usando mock HTTP.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-coletor-estado/epic-coletor-estado.md`, seção Requirements
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-7 e Stack
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, FR-2, FR-3, FR-8, NFR-8

## Notes

- Decision: 2026-12-21 — Adotar `urllib.request` + `google-auth` evitando `google-auth-httplib2` (depreciado no PyPI) conforme `AD-7`.
- Decision: 2026-12-21 — **`OQ-2` resolvida:** `lists: ["*"]` por padrão via `GET /tasks/v1/users/@me/lists`, persistindo `tasklist_id` e `list_title` no `state.json` para que `complete()` atualize a lista real (nunca `@default`).
