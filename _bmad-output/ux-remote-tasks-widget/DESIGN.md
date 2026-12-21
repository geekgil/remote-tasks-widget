---
name: "Remote Tasks Widget (PhoneBox Dark)"
description: "Tokens visuais dark-first para o widget Custom HTML do Remote Tasks Widget no PhoneBox, otimizados para leitura a 60–90 cm em smartphone Android de mesa."
colors:
  surface-bg: "#06080b"
  surface-card: "#11151b"
  surface-row: "#161b22"
  surface-row-hover: "#1e2530"
  surface-banner-warn: "#2a1f0b"
  surface-banner-error: "#2a1114"
  border-subtle: "#262d38"
  border-strong: "#394455"
  border-warn: "#8a5a10"
  border-error: "#7f2323"
  text-primary: "#eef2f6"
  text-secondary: "#a3aec0"
  text-muted: "#748094"
  text-on-accent: "#06080b"
  source-azure: "#60a5fa"
  source-azure-bg: "#10243d"
  source-azure-border: "#254b7a"
  source-google: "#2dd4bf"
  source-google-bg: "#0b2926"
  source-google-border: "#185e55"
  status-ok: "#22c55e"
  status-warn: "#f59e0b"
  status-error: "#ef4444"
  status-optimistic: "#22c55e"
  focus-ring: "#60a5fa"
typography:
  header-title:
    fontFamily: "Roboto, \"Segoe UI\", system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: "600"
    lineHeight: "1.2"
    letterSpacing: "0.02em"
  header-meta:
    fontFamily: "Roboto, \"Segoe UI\", system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: "500"
    lineHeight: "1.2"
    letterSpacing: "0.01em"
  task-title:
    fontFamily: "Roboto, \"Segoe UI\", system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: "500"
    lineHeight: "1.3"
    letterSpacing: "0"
  task-subtitle:
    fontFamily: "Roboto, \"Segoe UI\", system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: "400"
    lineHeight: "1.25"
    letterSpacing: "0.01em"
  badge-source:
    fontFamily: "Roboto, \"Segoe UI\", system-ui, sans-serif"
    fontSize: "11px"
    fontWeight: "700"
    lineHeight: "1.1"
    letterSpacing: "0.04em"
  banner-text:
    fontFamily: "Roboto, \"Segoe UI\", system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: "500"
    lineHeight: "1.3"
    letterSpacing: "0"
  state-title:
    fontFamily: "Roboto, \"Segoe UI\", system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: "600"
    lineHeight: "1.3"
    letterSpacing: "0"
rounded:
  sm: "6px"
  md: "10px"
  lg: "12px"
  full: "9999px"
spacing:
  "1": "4px"
  "2": "8px"
  "3": "12px"
  "4": "16px"
  row-gap: "6px"
  container-pad: "10px"
  touch-min: "44px"
  row-min-h: "52px"
components:
  widget-shell:
    background: "transparent"
    color: "{colors.text-primary}"
    padding: "{spacing.container-pad}"
    gap: "{spacing.2}"
  header-bar:
    textColor: "{colors.text-secondary}"
    countColor: "{colors.text-primary}"
    borderBottom: "{colors.border-subtle}"
    minHeight: "28px"
  section-header:
    height: "24px"
    textColor: "{colors.text-secondary}"
    countColor: "{colors.text-muted}"
    background: "rgba(255,255,255,0.03)"
    borderBottom: "{colors.border-subtle}"
  task-row:
    background: "{colors.surface-row}"
    activeBackground: "{colors.surface-row-hover}"
    border: "{colors.border-subtle}"
    radius: "{rounded.md}"
    minHeight: "{spacing.row-min-h}"
    paddingY: "{spacing.2}"
    paddingX: "{spacing.2}"
  check-button:
    hitArea: "{spacing.touch-min}"
    boxSize: "22px"
    radius: "{rounded.sm}"
    border: "{colors.border-strong}"
    checkedBackground: "{colors.status-optimistic}"
    checkedIconColor: "{colors.text-on-accent}"
  badge-azure:
    background: "{colors.source-azure-bg}"
    border: "{colors.source-azure-border}"
    color: "{colors.source-azure}"
    radius: "{rounded.sm}"
  badge-google:
    background: "{colors.source-google-bg}"
    border: "{colors.source-google-border}"
    color: "{colors.source-google}"
    radius: "{rounded.sm}"
  status-banner-warn:
    background: "{colors.surface-banner-warn}"
    border: "{colors.border-warn}"
    color: "{colors.status-warn}"
    radius: "{rounded.sm}"
  status-banner-error:
    background: "{colors.surface-banner-error}"
    border: "{colors.border-error}"
    color: "{colors.status-error}"
    radius: "{rounded.sm}"
status: final
created: "2026-12-21"
updated: "2026-12-21"
---

# Remote Tasks Widget — DESIGN.md

> **Nota de herança:** Os tokens acima derivam diretamente da paleta dark-first do PhoneBox (`android/app/src/main/assets/www/style.css`: `--bg: #06080b`, `--text: #eef2f6`, `--muted: #8a94a3`, `--ok: #22c55e`, `--warn: #f59e0b`, `--err: #ef4444`, `--up: #60a5fa`, `--cpu: #2dd4bf`), traduzidos em cores sólidas opacas nos tokens YAML e aplicáveis em `rgba()` translúcido no CSS do widget para suportar tanto `transparent: false` quanto `transparent: true` (`.w-html.bare-html`). `[ASSUMPTION: UX-PRE-1]`

## Brand & Style

Interface utilitária de **painel de mesa silencioso**: escura, de alto contraste, zero ornamentação desnecessária e foco imediato na próxima ação. O widget deve parecer nativo ao lado dos gráficos de CPU/RAM do PhoneBox, sem competir com o monitor principal nem piscar para chamar atenção.

## Colors

- **Superfícies:** `{colors.surface-bg}` é a base de referência do tema padrão do PhoneBox; dentro do iframe, o root usa fundo `transparent` para respeitar a opção `transparent` do catálogo do widget (`false` usa o card do host; `true` deixa flutuar sobre o papel de parede). As linhas usam `{colors.surface-row}` (no CSS real, `rgba(255,255,255,0.045)`) e mudam para `{colors.surface-row-hover}` no toque ativo.
- **Identidade de fonte:** Azure DevOps usa `{colors.source-azure}` (azul celeste, remetendo ao trabalho técnico/Microsoft) e Google Tarefas usa `{colors.source-google}` (verde-água/teal, distinto mesmo em brilho reduzido). Nunca misturar as duas cores sem rótulo textual (`AZ` / `GT` ou `Azure` / `Google`).
- **Semântica de estado:** `{colors.status-ok}` confirma conclusão otimista e fontes saudáveis; `{colors.status-warn}` sinaliza dado obsoleto (`stale`) ou alerta recuperável; `{colors.status-error}` indica falha de fonte ou `auth_expired`.
- **Legibilidade:** `{colors.text-primary}` sobre `{colors.surface-row}` mantém contraste elevado (> 12:1) para leitura rápida a ~60–90 cm; `{colors.text-secondary}` e `{colors.text-muted}` ficam reservados a metadados, subtítulos e idade do sync.

## Typography

- Família herdada do `HTML_PRELUDE` do PhoneBox (`Roboto, "Segoe UI", system-ui, sans-serif`) com `font-variant-numeric: tabular-nums` no contador e na idade do último sync para evitar saltos horizontais.
- Títulos de tarefa em `15px` (`{typography.task-title.fontSize}`) — acima do `13px` do checklist nativo do PhoneBox (`.cl-i`) — para leitura confortável à distância de mesa.
- Subtítulos e metadados nunca descem abaixo de `11px`–`12px`. Em cartões muito estreitos (`minW: 1` ou `< 240px`), o título pode quebrar em até 2 linhas (`-webkit-line-clamp: 2`) em vez de encolher a fonte.

## Layout & Spacing

- Root em flex coluna (`height: 100%; display: flex; flex-direction: column; overflow: hidden`) para manter o cabeçalho fixo.
- Container da lista (`.rt-list`) recebe explicitamente `flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior-y: contain;` — sobrescrevendo o `overflow: hidden` imposto pelo `HTML_PRELUDE` do PhoneBox.
- Padding compacto (`{spacing.container-pad}`) e `gap: {spacing.row-gap}` maximizam tarefas visíveis em **paisagem (landscape)** (~360–412 dp de altura lógica no Redmi Note 10S e Motorola Edge 60 Pro; espaço amplo para 2 cards lado a lado no Galaxy Tab S6 Lite), mantendo alvos de toque de `{spacing.touch-min}` (`44px`) e cabeçalhos de seção colapsáveis compactos (`24–26px`).
- **Regra inquebrável de layout:** a coluna do checkbox tem `flex: 0 0 44px; min-width: 44px;` e a coluna de texto tem `flex: 1; min-width: 0; overflow: hidden;`. O texto trunca com reticências; o botão de concluir **nunca** encolhe nem sai da tela.

## Elevation & Depth

Hierarquia totalmente tonal (sem `box-shadow` pesado nem glow): camadas se separam por opacidade de fundo e borda hairline de `1px` em `{colors.border-subtle}`. No modo `transparent: true`, as linhas ganham uma leve borda e contraste tonal suficiente para permanecerem clicáveis sobre o fundo do dashboard.

## Shapes

- Linhas de tarefa: `{rounded.md}` (`10px`), próximo ao raio do `.cl-i` (`9px`) e dos cards quiet do PhoneBox.
- Badges e banners: `{rounded.sm}` (`6px`).
- Caixa visual do checkbox: `{rounded.sm}` (`6px`, `22×22px` centralizados dentro da área de toque de `44×44px`).
- Indicadores de saúde (pontos de fonte) e spinner mínimo: `{rounded.full}`.

## Components

- **`header-bar`:** barra única discreta com label `Tarefas`, contador tabular, mini-dots das fontes (Azure / Google) e idade relativa (`há 1 min`, `obsoleto`).
- **`task-row`:** cartão horizontal de 2 zonas interativas independentes — botão checkbox (`concluir-tarefa`, `44×44px`) aprovado à **esquerda** (`UX-OQ-4`) e corpo clicável (`abrir-tarefa`) à direita.
- **`section-header`:** botão compacto (`24–26px`, uppercase, `tabular-nums`) exibindo chevron (`▾`/`▸`), nome do grupo/lista e contagem (ex.: `ESTUDOS (2)`), colapsável ao toque para poupar altura em landscape (`UX-OQ-2`).
- **`badge-azure` / `badge-google`:** pílula compacta com texto curto (`AZ` / `GT` em largura compacta; `Azure` / `Google` acima de `300px`) e cor distinta.
- **`status-banner`:** faixa compacta acima da lista para falha parcial (`auth_expired`, `error`), `stale` ou erro total com cache, com ícone simples Unicode/CSS e mensagem curta higienizada (uma linha).
- **`footer-truncated`:** rodapé discreto ao final da lista quando `truncated: true` (`"+N tarefas omitidas"`).

## Do's and Don'ts

- **Faça:** usar apenas `document.createElement`, `textContent` e `addEventListener`.
- **Faça:** manter o botão de concluir sempre visível (`>= 44×44px`) com área clicável isolada da ação de abrir.
- **Faça:** usar cores + rótulo de texto nos badges de origem (`AZ`/`GT`) e nos banners de erro.
- **Não faça:** incluir `<!DOCTYPE html>`, `<html>` ou `<head>` no fragmento `widget_tasks.html`.
- **Não faça:** usar `innerHTML`, `onclick` inline, `font-size < 11px` ou animações pulsantes contínuas em tela de mesa.
- **Não faça:** depender de `box-shadow` ou fundo opaco obrigatório que quebre o modo `transparent: true` do PhoneBox.
