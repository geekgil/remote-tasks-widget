# 00 — Leia Primeiro (Concepção `remote-tasks-widget`)

Bem-vindo de volta do almoço, Gil! ☕  
Enquanto você estava fora, o repositório público foi configurado, o **BMAD Method v7.2.1** e o **Ponytail 5.4.0** foram instalados, o código-fonte real do **PhoneBox** foi auditado e todas as fases de concepção rodaram em modo autônomo (`headless`).

> **Status geral:** **`final`** — todas as decisões do Gil (`OQ-1`..`OQ-6`, `UX-OQ-1`..`UX-OQ-4`), o mapeamento local (`PhoneBoxAgent 0.11.8` / `COSMIC Wayland` / `az 2.94.1`), a licença **`MITNC-1.0`** ([LICENSE](../LICENSE)) e o guia [docs/google-oauth-setup.md](../docs/google-oauth-setup.md) foram consolidados em todos os documentos e tickets (`trace clean: True`). Pronto para iniciar a implementação pela **Story `1.1`**!

---

## 1. Solução Proposta em Poucas Linhas

O **Remote Tasks Widget** é uma ponte local-first de três camadas para Linux que unifica suas tarefas do **Azure DevOps** (trabalho) e do **Google Tarefas** (pessoal) em um único widget **Custom HTML** no desk panel do **PhoneBox**, sem expor credenciais no WebView do celular:

1. **Coletor (`sync.py`, via `systemd --user` timer a cada 2 min):** busca Azure DevOps (`az boards` CLI) e Google Tarefas (`google-auth` + REST `urllib.request`, sem `google-auth-httplib2`), isola falhas por fonte, persiste o mapa de IDs inteiros monotônicos (`seq_id` `0..999999`, *tombstone* 24 h) em `~/.local/state/phonebox-tasks/state.json` (`0600`, `flock` + escrita atômica) e envia até `48 KiB` via `POST http://127.0.0.1:8765/api/push/minhas_tarefas`.
2. **Widget Custom HTML (`widget_tasks.html`, `widget_azure.html`, `widget_google.html`):** fragmento HTML dark-first sem `<!DOCTYPE html>`, com `WIDGET_CONFIG` (`source`, `groupBy`, `title`), seções compactas colapsáveis por lista (`24–26 px` para uso em paisagem), `overflow-y: auto`, `touch-action: pan-y`, leitura segura do envelope `{ data, at, expiresAt }` via `window.phonebox.on('push', fn)`, renderização 100% livre de XSS (`createElement` + `textContent` + `addEventListener`), checkbox `44×44 px` à esquerda e fila FIFO cliente de `350 ms` contra descarte de toques rápidos.
3. **Executor de Ações (`action.py`, via shortcuts `abrir-tarefa` / `concluir-tarefa`):** recebe apenas o inteiro validado `{value}` sem shell (`UseShellExecute = false`), valida URL `https://` contra allowlist antes de chamar `xdg-open`, conclui na origem correta (`"Closed"` padrão no Azure; `tasklist_id` real no Google), grava *tombstone*, atualiza `action.log` sanitizado, envia notificações vistosas (`POST /api/notify`, `enabled = true`) em falhas e dispara re-sync imediato.

---

## 2. Mapa dos Artefatos Produzidos

| Ordem | Fase | Artefato Principal | Companheiros / Visualização |
| --- | --- | --- | --- |
| 0 | **Plano Original** | [plano-remote-tasks-widget.md](../plano-remote-tasks-widget.md) | — |
| 1 | **Pesquisa PhoneBox** | [phonebox-integracao.md](research/phonebox-integracao.md) | Commit PhoneBox analisado: `e6f28406` |
| 2 | **Product Brief (Mary)** | [brief-remote-tasks-widget.md](brief-remote-tasks-widget/brief-remote-tasks-widget.md) | [brief-remote-tasks-widget.html](brief-remote-tasks-widget/brief-remote-tasks-widget.html) |
| 3 | **PRD (John)** | [prd-remote-tasks-widget.md](prd-remote-tasks-widget/prd-remote-tasks-widget.md) | [prd-remote-tasks-widget.html](prd-remote-tasks-widget/prd-remote-tasks-widget.html) |
| 4 | **UX Quick Spec (Sally)** | [ux-remote-tasks-widget.md](ux-remote-tasks-widget/ux-remote-tasks-widget.md) | [EXPERIENCE.md](ux-remote-tasks-widget/EXPERIENCE.md) · [DESIGN.md](ux-remote-tasks-widget/DESIGN.md) · [Mockup interativo](ux-remote-tasks-widget/mockups/widget-states-preview.html) |
| 5 | **Arquitetura (Winston)** | [arch-remote-tasks-widget.md](arch-remote-tasks-widget/arch-remote-tasks-widget.md) | 9 ADRs (`AD-1`..`AD-9`) · `status: final` |
| 6 | **Iniciativa, Épicos & Stories (Sofia)** | [initiative-remote-tasks-widget.md](initiative-remote-tasks-widget/initiative-remote-tasks-widget.md) | 4 épicos · 16 stories refinadas (`trace clean: True`) |
| 7 | **Setup Google Cloud OAuth2** | [google-oauth-setup.md](../docs/google-oauth-setup.md) | Alerta 7 dias (*Testing* vs *In production*) |
| 8 | **Licença** | [LICENSE](../LICENSE) | `MITNC-1.0` |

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

## 4. Decisões Fechadas do Gil (`2026-12-21`)

Todas as perguntas em aberto foram respondidas e propagadas para Brief, PRD, UX, Arquitetura, Mockup e Tickets:

| ID | Tema | Decisão final |
| --- | --- | --- |
| **`OQ-1`** | **Azure DevOps** | Organização única (`https://sua-org.visualstudio.com` ou `https://dev.azure.com/sua-org`), todos os projetos (`projects: []`, `--detect false --project ""`) ou filtro `projects: ["Meu Projeto"]`; URL por item com `urllib.parse.quote(project, safe="")`; conclusão padrão **`"Closed"`** (`complete_state_by_type` opcional); `include_work_item_types: ["Task", "Deliverable", "Bug"]`; `exclude_states: ["Closed", "Done", "Removed"]`; sempre parsear apenas `stdout`. |
| **`OQ-2` + `UX-OQ-2`** | **Google Tarefas** | Consulta `GET /tasks/v1/users/@me/lists` com `lists: ["*"]` (todas as listas por padrão); persiste `tasklist_id` e `list_title` em `state.json` (para concluir no `tasklist_id` real!); widget agrupa com cabeçalhos de seção compactos (`24–26 px`) colapsáveis ao toque. |
| **`OQ-3`** | **Múltiplas instâncias** | Confirmado no PhoneBox: `Custom HTML` não é singleton. **1 backend único** alimenta múltiplas instâncias via `WIDGET_CONFIG` (`source`, `groupBy`, `title`), com 3 variantes prontas (`widget_tasks.html`, `widget_azure.html`, `widget_google.html`). Banners filtram apenas a(s) fonte(s) da instância. `due_date`/filtros inline ficam para pós-v1. |
| **`OQ-4`** | **Notificações vistosas** | `notifications.enabled = true` por padrão via `POST /api/notify` com `{"title", "text", "level": "error", "sound": true, "vibrate": true, "wake": true, "seconds": 12}` (toast vermelho 12 s, som forçado, vibração dupla intensa, acorda tela noturna por 30 s + notas). Imediato em falhas de ação (`done`/`open`) e cooldown anti-spam de **6 h** em `auth_expired`. |
| **`OQ-5`** | **Ambiente Linux** | Mapeado localmente: `PhoneBoxAgent 0.11.8` (`~/.local/share/PhoneBox/app/PhoneBoxAgent`), `systemd --user` (`phonebox.service`, `After=graphical-session.target`), porta `8765` (`lan.enabled: true`), **COSMIC Wayland** (`WAYLAND_DISPLAY=wayland-1`, `DISPLAY=:1`, `DBUS_SESSION_BUS_ADDRESS` e `PATH` herdados), `az` CLI `2.94.1` + `azure-devops 1.0.11`. |
| **`OQ-6`** | **Google Cloud Console** | Guia completo criado em [docs/google-oauth-setup.md](../docs/google-oauth-setup.md) (incluindo dica para mudar de *Testing* para *In production*). |
| **`OQ-7`** | **Faixa `seq_id`** | Fixado em `AD-4`: `0..999999`, *tombstone* de 24 h e wrap circular pulando ativos e *tombstones* recentes. |
| **`UX-OQ-3`** | **Landscape + devices** | Uso sempre em **paisagem** no **Galaxy Tab S6 Lite** (ótimo para 2 cards lado a lado), **Redmi Note 10S** e **Motorola Edge 60 Pro** (~360–412 dp de altura lógica em landscape). |
| **`UX-OQ-4`** | **Checkbox** | À **esquerda** (`44×44 px`), aprovado como no mockup. |
| **Licença** | **Repositório público** | **`MITNC-1.0`** ([LICENSE](../LICENSE)). *(Nunca commitar org/projeto/IDs reais do ADO!)* |

### Premissas técnicas vigentes (`[ASSUMPTION]`)

- **`PRE-1`..`PRE-6` / `PRD-PRE-2` / `PRD-PRE-5`:** foco em Linux com Python `>= 3.10` (`3.12.3` local), sync a cada `2 min`, 2 semanas de uso para validação (`OKR-4`).
- **`PRD-PRE-3` / `ARCH-PRE-4`:** `https://` estrito com allowlist padrão `dev.azure.com`, `*.visualstudio.com`, `tasks.google.com`.
- **`ARCH-PRE-3`:** Google Tasks via `google-auth` + `google-auth-oauthlib` + REST v1 com `urllib.request` (sem o depreciado `google-auth-httplib2`).
- **`UX-PRE-1` / `UX-PRE-2` / `ARCH-PRE-1`:** dark-first (`#06080b` / `#eef2f6`), `transparent: false|true`, `swipe: false` com `touch-action: pan-y`.
- **`ARCH-PRE-2`:** alerta e correção `0600` para `credentials.json`/`token.json`.

---

## 5. Próximos Passos Recomendados (BMAD + Ponytail)

1. **Abrir o [mockup interativo](ux-remote-tasks-widget/mockups/widget-states-preview.html)** atualizado no navegador para conferir as 3 variantes (`all | azure | google`) e as seções colapsáveis por lista.
2. **Iniciar a implementação pela Story `1.1`** ([story-configuracao-e-logging-seguro.md](initiative-remote-tasks-widget/tickets/epic-coletor-estado/tickets/story-configuracao-e-logging-seguro.md)) usando `bmad-build` (ou Amelia / `bmad-agent-dev`).
3. **⚠️ Lembrete importante logo após a Story `1.1`:** rodar **`bmad-project-context`** assim que o primeiro esqueleto de código (`pyproject.toml`, `src/`, `tests/`) existir para gerar o `AGENTS.md` da repo.
4. **Revisar cada PR/diff com o Ponytail** rodando `/ponytail-review` (ou `/ponytail-audit` ao fechar cada épico).
5. **Configurar o OAuth2 Google** seguindo [docs/google-oauth-setup.md](../docs/google-oauth-setup.md) antes da validação E2E (`Story 4.3`).
