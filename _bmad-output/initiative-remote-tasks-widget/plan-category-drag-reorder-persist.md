---
title: 'Reordenação de categorias com drag-and-drop e persistência em config.json'
type: feature
ticket: ''
created: '2026-12-23'
status: built
baseline_revision: '9304bea3b097382312348298381977ed29209bbd'
route: full
route_source: auto
risk: medium
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - _bmad-output/research/phonebox-integracao.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** As categorias exibidas nos widgets agrupados (Azure DevOps por Deliverable, Google Tarefas por lista) seguem apenas a ordem de chegada no payload, sem drag-and-drop no celular nem persistência da ordem escolhida entre reinícios/recarregamentos do PhoneBox.

**Approach:** Substituir os botões `↑`/`↓` por um handle de arraste `⋮⋮` baseado em Pointer Events nos três widgets HTML, codificando a movimentação `(source, fromIdx, toIdx)` num inteiro enviado via shortcut PhoneBox `reordenar-categoria` para `phonebox-tasks action reorder {value}`, que atualiza `category_order` em `config.json` atomicamente (`0600`) sob `state.lock` e publica push imediato com a nova ordem.

**Success signal:** Arrastar uma categoria pelo handle `⋮⋮` no widget reordena visualmente na hora, grava a nova lista em `config.json` (`category_order.<source>`), publica push com `category_order`, e a ordem sobrevive a novos syncs e reinícios do PhoneBox.

## Boundaries & Constraints

**Always:**
- Manter `config.json`, `state.json`, `state.lock` e logs em `0600` dentro de diretórios `0700`, nunca sob `/tmp` (`INV-7`).
- Construir DOM dos widgets exclusivamente com `createElement`/`textContent`/`addEventListener` (zero `innerHTML`, zero handlers inline `on*`, zero frameworks JS).
- Manter os 3 arquivos em `widget/` com corpo 100% idêntico fora do bloco `WIDGET_CONFIG`.
- Usar ID de shortcut com hífen (`reordenar-categoria`), `cmd` e `args` separados (`UseShellExecute = false`), e `{value}` isolado sem aspas.
- Preservar todas as demais chaves de `config.json` ao atualizar `category_order`, sempre com escrita atômica (`write_json_atomic`) sob `state.lock`.
- Manter compatibilidade retroativa: `config.json` sem `category_order` e payloads sem `category_order` continuam funcionando normalmente.

**Never:**
- Não usar `draggable="true"` (não funciona em touch no Android WebView) nem bibliotecas externas de drag-and-drop.
- Não manter botões `↑`/`↓` visuais no cabeçalho da categoria (apenas o handle `⋮⋮`, com suporte a setas no teclado no handle para acessibilidade).
- Não quebrar `doctor` em instalações existentes que ainda não cadastraram `reordenar-categoria` (emitir `WARN`, não `FAIL`).
- Não expor segredos, URLs ou dados pessoais reais em payloads, logs, exemplos ou testes.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| R1 | Arraste válido no widget | Pointer down em `⋮⋮` da categoria `idx=2`, move sobre `idx=0`, pointer up | Ordem otimista `[C, A, B]` aplicada na hora; `phonebox.run('reordenar-categoria', code)` disparado com `source*10000 + 2*100 + 0` | Sem erro esperado |
| R2 | Soltar na mesma posição / cancelamento | `targetIdx === fromIdx` ou `pointercancel` | Nenhuma mudança na ordem; `phonebox.run` não é chamado | Sem erro esperado |
| R3 | Persistência no backend (`action reorder`) | `action reorder 20200` (`google`, `2 -> 0`) com `config.json` e `state.json` válidos | Atualiza `category_order.google` em `config.json` (`0600`, demais chaves intactas), publica push com `category_order` e retorna exit `0` | Exit `1` + log em erro de I/O/lock |
| R4 | Código numérico inválido ou fora da faixa | `raw="abc"`, `"-1"`, `"39999"` (source inválida), ou `fromIdx`/`toIdx` >= qtde de categorias | Não altera `config.json`; publica rollback do estado atual quando índice está fora da faixa | Retorna exit `2` (formato inválido) ou `1` (índice fora da faixa) |
| R5 | Categoria única | Payload com apenas 1 categoria visível | Handle `⋮⋮` não é renderizado | Sem erro esperado |
| R6 | Novo sync com nova categoria | `config.json` tem `["B", "A"]`; sync traz categorias `["A", "B", "C"]` | Widget renderiza `["B", "A", "C"]` | Sem erro esperado |

</frozen-after-approval>

## Code Map

- `src/phonebox_tasks/config.py` -- Adicionar `category_order: dict[str, tuple[str, ...]]` em `AppConfig`, validar em `load_config` (chaves `all|azure|google` -> lista de strings) e criar `save_category_order(config_path, source, order)` usando `write_json_atomic` (`0600`, `_reject_tmp_path`).
- `src/phonebox_tasks/payload.py` -- Adicionar parâmetro opcional `category_order` em `build_push_payload`, incluindo `"category_order"` no JSON publicado (truncando nomes a `MAX_GROUP_CHARS`), e exportar helper compartilhado `resolve_category_labels(state, source, max_items, category_order)` para backend e payload calcularem a mesma ordem de categorias.
- `src/phonebox_tasks/sync.py` -- Passar `category_order=config.category_order` para `build_push_payload`.
- `src/phonebox_tasks/action.py` -- Estender `VALID_ACTIONS` com `"reorder"`, adicionar `parse_reorder_code(raw)` e ramo `reorder` em `run_action` (sob `store.locked()`: lê `state.json` + `config.json` fresco, aplica movimento `from_idx -> to_idx`, chama `save_category_order`, libera lock e faz `publish_state`).
- `src/phonebox_tasks/cli.py` -- Aceitar `"reorder"` em `action`, avisar (`WARN`) no `doctor` quando `reordenar-categoria` estiver ausente ou mal configurado.
- `widget/widget_tasks.html`, `widget/widget_azure.html`, `widget/widget_google.html` -- Substituir botões `↑`/`↓` por handle `⋮⋮` (`.rt-sec-drag`, `touch-action: none`) com Pointer Events (`pointerdown`/`pointermove`/`pointerup`/`pointercancel`), indicador visual de drop (`.dragging`, `.drop-before`, `.drop-after`), leitura de `payload.category_order[WIDGET_CONFIG.source]`, estado otimista e enqueue de `reordenar-categoria`.
- `config/config.example.json`, `config/phonebox-shortcuts.example.json`, `scripts/install.sh` -- Documentar `category_order: {}` e o shortcut `reordenar-categoria`.
- `tests/test_config.py`, `tests/test_payload.py`, `tests/test_action.py`, `tests/test_cli_doctor.py`, `tests/test_widget.mjs` -- Cobrir validação/gravação de `category_order`, payload, `action reorder`, `doctor`, e drag-and-drop Pointer Events nos widgets.

## Tasks & Acceptance

**Execution:**
- [x] `src/phonebox_tasks/config.py` -- Adicionar validação de `category_order` em `load_config` e função atômica `save_category_order` -- permite persistir e editar manualmente a ordem no `config.json` com modo `0600`.
- [x] `src/phonebox_tasks/payload.py` e `src/phonebox_tasks/sync.py` -- Incluir `category_order` no payload de push e helper compartilhado de resolução de categorias -- garante que o widget receba a ordem persistida em todo push e que backend/widget concordem nos índices.
- [x] `src/phonebox_tasks/action.py` e `src/phonebox_tasks/cli.py` -- Implementar `action reorder <codigo>` e checagem `WARN` em `doctor` -- fecha o canal numérico do PhoneBox para persistir reordenações no `config.json`.
- [x] `widget/widget_tasks.html`, `widget/widget_azure.html`, `widget/widget_google.html` -- Substituir `↑`/`↓` pelo drag-and-drop com Pointer Events no handle `⋮⋮` e envio de `reordenar-categoria` -- entrega UX limpa em touch e mantém corpo 100% idêntico entre as 3 variantes.
- [x] `config/config.example.json`, `config/phonebox-shortcuts.example.json`, `scripts/install.sh` -- Adicionar `category_order` e exemplo do shortcut `reordenar-categoria` -- mantém templates e instalação sincronizados.
- [x] `tests/test_config.py`, `tests/test_payload.py`, `tests/test_action.py`, `tests/test_cli_doctor.py`, `tests/test_widget.mjs` -- Adicionar testes cobrindo toda a matriz R1–R6 e regressões -- prova funcionamento ponta a ponta.

**Acceptance Criteria:**
- R1: WHEN o usuário arrasta o handle `⋮⋮` de uma categoria para outra posição no widget, the system shall reordenar imediatamente a lista na UI e acionar `window.phonebox.run('reordenar-categoria', code)` com o código `source*10000 + fromIdx*100 + toIdx`.
- R2: WHEN o arraste termina na mesma posição ou é cancelado (`pointercancel`), the system shall restaurar o visual sem alterar a ordem nem chamar `phonebox.run`.
- R3: WHEN `phonebox-tasks action reorder <code>` executa com índices válidos, the system shall gravar `category_order.<source>` atomicamente em `config.json` (`0600`) preservando as demais chaves e publicar push atualizado ao PhoneBox.
- R4: WHEN `payload.category_order` chega em um novo push ou após remontagem do widget, the system shall renderizar as categorias na ordem recebida, anexando categorias novas ao final.
- R5: WHEN `reordenar-categoria` não estiver configurado no `~/.config/PhoneBox/config.json`, the system shall reportar `WARN` no `doctor` sem falhar os checks obrigatórios existentes.

## Implementation Notes

- Implementado fim a fim conforme plano e revisado com lente `quick`: todos os 5 achados (reload fresco de `category_order` sob `state.lock`, preservação de categorias dormentes em `config.json`, limpeza de `pendingOrder` em rollback via `generated_at_ms`, `lostpointercapture` e guarda `groupMode === 'list'`) foram corrigidos e cobertos por testes (`14/14` em `tests/test_widget.mjs`, `172/172` em `pytest`).

## Plan Change Log

## Review Triage Log

### Pass 1 (`quick`) — counts: high=0, medium=3, low=2, false=0, maybe-false=0
| Finding | Verdict | Route | Evidence |
|---|---|---|---|
| `sync.py` / `action.py` usam `config.category_order` obsoleto após I/O lento em vez de reler `config.json` sob `store.locked()` | `medium` | `patch` | Confirmado em `sync.py:104` e `action.py:451`; se `reorder` rodar durante fetch/complete, push subsequente sobrescreve `category_order` no widget. |
| `widget/*.html` `handlePush` não limpa `pendingOrder` em rollback (`incomingKey === prevServerKey`) e pode limpar cedo em 2 arrastes seguidos | `medium` | `patch` | Confirmado em `widget_azure.html:963-973`; rollback de R4 mantém `category_order` igual e fica ignorado por 15 s. |
| `action.py` sobrescreve `category_order.<source>` só com categorias visíveis, apagando categorias temporariamente vazias | `medium` | `patch` | Confirmado em `action.py:242-252`; categorias sem tarefas ativas no momento são removidas do `config.json`. |
| `widget/*.html` não escuta `lostpointercapture` no `dragHandle`, podendo prender `dragState` em gestos do sistema | `low` | `patch` | Confirmado em `widget_azure.html:910-938`; correção direta de 1 linha (`lostpointercapture` -> `finishDrag(false)`). |
| `resolve_category_labels` assume modo `list`, divergindo se usuário configurar manualmente `groupBy: 'type'` | `low` | `patch` | Confirmado em `payload.py:62-72` vs `widget/*.html:544-552`; restringir renderização do handle `⋮⋮` a `groupMode === 'list'` evita desalinhamento com 1 condição. |

## Design Notes

- **Codificação numérica do shortcut:** `code = sourceCode * 10000 + fromIdx * 100 + toIdx`, com `sourceCode ∈ {0: 'all', 1: 'azure', 2: 'google'}` e `fromIdx, toIdx ∈ 0..99`. Cabe em `0..29999` (dentro do limite `0..999999` já padrão dos shortcuts).
- **Resolução de `config.json` sob lock:** `save_category_order` roda dentro de `store.locked()` (`state.lock`) para serializar com `sync` e outros `action`, evitando leitura/gravação concorrente.
- **Pointer Events no widget:** `touch-action: none` aplica-se apenas a `.rt-sec-drag`; `.rt-list` mantém `touch-action: pan-y` para não atrapalhar o scroll no celular. O estado otimista `pendingOrder` é limpo assim que chega um novo push com `category_order` atualizado (ou após `OPTIMISTIC_TIMEOUT_MS`), evitando flicker enquanto o PC processa o shortcut.
- **Repetição dos 3 widgets:** manter o padrão atual (corpo idêntico nos 3 HTMLs fora de `WIDGET_CONFIG`), já validado por `tests/test_widget.mjs`.

## Verification

**Commands:**
- `node --test tests/test_widget.mjs` -- expected: todos os testes dos 3 widgets passando (incluindo consistência entre variantes e drag-and-drop Pointer Events).
- `uv run --extra dev pytest` -- expected: toda a suíte Python passando sem regressões.
