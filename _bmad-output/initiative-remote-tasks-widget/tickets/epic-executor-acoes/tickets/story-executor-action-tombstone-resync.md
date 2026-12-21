---
id: 3
type: story
title: "Executor `action.py` com `seq_id`, *tombstone*, re-sync e `action.log`"
parent: "epic-executor-acoes"
covers:
  - E03-REQ-01
  - E03-REQ-02
  - E03-REQ-07
  - E03-REQ-08
okrs:
  - OKR-2
  - OKR-4
invariants:
  - INV-3
  - INV-4
  - INV-5
  - INV-7
  - INV-10
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-executor-acoes/epic-executor-acoes.md"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
  - "_bmad-output/research/phonebox-integracao.md"
after:
  - 1
  - 2
  - "1.2"
  - "1.5"
refined: true
hitl: false
risk: high
---

# Executor `action.py` com `seq_id`, *tombstone*, re-sync e `action.log`

## Description

Esta história implementa `src/phonebox_tasks/action.py`, o ponto de entrada acionado pelos shortcuts `abrir-tarefa` e `concluir-tarefa` do PhoneBox (`UseShellExecute = false`). Garante validação estrita de `seq_id`, proteção contra *index shift*/*tombstone*, gravação imediata de *tombstone*, publicação rápida + re-sync e log auditável em `action.log`.

## Requirements

- **E03-REQ-01 — Validação estrita de argumentos (`FR-10`, `INV-4`, `AD-9`):** `action.py` shall aceitar exatamente dois argumentos posicionais (`open|done` e `seq_id` casando `^[0-9]{1,7}$` em `0..999999`) e encerrar com código `!= 0` caso contrário.
- **E03-REQ-02 — Resolução segura sob `flock` (`FR-11`, `INV-5`, `AD-4`):** `action.py` shall localizar o item pelo `seq_id` sob `state.lock`/`flock`.
- **E03-REQ-02 — Aborto seguro em *tombstone* (`FR-11`, `INV-5`, `AD-4`):** IF `seq_id` for inexistente ou estiver em *tombstone*, THEN `action.py` shall abortar sem alterar tarefas, registrar o motivo em `action.log` e acionar re-sync.
- **E03-REQ-07 — Tombstone e re-sync pós-conclusão (`FR-15`, `AD-8`):** WHEN `done <seq_id>` concluir com sucesso na origem, `action.py` shall gravar *tombstone* em `state.json`, liberar `state.lock`, chamar `publish_state()` rápido e executar `run_sync()`.
- **E03-REQ-08 (OKR-2) — Log estruturado *fire-and-forget* (`FR-16`, `NFR-6`):** `action.py` shall registrar cada execução em `action.log` (`0600`, rotação `1 MiB x 3`) contendo timestamp, ação, `seq_id`, fonte, status, `duration_ms` e erro higienizado.

## Invariants & Boundaries

- Binding invariants: `INV-3` (Execução sem shell), `INV-4` (Parâmetro numérico estrito), `INV-5` (Estabilidade de `seq_id`), `INV-7` (Arquivos `0600`), `INV-10` (IDs `abrir-tarefa`/`concluir-tarefa`).
- Must not change: Nunca manter `state.lock` preso durante chamadas de rede externas (`az`, Google Tasks ou `POST /api/push`).

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E03-REQ-01 (argv) | `["delete", "1"]`, `["done", "-1"]`, `["done", "1000000"]`, `["done", "abc"]` | Exit code != 0 e zero chamadas a conectores ou `xdg-open` | `pytest tests/test_action.py` |
| E03-REQ-02 (*tombstone*) | `done 42` quando `42` já é *tombstone* (simula *index shift*) | Não altera outra tarefa, loga motivo e dispara re-sync | `pytest tests/test_action.py` |
| E03-REQ-07 (`done` ok) | `done 42` válido | Chama `connector.complete`, grava *tombstone* de `42`, publica estado e chama `run_sync` | `pytest tests/test_action.py` |
| E03-REQ-08 (log) | Execuções `open` e `done` | `action.log` `0600` recebe JSON-lines com `action`, `seq_id`, `status` e `duration_ms` | `pytest tests/test_action.py` |

Verify: Executar `uv run pytest tests/test_action.py` com 100% de aprovação offline.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-executor-acoes/epic-executor-acoes.md`, seção Requirements
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-2, AD-4, AD-8, AD-9
- research — `_bmad-output/research/phonebox-integracao.md`, seção 4.3 (Execução *fire-and-forget* no Linux)

## Notes

- Extra check (risco `high`): confirmar por teste que `state.lock` é liberado antes de chamar `connector.complete()`, evitando deadlock caso `systemd` rode `sync` simultaneamente.
