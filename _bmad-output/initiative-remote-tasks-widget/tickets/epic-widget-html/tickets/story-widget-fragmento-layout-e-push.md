---
id: 1
type: story
title: "Fragmento HTML compatível com `HTML_PRELUDE`, scroll e evento `push`"
parent: "epic-widget-html"
covers:
  - E02-REQ-01
  - E02-REQ-02
okrs:
  - OKR-1
invariants:
  - INV-1
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-widget-html/epic-widget-html.md"
  - "_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md"
  - "_bmad-output/ux-remote-tasks-widget/DESIGN.md"
  - "_bmad-output/ux-remote-tasks-widget/mockups/widget-states-preview.html"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
  - "_bmad-output/research/phonebox-integracao.md"
after:
  - "1.5"
refined: true
hitl: false
risk: medium
---

# Fragmento HTML compatível com `HTML_PRELUDE`, scroll e evento `push`

## Description

Esta história cria o esqueleto autocontido de `widget/widget_tasks.html` compatível com o `HTML_PRELUDE` real do PhoneBox, sobrescrevendo o `overflow: hidden` para permitir rolagem suave e conectando-se à API `window.phonebox.on('push', fn)` com desempacotamento defensivo do envelope `{ data, at, expiresAt }`.

## Requirements

- **E02-REQ-01 — Fragmento sem documento duplicado (`FR-18`, `AD-3`):** `widget/widget_tasks.html` shall conter apenas `<style>`, markup e `<script>`, sem `<!DOCTYPE html>`, `<html>` ou `<head>`.
- **E02-REQ-01 — Container raiz flex (`FR-20`, `AD-3`, `EXPERIENCE.md`):** O CSS de `.rt-root` shall aplicar `display: flex; flex-direction: column; height: 100%; overflow: hidden;`.
- **E02-REQ-01 — Sobrescrita de scroll (`FR-20`, `AD-3`, `EXPERIENCE.md`):** O CSS de `.rt-list` shall aplicar `flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior-y: contain; touch-action: pan-y;`.
- **E02-REQ-01 — Chave e `WIDGET_CONFIG` declarados no JS (`AD-3`, `OQ-3`):** O script shall declarar `PUSH_KEY = "minhas_tarefas"` (comentando ausência de *Push key* na UI) e `WIDGET_CONFIG` (`source: "all" | "azure" | "google"`, `groupBy: "auto" | "list" | "type" | "none"`, `title: "auto"`), gerando as 3 variantes prontas `widget/widget_tasks.html`, `widget/widget_azure.html` e `widget/widget_google.html` alimentadas pelo mesmo backend.
- **E02-REQ-02 — Evento real `window.phonebox.on('push')` (`FR-19`, `AD-1`):** O widget shall assinar `window.phonebox.on('push', handlePush)` (nunca `phonebox:data` nem `window.PhoneBox`) e ler `window.phonebox.data.push` na inicialização.
- **E02-REQ-02 — Unwrap defensivo do envelope (`FR-19`, `AD-1`):** `handlePush` shall extrair `entry = pushMap && pushMap[PUSH_KEY]` e `payload = entry && entry.data`, ignorando sem exceção envelopes ausentes ou malformados.

## Invariants & Boundaries

- Binding invariants: `INV-1` (Isolamento de credenciais — zero tokens, cookies ou comandos no widget).
- Must not change: Manter `widget/widget_tasks.html` 100% autocontido para colagem direta no campo `html` do PhoneBox (sem CDN, sem imports externos).

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E02-REQ-01 (fragmento) | Inspeção de `widget/widget_tasks.html` | Sem `<!DOCTYPE`, `<html>`, `<head>`; contém `.rt-list` com `overflow-y: auto` e `touch-action: pan-y` | Inspeção + `widget_check.test.mjs` |
| E02-REQ-02 (unwrap) | Push `{ minhas_tarefas: { data: { items: [...] }, at: 1700000000000, expiresAt: null } }` | Lê `entry.data.items` sem erro; push `null` ou `{}` não lança exceção | `node --test` |

Verify: Confirmar que `widget/widget_tasks.html` carrega sobre o `HTML_PRELUDE` simulado (sem `phonebox:data`) e rola uma lista de 30 itens.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-widget-html/epic-widget-html.md`, seção Requirements
- design — `_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md`, Fundamento e superfícies; Contratos de interação
- design — `_bmad-output/ux-remote-tasks-widget/DESIGN.md`, Layout & Spacing
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-1, AD-3
- research — `_bmad-output/research/phonebox-integracao.md`, seção 2 (Widget Custom HTML e envelope `push`)

## Notes

- Decision: 2026-12-21 — **`OQ-3` resolvida:** `Custom HTML` não é singleton; um único backend alimenta múltiplas instâncias independentes via `WIDGET_CONFIG`.
- Assumption: `swipe: false` e `touch-action: pan-y` seguem `UX-PRE-2` / `ARCH-PRE-1`; documentar ajuste para `pan-x pan-y` caso o usuário ative `swipe: true`.
