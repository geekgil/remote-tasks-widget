---
id: 2
type: story
title: "Renderização DOM segura, tokens `DESIGN.md` e checkbox `44x44 px`"
parent: "epic-widget-html"
covers:
  - E02-REQ-03
  - E02-REQ-07
okrs:
  - OKR-4
invariants:
  - INV-1
  - INV-2
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-widget-html/epic-widget-html.md"
  - "_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md"
  - "_bmad-output/ux-remote-tasks-widget/DESIGN.md"
  - "_bmad-output/ux-remote-tasks-widget/mockups/widget-states-preview.html"
after:
  - 1
refined: true
hitl: false
risk: high
---

# Renderização DOM segura, tokens `DESIGN.md` e checkbox `44x44 px`

## Description

Esta história implementa a renderização visual completa do cabeçalho e das linhas de tarefa em `widget/widget_tasks.html` usando exclusivamente DOM seguro (`createElement`/`textContent`/`addEventListener`), aplicando os tokens dark-first de `DESIGN.md`, badges distintos `AZ`/`GT` (`Azure`/`Google`), suporte a `transparent: true|false` e checkbox `44×44 px` à esquerda que nunca é truncado.

## Requirements

- **E02-REQ-03 — Zero APIs de injeção HTML (`FR-21`, `INV-2`, `AD-9`):** O script de `widget/widget_tasks.html` shall construir todos os nós DOM exclusivamente com `document.createElement`, `textContent` e `addEventListener`, sem `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, `new Function` ou handlers inline `on*`.
- **E02-REQ-07 — Cabeçalho fixo e tokens dark-first (`NFR-5`, `DESIGN.md`):** O widget shall exibir cabeçalho fixo (`Tarefas`, contador `tabular-nums`, pontos de saúde `AZ`/`GT` e idade relativa) sobre fundo root `transparent` compatível com `transparent: false|true`.
- **E02-REQ-07 — Cabeçalhos de seção colapsáveis (`UX-OQ-2`, `DESIGN.md`):** QUANDO `WIDGET_CONFIG.groupBy` estiver ativo (`list`, `type` ou `auto` em `source: "google"`), o widget shall agrupar tarefas sob botões de seção compactos (`24–26 px`, ex.: `▾ ESTUDOS (2)`, `▸ PESSOAL (4)`), colapsáveis ao toque para economizar altura em telas landscape.
- **E02-REQ-07 — Anatomia de linha e checkbox inquebrável (`EXPERIENCE.md`, `DESIGN.md`, `UX-OQ-4`):** Cada linha shall renderizar checkbox `<button type="button">` aprovado à esquerda (`flex: 0 0 44px; min-width: 44px; min-height: 44px`) e corpo `<button type="button">` com título `15px` (`line-clamp: 2`, `overflow-wrap: anywhere`), badge `AZ`/`GT` (`< 300px`) ou `Azure`/`Google` (`>= 300px`) e subtítulo fallback (`Trabalho`/`Pessoal`).
- **E02-REQ-07 — Acessibilidade básica e movimento (`EXPERIENCE.md`):** O widget shall definir `aria-label` nos botões (`Concluir: {title}`, `Abrir no PC: {title}`), `role="status"` nos banners, foco `:focus-visible` de `2px` e respeito a `prefers-reduced-motion: reduce`.

## Invariants & Boundaries

- Binding invariants: `INV-1` (Isolamento de credenciais), `INV-2` (Renderização sem XSS).
- Must not change: Nenhuma fonte abaixo de `11px` em metadados nem abaixo de `15px` no título; checkbox nunca encolhe mesmo com título de 120 chars sem espaços.

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E02-REQ-03 (XSS) | Título contendo `<img src=x onerror=alert(1)>` | Texto exibido literalmente via `textContent`; nenhum elemento `<img>` criado | `widget_check.test.mjs` + preview |
| E02-REQ-07 (largura) | Card estreito (`< 300px`) + título contínuo de 120 chars | Badge exibe `AZ`/`GT`, texto quebra com `overflow-wrap: anywhere`, checkbox mantém `44×44 px` | Preview + CSS check |
| E02-REQ-07 (transparent) | Alternar `transparent: true` e `false` | Root transparente, linhas com contraste e borda hairline legíveis | `widget-states-preview.html` |

Verify: Renderizar o widget com payload hostil XSS e string de 120 chars sem espaços confirmando integridade visual e zero HTML injetado.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-widget-html/epic-widget-html.md`, seção Requirements
- design — `_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md`, Anatomia da linha; Regras de segurança e acessibilidade
- design — `_bmad-output/ux-remote-tasks-widget/DESIGN.md`, Colors, Typography, Layout & Spacing e Components
- design — `_bmad-output/ux-remote-tasks-widget/mockups/widget-states-preview.html`, referência interativa

## Notes

- Decision: 2026-12-21 — **`UX-OQ-4` resolvida:** checkbox posicionado à **esquerda** (`44×44 px`) aprovado pelo Gil conforme mockup.
- Decision: 2026-12-21 — **`UX-OQ-2` resolvida:** agrupamento visual com cabeçalhos compactos (`24–26 px`) colapsáveis ao toque.
- Extra check (risco `high`): testar também strings hostis nos campos `subtitle`, `list_title`, `group` e `error_summary` (todos devem passar por `textContent`).
