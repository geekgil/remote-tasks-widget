---
type: epic
title: "Widget Custom HTML seguro (widget_tasks.html)"
parent: "initiative-remote-tasks-widget"
covers:
  - CAP-3
  - CAP-4
  - E02
okrs:
  - OKR-1
  - OKR-3
  - OKR-4
invariants:
  - INV-1
  - INV-2
  - INV-4
  - INV-10
sources:
  - "_bmad-output/initiative-remote-tasks-widget/initiative-remote-tasks-widget.md"
  - "_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md"
  - "_bmad-output/research/phonebox-integracao.md"
companions:
  - "_bmad-output/ux-remote-tasks-widget/ux-remote-tasks-widget.md"
  - "_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md"
  - "_bmad-output/ux-remote-tasks-widget/DESIGN.md"
  - "_bmad-output/ux-remote-tasks-widget/mockups/widget-states-preview.html"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
after:
  - epic-coletor-estado
refined: true
status: done
risk: high
---

# Widget Custom HTML seguro (`widget_tasks.html`)

## Description

Este épico entrega o fragmento autocontido `widget/widget_tasks.html` para o widget **Custom HTML** (`type: "html"`) do PhoneBox e a suíte `tests/widget_check.test.mjs` (`node --test`). Consome o contrato real `window.phonebox.on('push', fn)` e envelope `{ data, at, expiresAt }`, constrói o DOM sem `innerHTML`, protege toques rápidos com fila FIFO `350 ms` e cobre todos os 9 estados visuais definidos em `EXPERIENCE.md` e `DESIGN.md`.

## Outcome

Gil visualiza a fila unificada com legibilidade a `60–90 cm`, rola listas extensas sem corte, recebe alertas discretos de falha parcial ou obsolescência (`OKR-3`) e dispara `abrir-tarefa`/`concluir-tarefa` sem perda de toque nem risco de XSS (`OKR-4`).

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| OKR-1 | Tempo entre mudança na origem e reflexo no widget | Manual | <= 5 min | <= 2 min | <= 60 s | Renderização imediata no evento `push` + idade `tabular-nums` | S1, S4 |
| OKR-3 | Visibilidade da fonte saudável em falha parcial | 0% | 100% visível + cache | Idem + motivo resumido | Idem + alerta | Testes `node --test` + preview de falha parcial | S4 |
| OKR-4 | Dias consecutivos usando o widget no desk panel | 0 dias | >= 7 dias úteis | >= 14 dias | >= 30 dias | Uso diário com feedback otimista estável | S2, S3, S4 |

## Invariants

- **INV-1 — Isolamento de credenciais:** O widget Custom HTML nunca deve receber, armazenar ou solicitar tokens OAuth, chaves de API ou credenciais CLI.
- **INV-2 — Renderização sem XSS:** O widget Custom HTML nunca deve usar `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` ou handlers inline `on*`.
- **INV-4 — Parâmetro numérico estrito:** O widget nunca deve chamar `phonebox.run` com valor diferente de inteiro em `0..999999`.
- **INV-10 — Compatibilidade estrita de shortcut IDs:** O widget deve chamar apenas `abrir-tarefa` e `concluir-tarefa`, nunca IDs com underscore (`_`).

## Requirements

- **E02-REQ-01 — Fragmento compatível com `HTML_PRELUDE` e `WIDGET_CONFIG` (`FR-18`, `FR-20`, `FR-24b`, `AD-3`):** os fragmentos `widget/widget_tasks.html` (`all`), `widget/widget_azure.html` (`azure`) e `widget/widget_google.html` (`google`, `groupBy: "list"`) shall conter apenas fragmento (`<style>`, markup, `<script>`) sem `<!DOCTYPE html>`, `<html>` ou `<head>`, expondo `WIDGET_CONFIG` (`source`, `groupBy`, `title`), aplicando `overflow-y: auto` e `touch-action: pan-y` em `.rt-list` e filtrando banners apenas para a(s) fonte(s) da instância.
- **E02-REQ-02 — Contrato real `window.phonebox` (`FR-19`, `AD-1`):** O widget shall registrar `window.phonebox.on('push', handlePush)`, ler o estado inicial de `window.phonebox.data.push[PUSH_KEY]` e desempacotar `{ data, at, expiresAt }` defensivamente.
- **E02-REQ-03 — Renderização DOM segura (`FR-21`, `AD-9`, `INV-2`):** O widget shall construir todos os elementos via `document.createElement`, `textContent` e `addEventListener`, sem `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval` ou `onclick`.
- **E02-REQ-04 (OKR-4) — Fila FIFO e proteção de toque (`FR-22`, `NFR-3`, `AD-2`, `INV-4`, `INV-10`):** O widget shall enfileirar chamadas `abrir-tarefa` (cooldown `600 ms`) e `concluir-tarefa` (otimista `15 s` com reversão e aviso) em fila FIFO com intervalo de `350 ms` validando inteiro `0..999999`.
- **E02-REQ-05 — Estados de erro e obsolescência (`FR-23`, `EXPERIENCE.md`):** O widget shall exibir os estados carregando, vazio (`Tudo em dia`), populada, erro total sem cache (`Sem conexão com as fontes`), falha parcial (`auth_expired`/`error`) e `stale` recalculado em intervalo `>= 30 s`.
- **E02-REQ-06 — Aviso de truncamento (`FR-24`):** IF `payload.truncated === true`, THEN o widget shall renderizar o rodapé `+{omitted_count} tarefas omitidas` (ou singular `+1 tarefa omitida`).
- **E02-REQ-07 — Layout dark-first, seções colapsáveis e acessibilidade (`NFR-5`, `DESIGN.md`, `UX-OQ-2`, `UX-OQ-4`):** O widget shall aplicar os tokens de `DESIGN.md` com suporte a `transparent: false|true`, cabeçalhos de seção compactos (`24–26 px`) colapsáveis ao toque para uso em paisagem (~360–412 dp), checkbox `44×44 px` aprovado à esquerda (`flex: 0 0 44px`), badges `AZ`/`GT` (ou `Azure`/`Google` >= `300px`), `aria-label`, `role="status"` e `:focus-visible`.
- **E02-REQ-08 (OKR-1, OKR-3) — Verificação automatizada Node:** `tests/widget_check.test.mjs` shall extrair o CSS/JS de `widget/widget_tasks.html` e validar estaticamente e em VM `node:vm` o unwrap do envelope, fila FIFO `350 ms`, `stale`, falha parcial e ausência de XSS/APIs proibidas.

## Story Coverage Matrix

| Story | Chunky Vertical Slice | Requirements Covered | Binding Invariants | OKRs Moved |
| --- | --- | --- | --- | --- |
| **S1** | Fragmento `HTML_PRELUDE`, scroll `overflow-y: auto` e assinatura `window.phonebox.on('push')` | E02-REQ-01, E02-REQ-02 | INV-1 | OKR-1 |
| **S2** | Renderização DOM segura, tokens `DESIGN.md`, checkbox `44×44 px`, badges `AZ`/`GT` e acessibilidade | E02-REQ-03, E02-REQ-07 | INV-1, INV-2 | OKR-4 |
| **S3** | Fila FIFO `350 ms`, validação `seq_id`, `abrir-tarefa` (`600 ms`) e `concluir-tarefa` (otimista `15 s`) | E02-REQ-04 | INV-4, INV-10 | OKR-4 |
| **S4** | Estados carregando/vazio/erro parcial/erro total/`stale`/truncado + `tests/widget_check.test.mjs` | E02-REQ-05, E02-REQ-06, E02-REQ-08 | INV-1, INV-2 | OKR-1, OKR-3, OKR-4 |

## Done when

- `node --test tests/widget_check.test.mjs` passa 100% offline sem `npm install`.
- Busca estática confirma zero ocorrências de `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `onclick=`, `<!DOCTYPE`, `phonebox:data` e `window.PhoneBox`.
- Todos os 9 estados e a fila FIFO `350 ms` funcionam de forma consistente com `EXPERIENCE.md` e `DESIGN.md`.

## Boundaries

- Non-goal: Nenhuma opção de *Push key* existe no widget `type: "html"`; `PUSH_KEY` permanece declarado como constante JS no fragmento.
- Non-goal: Filtros interativos, `due_date` e tema claro (*Paper*) ficam para pós-v1 (`OQ-3`, `UX-PRE-1`).
- Touch point: `HTML_PRELUDE` e `window.phonebox` (`android/app/src/main/assets/www/widgets/pc.js`).

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/initiative-remote-tasks-widget.md`, seções Capabilities e Invariants
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, seções FR-18..FR-24, NFR-3, NFR-5
- design — `_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md`, fluxos, estados, microcopy e fila FIFO
- design — `_bmad-output/ux-remote-tasks-widget/DESIGN.md`, tokens visuais e layout
- design — `_bmad-output/ux-remote-tasks-widget/mockups/widget-states-preview.html`, referência visual interativa
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-1, AD-2, AD-3, AD-9

## Notes

- Decision: 2026-12-21 — Checkbox posicionado à esquerda (`flex: 0 0 44px`) e `swipe: false` / `touch-action: pan-y` como padrão (`UX-PRE-2`, `UX-PRE-3`).
- Decision: 2026-12-21 — **`OQ-3` resolvida (`AD-3`):** `Custom HTML` não é singleton; 1 backend único alimenta `widget_tasks.html`, `widget_azure.html` e `widget_google.html` via `WIDGET_CONFIG`. `due_date`/filtros inline ficam para pós-v1.
- Decision: 2026-12-21 — **`UX-OQ-2` / `UX-OQ-3` / `UX-OQ-4` resolvidas:** seções compactas (`24–26 px`) colapsáveis ao toque; uso sempre em landscape (Galaxy Tab S6 Lite, Redmi Note 10S, Motorola Edge 60 Pro); checkbox `44×44 px` aprovado à esquerda.
