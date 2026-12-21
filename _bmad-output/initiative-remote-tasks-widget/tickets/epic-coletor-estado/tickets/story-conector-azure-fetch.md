---
id: 3
type: story
title: "Conector Azure DevOps (`fetch` via `az boards query`)"
parent: "epic-coletor-estado"
covers:
  - E01-REQ-05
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

# Conector Azure DevOps (`fetch` via `az boards query`)

## Description

Esta história implementa `AzureConnector.fetch()` em `src/phonebox_tasks/connectors/azure.py`, consultando work items pendentes via CLI `az boards query` sem shell e classificando falhas de autenticação, timeout e CLI para o isolamento de falhas parciais.

## Requirements

- **E01-REQ-05 — Query WIQL sem shell (`FR-1`, `NFR-2`, `AD-6`, `OQ-1`):** `AzureConnector.fetch` shall invocar `[cli_path, "boards", "query", "--detect", "false", "--project", "", "--wiql", wiql, "--output", "json"]` (quando `projects: []` para todos os projetos da org, ou `--project` / WIQL `[System.TeamProject] IN (...)` se `projects` preenchido) com `shell=False` e timeout de `20 s`, **parseando exclusivamente `stdout`** (pois o `az` emite `WARNING: Auto-detect was enabled...` fora de um repo git do ADO).
- **E01-REQ-05 — Filtro de tipos e URL por projeto (`FR-3`, `AD-6`, `OQ-1`):** `AzureConnector.fetch` shall filtrar `include_work_item_types` (padrão `["Task", "Deliverable", "Bug"]`), excluir `exclude_states` (padrão `["Closed", "Done", "Removed"]`) e construir a URL de abertura por item com `System.TeamProject` codificado via `urllib.parse.quote(project, safe="")` (`{org_url}/{encoded_project}/_workitems/edit/{id}`).
- **E01-REQ-05 — Filtro defensivo pós-query (`FR-3`, `AD-6`):** `AzureConnector.fetch` shall descartar itens já em estado terminal conforme `exclude_states`, `complete_state_by_type` e fallback `default_complete_state: "Closed"`.
- **E01-REQ-05 — Classificação de erros (`FR-8`, `AD-6`):** IF `stderr` contiver `az login`, `AADSTS`, `TF400813`, `401` ou `Unauthorized`, THEN `AzureConnector.fetch` shall levantar `ConnectorError("auth_expired", resumo_higienizado)`.
- **E01-REQ-05 — Timeout e payload inválido (`FR-8`, `AD-6`):** IF `subprocess.TimeoutExpired` ou JSON inválido ocorrer, THEN `AzureConnector.fetch` shall levantar `ConnectorError("timeout" | "invalid_payload", resumo_higienizado)`.

## Invariants & Boundaries

- Binding invariants: `INV-7` (Proteção de arquivos sensíveis — nenhum PAT gravado em config ou logs).
- Must not change: Método `complete()` pertence à story `3.2`; não usar `shell=True` em nenhuma hipótese.

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E01-REQ-05 (ok) | Mock `az` retorna 3 work items (1 `Closed`, 1 `Project` container, 1 `Task` em projeto com espaço) e emite warning de auto-detect em `stderr` | Parseia só `stdout`, descarta `Closed` e `Project`, retorna 1 `FetchedTask` com URL `urllib.parse.quote` | `pytest tests/test_azure_connector.py` |
| E01-REQ-05 (auth) | Mock `az` retorna exit 1 com `AADSTS700082` | Levanta `ConnectorError` com `code="auth_expired"` e resumo `<= 90` chars | `pytest tests/test_azure_connector.py` |
| E01-REQ-05 (timeout) | Mock `az` dispara `TimeoutExpired(20)` | Levanta `ConnectorError` com `code="timeout"` | `pytest tests/test_azure_connector.py` |

Verify: Executar `uv run pytest tests/test_azure_connector.py` com 100% de aprovação offline usando mock de `subprocess.run`.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-coletor-estado/epic-coletor-estado.md`, seção Requirements
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-6
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, FR-1, FR-3, FR-8

## Notes

- Decision: 2026-12-21 — **`OQ-1` resolvida:** org única (`https://sua-org.visualstudio.com` ou `https://dev.azure.com/sua-org`), `projects: []` (`--detect false --project ""`) ou filtro via WIQL, `include_work_item_types: ["Task", "Deliverable", "Bug"]`, `exclude_states: ["Closed", "Done", "Removed"]`, `default_complete_state: "Closed"` e URL por item com `urllib.parse.quote`. (Usar apenas orgs/projetos genéricos em testes e docs.)
