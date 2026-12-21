---
title: "Remote Tasks Widget — PRD (Product Requirements Document)"
template: prd
label: "Initiative PRD"
version: 1.5.0
status: draft
created: "2026-12-21"
updated: "2026-12-21"
stakes: "hobby / personal use"
language: "pt-BR"
altitude: "produto / iniciativa (remote-tasks-widget)"
sources:
  - "../../plano-remote-tasks-widget.md"
  - "../research/phonebox-integracao.md"
  - "../brief-remote-tasks-widget/brief-remote-tasks-widget.md"
---

# Remote Tasks Widget — PRD

> **Status do documento:** `draft` (gerado em execução autônoma headless; revise [Premissas](#premissas) e [Decisões adiadas, riscos e questões em aberto](#decisões-adiadas-riscos-e-questões-em-aberto) antes de congelar o contrato para implementação).  
> **Base factual:** Todas as APIs, limites e restrições do PhoneBox foram verificados contra o commit `e6f2840675cca0c13f72362a6fc8cea1b89706ad` em [phonebox-integracao.md](../research/phonebox-integracao.md#L10-L12).  
> **Nota de altitude:** Por se tratar de um projeto pessoal open source enxuto (`hobby / personal use`), este PRD consolida em um único documento os elementos de iniciativa (`OKR`, `INV`, `CAP`, `UJ`, `E01..E04`) e os requisitos testáveis (`FR`, `NFR`) prontos para handoff direto a UX, Arquitetura e implementação — evitando dividir o trabalho em múltiplos `prd-epic` desnecessários.

## Índice

- [Problema e usuários](#problema-e-usuários)
- [OKRs e métricas de sucesso](#okrs-e-métricas-de-sucesso)
- [Escopo e não-objetivos](#escopo-e-não-objetivos)
- [Invariantes](#invariantes)
- [Requisitos funcionais](#requisitos-funcionais)
- [Requisitos não-funcionais](#requisitos-não-funcionais)
- [Substantivos compartilhados e fronteiras](#substantivos-compartilhados-e-fronteiras)
- [Jornadas de usuário](#jornadas-de-usuário)
- [Matriz de capacidades](#matriz-de-capacidades)
- [Mapa de épicos](#mapa-de-épicos)
- [Premissas](#premissas)
- [Decisões adiadas, riscos e questões em aberto](#decisões-adiadas-riscos-e-questões-em-aberto)

---

## Problema e usuários

**Leitores:** Gil (dono do produto), agentes de UX/Arquitetura/Desenvolvimento e contribuidores Linux do projeto open source.  
**Insumos:** [plano-remote-tasks-widget.md](../../plano-remote-tasks-widget.md), [phonebox-integracao.md](../research/phonebox-integracao.md) e [brief-remote-tasks-widget.md](../brief-remote-tasks-widget/brief-remote-tasks-widget.md).

O **Remote Tasks Widget** é uma ponte local-first para Linux que transforma um celular Android rodando **PhoneBox** em uma fila unificada e acionável de tarefas do **Azure DevOps** (trabalho) e do **Google Tarefas** (pessoal). Hoje, alternar entre abas e aplicativos móveis para conferir o próximo item ou dar baixa em uma tarefa quebra o foco de trabalho, enquanto o rascunho inicial ([plano-remote-tasks-widget.md](../../plano-remote-tasks-widget.md)) falharia em execução por seis divergências reais com o PhoneBox — quatro delas bloqueadoras ([phonebox-integracao.md](../research/phonebox-integracao.md#L14-L20)).

| Perfil | Trabalho principal (Job) | O que precisa que seja verdade |
|---|---|---|
| **Gil (persona primária)** | Monitorar pendências de trabalho e pessoais em um relance no painel de mesa, abrir o item no navegador do desktop ou concluí-lo com um toque. | Atualização automática, zero risco de concluir o item errado, zero credenciais no WebView e tolerância a falhas parciais. |
| **Comunidade PhoneBox Linux (secundário)** | Instalar e adaptar um widget **Custom HTML** bidirecional seguro (`push` + `run(id, value)`) em sua própria estação Linux. | Configuração externa fora do código, snippet exato para `config.json` do PhoneBox e documentação fiel ao agente real. |
| **Não-usuários** | Equipes buscando SaaS multiusuário, usuários Windows/macOS na v1 ou quem precisa editar comentários/anexos pelo celular. | Fora do escopo declarado para evitar complexidade e superfície de ataque. |

---

## OKRs e métricas de sucesso

Os OKRs abaixo operacionalizam os critérios observáveis do Brief — adoção diária (`CS-1`), atualização confiável (`CS-2`), ações corretas (`CS-3`), resiliência parcial (`CS-4`), higiene de segurança (`CS-5`) e reprodutibilidade (`CS-6`) em [brief-remote-tasks-widget.md](../brief-remote-tasks-widget/brief-remote-tasks-widget.md#L104-L111). As três faixas de cada indicador são propostas para revisão do Gil `[ASSUMPTION: PRD-PRE-1]`.

**Objetivo 1 — Tornar o painel de mesa confiável o bastante para substituir o monitoramento manual em abas separadas.**

| ID | Métrica | Hoje | Aceitável (Passable) | Bom (Good) | Excelente (Excellent) | Como medir / Quando | Épicos |
|---|---|---|---|---|---|---|---|
| **OKR-1 — Frescor da fila** | Tempo entre criar/concluir um item na origem e vê-lo refletido no widget (em modo periódico) | Manual (sem sync funcional) | ≤ 5 min em ≥ 95% das sincronizações | ≤ 2 min em ≥ 98% das sincronizações | ≤ 60 s em ≥ 99% ou sync manual/instantâneo sob demanda | Carimbos `last_sync_at` no log do `sync_tasks.py` e cronometragem de 10 eventos reais (1ª semana) | E01, E02 |
| **OKR-2 — Precisão de ação** | Proporção de toques em "concluir" que alteram exatamente o item exibido no celular, mesmo com re-sync concorrente | Não garantido (índice `0..N` sujeito a *shift*) | 100% em testes unitários de concorrência; 0 conclusões erradas em uso | 100% com *tombstone* auditável em log e feedback de atualização em ≤ 10 s | 100% com opção de desfazer/reabrir e confirmação visual/notificação | Testes automatizados de corrida (`seq_id`) + auditoria de log após 2 semanas de uso | E01, E03 |
| **OKR-3 — Continuidade em falha parcial** | Disponibilidade da fonte saudável quando a outra falha (offline, erro CLI ou token expirado) | 0% no rascunho se payload esvazia; risco de retorno `[]` | Fonte saudável permanece 100% visível; fonte com falha preserva último snapshot válido e exibe alerta | Idem + motivo resumido por fonte visível no widget e log estruturado | Idem + alerta proativo via `POST /api/notify` na transição OK → ERRO | Teste de injeção de falha (rede/token inválido) em cada conector antes da v1.0 | E01, E02, E04 |

**Objetivo 2 — Entregar uma base segura e reproduzível no Linux sem atrito de instalação.**

| ID | Métrica | Hoje | Aceitável (Passable) | Bom (Good) | Excelente (Excellent) | Como medir / Quando | Épicos |
|---|---|---|---|---|---|---|---|
| **OKR-4 — Adoção pessoal contínua** | Dias consecutivos usando o widget no desk panel sem reabrir abas dedicadas (`CS-1`) | 0 dias (ainda não construído) | ≥ 7 dias úteis | ≥ 14 dias consecutivos | ≥ 30 dias + compartilhado publicamente com feedback externo | Registro pessoal de uso do Gil | E01–E04 |
| **OKR-5 — Instalação em ambiente limpo** | Tempo de setup em máquina Linux com PhoneBox, `az` e `credentials.json` já disponíveis (`CS-6`) | Quebrado por 6 bugs no plano | ≤ 30 min seguindo o README, zero erros de execução | ≤ 15 min com script de verificação (`doctor`/check) | ≤ 10 min com assistente interativo de geração de snippet `config.json` | Walkthrough limpo em diretório/conta de teste antes da tag `v1.0` | E04 |

**Contramétricas (guardrails):**
- **CM-1 (contra OKR-1):** taxa de falha HTTP `429`/quota nas APIs Azure DevOps e Google Tarefas deve permanecer igual a `0` por dia em operação normal.
- **CM-2 (contra OKR-1/OKR-5):** tamanho do payload enviado a `/api/push/<key>` nunca deve exceder `64 KiB` (`PushStore.MaxBytes`).

---

## Escopo e não-objetivos

Consolidado a partir de [brief-remote-tasks-widget.md](../brief-remote-tasks-widget/brief-remote-tasks-widget.md#L113-L124) e expandido com as exigências de configuração flexível e tratamento de erro/obsolescência deste PRD:

| Em escopo — v1 (MVP) | Pós-v1 (evolução planejada) | Fora de escopo (não-objetivos) |
|---|---|---|
| Coletor `sync_tasks.py` unificando **Azure DevOps** (`az boards query`) e **Google Tarefas** (API OAuth2 Desktop) com envio via `POST http://127.0.0.1:8765/api/push/<key>` | Notificação opcional de conclusão/falha crítica ao celular via `POST /api/notify` *(gatilho: validação da `QA-5` / `OQ-4`)* | App Android nativo ou fork do PhoneBox |
| Configuração externa (`0600`) para organização/projeto/WIQL/mapeamento de estado por `WorkItemType` no Azure, lista `@default` ou múltiplas listas no Google, intervalo de sync e porta/`push_key` do PhoneBox | Filtros interativos no widget (origem, atrasadas), exibição de **data de vencimento (*due date*)** e ordenação inteligente *(gatilho: `QA-3` / `OQ-3`)* | Servidor intermediário em nuvem, banco de dados externo ou conta própria |
| Estado local em `~/.local/state/phonebox-tasks/state.json` (`0600`, escrita atômica, `fcntl.flock`) com **`seq_id` inteiro monotônico persistente** | Conectores plugáveis adicionais (GitHub Issues, Jira, Linear, arquivo local `todo.txt`) | Criação/edição completa de tarefas, comentários ou anexos no celular |
| Executor `task_action.py` acionado por shortcuts `abrir-tarefa` e `concluir-tarefa` (`cmd`/`args` separados sem shell, `{value}` isolado, `min: 0`), validando `https://` antes de `xdg-open` e disparando re-sync após conclusão | Ação de **desfazer/reabrir** tarefa concluída recentemente e uso de `phonebox.attention(true)` em *Smart Stack* | Suporte a Windows ou macOS na v1 `[ASSUMPTION: PRD-PRE-2]` |
| Widget **Custom HTML** (fragmento HTML, `overflow-y: auto`, `window.phonebox.on('push', fn)`, envelope `{ data, at, expiresAt }`, DOM via `textContent` + `addEventListener`, indicador discreto de erro/obsolescência por fonte) | Suporte opcional a LAN/Tailscale HTTPS (`8766` + `webhookToken`) e modos visuais extras (`transparent`/compacto) | Expor credenciais ao WebView ou executar comandos arbitrários vindos do celular |
| Agendamento via `systemd --user` timer (default `2 min`), snippet pronto para `~/.config/PhoneBox/config.json`, testes unitários de segurança/concorrência e README passo a passo | Script de empacotamento/instalação automatizado (`.deb`/Makefile/assistente OAuth) | Painel web próprio de configuração |

> **Candidatos a postergar se a v1 ficar pesada (sem cortar nada automaticamente):** suporte a múltiplas listas do Google Tarefas no parser de v1 (manter apenas `@default` até confirmação de `QA-2`) e suporte a múltiplos projetos/orgs no Azure DevOps (até confirmação de `QA-1`). Ver [Decisões adiadas](#decisões-adiadas-riscos-e-questões-em-aberto).

---

## Invariantes

Regras binárias (passa/falha) herdadas por todos os épicos e histórias, escritas em sintaxe **EARS** (*Ubiquitous* / *Unwanted*):

- **INV-1 — Isolamento de credenciais:** O widget Custom HTML nunca deve receber, armazenar ou solicitar tokens OAuth, chaves de API, cookies ou credenciais do Azure CLI.
- **INV-2 — Renderização sem XSS:** O widget Custom HTML nunca deve interpolar campos externos (`title`, `subtitle`, `error`, nomes de lista ou origem) em `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` ou handlers inline (`onclick`), pois o iframe `sandbox="allow-scripts"` não aplica CSP e expõe `window.phonebox.run` ([phonebox-integracao.md](../research/phonebox-integracao.md#L48-L49), [#L99](../research/phonebox-integracao.md#L99)).
- **INV-3 — Execução sem shell:** O executor `task_action.py` e os shortcuts do PhoneBox nunca devem invocar shell intermediário (`UseShellExecute = false`, `shell=False`) nem concatenar entrada externa em strings de comando ([phonebox-integracao.md](../research/phonebox-integracao.md#L197-L202), [#L210-L214](../research/phonebox-integracao.md#L210-L214)).
- **INV-4 — Parâmetro numérico estrito:** O widget e o executor nunca devem aceitar ou transmitir valor diferente de inteiro não negativo dentro da faixa `[min, max]` configurada no shortcut (`min: 0`, `step: 1`).
- **INV-5 — Estabilidade de identidade (`seq_id`):** O coletor nunca deve reutilizar o `seq_id` de uma tarefa ativa ou recém-removida (janela de retenção mínima de 24 h) para outra tarefa diferente.
- **INV-6 — Validação estrita de URL:** SE a URL de uma tarefa não usar o esquema `https://` válido e com host não vazio, ENTÃO o executor deve recusar a execução de `xdg-open`, registrar o motivo no log local e encerrar com código diferente de zero.
- **INV-7 — Proteção de arquivos sensíveis:** O coletor e o executor nunca devem gravar estado (`state.json`), configuração (`config.json`) ou tokens (`token.json`, `credentials.json`) dentro do repositório Git nem em `/tmp` compartilhado, e devem aplicar permissão `0600` (arquivos) e `0700` (diretórios).
- **INV-8 — Preservação de fonte saudável:** SE uma das fontes (Azure DevOps ou Google Tarefas) falhar durante uma sincronização, ENTÃO o coletor não deve apagar nem sobrescrever com lista vazia os itens válidos previamente coletados dessa fonte ou da outra fonte saudável.
- **INV-9 — Teto de payload PhoneBox:** O coletor nunca deve enviar um corpo JSON maior que `65536` bytes (`64 KiB`) nem com profundidade acima de `32` níveis para `POST /api/push/<key>` ([phonebox-integracao.md](../research/phonebox-integracao.md#L127-L128)).
- **INV-10 — Compatibilidade estrita de IDs de shortcut:** Todos os IDs de shortcut registrados e chamados por `window.phonebox.run(id, value)` devem conter apenas `[a-z0-9-]` (`abrir-tarefa`, `concluir-tarefa`), nunca underscore (`_`) ([phonebox-integracao.md](../research/phonebox-integracao.md#L162-L171)).

---

## Requisitos funcionais

Todos os requisitos abaixo usam padrão **EARS** em português do Brasil, sujeito explícito e valor verificável.

### Coleta, unificação e envio ao PhoneBox (`sync_tasks.py`)

- **FR-1 — Coleta Azure DevOps:** O coletor deve consultar work items pendentes do Azure DevOps via CLI `az boards query --wiql <query> --output json`, usando organização, projeto e WIQL definidos na configuração local (padrão: `[System.AssignedTo] = @me` excluindo estados concluídos do mapeamento configurado).
- **FR-2 — Coleta Google Tarefas:** O coletor deve consultar tarefas pendentes (`showCompleted=false`) do Google Tarefas via Google Tasks API v1 com OAuth2 Desktop (`token.json` fora do repo), lendo a lista `@default` por padrão ou todas as listas configuradas em `google.tasklists`.
- **FR-3 — Filtro de listas e `WorkItemType`:** ONDE a configuração definir múltiplas listas do Google Tarefas ou estados de conclusão distintos por `WorkItemType` no Azure DevOps (ex.: `Task: Done`, `Bug: Resolved`, `User Story: Closed`), o coletor deve incluir o identificador da lista/tipo no estado local e excluir itens já em estado terminal.
- **FR-4 — Atribuição de `seq_id` monotônico:** QUANDO o coletor detectar uma tarefa ainda não vista (chave lógica `(source, source_scope, real_id)`), o coletor deve atribuir o próximo `seq_id` inteiro monotônico disponível em `state.json`, respeitando `0 <= seq_id <= max_shortcut_value` (padrão `max: 999999`, com compactação segura fora da janela de retenção de 24 h caso `next_seq_id` atinja `max`).
- **FR-5 — Persistência atômica e bloqueio:** O coletor e o executor devem serializar acessos a `state.json` com `fcntl.flock` (timeout de espera `5 s`) e gravar alterações por escrita atômica (arquivo temporário no mesmo diretório com `0600` + `fsync` + `os.replace`).
- **FR-6 — Construção do payload de push:** O coletor deve enviar `POST http://127.0.0.1:<port>/api/push/<push_key>` (padrão porta `8765`, chave `minhas_tarefas`, `Content-Type: application/json`) contendo `schema_version`, `generated_at` (ISO 8601 UTC + epoch ms), `sync_interval_s`, `sources` (status `ok`/`error`/`stale`, `last_ok_at`, `error_code`, `error_summary` por fonte), `truncated` (bool + contagem omitida) e `items` (cada item com `seq_id`, `source`, `title`, `subtitle`, `list_name` opcional).
- **FR-7 — Truncamento e orçamento de 64 KiB:** SE o payload serializado ultrapassar `49152` bytes (margem de segurança de `75%` sobre os `64 KiB` do `PushStore.MaxBytes`) ou `max_items` (padrão `50`), ENTÃO o coletor deve truncar `title`/`subtitle` (padrão `120`/`80` caracteres) e limitar a lista de itens, preenchendo `truncated: true` e `omitted_count` antes do envio.
- **FR-8 — Tratamento de falha parcial e erro contextual:** SE o Azure DevOps ou o Google Tarefas retornar erro, timeout, saída inválida ou token expirado (`401`/`invalid_grant`), ENTÃO o coletor deve manter o último conjunto válido dessa fonte em `state.json`, marcar `sources.<fonte>.status` como `"error"` (ou `"stale"` se idade `> 3 * sync_interval_s`), registrar `error_code` e mensagem curta higienizada (sem tokens/stack traces) e enviar o payload atualizado ao PhoneBox.
- **FR-9 — Saída limpa com falha total do PhoneBox:** SE o PhoneBox Agent em `127.0.0.1:<port>` estiver inacessível (connection refused/timeout de `5 s`), ENTÃO o coletor deve preservar `state.json` atualizado localmente, registrar o erro no log estruturado e encerrar sem corromper o estado.

### Ações no desktop (`task_action.py` e Shortcuts)

- **FR-10 — Validação de entrada no executor:** O executor deve aceitar exatamente dois argumentos posicionais (`open|done` e `<seq_id>`), rejeitar qualquer ação fora desse conjunto e validar `<seq_id>` com regex `^[0-9]{1,7}$` dentro de `[0, max_shortcut_value]`.
- **FR-11 — Resolução segura por `seq_id`:** O executor deve consultar `state.json` sob `fcntl.flock` buscando a entrada exata cujo `seq_id` corresponda ao argumento recebido; SE o `seq_id` não existir ou estiver marcado como *tombstone* (removido/concluído), ENTÃO o executor deve abortar sem alterar nenhuma tarefa, registrar o motivo no log e acionar re-sync em segundo plano para atualizar o widget.
- **FR-12 — Ação `open` no navegador:** QUANDO o executor receber `open <seq_id>` para tarefa válida com URL `https://` validada (`urllib.parse` + esquema exato `https` + `netloc` não vazio + sem caracteres de controle), o executor deve invocar `["xdg-open", url]` com `shell=False`.
- **FR-13 — Ação `done` no Azure DevOps:** QUANDO o executor receber `done <seq_id>` para tarefa `azure`, o executor deve resolver o estado alvo pelo mapa `azure.complete_state_by_type` (fallback `azure.default_complete_state`) e executar `["az", "boards", "work-item", "update", "--id", real_id, "--state", target_state]` com `shell=False` e timeout de `15 s`.
- **FR-14 — Ação `done` no Google Tarefas:** QUANDO o executor receber `done <seq_id>` para tarefa `google`, o executor deve atualizar o status da tarefa para `"completed"` na Google Tasks API v1 usando o `tasklist_id` e `real_id` armazenados no item (timeout de `15 s`).
- **FR-15 — Re-sync imediato pós-conclusão:** QUANDO a ação `done <seq_id>` concluir com sucesso na origem, o executor deve marcar o `seq_id` como *tombstone* em `state.json` e executar `sync_tasks.py` imediatamente para remover a tarefa concluída do painel.
- **FR-16 — Registro de resultado (*fire-and-forget*):** Como o PhoneBox Agent inicia shortcuts sem aguardar stdout/exit code ([phonebox-integracao.md](../research/phonebox-integracao.md#L205)), o executor deve gravar cada execução (timestamp, ação, `seq_id`, fonte, status, duração, código de erro higienizado) no log local rotacionado em `~/.local/state/phonebox-tasks/action.log` (`0600`).
- **FR-17 — Notificação opcional via `/api/notify`:** ONDE a configuração habilitar `notifications.enabled = true`, SE uma ação `done` falhar ou uma fonte entrar em estado de erro de autenticação (`auth_expired`), ENTÃO o script deve enviar `POST http://127.0.0.1:<port>/api/notify` com título e resumo sem credenciais (desligado por padrão até confirmação de `QA-5` / `OQ-4`) `[ASSUMPTION: PRD-PRE-4]`.

### Widget Custom HTML (`widget_tasks.html`)

- **FR-18 — Fragmento compatível com `HTML_PRELUDE`:** O arquivo `widget_tasks.html` deve conter apenas fragmento HTML (`<style>`, markup e `<script>`), sem `<!DOCTYPE html>`, `<html>` ou `<head>`, pois o `HTML_PRELUDE` do PhoneBox já injeta o cabeçalho do documento ([phonebox-integracao.md](../research/phonebox-integracao.md#L50-L54), [#L100](../research/phonebox-integracao.md#L100)).
- **FR-19 — Consumo real da API `window.phonebox`:** O widget deve registrar `window.phonebox.on('push', handler)` (nunca `phonebox:data`), ler o estado inicial de `window.phonebox.data.push.<push_key>` e desempacotar o envelope `{ data, at, expiresAt }` acessando `entry.data.items` com guarda defensiva ([phonebox-integracao.md](../research/phonebox-integracao.md#L62-L63), [#L73-L93](../research/phonebox-integracao.md#L73-L93)).
- **FR-20 — Rolagem e layout escuro:** O widget deve sobrescrever o `overflow: hidden` do `HTML_PRELUDE` aplicando `overflow-y: auto` e `touch-action: pan-y` no container da lista para exibir corretamente filas maiores que a altura do card.
- **FR-21 — Renderização DOM segura:** O widget deve construir cada linha, badge de origem, título, subtítulo, banner de status e estado vazio exclusivamente com `document.createElement`, `textContent` e `addEventListener`, sem `innerHTML` nem handlers inline.
- **FR-22 — Disparo de shortcuts com proteção de toque:** QUANDO o usuário tocar no corpo da tarefa, o widget deve chamar `window.phonebox.run('abrir-tarefa', item.seq_id)`; QUANDO tocar no checkbox, o widget deve desabilitar o botão temporariamente (feedback visual otimista por `15 s` ou até novo push sem aquele `seq_id`) e chamar `window.phonebox.run('concluir-tarefa', item.seq_id)` respeitando `VALUE_GAP = 300 ms` ([phonebox-integracao.md](../research/phonebox-integracao.md#L65)).
- **FR-23 — Exibição de estado vazio, erro e obsolescência:** O widget deve distinguir visualmente quatro estados: (a) carregando (sem push recebido ainda), (b) nenhuma tarefa pendente (com fontes `ok`), (c) alerta discreto por fonte em `error`/`auth_expired` (mantendo itens das fontes saudáveis/em cache visíveis) e (d) indicador de dados obsoletos (`stale`) quando `Date.now() - Math.min(entry.at, generated_at_ms) > 3 * sync_interval_s * 1000` ou `entry.expiresAt` estiver vencido.
- **FR-24 — Aviso de truncamento:** SE o payload trouxer `truncated: true`, ENTÃO o widget deve exibir um rodapé compacto informando quantas tarefas foram omitidas (ex.: `"+12 tarefas omitidas"`).

### Configuração, agendamento e documentação

- **FR-25 — Arquivo de configuração único:** O coletor e o executor devem ler `~/.config/phonebox-tasks/config.json` (respeitando `$XDG_CONFIG_HOME` e override via flag/variável de ambiente `PHONEBOX_TASKS_CONFIG`), com validação de esquema e mensagens de erro claras para chaves obrigatórias ausentes.
- **FR-26 — Agendamento `systemd --user`:** O repositório deve fornecer templates `phonebox-tasks-sync.service` e `phonebox-tasks-sync.timer` configurados para o intervalo padrão de `2 min` (`OnUnitActiveSec=2min`, `OnBootSec=30s`) com caminhos configuráveis e `PATH` explícito.
- **FR-27 — Snippet pronto de shortcuts PhoneBox:** O repositório deve incluir snippet JSON de referência para `~/.config/PhoneBox/config.json` definindo `abrir-tarefa` e `concluir-tarefa` com `cmd` e `args` separados, caminho absoluto do Python, `{value}` isolado sem aspas e `value: { "min": 0, "max": 999999, "step": 1 }`.
- **FR-28 — Coexistência de configuração PhoneBox:** A documentação deve advertir explicitamente que o widget **Custom HTML** não possui opção *Push key* na UI do PhoneBox e que o campo `Id` do shortcut é somente leitura na UI web ([phonebox-integracao.md](../research/phonebox-integracao.md#L41), [#L171](../research/phonebox-integracao.md#L171)).

---

## Requisitos não-funcionais

- **NFR-1 — Segurança de permissões:** O coletor, o executor e o guia de instalação devem garantir permissão `0700` para diretórios de estado/configuração e `0600` para `config.json`, `state.json`, `credentials.json`, `token.json` e logs.
- **NFR-2 — Timeouts determinísticos:** Cada chamada externa deve respeitar timeout explícito: `az boards query` `20 s`, `az boards work-item update` `15 s`, Google Tasks API `15 s`, `POST /api/push/<key>` `5 s`, `POST /api/notify` `5 s` e espera por `flock` `5 s`.
- **NFR-3 — Limite de taxa (client/server):** O widget e o executor não devem exceder `4` chamadas por segundo ao mesmo shortcut (limite `ValueRateGate.PerSecond = 4` no agente PhoneBox) e o timer padrão deve manter intervalo `>= 60 s`.
- **NFR-4 — Compatibilidade de plataforma:** Os scripts Python da v1 devem executar em Linux com Python `>= 3.10` `[ASSUMPTION: PRD-PRE-5]`, sem exigir privilégios `root` e rodando sob o mesmo `uid` do processo `phonebox-agent` (exigência do `LocalPeer` via `/proc/net/tcp`, [phonebox-integracao.md](../research/phonebox-integracao.md#L140)).
- **NFR-5 — Consumo leve:** O coletor em execução normal deve concluir em `<= 5 s` (excluindo latência de rede das APIs) e o widget no WebView não deve usar `setInterval` de polling abaixo de `30 s` para recalcular o badge de obsolescência (`stale`).
- **NFR-6 — Logs higienizados e limitados:** Os arquivos de log em `~/.local/state/phonebox-tasks/` devem usar rotação (teto `1 MiB` x `3` backups) e nunca gravar valores de `token.json`, `Authorization` ou `webhookToken`.
- **NFR-7 — Testabilidade offline:** A lógica central (alocação de `seq_id`, *tombstone*, truncamento `<= 64 KiB`, validação `https://`, mapeamento `WorkItemType`, preservação em falha parcial e geração do payload) deve possuir testes automatizados executáveis sem acesso à internet nem ao PhoneBox ativo.
- **NFR-8 — Dependências mínimas:** O projeto deve restringir dependências Python de runtime a `requests` (ou `urllib.request` da stdlib) e `google-api-python-client` / `google-auth-oauthlib` / `google-auth-httplib2` `[ASSUMPTION: PRD-PRE-6]`, usando apenas a CLI `az` já instalada para o Azure DevOps.
- **NFR-9 — Verificação de ambiente gráfico:** A documentação de troubleshooting deve listar `DISPLAY`, `WAYLAND_DISPLAY`, `DBUS_SESSION_BUS_ADDRESS` e `PATH` como variáveis obrigatórias no processo `phonebox-agent` para que `xdg-open` e `az` funcionem ([phonebox-integracao.md](../research/phonebox-integracao.md#L204), [#L281](../research/phonebox-integracao.md#L281)).

---

## Substantivos compartilhados e fronteiras

| Substantivo | O que é | Estados principais | Fonte da verdade (System of Record) |
|---|---|---|---|
| **Tarefa unificada (`TaskItem`)** | Representação normalizada de um item do Azure DevOps ou Google Tarefas exibível na fila | `active`, `completing` (otimista no widget), `tombstone` (concluída/removida, retida 24 h), `purged` | Origem externa para status real; `state.json` para mapeamento local |
| **`seq_id`** | Identificador inteiro monotônico persistente (`0..max`) que liga o item no widget ao `real_id` na origem | `allocated`, `tombstone`, `expired` | `state.json` (`~/.local/state/phonebox-tasks/state.json`) |
| **Snapshot de fonte (`SourceStatus`)** | Saúde da última tentativa de coleta de `azure` ou `google` | `ok`, `stale`, `error`, `auth_expired`, `disabled` | `state.json` + payload de push |
| **Envelope de push (`PushItem`)** | Estrutura devolvida pelo PhoneBox em `phonebox.data.push.<key>` | `{ data, at, expiresAt }` (persistido em `~/.config/PhoneBox/data.json`) | PhoneBox Agent (`PushStore`) |
| **Shortcut de ação** | Atalho registrado em `~/.config/PhoneBox/config.json` com parâmetro numérico sem shell | `abrir-tarefa`, `concluir-tarefa` | PhoneBox Agent (`Config.cs`) |
| **Configuração local (`config.json`)** | Parâmetros de organização/projeto/WIQL/mapeamento, listas Google, porta, `push_key` e limites | `valid`, `invalid` | `~/.config/phonebox-tasks/config.json` (`0600`) |

### Ciclo de vida do `seq_id`

```mermaid
stateDiagram-v2
    [*] --> Active: "Nova tarefa (source, scope, real_id)"
    Active --> Active: "Re-sync encontra tarefa ativa (mantém seq_id)"
    Active --> Tombstone: "done OK ou ausente na origem (retém >= 24 h)"
    Tombstone --> Purged: "Janela de retenção expirada"
    Purged --> [*]
    note right of Tombstone
      Se o celular enviar seq_id em Tombstone,
      task_action.py recusa e dispara re-sync.
    end note
```

### Fronteiras de sistema (Seams)

```mermaid
flowchart LR
    subgraph External["Serviços externos"]
        ADO["Azure DevOps (CLI az)"]
        GT["Google Tarefas (API v1 OAuth2)"]
    end

    subgraph UserConfig["Arquivos privados do usuário (0600)"]
        CFG["~/.config/phonebox-tasks/config.json"]
        TOK["credentials.json / token.json"]
        STATE["~/.local/state/phonebox-tasks/state.json"]
        LOGS["~/.local/state/phonebox-tasks/*.log"]
    end

    subgraph Linux["Desktop Linux (mesmo uid)"]
        TMR["systemd --user timer (2 min)"] --> SYNC["sync_tasks.py"]
        SYNC --> CFG
        SYNC --> TOK
        SYNC --> ADO
        SYNC --> GT
        SYNC <--> STATE
        SYNC --> LOGS
        SYNC -- "POST 127.0.0.1:8765/api/push/minhas_tarefas (<= 64 KiB)" --> AGENT["PhoneBox Agent"]
        AGENT -- "cmd + args separados, sem shell" --> ACT["task_action.py"]
        ACT --> CFG
        ACT --> TOK
        ACT <--> STATE
        ACT --> LOGS
        ACT -- "xdg-open (https:// validado)" --> BROWSER["Navegador desktop"]
        ACT -- "az boards update" --> ADO
        ACT -- "tasks.update completed" --> GT
        ACT -- "re-sync imediato" --> SYNC
        SYNC -. "POST /api/notify (opcional pós-v1)" .-> AGENT
    end

    subgraph Phone["Celular Android (Desk Panel)"]
        WIDGET["Widget Custom HTML (sandbox allow-scripts, sem CSP)"]
    end

    AGENT -- "postMessage kind='push' ({data,at,expiresAt})" --> WIDGET
    WIDGET -- "phonebox.run('abrir-tarefa'|'concluir-tarefa', seq_id)" --> AGENT
```

---

## Jornadas de usuário

- **UJ-1 — Visualizar e abrir uma tarefa no desktop (Gil):** Gil olha para o celular de mesa (E02), vê uma tarefa do Azure DevOps ou Google Tarefas na fila unificada (E01), toca no título (E02) e o desktop abre a URL `https://` validada no navegador padrão (E03).
- **UJ-2 — Concluir uma tarefa com re-sync concorrente (Gil):** Gil olha o painel com a tarefa `seq_id=42` no topo; enquanto o `systemd --user` dispara um novo sync em background (E01), Gil toca no checkbox de `seq_id=42` (E02); o executor resolve `seq_id=42` sem *index shift*, conclui exatamente essa tarefa na origem (E03), marca `tombstone` e atualiza o painel imediatamente (E01/E02).
- **UJ-3 — Sobreviver a falha parcial ou token expirado (Gil):** O `token.json` do Google expira no meio do dia; o próximo sync (E01) preserva o último snapshot do Google, mantém as tarefas do Azure DevOps atualizadas, marca `google` como `auth_expired` com mensagem clara e o widget exibe o aviso sem esconder a fila do Azure (E02) enquanto o log local registra o diagnóstico (E04).
- **UJ-4 — Instalar e configurar em Linux limpo (Usuário open source):** Um usuário Linux clona o repositório, cria `~/.config/phonebox-tasks/config.json` (mapeando estados por `WorkItemType` e listas Google), aplica o snippet de shortcuts com hífen no PhoneBox, ativa o `systemd --user` timer, cola o fragmento HTML no widget **Custom HTML** e valida a fila funcionando com o checklist do README (E04).

---

## Matriz de capacidades

| ID | Capacidade | Épicos donos | OKRs movidos |
|---|---|---|---|
| **CAP-1** | Coleta multi-fonte (Azure DevOps + Google Tarefas), configuração flexível e tolerância a falhas parciais | E01 | OKR-1, OKR-3 |
| **CAP-2** | Estado local seguro (`0600`, escrita atômica, `flock`) e identidade estável (`seq_id` + *tombstone*) | E01, E03 | OKR-2, OKR-3 |
| **CAP-3** | Publicação limitada (`<= 64 KiB`) e contrato real do PhoneBox (`push` envelope + `window.phonebox.on`) | E01, E02 | OKR-1, OKR-3 |
| **CAP-4** | Renderização segura no WebView (fragmento HTML, sem `innerHTML`, rolagem, estados de erro/obsolescência) | E02 | OKR-3, OKR-4 |
| **CAP-5** | Execução segura no desktop (`abrir-tarefa` / `concluir-tarefa`, sem shell, validação `https://`, re-sync imediato) | E03 | OKR-2, OKR-4 |
| **CAP-6** | Empacotamento operacional Linux (`systemd --user`, snippet `config.json`, testes offline e documentação) | E04 | OKR-4, OKR-5 |

---

## Mapa de épicos

Divisão vertical enxuta para permitir entrega e teste incremental (primeiro épico recomendado: **E01**, pois fixa `config.json`, `state.json`, `seq_id` e o contrato do payload consumido por E02 e E03).

### E01: Coletor e estado estável (`sync_tasks.py`)
- **Capacidades:** `CAP-1`, `CAP-2`, `CAP-3` · **OKRs:** `OKR-1`, `OKR-3`
- **Entrega:** `sync_tasks.py` lendo `config.json`, coletando Azure DevOps (`az boards query`) e Google Tarefas (API OAuth2), mantendo `state.json` (`0600`, `flock`, atômico, `seq_id` monotônico + *tombstone*), preservando snapshots em falha parcial, truncando `<= 64 KiB` e enviando `POST /api/push/<push_key>`.
- **Verificação:** Executar `sync_tasks.py` com mocks e em conta real, confirmar `GET /api/push/minhas_tarefas` e simular falha em uma fonte verificando preservação da outra.
- **Dependências:** Nenhuma (define o contrato de `state.json` e do payload de push).
- *Saved for this epic:* Incluir suporte opcional a múltiplas listas Google e mapa `complete_state_by_type` do Azure DevOps no schema de `config.json`; manter defaults simples (`@default`, `Done`).

### E02: Widget Custom HTML seguro (`widget_tasks.html`)
- **Capacidades:** `CAP-3`, `CAP-4` · **OKRs:** `OKR-1`, `OKR-3`, `OKR-4`
- **Entrega:** Fragmento HTML escuro e rolável consumindo `window.phonebox.on('push', fn)` e `entry.data.items`, renderizado com `document.createElement`/`textContent`/`addEventListener`, estados vazio/erro/`stale`/truncado e chamadas `window.phonebox.run('abrir-tarefa'|'concluir-tarefa', seq_id)` com feedback otimista.
- **Verificação:** Renderizar payload real e payload hostil (`<img src=x onerror=alert(1)>`), testar rolagem com 30 itens e validar exibição de `stale`/`error`.
- **Dependências:** Contrato de payload de E01 (pode ser desenvolvido em paralelo com mock JSON).
- *Saved for this epic:* Detalhes visuais (tamanho de fonte, espaçamento touch, badges de cor e indicador de idade) serão refinados na etapa de UX (`bmad-agent-ux-designer`).

### E03: Executor de ações seguro (`task_action.py`)
- **Capacidades:** `CAP-2`, `CAP-5` · **OKRs:** `OKR-2`, `OKR-4`
- **Entrega:** `task_action.py` validando `open|done` + `seq_id` inteiro não negativo, resolvendo sob `flock`, validando `https://` antes de `xdg-open`, concluindo no Azure (`WorkItemType` → estado) ou Google Tarefas, gravando *tombstone*, log higienizado e disparando re-sync imediato.
- **Verificação:** Testes unitários cobrindo *index shift*/tombstone, URL `file://`/`javascript:`/`http://` rejeitada, `seq_id` inválido e execução real de `open` e `done` via shortcuts `abrir-tarefa` e `concluir-tarefa`.
- **Dependências:** Contrato de `state.json` e `config.json` de E01.
- *Saved for this epic:* Avaliar gancho opcional `POST /api/notify` desligado por padrão até resposta da `OQ-4`.

### E04: Setup Linux, testes ponta a ponta e documentação
- **Capacidades:** `CAP-6` · **OKRs:** `OKR-4`, `OKR-5`
- **Entrega:** Templates `systemd --user` (`.service`/`.timer`), exemplo `config.example.json`, snippet pronto de shortcuts para `~/.config/PhoneBox/config.json`, script/checklist de verificação de ambiente (`az`, `token.json`, permissões `0600`, `DISPLAY`/`WAYLAND_DISPLAY`/`DBUS_SESSION_BUS_ADDRESS`) e README fiel ao PhoneBox real.
- **Verificação:** Walkthrough limpo em diretório de teste reproduzindo instalação em `<= 30 min` com todos os testes offline verdes.
- **Dependências:** E01, E02 e E03.
- *Saved for this epic:* Documentar explicitamente a criação do OAuth2 Desktop no Google Cloud Console (`QA-6`) e a ausência de *Push key* no widget **Custom HTML**.

---

## Premissas

Todas as premissas inferidas durante a execução headless estão registradas abaixo para validação rápida do Gil (além das premissas herdadas `PRE-1..PRE-6` de [brief-remote-tasks-widget.md](../brief-remote-tasks-widget/brief-remote-tasks-widget.md#L153-L164)):

| ID | Seção | Premissa (`[ASSUMPTION]`) | Impacto se falsa / Quando revisitar |
|---|---|---|---|
| **PRD-PRE-1** | OKRs | As faixas *Passable/Good/Excellent* de `OKR-1..OKR-5` refletem metas pessoais realistas para uso diário. | Baixo; ajustar números na revisão do PRD. |
| **PRD-PRE-2** | Escopo | A v1 suporta exclusivamente Linux (`PRE-6` do Brief). | Baixo; revisitar apenas após v1.0 estável. |
| **PRD-PRE-3** | INV-6, FR-12 | Todas as URLs abertas no desktop usam `https://` (Azure DevOps Cloud e Google Tarefas). | Se houver Azure DevOps Server interno em `http://`, permitir exceção explícita em `config.json` (allowlist de host). |
| **PRD-PRE-4** | FR-17 | Notificações via `POST /api/notify` entram como gancho opcional desligado por padrão na v1 até decisão em `OQ-4` (`QA-5`). | Baixo; pode ser ativado apenas via config se aprovado. |
| **PRD-PRE-5** | NFR-4 | Ambiente Linux alvo possui Python `>= 3.10` (padrão em distros atuais; `plano-remote-tasks-widget.md` citava `3.8+`). | Se precisar rodar em distro antiga com Python 3.8/3.9, ajustar type hints (`from __future__ import annotations`). |
| **PRD-PRE-6** | NFR-8 | Uso de `google-api-python-client`, `google-auth-httplib2` e `google-auth-oauthlib` é aceitável em venv dedicado para o Google Tarefas. | Baixo; alternativa futura seria `gtasks` CLI ou chamadas REST diretas com `refresh_token`. |

---

## Decisões adiadas, riscos e questões em aberto

### Questões em aberto (`OQ-N`)

Consolidando e rastreando as dúvidas do Brief ([QA-1..QA-6](../brief-remote-tasks-widget/brief-remote-tasks-widget.md#L166-L177)):

| ID | Origem | Questão | Dono | Quando necessária |
|---|---|---|---|---|
| **OQ-1** | `QA-1` | Qual é o process template do Azure DevOps, o estado exato de conclusão por `WorkItemType` (`Done`/`Closed`/`Resolved`) e se há necessidade de consultar múltiplos projetos/organizações na v1? | Gil | Antes de E01 (config real) |
| **OQ-2** | `QA-2` | No Google Tarefas, usar apenas `@default` ou configurar múltiplas listas separadas já na v1? | Gil | Antes de E01 / UX |
| **OQ-3** | `QA-3` | Incluir **data de vencimento (*due date*)**, prioridade ou filtros por origem já na v1 ou deixar para pós-v1? | Gil | Etapa de UX |
| **OQ-4** | `QA-5` | Ativar notificações no celular via `POST /api/notify` em falhas críticas (`auth_expired`, falha em `done`) ou manter apenas banner no widget + log local? | Gil | Etapa de Arquitetura / E03 |
| **OQ-5** | `QA-4` | Qual versão do PhoneBox Agent está instalada no desktop do Gil e como ela é iniciada (`systemctl --user`, launcher desktop ou manual)? | Gil | Antes de E04 / primeiro teste real |
| **OQ-6** | `QA-6` | Já existe projeto OAuth2 Desktop configurado no Google Cloud Console ou incluir guia completo de criação no README? | Gil | Antes de E04 |
| **OQ-7** | Novo | Qual valor máximo para `seq_id` (`999999` vs `99999`) e política preferida ao atingir o teto (wrap seguro pulando IDs ativos e *tombstones*)? | Arquiteto / E01 | Etapa de Arquitetura |

### Riscos transversais

| Risco | Impacto | Mitigação planejada |
|---|---|---|
| **Variáveis de sessão ausentes no `phonebox-agent`** (`DISPLAY`/`WAYLAND_DISPLAY`/`DBUS_SESSION_BUS_ADDRESS`/`PATH`) | Alto — `xdg-open` ou `az` falham silenciosamente no *fire-and-forget* | `NFR-9`, caminho absoluto do Python/CLI, log estruturado em `action.log` (`FR-16`) e checklist de diagnóstico em E04. |
| **Atualização do PhoneBox muda o contrato de `window.phonebox` ou `PushItem`** | Médio — widget para de renderizar | Fixar commit analisado (`e6f28406`) na doc, manter `schema_version` e testes de contrato baseados no envelope real `{ data, at, expiresAt }`. |
| **Token OAuth2 do Google em app modo *Testing* expira a cada 7 dias** | Médio — Google Tarefas entra em `auth_expired` frequentemente | `FR-8`/`FR-23` expõem `auth_expired` claramente sem apagar Azure; README de E04 documenta renovação de token e opção de status de app no GCP. |
| **Crescimento silencioso de tarefas acima de `64 KiB`** | Baixo/Médio — PhoneBox rejeita push com HTTP `400` | `INV-9`, `FR-7` (margem de `48 KiB`, truncamento e `max_items: 50`) e aviso no rodapé (`FR-24`). |
