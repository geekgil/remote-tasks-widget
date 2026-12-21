---
id: 2
type: story
title: "Métodos `complete()` em `AzureConnector` e `GoogleTasksConnector`"
parent: "epic-executor-acoes"
covers:
  - E03-REQ-05
  - E03-REQ-06
okrs:
  - OKR-2
invariants:
  - INV-3
  - INV-7
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-executor-acoes/epic-executor-acoes.md"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
after:
  - "1.3"
  - "1.4"
refined: true
hitl: false
risk: high
---

# Métodos `complete()` em `AzureConnector` e `GoogleTasksConnector`

## Description

Esta história adiciona os métodos `complete(task)` em `AzureConnector` e `GoogleTasksConnector` para marcar tarefas como concluídas na origem sem shell, com timeouts determinísticos de `15 s` e mapeamento configurável de estado por `WorkItemType`.

## Requirements

- **E03-REQ-05 — Estado alvo Azure (`FR-13`, `AD-6`, `OQ-1`):** `AzureConnector.complete` shall resolver `target_state` via `azure.complete_state_by_type.get(work_item_type, azure.default_complete_state)` (padrão **`"Closed"`**).
- **E03-REQ-05 — Execução `az update` sem shell (`FR-13`, `INV-3`, `NFR-2`, `AD-6`):** `AzureConnector.complete` shall executar `[cli_path, "boards", "work-item", "update", "--detect", "false", "--id", real_id, "--state", target_state]` com `shell=False` e timeout de `15 s`.
- **E03-REQ-06 — `PATCH` REST Google Tarefas (`FR-14`, `NFR-2`, `AD-7`, `OQ-2`):** `GoogleTasksConnector.complete` shall enviar `PATCH /tasks/v1/lists/{tasklist_id}/tasks/{real_id}` com `{"status": "completed"}` via `urllib.request` usando o `tasklist_id` real salvo em `state.json` (nunca `@default` hardcoded) e timeout de `15 s`.
- **E03-REQ-06 — Refresh `0600` e erro `auth_expired` (`INV-7`, `AD-7`):** IF o token expirar durante `complete()`, THEN `GoogleTasksConnector.complete` shall renovar atomicamente (`0600`) ou levantar `ConnectorError("auth_expired", resumo_higienizado)` sem abrir navegador.

## Invariants & Boundaries

- Binding invariants: `INV-3` (Execução sem shell), `INV-7` (Proteção de arquivos sensíveis `0600`).
- Must not change: Não alterar a lógica de `fetch()` já coberta em `1.3` e `1.4`; não usar `google-auth-httplib2`.

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E03-REQ-05 (mapa) | Work item tipo `Bug` com `{"Bug":"Resolved"}` | Chama `az boards work-item update --detect false --id 42 --state Resolved` com `shell=False`, `timeout=15` | `pytest tests/test_azure_connector.py` |
| E03-REQ-05 (fallback) | Work item tipo desconhecido | Usa `default_complete_state` (`"Closed"`) | `pytest tests/test_azure_connector.py` |
| E03-REQ-06 (patch) | Tarefa Google com `tasklist_id="L1"`, `real_id="T9"` | Envia `PATCH .../lists/L1/tasks/T9` com `{"status":"completed"}` e `timeout=15` | `pytest tests/test_google_connector.py` |

Verify: Executar `uv run pytest tests/test_azure_connector.py tests/test_google_connector.py` com 100% de aprovação offline.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-executor-acoes/epic-executor-acoes.md`, seção Requirements
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-6, AD-7
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, FR-13, FR-14, NFR-2

## Notes

- Decision: 2026-12-21 — **`OQ-1` resolvida:** `default_complete_state: "Closed"` (`complete_state_by_type` opcional), sempre passando `--detect false`.
- Decision: 2026-12-21 — **`OQ-2` resolvida:** `complete()` usa sempre o `tasklist_id` real da tarefa persistido em `state.json`.
- Extra check (risco `high`): validar que `real_id` vindo do estado do Azure é validado como inteiro/string numérica antes de ser passado a `--id`, evitando interpretação como flag CLI.
