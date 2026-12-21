---
id: 4
type: story
title: "Estados vazio/erro/stale/truncado e suíte `node --test`"
parent: "epic-widget-html"
covers:
  - E02-REQ-05
  - E02-REQ-06
  - E02-REQ-08
okrs:
  - OKR-1
  - OKR-3
  - OKR-4
invariants:
  - INV-1
  - INV-2
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-widget-html/epic-widget-html.md"
  - "_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md"
  - "_bmad-output/ux-remote-tasks-widget/DESIGN.md"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
after:
  - 3
refined: true
hitl: false
risk: medium
---

# Estados vazio/erro/stale/truncado e suíte `node --test`

## Description

Esta história completa os 9 estados visuais do `widget/widget_tasks.html` (carregando, vazio `Tudo em dia`, erro total sem cache, falha parcial `auth_expired`/`error`, dado obsoleto `stale` e rodapé `truncated`) e entrega a suíte automatizada `tests/widget_check.test.mjs` executada com `node --test` (zero `npm install`).

## Requirements

- **E02-REQ-05 — Carregando, vazio e erro total (`FR-23`, `EXPERIENCE.md`):** O widget shall distinguir `entry === undefined` (`Aguardando primeira sincronização…`), `items=[]` com fontes saudáveis (`Tudo em dia`) e `items=[]` com ambas as fontes em `error`/`auth_expired` (`Sem conexão com as fontes`).
- **E02-REQ-05 — Banners de falha parcial filtrados por instância (`FR-23`, `FR-24b`, `EXPERIENCE.md`):** IF `sources.<f>.status` for `auth_expired` ou `error`, THEN o widget shall exibir banner compacto apenas para a(s) fonte(s) incluída(s) em `WIDGET_CONFIG.source`, mantendo itens saudáveis e em cache visíveis (`error_summary` truncado em `90` chars).
- **E02-REQ-05 — Cálculo de `stale` (`FR-23`, `NFR-5`, `EXPERIENCE.md`):** O widget shall recalcular a idade relativa em intervalo `>= 30 s` usando `refAt = Math.min(entry.at, generated_at_ms)` e exibir aviso `stale` quando `Date.now() - refAt > 3 * sync_interval_s * 1000` ou `entry.expiresAt <= Date.now()`.
- **E02-REQ-06 — Rodapé de truncamento (`FR-24`, `EXPERIENCE.md`):** IF `payload.truncated === true`, THEN o widget shall exibir `+{omitted_count} tarefas omitidas` (singular `+1 tarefa omitida`).
- **E02-REQ-08 (OKR-1, OKR-3) — Suíte `widget_check.test.mjs`:** `tests/widget_check.test.mjs` shall extrair CSS e `<script>` de `widget/widget_tasks.html`, falhar em ocorrências de `innerHTML`/`outerHTML`/`insertAdjacentHTML`/`document.write`/`onclick=`/`<!DOCTYPE`/`phonebox:data`/`window.PhoneBox`, confirmar `overflow-y: auto` e exercitar unwrap, FIFO `350 ms`, `stale` e erro parcial via `node:vm`.

## Invariants & Boundaries

- Binding invariants: `INV-1` (Isolamento de credenciais), `INV-2` (Renderização sem XSS).
- Must not change: Nunca exibir `"Tudo em dia"` quando ambas as fontes estiverem em falha (`error`/`auth_expired`); nunca usar `setInterval` `< 30000 ms` para idade/stale.

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E02-REQ-05 (erro total) | `items: []`, Azure `error`, Google `auth_expired` | Exibe `Sem conexão com as fontes` (não `Tudo em dia`) | `node --test tests/widget_check.test.mjs` |
| E02-REQ-05 (`stale`) | `entry.at` ou `expiresAt` vencido | Mostra `· antigo` e banner `Dados podem estar desatualizados.` | `node --test tests/widget_check.test.mjs` |
| E02-REQ-06 (truncado) | `truncated: true`, `omitted_count: 1` e `7` | `+1 tarefa omitida` e `+7 tarefas omitidas` | `node --test tests/widget_check.test.mjs` |
| E02-REQ-08 (estático) | Análise regex do HTML/JS extraído | Zero APIs proibidas, presença de `window.phonebox.on('push'` e `overflow-y: auto` | `node --test tests/widget_check.test.mjs` |

Verify: Executar `node --test tests/widget_check.test.mjs` com 100% de aprovação offline e zero dependências npm.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-widget-html/epic-widget-html.md`, seção Requirements
- design — `_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md`, Estados e microcopy
- design — `_bmad-output/ux-remote-tasks-widget/DESIGN.md`, `status-banner-warn`/`status-banner-error`
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, Estratégia de testes (`node --test`)

## Notes

- Decision: 2026-12-21 — **`OQ-3` / `UX-OQ-1` resolvidas:** fila enxuta na v1 (`due_date`/filtros inline ficam para pós-v1); múltiplas instâncias independentes (`widget_tasks.html`, `widget_azure.html`, `widget_google.html`) cobrem a separação visual.
- Decision: 2026-12-21 — **`UX-OQ-3` resolvida:** uso sempre em landscape (Galaxy Tab S6 Lite, Redmi Note 10S, Motorola Edge 60 Pro — ~360–412 dp de altura lógica).
