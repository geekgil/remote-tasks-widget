---
id: 3
type: story
title: "Fila FIFO `350 ms`, `abrir-tarefa` e conclusão otimista `15 s`"
parent: "epic-widget-html"
covers:
  - E02-REQ-04
okrs:
  - OKR-4
invariants:
  - INV-4
  - INV-10
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-widget-html/epic-widget-html.md"
  - "_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
after:
  - 2
refined: true
hitl: false
risk: high
---

# Fila FIFO `350 ms`, `abrir-tarefa` e conclusão otimista `15 s`

## Description

Esta história implementa no `widget/widget_tasks.html` o controle de envio de ações `window.phonebox.run(id, seqId)` com fila FIFO de `350 ms` (evitando descarte silencioso do `VALUE_GAP = 300 ms`), validação estrita `0..999999`, cooldown de `600 ms` em `abrir-tarefa` e estado otimista `completing` (`15 s` com reversão e aviso) em `concluir-tarefa`.

## Requirements

- **E02-REQ-04 — Validação estrita e IDs com hífen (`INV-4`, `INV-10`, `AD-2`):** O widget shall chamar `window.phonebox.run` apenas com os IDs `abrir-tarefa` e `concluir-tarefa` e somente quando `Number.isInteger(seqId) && seqId >= 0 && seqId <= 999999`.
- **E02-REQ-04 — Fila FIFO `350 ms` (`NFR-3`, `AD-2`, `EXPERIENCE.md`):** O widget shall enfileirar chamadas em fila FIFO por shortcut ID garantindo espaçamento mínimo de `350 ms` entre envios consecutivos do mesmo `id`.
- **E02-REQ-04 — Anti-duplo toque `abrir-tarefa` (`AD-2`, `EXPERIENCE.md`):** WHEN o usuário tocar repetidamente no corpo da mesma tarefa em menos de `600 ms`, o widget shall ignorar o toque duplicado.
- **E02-REQ-04 — Conclusão otimista e reversão (`FR-22`, `EXPERIENCE.md`):** WHEN o usuário tocar no checkbox de `seq_id`, o widget shall marcar o item como `completing` (verde, riscado, opacidade `0.55`, bloqueando `abrir-tarefa` e novos cliques por `15 s`), remover no próximo push sem o `seq_id` e, IF `15 s` expirarem com o `seq_id` ainda presente, THEN reverter o visual e exibir `"Sem confirmação para concluir — tente novamente."`.

## Invariants & Boundaries

- Binding invariants: `INV-4` (Parâmetro numérico estrito `0..999999`), `INV-10` (IDs `abrir-tarefa`/`concluir-tarefa` sem underscore).
- Must not change: Nunca disparar `abrir-tarefa` quando o clique ocorrer no botão checkbox (nem enquanto o item estiver em `pendingDone`).

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E02-REQ-04 (FIFO) | Dois cliques em `concluir-tarefa` (`seq_id=42` e `43`) em `20 ms` | Envia `42` em `t=0` e `43` em `t>=350 ms`; nenhum é perdido | `node --test` (fake timers) |
| E02-REQ-04 (validação) | `seq_id` igual a `-1`, `1.5`, `1000000`, `"42"` ou `NaN` | Zero chamadas a `window.phonebox.run` | `node --test` |
| E02-REQ-04 (cooldown) | Dois cliques em `abrir-tarefa` para `seq_id=7` em `100 ms` | Apenas 1 chamada enviada | `node --test` |
| E02-REQ-04 (timeout 15 s) | `concluir-tarefa` `42` e push ainda contém `42` após `15 s` | Reverte para ativo e mostra banner `"Sem confirmação para concluir — tente novamente."` | `node --test` |

Verify: Exercitar a fila FIFO `350 ms`, validação de `seq_id` e timeout otimista `15 s` via `node --test`.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-widget-html/epic-widget-html.md`, seção Requirements
- design — `_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md`, Proteção contra `VALUE_GAP` e Fluxos 1–2
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-2
- research — `_bmad-output/research/phonebox-integracao.md`, seção 2.3 (`VALUE_GAP = 300 ms` e `ValueRateGate.PerSecond = 4`)

## Notes

- Extra check (risco `high`): garantir que o botão `stopPropagation()` impeça um toque no checkbox de acionar `abrir-tarefa` na linha pai e que o `seq_id = 0` funcione normalmente (`0` é válido e *falsy* em JS).
