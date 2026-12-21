---
name: "Remote Tasks Widget"
status: final
sources:
  - "../research/phonebox-integracao.md"
  - "../brief-remote-tasks-widget/brief-remote-tasks-widget.md"
  - "../prd-remote-tasks-widget/prd-remote-tasks-widget.md"
updated: "2026-12-21"
---

# Remote Tasks Widget — EXPERIENCE.md

> **Precedência:** Este documento é o contrato comportamental da UI para o épico **E02** (`widget_tasks.html`). Em caso de conflito com o mockup visual, `EXPERIENCE.md` vence. Tokens visuais vivem em [DESIGN.md](./DESIGN.md).
> **Base factual:** Contrato do PhoneBox verificado no commit `e6f2840675cca0c13f72362a6fc8cea1b89706ad` ([phonebox-integracao.md](../research/phonebox-integracao.md#L10-L12)).

## Fundamento e superfícies

Superfície: widget **Custom HTML** (`type: "html"`, aceita múltiplas instâncias independentes!) sempre em **paisagem (landscape)** no **Galaxy Tab S6 Lite** (ideal para 2 cards lado a lado: ADO + Google), **Redmi Note 10S** e **Motorola Edge 60 Pro** (~360–412 dp de altura lógica em landscape, leitura a ~60–90 cm).

### Configuração por instância (`WIDGET_CONFIG`)

No topo do `<script>` do widget, um único objeto controla a visualização sem duplicar backend nem chaves de push:
- `source`: `"all" | "azure" | "google"` (variantes prontas: `widget_tasks.html`, `widget_azure.html`, `widget_google.html`).
- `groupBy`: `"auto" | "list" | "type" | "none"` (`"auto"` agrupa por lista no Google e não agrupa no unificado/Azure quando desnecessário).
- `title`: `"auto"` (resolve para `"Tarefas"`, `"Azure DevOps"` ou `"Google Tarefas"`) ou string personalizada.
- **Banners filtrados:** erros/alertas de `sources.azure` só aparecem em instâncias que incluem `azure`, e `sources.google` só em instâncias que incluem `google`.

| Superfície / Opção real do PhoneBox | Valor / Comportamento | Regra de UX |
|---|---|---|
| `html` (textarea) | Fragmento HTML (`<style>`, markup, `<script>`) | Não incluir `<!DOCTYPE html>`, `<html>` ou `<head>` (`HTML_PRELUDE` já os injeta). |
| `url` (text) | Vazio | Modo local via `srcdoc` (`sandbox="allow-scripts"`, `referrerpolicy="no-referrer"`). |
| `transparent` (bool) | `false` (padrão) ou `true` | Root usa `background: transparent`; linhas têm fundo e borda próprios em `DESIGN.md`. |
| `swipe` (bool) | `false` (padrão) ou `true` | Lista usa `touch-action: pan-y` por padrão para evitar troca acidental de página ao rolar; se o usuário quiser swipe horizontal com `swipe: true`, usar `touch-action: pan-x pan-y` *(ver `pc.js:42`)*. `[ASSUMPTION: UX-PRE-2]` |
| `spectrum` (bool) | `false` | Não utilizado. |
| Opção *Push key* (`key`) | **Não existe** no widget `type: "html"` | Ler a chave `minhas_tarefas` diretamente na constante JS `PUSH_KEY` no topo do script. |

**Sobrescrita obrigatória de scroll:** `HTML_PRELUDE` injeta `html,body{...overflow:hidden}` (`widgets/pc.js:30`). O CSS do widget deve definir `.rt-root { display: flex; flex-direction: column; height: 100%; overflow: hidden; }` e `.rt-list { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior-y: contain; -webkit-overflow-scrolling: touch; }`.

→ Referência visual interativa: [mockups/widget-states-preview.html](./mockups/widget-states-preview.html) (demonstra todos os estados, `transparent`, largura compacta e simulação da fila `VALUE_GAP`).

## Anatomia da linha e hierarquia

A visualização prioriza **ler a tarefa em 1 segundo** e **tocar no alvo certo sem erro** à distância de mesa:

1. **Cabeçalho fixo (`header-bar`, ~28 px):**
   - Esquerda: `Tarefas` + contador numérico em `tabular-nums` (ex.: `6`) + dois mini-indicadores de saúde das fontes (`AZ`, `GT` com ponto verde/âmbar/vermelho).
   - Direita: idade relativa do último snapshot (`agora`, `há 1 min`, `há 8 min`).
   - Cálculo da idade: `refAt = Math.min(entry.at || Infinity, parsedGeneratedAtMs || Infinity)`. Recálculo leve a cada `30 s` (`NFR-5` — nunca polling `< 30 s`).
2. **Zona de banners (0 a 2 faixas compactas):** exibida apenas em `stale`, `error`, `auth_expired` ou erro de ação otimista sem confirmação.
3. **Lista rolável (`.rt-list`):**
   - **Cabeçalhos de seção colapsáveis (`UX-OQ-2` Opção 2):** quando `groupBy` estiver ativo (`list` ou `type`, e em `auto` para `source: "google"`), cada grupo exibe um cabeçalho `<button type="button">` compacto (`24–26 px` de altura, ex.: `▾ ESTUDOS (2)`, `▸ PESSOAL (4)`). Tocar no cabeçalho recolhe/expande as tarefas daquele grupo para economizar altura em telas landscape (~360–412 dp).
   - **Checkbox aprovado à esquerda (`UX-OQ-4`):** checkbox **à esquerda** com `44×44 px` de área de toque e borda sutil separando do corpo (padrão visual de checklist nativo do PhoneBox em `style.css:1481`), com `flex: 0 0 44px; min-width: 44px;` e `margin-right` separando a zona clicável do corpo (`abrir-tarefa`). Ele **nunca** é truncado, espremido ou ocultado em nenhuma largura.
   - **Corpo da tarefa (`flex: 1; min-width: 0;`):**
     - Linha 1: título da tarefa (`15px`, peso `500`, máx. 2 linhas com `line-clamp: 2`).
     - Linha 2: badge de origem (`AZ`/`Azure` ou `GT`/`Google`) + subtítulo contextual (estado no Azure DevOps ou nome da lista no Google, máx. 1 linha truncada com `ellipsis`).
4. **Rodapé opcional (`footer-truncated`):** exibido somente quando `data.truncated === true` (ex.: `+12 tarefas omitidas`).

## Contratos de interação e fila de ações

### Eventos `window.phonebox`
- O widget deve registrar `window.phonebox.on('push', handlePush)` (nunca `phonebox:data`).
- Na inicialização, o widget deve ler `window.phonebox.data && window.phonebox.data.push` e invocar `handlePush` caso já exista entrada.
- Desempacotamento defensivo do envelope: `const entry = pushMap && pushMap[PUSH_KEY]; const payload = entry && entry.data;`. Se `entry` ou `payload` for inválido, o widget não deve lançar exceção.

### Proteção contra `VALUE_GAP = 300 ms` e `ValueRateGate.PerSecond = 4`
No `HTML_PRELUDE` (`widgets/pc.js:34-36`), duas chamadas seguidas a `phonebox.run(id, value)` em menos de `300 ms` **sobrescrevem `q.v`**, descartando silenciosamente o primeiro valor. Além disso, o servidor limita `4` chamadas/s por `id` (`ValueRateGate.PerSecond = 4`).

Portanto, o widget deve implementar:
- **Fila FIFO por shortcut ID com espaçamento de `350 ms`:** quando Gil tocar em concluir `seq_id=42` e logo depois `seq_id=43`, o widget enfileira `[42, 43]`, envia `42` imediatamente, aguarda `350 ms` e então envia `43`. Nenhum toque válido é descartado.
- **Trava otimista por `seq_id` (`15 s`):** enquanto `seq_id` estiver no mapa `pendingDone`, novos toques no checkbox desse item são ignorados e o corpo da tarefa não dispara `abrir-tarefa`.
- **Anti-duplo toque em `abrir-tarefa` (`600 ms`):** ignora toques repetidos no mesmo `seq_id` em menos de `600 ms` para evitar abrir abas duplicadas no desktop.
- **Validação numérica (`INV-4`):** o widget só chama `phonebox.run(id, seqId)` se `Number.isInteger(seqId) && seqId >= 0 && seqId <= 999999`.

## Fluxos principais

### Fluxo 1 — Abrir tarefa no desktop (`UJ-1`)
1. Gil olha o painel de mesa e identifica uma tarefa pendente pelo título e badge (`AZ` ou `GT`).
2. Gil toca no corpo da tarefa (fora da caixa de toque `44×44 px` do checkbox).
3. O widget aplica feedback visual imediato de toque (`active` por ~180 ms) e verifica trava de `600 ms`.
4. O widget envia `window.phonebox.run('abrir-tarefa', item.seq_id)` pela fila (`350 ms`).
5. **Clímax:** o desktop abre a URL `https://` da tarefa no navegador padrão.
- **Falha:** se o `seq_id` não for inteiro válido ou o PhoneBox Agent estiver inacessível, o PhoneBox exibe o toast nativo `panel.pcNoAnswer` e o `task_action.py` grava o motivo em `action.log`.

### Fluxo 2 — Concluir tarefa com feedback otimista (`UJ-2`)
1. Gil toca no botão checkbox (`44×44 px`) de uma tarefa (ex.: `seq_id = 42`).
2. O widget marca `42` imediatamente como `completing`: checkbox preenchido em verde com `✓`, texto riscado e opacidade `0.55`, área de toque desabilitada.
3. O widget coloca `42` na fila FIFO de `concluir-tarefa` e chama `window.phonebox.run('concluir-tarefa', 42)`.
4. O `task_action.py` conclui a tarefa na origem, grava *tombstone* e aciona `sync_tasks.py`.
5. **Clímax:** em até `15 s`, chega novo evento `push` sem o `seq_id = 42`; o widget remove o item da lista e decrementa o contador do cabeçalho.
- **Falha / timeout:** se `15 s` se passarem e o `seq_id = 42` ainda constar no payload (ou se um erro de fonte impedir o sync), o widget reverte o visual de `completing`, reabilita o checkbox e exibe o banner temporário `"Não confirmou a conclusão — verifique o PC ou tente novamente."` (`FR-22`).

### Fluxo 3 — Sobreviver a falha parcial (`UJ-3`)
1. O `token.json` do Google Tarefas expira (`auth_expired`), mas o Azure DevOps responde `ok`.
2. O `sync_tasks.py` mantém o último snapshot válido do Google e envia `sources.google.status = "auth_expired"` (`FR-8`).
3. O widget mantém todas as tarefas visíveis (Azure atualizadas + Google em cache identificáveis pelo ponto âmbar/vermelho) e exibe um banner compacto acima da lista: `"Google: sessão expirada — exibindo cache. Renove o login no PC."`.
4. **Clímax:** Gil continua abrindo e concluindo tarefas do Azure DevOps normalmente sem interrupção.

## Estados e microcopy

Todas as strings abaixo são inseridas exclusivamente via `textContent`.

| Estado | Condição de disparo | Tratamento visual | Microcopy exata (pt-BR) |
|---|---|---|---|
| **Carregando inicial** | Nenhum `push` recebido ainda (`entry === undefined`) | Skeleton discreto de 3 linhas estáticas (sem shimmer pesado) + cabeçalho neutro | Cabeçalho: `Tarefas` · `—` / Corpo: `Aguardando primeira sincronização…` |
| **Vazio (`Tudo em dia`)** | Push recebido, `items.length === 0`, fontes `ok` ou `disabled` | Ícone de check circular verde (`36px`) centralizado e texto curto | Título: `Tudo em dia` / Subtítulo: `Nenhuma tarefa pendente nas fontes ativas.` |
| **Lista populada** | `items.length > 0` | Cabeçalho fixo com contador + lista rolável suave (`overflow-y: auto`) | Cabeçalho: `Tarefas` · `{N}` · `{idade}` |
| **Concluindo (otimista)** | Toque no checkbox de `seq_id` | Checkbox verde com `✓`, título riscado e opacidade `0.55`, bloqueado por `15 s` | `aria-label` muda para `Concluindo: {title}` |
| **Timeout otimista** | Passaram `15 s` e `seq_id` continua no payload | Reverte visual para ativo e mostra faixa âmbar dispensável ao tocar | `Sem confirmação para concluir — tente novamente.` |
| **Falha parcial — `auth_expired`** | `sources.<f>.status === "auth_expired"` | Banner vermelho suave acima da lista; mantém fonte saudável e cache visíveis | `Azure: login expirado. Rode az login no PC.` / `Google: token expirado. Renove o OAuth no PC.` |
| **Falha parcial — `error`** | `sources.<f>.status === "error"` | Banner vermelho/âmbar compacto acima da lista com `error_summary` truncado | `{Fonte}: falha ao sincronizar ({resumo}).` |
| **Dado obsoleto (`stale`)** | `Date.now() - refAt > 3 * sync_interval_s * 1000` ou `entry.expiresAt <= Date.now()` | Rótulo de idade em âmbar + banner compacto de obsolescência | Cabeçalho: `há {tempo} · antigo` / Banner: `Dados podem estar desatualizados.` |
| **Erro total sem itens** | `items.length === 0` e ambas as fontes em `error`/`auth_expired` | Estado central em âmbar/vermelho com instrução clara (não mostrar "Tudo em dia"!) | Título: `Sem conexão com as fontes` / Subtítulo: `Verifique o sync e os logs no PC.` |
| **Lista truncada** | `payload.truncated === true` | Rodapé discreto no final da lista rolável | `+{omitted_count} tarefas omitidas` *(ou `+1 tarefa omitida`)* |
| **Badge de origem** | Por item em `items` | Pílula colorida + texto distinto (nunca só cor) | Compacto (`< 300px`): `AZ` / `GT` · Amplo (`>= 300px`): `Azure` / `Google` |
| **Subtítulo fallback** | `subtitle` vazio | Exibe apenas `list_name` ou texto curto da origem | `Trabalho` (Azure) / `Pessoal` (Google) |
| **Idade do sync** | Recalculada a cada `30 s` | `tabular-nums`, discreta à direita | `< 60 s`: `agora` · `1–59 min`: `há {m} min` · `>= 60 min`: `há {h} h` |

## Regras de segurança e acessibilidade básica

- **Zero XSS (`INV-2`, `FR-21`):** criar todos os nós com `document.createElement`, preencher textos exclusivamente com `textContent` e ligar eventos com `addEventListener`. Proibir `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` e `onclick` inline.
- **Zero vazamento de credencial (`INV-1`):** o widget não exibe nem lê tokens, cookies ou comandos de shell.
- **Nunca esconder ação principal:** o botão checkbox (`44×44 px`) mantém `flex-shrink: 0` em todas as resoluções e comprimentos de título (incluindo títulos hostis sem espaços com 120 caracteres via `overflow-wrap: anywhere`).
- **Acessibilidade básica pragmática:** cada botão checkbox é `<button type="button">` com `aria-label="Concluir: {title}"` e `aria-pressed`; o corpo é `<button type="button">` com `aria-label="Abrir no PC: {title}"`; estados de banner usam `role="status"`. Foco visível (`:focus-visible`) usa borda de `2px` em `{colors.focus-ring}` (`DESIGN.md`). `[ASSUMPTION: UX-PRE-4]`
- **Regra de movimento:** transições curtas (`<= 150 ms`) apenas em cor/opacidade de toque; respeitar `prefers-reduced-motion: reduce`.

## Restrições de payload e truncamento

O widget deve renderizar com segurança mesmo com valores extremos:
- `items`: até `50` itens por padrão (`FR-7`).
- `title`: truncado na origem em `120` caracteres; na UI usa `line-clamp: 2` + `overflow-wrap: anywhere`.
- `subtitle`: truncado na origem em `80` caracteres; na UI usa `white-space: nowrap; text-overflow: ellipsis;`.
- `error_summary`: truncado em `90` caracteres na UI para manter o banner em no máximo 2 linhas em telas compactas.
