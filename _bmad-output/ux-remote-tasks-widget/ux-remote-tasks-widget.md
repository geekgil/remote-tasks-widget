---
title: "Remote Tasks Widget — Quick UX Spec"
template: ux-quick
label: "Quick UX Spec"
version: 1.1.0
category: ux-product
status: final
created: "2026-12-21"
updated: "2026-12-21"
stakes: "hobby / personal use"
language: "pt-BR"
companions:
  - EXPERIENCE.md
  - DESIGN.md
  - mockups/widget-states-preview.html
sources:
  - "../research/phonebox-integracao.md"
  - "../brief-remote-tasks-widget/brief-remote-tasks-widget.md"
  - "../prd-remote-tasks-widget/prd-remote-tasks-widget.md"
---

# Remote Tasks Widget — Quick UX Spec

> **Status:** `final` (todas as questões `UX-OQ-1`..`UX-OQ-4` decididas com o Gil em `2026-12-21`).  
> **Precedência:** `EXPERIENCE.md` vence em caso de conflito comportamental; `DESIGN.md` define os tokens visuais; `mockups/widget-states-preview.html` é o protótipo interativo de referência.

## Table of Contents

- [Goal and surfaces](#goal-and-surfaces)
- [Key flow](#key-flow)
- [States and microcopy](#states-and-microcopy)
- [Visual direction and mockups](#visual-direction-and-mockups)
- [Premissas](#premissas)
- [Open questions](#open-questions)

## Goal and surfaces

Especificação UX enxuta para o épico **E02** (`widget_tasks.html`, derivado do [PRD](../prd-remote-tasks-widget/prd-remote-tasks-widget.md#L281-L287) e do [Brief](../brief-remote-tasks-widget/brief-remote-tasks-widget.md)):

- **Contratos completos:** [EXPERIENCE.md](./EXPERIENCE.md) (fluxos, estados, microcopy, fila `VALUE_GAP`, segurança) e [DESIGN.md](./DESIGN.md) (tokens dark-first compatíveis com o PhoneBox).
- **Superfícies:** widget **Custom HTML** (`type: "html"`, não singleton!) em **modo paisagem (landscape)** no **Galaxy Tab S6 Lite** (ótimo para 2 cards lado a lado: ADO + Google), **Redmi Note 10S** e **Motorola Edge 60 Pro** (~360–412 dp de altura lógica em landscape), legível a **~60–90 cm**.
- **Múltiplas instâncias (`WIDGET_CONFIG`):** um único backend (`minhas_tarefas`) alimenta 3 variantes prontas (`widget_tasks.html`, `widget_azure.html`, `widget_google.html`) com `source: "all" | "azure" | "google"`, `groupBy: "auto" | "list" | "type" | "none"` e `title: "auto"`. Banners filtram apenas a(s) fonte(s) da instância.
- **Restrições reais do host aplicadas:**
  - `HTML_PRELUDE` injeta `<!doctype html>` e `html,body{overflow:hidden}` → o widget é apenas fragmento e sobrescreve com `.rt-list { overflow-y: auto; }`.
  - Opções reais do widget `html`: `html`, `url`, `transparent`, `swipe`, `spectrum` (não existe opção *Push key* — a chave `minhas_tarefas` fica no JS).
  - API real: `window.phonebox.on('push', fn)` + envelope `{ data, at, expiresAt }` + fila FIFO cliente (`350 ms`) para respeitar `VALUE_GAP = 300 ms` e `ValueRateGate.PerSecond = 4` sem sobrescrever toques rápidos.
  - Cabeçalhos de seção compactos (`24–26 px`, ex.: `ESTUDOS (2)`, `PESSOAL (4)`) colapsáveis ao toque para economizar altura em telas landscape.
  - Segurança: apenas `createElement`/`textContent`/`addEventListener` (zero `innerHTML`/`onclick`), e botão checkbox à esquerda (`44×44 px`, aprovado pelo Gil) protegido com `flex: 0 0 44px`.

## Key flow

Resumo da jornada principal de **Gil** (detalhamento completo e fluxos alternativos em [EXPERIENCE.md#fluxos-principais](./EXPERIENCE.md#fluxos-principais)):

1. Gil bate o olho no celular de mesa e vê a fila unificada com cabeçalho discreto (contador, saúde `AZ`/`GT` e idade do sync).
2. Para inspecionar, toca no **corpo da linha** → dispara `window.phonebox.run('abrir-tarefa', seq_id)` (cooldown `600 ms`) e abre a URL `https://` no navegador do Linux.
3. Para concluir, toca no **checkbox `44×44 px`** → estado otimista imediato (`completing`, riscado + check verde, travado por `15 s`), entra na fila FIFO (`350 ms`) e dispara `window.phonebox.run('concluir-tarefa', seq_id)`.
4. **Clímax:** o `task_action.py` conclui na origem, grava *tombstone* e dispara `sync_tasks.py`; o próximo `push` remove o item e atualiza o contador.
5. **Falha:** se o `seq_id` não sumir em `15 s`, o widget reverte o visual e mostra faixa de aviso `"Sem confirmação para concluir — tente novamente."`. Se uma fonte falhar (`error`/`auth_expired`), o widget exibe banner por fonte mantendo a fonte saudável e o cache visíveis.

## States and microcopy

Todos os 9 estados exigidos (`carregando`, `vazio`, `populada`, `concluindo otimista`, `timeout otimista`, `falha parcial auth_expired/error`, `erro total sem cache`, `obsoleto stale` e `truncado`) estão detalhados com strings exatas em [EXPERIENCE.md#estados-e-microcopy](./EXPERIENCE.md#estados-e-microcopy).

```text
+----------------------------------------------------+
| Tarefas  4  ●AZ ●GT                    há 1 min    |  <- header fixo (28px, tabular-nums)
+----------------------------------------------------+
| ! Google: token expirado. Renove o OAuth no PC.    |  <- banner compacto (só em erro/stale)
+----------------------------------------------------+
| [ ]  Corrigir validacao de state em sync_tasks     |  <- corpo: abrir-tarefa (>=52px)
|      [AZ] Active · Sprint 14                       |  <- [ ] = button 44x44 (nunca trunca)
+----------------------------------------------------+
| [✓]  Comprar filtro de cafe                        |  <- otimista: verde + riscado (15s)
|      [GT] Pessoal                                  |
+----------------------------------------------------+
| [ ]  Revisar PR #128 do widget custom html         |  <- lista com overflow-y: auto
|      [AZ] Code Review · phonebox-tasks             |
+----------------------------------------------------+
|            +3 tarefas omitidas                     |  <- rodapé só se truncated=true
+----------------------------------------------------+
```

## Visual direction and mockups

- **Direção visual:** herdada da linguagem dark-first do PhoneBox (`#06080b`, `#eef2f6`, `#22c55e`, `#f59e0b`, `#ef4444`, `#60a5fa`, `#2dd4bf`), com escala de título ampliada para `15px` (contra `13px` do checklist nativo) para legibilidade a 60–90 cm e contraste > 12:1 entre título e linha.
- **Diferenciação de fontes:** pílulas distintas por cor **e** texto (`AZ`/`Azure` em azul celeste `#60a5fa`; `GT`/`Google` em verde-água `#2dd4bf`).
- **Mockup interativo:** [mockups/widget-states-preview.html](./mockups/widget-states-preview.html) — arquivo HTML autossuficiente (zero dependências externas, DOM seguro com `createElement`/`textContent`/`addEventListener`) que simula o envelope real `window.phonebox` e permite alternar entre:
  - todos os estados (Carregando, Vazio, Populada + scroll, Falha parcial Azure OK / Google `auth_expired`, Erro total, Obsoleto `stale`, Truncado, Título hostil XSS sanitizado),
  - largura de card (`w:3 h:2` padrão vs compacto estreito `< 260px`),
  - modo `transparent: false` vs `transparent: true` (`.bare-html`),
  - clique real nos checkboxes para ver a fila FIFO (`350 ms`) e o feedback otimista em ação (incluindo simulação de timeout otimista).

## Premissas

Decisões inferidas em execução headless para manter o fluxo desbloqueado:

| ID | Seção | Premissa (`[ASSUMPTION]`) | Impacto / Quando revisitar |
|---|---|---|---|
| **UX-PRE-1** | `DESIGN.md` | A paleta dark-first do PhoneBox padrão (`#06080b` / `#eef2f6`) é a referência visual primária, com linhas translúcidas que funcionam em `transparent: false` e `transparent: true`. | Se o Gil usar tema *Paper* (claro) no PhoneBox, adicionar bloco `@media` ou opção de paleta clara. |
| **UX-PRE-2** | `EXPERIENCE.md` | `swipe: false` é o padrão recomendado; a lista usa `touch-action: pan-y` para priorizar scroll vertical sem disparar troca acidental de página no PhoneBox. | Se o Gil ativar `swipe: true` e quiser passar páginas sobre a lista, trocar para `touch-action: pan-x pan-y`. |
| **UX-PRE-3** | `EXPERIENCE.md` | Checkbox posicionado à **esquerda** (consistente com `.cl-i` nativo do PhoneBox), com hit area isolada de `44×44 px`. | Caso prefira concluir com o polegar direito em modo mão única, espelhar para a direita no CSS (`order: 2`). |
| **UX-PRE-4** | `EXPERIENCE.md` | Acessibilidade mantida em nível pragmático (`button`, `aria-label`, `role="status"`, foco visível, `prefers-reduced-motion`), sem cerimônia formal de certificação WCAG. | Adequado ao perfil `hobby / personal use`. |

## Open questions — Todas resolvidas

Todas as questões UX foram fechadas pelo Gil em `2026-12-21`:

| ID | Origem | Status | Resolução final |
|---|---|---|---|
| **UX-OQ-1** | `OQ-3` / `QA-3` | **Resolvida** | Fila enxuta na v1 (sem `due_date`/filtros inline); separação por origem resolvida com múltiplas instâncias (`WIDGET_CONFIG`: `widget_tasks.html`, `widget_azure.html`, `widget_google.html`). |
| **UX-OQ-2** | `OQ-2` / `QA-2` | **Resolvida** | **Opção 2 aprovada:** cabeçalhos de seção compactos (`24–26 px`) por categoria/lista (ex.: `ESTUDOS (2)`, `PESSOAL (4)`), colapsáveis ao toque para economizar altura em landscape. |
| **UX-OQ-3** | Novo | **Resolvida** | Uso sempre em **paisagem (landscape)** no **Galaxy Tab S6 Lite** (ótimo para 2 cards lado a lado: ADO + Google), **Redmi Note 10S** e **Motorola Edge 60 Pro** (~360–412 dp de altura lógica). |
| **UX-OQ-4** | `UX-PRE-3` | **Resolvida** | Checkbox à **esquerda** (`44×44 px`) aprovado como no mockup. |
