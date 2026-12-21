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

- **E01-REQ-05 — Query WIQL sem shell (`FR-1`, `NFR-2`, `AD-6`):** `AzureConnector.fetch` shall invocar `[cli_path, "boards", "query", "--wiql", wiql, "--output", "json"]` com `shell=False` e timeout de `20 s`.
- **E01-REQ-05 — Mapeamento por `WorkItemType` (`FR-3`, `AD-6`):** `AzureConnector.fetch` shall gerar WIQL padrão excluindo estados terminais de `complete_state_by_type` e `extra_excluded_states` (ou usar `azure.wiql` configurado) e normalizar `FetchedTask` com `url`, `title`, `subtitle` e `work_item_type`.
- **E01-REQ-05 — Filtro defensivo pós-query (`FR-3`, `AD-6`):** `AzureConnector.fetch` shall descartar itens já em estado terminal conforme o mapa `complete_state_by_type` e fallback `default_complete_state`.
- **E01-REQ-05 — Classificação de erros (`FR-8`, `AD-6`):** IF `stderr` contiver `az login`, `AADSTS`, `TF400813`, `401` ou `Unauthorized`, THEN `AzureConnector.fetch` shall levantar `ConnectorError("auth_expired", resumo_higienizado)`.
- **E01-REQ-05 — Timeout e payload inválido (`FR-8`, `AD-6`):** IF `subprocess.TimeoutExpired` ou JSON inválido ocorrer, THEN `AzureConnector.fetch` shall levantar `ConnectorError("timeout" | "invalid_payload", resumo_higienizado)`.

## Invariants & Boundaries

- Binding invariants: `INV-7` (Proteção de arquivos sensíveis — nenhum PAT gravado em config ou logs).
- Must not change: Método `complete()` pertence à story `3.2`; não usar `shell=True` em nenhuma hipótese.

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E01-REQ-05 (ok) | Mock `az` retorna 3 work items (1 já `Done`, 2 ativos) | Retorna 2 `FetchedTask` normalizados com `source="azure"` e `url` correta | `pytest tests/test_azure_connector.py` |
| E01-REQ-05 (auth) | Mock `az` retorna exit 1 com `AADSTS700082` | Levanta `ConnectorError` com `code="auth_expired"` e resumo `<= 90` chars | `pytest tests/test_azure_connector.py` |
| E01-REQ-05 (timeout) | Mock `az` dispara `TimeoutExpired(20)` | Levanta `ConnectorError` com `code="timeout"` | `pytest tests/test_azure_connector.py` |

Verify: Executar `uv run pytest tests/test_azure_connector.py` com 100% de aprovação offline usando mock de `subprocess.run`.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-coletor-estado/epic-coletor-estado.md`, seção Requirements
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-6
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, FR-1, FR-3, FR-8

## Notes

- Open question: **OQ-1 (Gil)** — Confirmar process template, estados exatos por `WorkItemType` (`Done`/`Closed`/`Resolved`) e necessidade de múltiplos projetos/orgs no Azure DevOps antes de preencher o `config.json` real.
- Assumption: Default `default_complete_state = "Done"` e projeto único permitem implementação e testes offline completos desde já.
