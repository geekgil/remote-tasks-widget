---
id: 2
type: story
title: "Estado local atômico (`state.json`), `flock` e alocador `seq_id`"
parent: "epic-coletor-estado"
covers:
  - E01-REQ-03
  - E01-REQ-04
  - E01-REQ-12
okrs:
  - OKR-2
invariants:
  - INV-5
  - INV-7
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-coletor-estado/epic-coletor-estado.md"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
after:
  - 1
refined: true
hitl: false
risk: high
---

# Estado local atômico (`state.json`), `flock` e alocador `seq_id`

## Description

Esta história implementa `src/phonebox_tasks/state.py`, garantindo persistência privada (`0600`), exclusão mútua via `state.lock` (`fcntl.flock`), escrita atômica (`fsync` + `os.replace`) e o alocador monotônico de `seq_id` (`0..999999`) com retenção de *tombstone* por `24 h` que elimina o risco de *index shift*.

## Requirements

- **E01-REQ-03 — Alocação monotônica (`FR-4`, `INV-5`, `AD-4`):** QUANDO uma nova chave lógica `(source, source_scope, real_id)` surgir, `state.py` shall atribuir `next_seq_id` e avançar módulo `1000000`.
- **E01-REQ-03 — Retenção e wrap seguro (`INV-5`, `AD-4`):** `state.py` shall purgar *tombstones* com idade `>= 86400 s` e pular qualquer `seq_id` presente em itens ativos ou *tombstones* recentes durante o wrap circular.
- **E01-REQ-03 — Esgotamento explícito (`AD-4`):** IF todos os `1000000` slots estiverem ocupados, THEN `state.py` shall lançar erro explícito sem sobrescrever nenhuma tarefa existente.
- **E01-REQ-04 — Bloqueio em arquivo separado (`FR-5`, `NFR-2`, `AD-4`):** `state.py` shall adquirir `fcntl.flock(LOCK_EX)` em `state.lock` (`0600`) com polling de `50 ms` e timeout de `5 s`.
- **E01-REQ-04 — Escrita atômica `0600` (`FR-5`, `INV-7`, `AD-4`):** `state.py` shall gravar `state.json` via arquivo temporário no mesmo diretório com `os.fchmod(0o600)`, `fsync` e `os.replace`, removendo o temporário em exceção.
- **E01-REQ-12 (OKR-2) — Tombstone apenas em coleta saudável:** `state.py` shall converter um item ativo em *tombstone* apenas quando `done` confirmar sucesso ou a fonte concluir com `status == "ok"` sem o item.

## Invariants & Boundaries

- Binding invariants: `INV-5` (Estabilidade de identidade `seq_id`, janela 24 h), `INV-7` (Proteção de arquivos sensíveis `0600`/`0700`).
- Must not change: `state.json` inclui `"schema_version": 1`; o inode de `state.lock` nunca é substituído por `os.replace`.

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E01-REQ-03 (estabilidade) | Re-sync reordena e remove item 0 | Item restante preserva exatamente o mesmo `seq_id` | `pytest tests/test_state_seq_id.py` |
| E01-REQ-03 (wrap 24 h) | `next_seq_id = 999999` com `0` em *tombstone* `< 24 h` e `1` expirado | Wrap pula `0` e ativos, reutiliza apenas após `86400 s` | `pytest tests/test_state_seq_id.py` |
| E01-REQ-04 (concorrência) | 2 processos concorrentes atualizando `state.json` via `flock` | Zero JSON corrompido, zero `seq_id` duplicado, modo final `0600` | `pytest tests/test_state_seq_id.py` |
| E01-REQ-12 (falha) | Fonte retorna `status="error"` com lista vazia | Nenhum item vira *tombstone* | `pytest tests/test_state_seq_id.py` |

Verify: Executar `uv run pytest tests/test_state_seq_id.py` validando concorrência real com `multiprocessing` e verificação de permissão `0600`.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-coletor-estado/epic-coletor-estado.md`, seção Requirements
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-4 (inclui resolução de `OQ-7`)
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, FR-4, FR-5, INV-5, INV-7

## Notes

- Decision: 2026-12-21 — `OQ-7` resolvida por `AD-4` (`0..999999`, *tombstone* 24 h, wrap circular seguro).
- Extra check (risco `high`): incluir teste de falha simulada no meio da escrita garantindo que o `state.json` anterior permaneça íntegro e nenhum `.tmp` órfão sobreviva.
