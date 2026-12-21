---
type: initiative
title: "Remote Tasks Widget — Fila unificada e acionável no PhoneBox (Linux)"
okrs:
  - OKR-1
  - OKR-2
  - OKR-3
  - OKR-4
  - OKR-5
sources:
  - "_bmad-output/research/phonebox-integracao.md"
  - "_bmad-output/brief-remote-tasks-widget/brief-remote-tasks-widget.md"
  - "_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md"
companions:
  - "_bmad-output/ux-remote-tasks-widget/ux-remote-tasks-widget.md"
  - "_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md"
  - "_bmad-output/ux-remote-tasks-widget/DESIGN.md"
  - "_bmad-output/ux-remote-tasks-widget/mockups/widget-states-preview.html"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
risk: high
---

# Remote Tasks Widget — Fila unificada e acionável no PhoneBox (Linux)

## Description

Esta iniciativa entrega o **Remote Tasks Widget**, uma ponte local-first em Linux para o **PhoneBox** que unifica tarefas do **Azure DevOps** (trabalho) e do **Google Tarefas** (pessoal) em um widget **Custom HTML** seguro e acionável. Todas as decisões técnicas respeitam o código real do PhoneBox no commit `e6f2840675cca0c13f72362a6fc8cea1b89706ad` (`window.phonebox.on('push', fn)`, envelope `{ data, at, expiresAt }`, shortcuts slugificados sem shell, `HTML_PRELUDE` e `overflow-y: auto`).

## Outcome

Gil acompanha pendências do Azure DevOps e do Google Tarefas no painel de mesa do PhoneBox, abre links `https://` no desktop ou conclui o item exato sem *index shift*, mantendo atualização em `<= 2 min` (`OKR-1`), zero conclusões erradas (`OKR-2`) e isolamento de falhas parciais (`OKR-3`).

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Children |
| --- | --- | --- | --- | --- | --- | --- | --- |
| OKR-1 | Tempo entre mudança na origem e reflexo no widget | Manual (sem sync) | <= 5 min (>= 95%) | <= 2 min (>= 98%) | <= 60 s (>= 99%) | `generated_at_ms` e `duration_ms` em `sync.log` + cronometragem real | E01, E02 |
| OKR-2 | Toques em concluir que alteram exatamente o item tocado | Não garantido (índice `0..N`) | 100% em testes; 0 erros | 100% + *tombstone* auditável em <= 10 s | Idem + desfazer/notificação | Testes de concorrência (`seq_id`) + auditoria de `action.log` | E01, E03 |
| OKR-3 | Disponibilidade da fonte saudável quando a outra falha | 0% se esvazia lista | 100% visível + cache | Idem + motivo resumido no widget/log | Idem + alerta via `/api/notify` | Injeção de falha em cada conector (offline/`auth_expired`) | E01, E02, E04 |
| OKR-4 | Dias consecutivos usando o widget no desk panel | 0 dias | >= 7 dias úteis | >= 14 dias consecutivos | >= 30 dias + compartilhado | Registro pessoal de uso do Gil | E02, E03, E04 |
| OKR-5 | Tempo de instalação limpa no Linux (PhoneBox + `az` + OAuth2) | Quebrado (6 bugs) | <= 30 min sem erros | <= 15 min com `doctor` | <= 10 min com assistente | Walkthrough limpo seguindo `README.md` | E04 |

## Capabilities

| ID | Capability / Workstream | Owning Children | OKRs Moved |
| --- | --- | --- | --- |
| CAP-1 | Coleta multi-fonte (Azure DevOps + Google Tarefas), config flexível e tolerância a falhas parciais | E01 | OKR-1, OKR-3 |
| CAP-2 | Estado local seguro (`0600`, atômico, `flock`) e identidade estável (`seq_id` + *tombstone* 24 h) | E01, E03 | OKR-2, OKR-3 |
| CAP-3 | Publicação limitada (`<= 48 KiB` margem / `64 KiB` teto) e contrato real `push` envelope + `window.phonebox.on` | E01, E02 | OKR-1, OKR-3 |
| CAP-4 | Renderização segura no WebView (fragmento HTML, sem `innerHTML`, rolagem, estados erro/obsolescência) | E02 | OKR-3, OKR-4 |
| CAP-5 | Execução segura no desktop (`abrir-tarefa`/`concluir-tarefa`, sem shell, allowlist `https://`, re-sync imediato) | E03 | OKR-2, OKR-4 |
| CAP-6 | Empacotamento operacional Linux (`systemd --user`, snippet `config.json`, `doctor`, testes offline e docs) | E04 | OKR-3, OKR-4, OKR-5 |
| E01 | Coletor e estado estável (`sync_tasks.py` / `phonebox_tasks.sync`) | E01 | OKR-1, OKR-2, OKR-3 |
| E02 | Widget Custom HTML seguro (`widget_tasks.html`) | E02 | OKR-1, OKR-3, OKR-4 |
| E03 | Executor de ações seguro (`task_action.py` / `phonebox_tasks.action`) | E03 | OKR-2, OKR-4 |
| E04 | Setup Linux, testes ponta a ponta e documentação | E04 | OKR-3, OKR-4, OKR-5 |

## Invariants

- **INV-1 — Isolamento de credenciais:** O widget Custom HTML nunca deve receber, armazenar ou solicitar tokens OAuth, chaves de API, cookies ou credenciais do Azure CLI.
- **INV-2 — Renderização sem XSS:** O widget Custom HTML nunca deve usar `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` ou handlers inline com dados externos.
- **INV-3 — Execução sem shell:** O executor e os shortcuts do PhoneBox nunca devem invocar shell intermediário (`UseShellExecute = false`, `shell=False`) nem concatenar entrada externa.
- **INV-4 — Parâmetro numérico estrito:** O widget e o executor nunca devem aceitar ou enviar valor fora de inteiro `0..999999` (`min: 0`, `step: 1`).
- **INV-5 — Estabilidade de identidade (`seq_id`):** O coletor nunca deve reutilizar `seq_id` ativo ou em *tombstone* recente (janela mínima de 24 h) para outra tarefa.
- **INV-6 — Validação estrita de URL:** SE a URL não for `https://` válida em host permitido, ENTÃO o executor deve recusar `xdg-open`, logar e retornar código diferente de zero.
- **INV-7 — Proteção de arquivos sensíveis:** O coletor e o executor nunca devem gravar estado, config ou tokens no repositório nem em `/tmp`, mantendo `0600` (arquivos) e `0700` (diretórios).
- **INV-8 — Preservação de fonte saudável:** SE uma fonte falhar durante o sync, ENTÃO o coletor não deve apagar os itens válidos anteriores dessa fonte nem da fonte saudável.
- **INV-9 — Teto de payload PhoneBox:** O coletor nunca deve enviar JSON maior que `65536` bytes (`64 KiB`, margem `49152` bytes) nem profundidade acima de `32` níveis.
- **INV-10 — Compatibilidade estrita de shortcut IDs:** Todos os shortcut IDs registrados e chamados devem conter apenas `[a-z0-9-]` (`abrir-tarefa`, `concluir-tarefa`), nunca underscore (`_`).

## Done when

- Todas as stories dos épicos `E01..E04` estão concluídas com `uv run pytest` e `node --test tests/widget_check.test.mjs` verdes offline.
- `phonebox-tasks doctor` valida permissões `0600`/`0700`, alcance `127.0.0.1:8765`, `az`, `token.json`, variáveis gráficas e shortcuts em `~/.config/PhoneBox/config.json`.
- Validação em Linux real com PhoneBox ativo confirma `OKR-1` (<= 2 min), `OKR-2` (0 conclusões erradas), `OKR-3` (falha parcial preservada) e `OKR-5` (setup <= 30 min).
- Contramétricas verificadas: `CM-1` (0 HTTP `429`/quota por dia) e `CM-2` (payload sempre `<= 65536` bytes).

## Boundaries

- Non-goal: App Android nativo, fork do PhoneBox, servidor em nuvem, painel web próprio ou suporte a Windows/macOS na v1.
- Non-goal: Criação/edição completa de tarefas, comentários ou anexos pelo celular na v1.
- Touch point: PhoneBox.Agent (`127.0.0.1:8765`, `~/.config/PhoneBox/config.json`, `PushStore`, `HTML_PRELUDE`) — consumido somente via contrato público `POST /api/push/<key>` e shortcuts; owner: `epic-coletor-estado` / `epic-widget-html` / `epic-executor-acoes`.
- Touch point: Azure CLI (`az boards`) — consumido via `subprocess` sem shell; owner: `epic-coletor-estado` / `epic-executor-acoes`.
- Touch point: Google Tasks REST API v1 — consumida via `google-auth` + `urllib.request` (sem `google-auth-httplib2`); owner: `epic-coletor-estado` / `epic-executor-acoes`.
- Touch point: `systemd --user` e `xdg-open` — configurados/invocados no host Linux; owner: `epic-executor-acoes` / `epic-setup-docs`.

## References

- research — `_bmad-output/research/phonebox-integracao.md`, seções 1–7 (commit `e6f28406`)
- brief — `_bmad-output/brief-remote-tasks-widget/brief-remote-tasks-widget.md`, seções Escopo e Critérios de sucesso
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, seções OKRs, Invariantes, Requisitos funcionais e Mapa de épicos
- design — `_bmad-output/ux-remote-tasks-widget/EXPERIENCE.md`, fluxos, estados, microcopy e fila FIFO
- design — `_bmad-output/ux-remote-tasks-widget/DESIGN.md`, tokens visuais dark-first
- design — `_bmad-output/ux-remote-tasks-widget/mockups/widget-states-preview.html`, protótipo interativo de estados
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, decisões AD-1..AD-9 e estrutura do repositório

## Notes

- Decision: 2026-12-21 — Adotar o mapa de épicos `E01..E04` do PRD verbatim no ticket store em arquivos do repositório (`_bmad-output/initiative-remote-tasks-widget/`).
- Decision: 2026-12-21 — Resolução arquitetural de `OQ-7` adotada de `arch-remote-tasks-widget.md` (`AD-4`): `seq_id` `0..999999`, *tombstone* 24 h e wrap circular pulando IDs ocupados.
- Decision: 2026-12-21 — Usar `google-auth` + `google-auth-oauthlib` + `urllib.request` direto (sem `google-auth-httplib2`, depreciado no PyPI) conforme `AD-7`.
- Decision: 2026-12-21 — Padronizar `config.json` único em vez de `config.toml` para compatibilidade nativa com Python `>= 3.10` conforme `AD-5`.
- Assumption: Execução headless usando defaults seguros (`@default` no Google, `Done` no Azure, `notifications.enabled = false`, `swipe: false` com `touch-action: pan-y`) para destravar desenvolvimento e testes offline.
- Open question: **OQ-1 (Gil)** — Qual process template do Azure DevOps, estado exato de conclusão por `WorkItemType` (`Done`/`Closed`/`Resolved`) e necessidade de múltiplos projetos/orgs na v1? (Impacta `config.json` real em E01/E03; não bloqueia testes offline.)
- Open question: **OQ-2 (Gil)** — No Google Tarefas, usar apenas `@default` ou múltiplas listas separadas já na v1? (Impacta `config.json` real e subtítulos em E01/E02; não bloqueia testes offline.)
- Open question: **OQ-3 (Gil)** — Incluir *due date*, prioridade ou filtros por origem na v1 ou manter pós-v1? (Impacta possível evolução de E02.)
- Open question: **OQ-4 (Gil)** — Ativar `notifications.enabled = true` (`POST /api/notify`) em falha de `done`/`auth_expired` ou manter apenas banner + log? (Default seguro `false` em E03.)
- Open question: **OQ-5 (Gil)** — Qual versão do `PhoneBox.Agent` está instalada no desktop e como ela é iniciada (`systemctl --user`, launcher desktop ou manual)? (Necessária para validação real em E04.)
- Open question: **OQ-6 (Gil)** — Já existe projeto OAuth2 Desktop no Google Cloud Console ou o setup completo deve entrar no `README.md`? (Impacta E04.)
- Parked: Exibição de `due_date`, filtros interativos por origem, tema claro (*Paper*), Azure via REST/PAT, desfazer/reabrir tarefa e acesso LAN/Tailscale HTTPS (`8766`) ficam para pós-v1 conforme `arch-remote-tasks-widget.md`.
