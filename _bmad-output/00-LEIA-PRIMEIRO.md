# 00 — Leia Primeiro (Concepção `remote-tasks-widget`)

Bem-vindo de volta do almoço, Gil! ☕  
Enquanto você estava fora, o repositório público foi configurado, o **BMAD Method v7.2.1** e o **Ponytail 5.4.0** foram instalados, o código-fonte real do **PhoneBox** foi auditado e todas as fases de concepção rodaram em modo autônomo (`headless`).

> **Status geral:** Concepção completa em `draft` / `partial` (aguardando apenas sua validação rápida das premissas e perguntas em aberto abaixo antes de começar a codificar a Story `1.1`).

---

## 1. Solução Proposta em Poucas Linhas

O **Remote Tasks Widget** é uma ponte local-first de três camadas para Linux que unifica suas tarefas do **Azure DevOps** (trabalho) e do **Google Tarefas** (pessoal) em um único widget **Custom HTML** no desk panel do **PhoneBox**, sem expor credenciais no WebView do celular:

1. **Coletor (`sync.py`, via `systemd --user` timer a cada 2 min):** busca Azure DevOps (`az boards` CLI) e Google Tarefas (`google-auth` + REST `urllib.request`, sem `google-auth-httplib2`), isola falhas por fonte, persiste o mapa de IDs inteiros monotônicos (`seq_id` `0..999999`, *tombstone* 24 h) em `~/.local/state/phonebox-tasks/state.json` (`0600`, `flock` + escrita atômica) e envia até `48 KiB` via `POST http://127.0.0.1:8765/api/push/minhas_tarefas`.
2. **Widget Custom HTML (`widget_tasks.html`):** fragmento HTML dark-first sem `<!DOCTYPE html>`, com `overflow-y: auto`, `touch-action: pan-y`, leitura segura do envelope `{ data, at, expiresAt }` via `window.phonebox.on('push', fn)`, renderização 100% livre de XSS (`createElement` + `textContent` + `addEventListener`), alvos de toque de `44×44 px` e fila FIFO cliente de `350 ms` contra descarte de toques rápidos.
3. **Executor de Ações (`action.py`, via shortcuts `abrir-tarefa` / `concluir-tarefa`):** recebe apenas o inteiro validado `{value}` sem shell (`UseShellExecute = false`), valida URL `https://` contra allowlist antes de chamar `xdg-open`, conclui a tarefa na origem correta, grava *tombstone*, atualiza `action.log` sanitizado e dispara re-sync imediato.

---

## 2. Mapa dos Artefatos Produzidos

| Ordem | Fase | Artefato Principal | Companheiros / Visualização |
| --- | --- | --- | --- |
| 0 | **Plano Original** | [plano-remote-tasks-widget.md](../plano-remote-tasks-widget.md) | — |
| 1 | **Pesquisa PhoneBox** | [phonebox-integracao.md](research/phonebox-integracao.md) | Commit PhoneBox analisado: `e6f28406` |
| 2 | **Product Brief (Mary)** | [brief-remote-tasks-widget.md](brief-remote-tasks-widget/brief-remote-tasks-widget.md) | [brief-remote-tasks-widget.html](brief-remote-tasks-widget/brief-remote-tasks-widget.html) |
| 3 | **PRD (John)** | [prd-remote-tasks-widget.md](prd-remote-tasks-widget/prd-remote-tasks-widget.md) | [prd-remote-tasks-widget.html](prd-remote-tasks-widget/prd-remote-tasks-widget.html) |
| 4 | **UX Quick Spec (Sally)** | [ux-remote-tasks-widget.md](ux-remote-tasks-widget/ux-remote-tasks-widget.md) | [EXPERIENCE.md](ux-remote-tasks-widget/EXPERIENCE.md) · [DESIGN.md](ux-remote-tasks-widget/DESIGN.md) · [Mockup interativo](ux-remote-tasks-widget/mockups/widget-states-preview.html) |
| 5 | **Arquitetura (Winston)** | [arch-remote-tasks-widget.md](arch-remote-tasks-widget/arch-remote-tasks-widget.md) | 9 ADRs (`AD-1`..`AD-9`) |
| 6 | **Iniciativa, Épicos & Stories (Sofia)** | [initiative-remote-tasks-widget.md](initiative-remote-tasks-widget/initiative-remote-tasks-widget.md) | 4 épicos · 16 stories refinadas (`trace clean: True`) |

### Épicos no Ticket Store Local

- **E01 — Coletor e Estado** (`5` stories, `1.1`..`1.5`): [epic-coletor-estado.md](initiative-remote-tasks-widget/tickets/epic-coletor-estado/epic-coletor-estado.md) — **Story `1.1` pronta para iniciar imediatamente (`ready_to_start`)**.
- **E02 — Widget Custom HTML** (`4` stories, `2.1`..`2.4`): [epic-widget-html.md](initiative-remote-tasks-widget/tickets/epic-widget-html/epic-widget-html.md)
- **E03 — Executor de Ações** (`4` stories, `3.1`..`3.4`): [epic-executor-acoes.md](initiative-remote-tasks-widget/tickets/epic-executor-acoes/epic-executor-acoes.md)
- **E04 — Setup, CLI e Docs** (`3` stories, `4.1`..`4.3`): [epic-setup-docs.md](initiative-remote-tasks-widget/tickets/epic-setup-docs/epic-setup-docs.md)

---

## 3. Descobertas Críticas no Código Real do PhoneBox (`e6f28406`)

Auditar `.research/phonebox` antes de planejar evitou **4 bugs bloqueadores** e vários problemas de UX/segurança que estavam no plano original:

| Aspecto | O plano original dizia | O código real do PhoneBox diz | Como a arquitetura resolveu |
| --- | --- | --- | --- |
| **Evento de atualização JS** | `window.addEventListener("phonebox:data", ...)` | **Não existe.** A API real é `window.phonebox.on('push', fn)`. | `AD-1` / E02: usar `window.phonebox.on('push', fn)` + leitura inicial defensiva. |
| **Shape de `data.push.<key>`** | Lê `data.items` direto | Cada chave é um envelope `{ data, at, expiresAt }`; `data.items` daria `undefined`. | `AD-1` / E02: desembrulhar `entry.data.items` e usar `entry.at` para idade do sync. |
| **IDs de shortcut com `_`** | `abrir_tarefa` e `concluir_tarefa` via UI web | `Slug()` reescreve `_` para `-` (`abrir-tarefa`, `concluir-tarefa`), e `Id` é somente leitura na UI. | `AD-2` / E04: usar hífens e configurar via `config.json` (ou copiar o ID gerado). |
| **Campo `cmd` vs `args`** | Linha inteira em `cmd` (`python3 script.py open {value}`) | `cmd` e `args` são **separados** e rodam **sem shell** (`UseShellExecute = false`). | `AD-2`: `cmd: "python3"` (ou path absoluto do venv) e `args: "... open {value}"`. |
| **Opção *Push key* no widget** | Configurar *Push key* no widget Custom HTML | Widget `type: "html"` **não tem** opção `key` (só o widget `push`). | `AD-3`: constante `PUSH_KEY = "minhas_tarefas"` diretamente no JS. |
| **Scroll (`HTML_PRELUDE`)** | HTML completo (`<!DOCTYPE html>`) sem `overflow-y` | `HTML_PRELUDE` já injeta `<!doctype html>` e `html,body{overflow:hidden}`. | `AD-3` / UX: enviar apenas fragmento HTML + `overflow-y: auto` + `touch-action: pan-y`. |
| **Toques rápidos (< 300 ms)** | Clique direto em `phonebox.run` | `VALUE_GAP = 300 ms` sobrescreve `q.v` no mesmo ID e descarta o toque anterior em outro item. | `AD-2` / UX: fila FIFO cliente de `350 ms` + trava otimista de `15 s`. |
| **Segurança / CSP** | Dizia rodar "sem acesso à rede externa" | `W.html` usa `sandbox="allow-scripts"` **sem CSP**; `innerHTML` permitiria XSS chamando `phonebox.run`. | `AD-9`: zero `innerHTML`/`onclick`; usar `createElement` + `textContent` + `addEventListener`. |
| **Estado em `/tmp`** | `/tmp/phonebox_tasks.json` com índice `0..N` | Risco de exposição em `/tmp` e *index shift* após re-sync concorrente. | `AD-4`: `~/.local/state/phonebox-tasks/state.json` (`0600`, `flock`, atômico) + `seq_id` monotônico com *tombstone* 24 h. |
| **Global JS no texto** | Texto citava `window.PhoneBox` | A global real é `window.phonebox` (minúsculo). | Padronizado em todos os documentos. |

---

## 4. Decisões, Perguntas em Aberto e Premissas Consolidadas

Responda aos itens abaixo (especialmente os **6 primeiros**) para destravar a validação real e personalizar o `config.json`:

### Perguntas em Aberto (para você decidir)

1. **`OQ-1` (Azure DevOps — antes de `1.3`/`3.2` real):** Qual é o *process template* e o estado exato de conclusão por `WorkItemType` no seu board (`Done`, `Closed`, `Resolved` ou outro)? Precisa de múltiplos projetos/organizações já na v1? *(Padrão adotado: 1 org/projeto com mapa configurável `complete_state_by_type`.)*
2. **`OQ-2` (Google Tarefas — antes de `1.4` real):** Na v1 basta a lista `@default` ou você quer puxar múltiplas listas (ex.: Compras, Pessoal, Estudos)? *(Padrão adotado: `@default`, com campo de listas extensível no `config.json`.)*
3. **`OQ-3` / `UX-OQ-1` (Escopo visual v1 vs pós-v1):** Quer data de vencimento (*due date*), prioridade ou filtros rápidos por origem (`Todas / AZ / GT`) já na v1, ou prefere começar com a fila unificada enxuta? *(Padrão adotado: fila enxuta na v1; vencimento/filtros pós-v1.)*
4. **`OQ-4` (Notificações no celular — `E03`/`3.4`):** Quer habilitar `POST /api/notify` no celular quando houver erro crítico (`auth_expired`, falha em `done`) ou ficar só com banner no widget + log local? *(Padrão adotado: `notifications.enabled = false`, gancho pronto atrás de flag.)*
5. **`OQ-5` (Ambiente PhoneBox Linux — antes de `4.3`):** Qual versão do `PhoneBox.Agent` está instalada no seu Linux e como ela inicia (`systemctl --user`, launcher desktop ou manual)?
6. **`OQ-6` (Google Cloud Console — antes de `4.3`):** Você já tem projeto com OAuth2 Desktop ativado para a Google Tasks API, ou prefere um passo a passo completo no `README.md`?
7. **`UX-OQ-3` (Grid Android):** Qual o tamanho real de grid/resolução lógica do widget no seu celular (`w:3 h:2`, `w:4 h:3`, retrato ou paisagem)? *(O mockup já inclui toggle compacto `<260px`.)*
8. **`UX-OQ-4` (Posição do checkbox):** Prefere o checkbox de concluir à **esquerda** (padrão checklist nativo do PhoneBox — default adotado) ou à **direita** (mais perto do polegar direito)?
9. **`UX-OQ-2` (Exibição de múltiplas listas Google):** Se ativar múltiplas listas na v1, prefere o nome da lista no subtítulo ou agrupamento por lista?
10. **Decisão de repositório — `LICENSE`:** O repositório público está sem arquivo `LICENSE` (o PhoneBox é MIT). Quer adicionar licença **MIT**?
11. **Decisão de processo — Ponytail sempre ligado:** O Ponytail foi instalado globalmente para uso sob demanda (`/ponytail-review`, `/ponytail-audit`), **sem** copiar o `AGENTS.md` dele para o repo. Deseja manter assim ou ativar as regras sempre ligadas depois?

> *(Nota: `OQ-7` do PRD — faixa e reciclagem de `seq_id` — já foi fechada por Winston em `AD-4`: `0..999999`, tombstone de 24 h e wrap circular seguro.)*

### Premissas Inferidas pelos Agentes (`[ASSUMPTION]`)

12. **`PRE-1`:** O principal atrito diário é alternar entre Azure DevOps (trabalho) e Google Tarefas (pessoal) no Linux.
13. **`PRE-2` / `PRD-PRE-2` / `PRE-6`:** A v1 suporta exclusivamente Linux, como repo open source simples (sem pacotes `.deb`/`.rpm` ou suporte comercial).
14. **`PRE-3`:** 2 semanas de uso contínuo é um bom horizonte para validar a utilidade pessoal do widget.
15. **`PRE-4`:** Intervalo de sync de `2 min` equilibra frescor e baixo consumo.
16. **`PRE-5`:** V1 consulta `@default` no Google e work items atribuídos a `@me` não concluídos no Azure.
17. **`PRD-PRE-1`:** Faixas de metas `OKR-1..OKR-5` refletem expectativas pessoais realistas.
18. **`PRD-PRE-3` / `ARCH-PRE-4`:** URLs abertas via `xdg-open` usam exclusivamente `https://` com allowlist padrão `dev.azure.com`, `*.visualstudio.com` e `tasks.google.com` (extensível no `config.json`).
19. **`PRD-PRE-4`:** Gancho `POST /api/notify` desligado por padrão até resposta de `OQ-4`.
20. **`PRD-PRE-5`:** Ambiente Linux possui Python >= `3.10` (nesta máquina: `Python 3.12.3`).
21. **`PRD-PRE-6` / `ARCH-PRE-3`:** Google Tasks usa `google-auth` + `google-auth-oauthlib` + REST v1 via `urllib.request` em venv via `uv` (evitando `google-api-python-client` e o depreciado `google-auth-httplib2 0.4.4`).
22. **`UX-PRE-1`:** Paleta dark-first compatível com o PhoneBox (`#06080b` / `#eef2f6`) e suporte a `transparent: false` e `true`.
23. **`UX-PRE-2` / `ARCH-PRE-1`:** `swipe: false` como padrão com `touch-action: pan-y` para evitar troca acidental de página durante scroll vertical.
24. **`UX-PRE-3`:** Checkbox isolado à esquerda com `44×44 px` (`flex: 0 0 44px`).
25. **`UX-PRE-4`:** Acessibilidade pragmática (`button`, `aria-label`, `role=status`, `:focus-visible`, `prefers-reduced-motion`).
26. **`ARCH-PRE-2`:** `credentials.json` e `token.json` com permissão permissiva geram alerta e validação/correção para `0600`.

---

## 5. Próximos Passos Recomendados (BMAD + Ponytail)

1. **Validar as perguntas `1`–`11` acima** (pode responder direto no chat, ex.: `"OQ-1: Agile/Closed para Bug, Done para PBI; OQ-2: só @default; ..."`).
2. **Ajustar tickets se necessário** com Sofia (`bmad-agent-po`) caso alguma resposta mude o escopo.
3. **Abrir o [mockup interativo](ux-remote-tasks-widget/mockups/widget-states-preview.html)** no navegador para aprovar o visual dos 8 estados.
4. **Iniciar a implementação pela Story `1.1`** ([story-configuracao-e-logging-seguro.md](initiative-remote-tasks-widget/tickets/epic-coletor-estado/tickets/story-configuracao-e-logging-seguro.md)) usando `bmad-build` (ou Amelia / `bmad-agent-dev`).
5. **Revisar cada PR/diff com o Ponytail** rodando `/ponytail-review` (ou `/ponytail-audit` ao fechar cada épico).
6. **Criar o `AGENTS.md` da repo** com `bmad-project-context` assim que o primeiro esqueleto de código (`src/`, `tests/`) estiver no lugar.
