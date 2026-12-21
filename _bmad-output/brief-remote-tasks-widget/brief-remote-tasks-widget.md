---
title: "Remote Tasks Widget — Product Brief"
template: brief
label: "Product Brief"
version: 1.4.0
status: draft
created: "2026-12-21"
updated: "2026-12-21"
stakes: "hobby / personal use"
language: "pt-BR"
sources:
  - "../../plano-remote-tasks-widget.md"
  - "../research/phonebox-integracao.md"
---

# Remote Tasks Widget — Product Brief

> **Status do documento:** `draft` (execução autônoma em modo headless; ver [Premissas](#premissas) e [Questões em aberto](#questões-em-aberto) para validação com o Gil antes do fechamento do PRD/arquitetura).  
> **Base factual:** Verificado contra o código-fonte do PhoneBox no commit `e6f2840675cca0c13f72362a6fc8cea1b89706ad` em [phonebox-integracao.md](../research/phonebox-integracao.md#L10-L12).

## Resumo executivo

O **Remote Tasks Widget** é um widget **Custom HTML** open source para o **PhoneBox** no Linux que transforma um celular Android de mesa em uma fila única e acionável de tarefas vindas do **Azure DevOps** (trabalho) e do **Google Tarefas** (vida pessoal). Com um toque no painel, o usuário abre a tarefa no navegador do computador ou a marca como concluída na origem, sem digitar tokens, sem instalar extensões extras e sem expor credenciais OAuth ou do Azure CLI ao iframe do WebView.

O problema que ele resolve é cotidiano e concreto: quem trabalha em Linux dividindo a rotina entre um board corporativo no Azure DevOps e uma lista pessoal no Google Tarefas perde foco alternando abas, apps e contextos só para conferir o próximo item ou dar baixa em algo encerrado. O PhoneBox já oferece um painel de mesa conectado ao desktop pela rede local, mas não traz uma fila unificada e acionável para essas duas fontes — e o plano inicial ([plano-remote-tasks-widget.md](../../plano-remote-tasks-widget.md)) falharia em execução por seis divergências reais com a API do PhoneBox (quatro delas bloqueadoras).

Na v1 (MVP), a solução entrega três peças mínimas e seguras: um coletor local em Python agendado por `systemd --user`, um executor local de ações acionado via shortcuts com parâmetro numérico sem shell, e um widget **Custom HTML** corrigido contra o contrato real do PhoneBox (`window.phonebox.on('push', ...)`, envelope `data`, IDs com hífen, `cmd`/`args` separados, `overflow-y: auto` e DOM construído com `textContent`). Tudo roda localmente na conta do usuário, com estado persistido em `~/.local/state/` (`0600`) e identificadores numéricos persistentes que eliminam o risco de concluir a tarefa errada após uma ressincronização.

## Problema

A rotina de desenvolvimento do Gil em Linux se divide entre duas caixas de entrada que não conversam entre si: os work items atribuídos a ele no **Azure DevOps** (trabalho) e os lembretes pessoais no **Google Tarefas** (vida pessoal) `[ASSUMPTION: PRE-1]`. Hoje, manter visibilidade e dar baixa nesses itens exige manter abas fixadas no navegador ou alternar entre dois aplicativos no celular, quebrando o fluxo de foco mesmo com um celular Android dedicado rodando **PhoneBox** sobre a mesa.

Um painel de mesa só cumpre seu papel quando reduz cliques sem introduzir novos riscos ou manutenção. Além disso, o primeiro rascunho técnico ([plano-remote-tasks-widget.md](../../plano-remote-tasks-widget.md)) assumiu comportamentos que não existem no PhoneBox real — como o evento `phonebox:data`, o payload cru sem envelope `data`, IDs com underscore (`abrir_tarefa`), comando e argumentos em um único campo e uma opção inexistente de *Push key* no widget **Custom HTML** ([phonebox-integracao.md](../research/phonebox-integracao.md#L14-L20)). Sem corrigir essa base logo no recorte de produto, o projeto entregaria um código que falha silenciosamente na primeira execução.

## Solução

Um widget **Custom HTML** (`type: "html"`) no dashboard do PhoneBox exibe uma lista escura, rolável e compacta unificando tarefas pendentes do Azure DevOps e do Google Tarefas, cada uma com badge de origem e subtítulo contextual. O usuário interage de duas formas diretas no celular:

- **Tocar no corpo da tarefa:** abre o link da tarefa no navegador padrão do desktop Linux (`xdg-open`).
- **Tocar no checkbox:** marca a tarefa como concluída diretamente na origem (Azure DevOps ou Google Tarefas) e dispara ressincronização imediata para atualizar o painel.

Por baixo dos panos, toda autenticação e acesso à rede externa ficam restritos aos scripts Python locais do usuário no Linux — nunca no WebView. O fluxo abaixo resume a fronteira de confiança validada no relatório de pesquisa ([phonebox-integracao.md](../research/phonebox-integracao.md#L13-L252)):

```mermaid
flowchart LR
    subgraph Cloud["Serviços externos"]
        ADO["Azure DevOps (CLI az)"]
        GT["Google Tarefas (API OAuth2)"]
    end

    subgraph Linux["Desktop Linux (mesmo uid do usuário)"]
        TMR["systemd --user timer"] --> SYNC["sync_tasks.py"]
        SYNC --> ADO
        SYNC --> GT
        SYNC --> STATE[("state.json (0600, atômico, seq_id persistente)")]
        SYNC -- "POST 127.0.0.1:8765/api/push/minhas_tarefas (<= 64 KiB)" --> AGENT["PhoneBox Agent"]
        AGENT -- "cmd + args separados, sem shell" --> ACT["task_action.py"]
        ACT --> STATE
        ACT -- "xdg-open (http/https validado)" --> BROWSER["Navegador"]
        ACT -- "concluir" --> ADO
        ACT -- "concluir" --> GT
        ACT -- "ressync imediato" --> SYNC
    end

    subgraph Phone["Celular Android (Desk Panel)"]
        WIDGET["Widget Custom HTML (sandbox allow-scripts)"]
    end

    AGENT -- "postMessage kind='push' (envelope {data,at,expiresAt})" --> WIDGET
    WIDGET -- "phonebox.run('abrir-tarefa'|'concluir-tarefa', seq_id)" --> AGENT
```

## O que o diferencia

Existem alternativas prontas, mas nenhuma entrega uma fila unificada, local-first e acionável no desk panel do PhoneBox sem duplicar dados em outro serviço:

| Alternativa | O que resolve bem | Onde fica aquém frente ao Remote Tasks Widget |
|---|---|---|
| **Abas fixadas no navegador** | Acesso completo e nativo ao Azure DevOps e Google Tarefas | Ocupa espaço de monitor, mistura contextos em abas separadas e não aproveita o painel de mesa sempre visível. |
| **Apps móveis oficiais (Azure / Google Tasks)** | Experiência móvel oficial com notificações | Dois apps isolados, exige desbloquear e alternar entre telas; não abre a tarefa diretamente no navegador do Linux. |
| **Widget nativo *Pushed value* (`type: "push"`) do PhoneBox** | Zero HTML customizado; lê uma `key` de push diretamente | Apenas exibição: não oferece clique por item com checkbox nem aciona `phonebox.run(id, value)` por tarefa ([phonebox-integracao.md](../research/phonebox-integracao.md#L41)). |
| **Agregadores SaaS (Todoist, TickTick, Notion, etc.)** | UX rica e apps em todas as plataformas | Exige conta externa, integrações de terceiros/Zapier e cria mais uma fonte de verdade fora do Azure DevOps e Google Tarefas. |
| **Remote Tasks Widget (este projeto)** | Fila única, acionável no desk panel, zero SaaS intermediário | Escopo deliberadamente enxuto; requer setup local único no Linux (`az`, OAuth2 Google e `config.json` do PhoneBox). |

**Diferencial real e honesto:** não é uma nova plataforma de produtividade — é uma **ponte mínima, auditável e open source** que combina três escolhas práticas:
1. **Isolamento de credenciais no host Linux:** `token.json` e sessão do Azure CLI nunca chegam ao WebView; o widget só vê título, subtítulo, origem e um inteiro `seq_id` (`min: 0`), sem acesso direto ao shell.
2. **Ação de verdade sem *race condition*:** usar um `seq_id` inteiro monotônico persistente (em vez de índice posicional `0..N` reatribuído a cada sync) evita concluir a tarefa errada quando a lista muda entre olhar o celular e tocar no checkbox ([phonebox-integracao.md](../research/phonebox-integracao.md#L269-L271)).
3. **Alinhamento factual com o PhoneBox:** projetado em cima do código real do agente Linux e da WebView (`e6f28406`), evitando os seis erros que quebram receitas genéricas de internet.

## Quem atende

### Persona primária — Gil (Gileade)
- **Contexto:** desenvolvedor em Linux que mantém um celular Android na mesa rodando **PhoneBox** como painel auxiliar. Usa **Azure DevOps** para demandas de trabalho e **Google Tarefas** para compromissos pessoais `[ASSUMPTION: PRE-1]`.
- **O que quer:** bater o olho no painel ao lado do monitor, enxergar o que está pendente em um único lugar, abrir o work item no navegador do PC ou concluir um item rápido com um toque — sem trocar de janela nem pensar em qual ferramenta aquela tarefa mora.
- **Como é "funcionar bem":** o painel está sempre atualizado, nunca conclui a tarefa errada, aguenta reinicializações do PC sem configuração manual e não exige lembrar de tokens ou comandos complexos.

### Público secundário — Comunidade open source do PhoneBox (Linux)
- Desenvolvedores que já usam PhoneBox no Linux e querem um exemplo funcional e seguro de widget **Custom HTML** bidirecional (`push` + `run(id, value)`), fácil de adaptar para outras fontes de tarefa `[ASSUMPTION: PRE-2]`.

## Critérios de sucesso

Como projeto pessoal open source (`hobby / personal use`), o sucesso é medido por sinais observáveis no uso diário — sem metas artificiais de negócio:

| ID | Critério observável | Como verificar |
|---|---|---|
| **CS-1 — Adoção diária** | Gil mantém o widget ativo no desk panel como ponto principal de checagem rápida das duas filas por pelo menos 2 semanas seguidas `[ASSUMPTION: PRE-3]`. | Uso real contínuo sem voltar a deixar abas dedicadas abertas só para monitorar pendências. |
| **CS-2 — Atualização confiável** | Novas tarefas criadas ou concluídas fora do painel aparecem refletidas no widget em até 2 minutos (intervalo padrão do timer) `[ASSUMPTION: PRE-4]`. | Criar/concluir 1 item em cada origem e cronometrar o reflexo no widget sem intervenção manual. |
| **CS-3 — Ações corretas e sem índice trocado** | Tocar em "abrir" abre exatamente a URL `http`/`https` do item no navegador do Linux; tocar em "concluir" marca exatamente o `seq_id` tocado na origem correta — mesmo se um sync ocorrer entre a renderização e o toque. | Teste manual + teste automatizado unitário cobrindo reordenação/remoção entre sync e ação. |
| **CS-4 — Resiliência a falhas parciais** | Se o Azure DevOps ou o Google Tarefas estiver indisponível/sem auth, a outra fonte continua sendo exibida e o erro fica registrado em log local (sem apagar a fila boa por acidente). | Simular falha em uma das fontes e confirmar que a lista da outra permanece visível no widget. |
| **CS-5 — Higiene de segurança** | Zero credenciais no widget; zero `innerHTML` com dados externos; `state.json` fora de `/tmp` com permissão `0600` e escrita atômica; validação estrita de URL (`http`/`https`). | Revisão de código + verificação de permissões (`stat -c '%a'`) + teste com título contendo `<img src=x onerror=...>`. |
| **CS-6 — Reprodutibilidade em máquina limpa** | Um usuário Linux com PhoneBox, `az` e OAuth2 Google configurados instala o widget seguindo apenas a documentação do repositório (incluindo snippet de `config.json` para os shortcuts com hífen e `systemd --user` timer). | Walkthrough limpo em conta/diretório de teste validando todos os passos do README. |

## Escopo

O recorte da v1 prioriza **confiabilidade real e segurança básica** em vez de acumular recursos — mas já inclui as correções obrigatórias descobertas na pesquisa para que o widget seja verdadeiramente usável desde o dia 1.

| Em escopo — v1 (MVP) | Pós-MVP (evolução futura) | Fora de escopo (não-objetivos) |
|---|---|---|
| Coletor `sync_tasks.py` lendo Azure DevOps (`az boards query`) e Google Tarefas (`@default` via API OAuth2) `[ASSUMPTION: PRE-5]` | Múltiplas listas do Google Tarefas e filtros configuráveis (por projeto, tag, data de vencimento) | App Android nativo ou fork do PhoneBox |
| Estado local em `~/.local/state/phonebox-tasks/state.json` (`0600`, escrita atômica, `fcntl.flock`) com **`seq_id` monotônico persistente** | Conectores plugáveis para novas fontes (GitHub Issues, Jira, Linear, lembretes locais) | Servidor intermediário em nuvem, banco de dados externo ou sincronização própria |
| Push via `POST http://127.0.0.1:8765/api/push/minhas_tarefas` com truncamento/limite (ex.: top 50 tarefas, bem abaixo de `64 KiB`) | Ordenação inteligente, agrupamento por origem, destaque de atraso e uso de `phonebox.attention(true)` em *Smart Stack* | Criação/edição completa de tarefas, comentários ou anexos pelo celular |
| Executor `task_action.py` com ações `open` (validando `http`/`https` antes do `xdg-open`) e `done` (seguido de ressync imediato) + log local de erros | Notificação de confirmação/falha no celular via `POST /api/notify` e ação de desfazer/reabrir | Suporte a Windows ou macOS na v1 (repositório focado em Linux) `[ASSUMPTION: PRE-6]` |
| Widget `Custom HTML` (apenas fragmento HTML, `overflow-y: auto`, `window.phonebox.on('push', ...)`, leitura de `entry.data.items`, DOM seguro com `textContent` e `addEventListener`) | Temas/opções visuais (`transparent`, compact mode) e indicador de "última atualização" / stale state | Expor `token.json` ou executar comandos arbitrários vindos da WebView |
| Configuração documentada para `abrir-tarefa` / `concluir-tarefa` (com `cmd` e `args` separados) + `systemd --user` timer (2 min) | Suporte opcional a conexão via LAN/Tailscale HTTPS (`8766` + `webhookToken`) | Painel web próprio para gerenciar o widget (tudo vive em arquivos locais/config) |

## Restrições técnicas e riscos conhecidos

Todos os itens abaixo foram verificados diretamente no código do PhoneBox ([phonebox-integracao.md](../research/phonebox-integracao.md#L237-L284)):

| Risco / Restrição | Evidência no PhoneBox | Mitigação exigida na v1 |
|---|---|---|
| **Contrato JS e envelope de `push` divergentes do plano** | Evento `phonebox:data` não existe; `D.push[key]` é `{ data, at, expiresAt }`. | Usar `window.phonebox.on('push', fn)` e ler `entry?.data?.items` com guarda defensiva. |
| **IDs de shortcut com `_` são rejeitados silenciosamente** | `Slug()` troca `[^a-z0-9]+` por `-`; `Id` é somente leitura na UI web (`settings.html:7736`). | Padronizar **`abrir-tarefa`** e **`concluir-tarefa`** e fornecer snippet pronto para `~/.config/PhoneBox/config.json`. |
| **Execução de shortcuts com `value` não usa shell** | `cmd` e `args` são separados (`UseShellExecute = false`); `{value}` não pode estar em `cmd` nem entre aspas. | Definir `cmd: "/usr/bin/python3"` e `args: "/caminho/task_action.py open {value}"` (e `done {value}`). |
| **Sem CSP no `Custom HTML` (risco de XSS)** | `W.html` usa `sandbox="allow-scripts"` sem meta/header CSP; `innerHTML` permitiria acionar `phonebox.run(...)`. | Construir DOM exclusivamente com `document.createElement`, `textContent` e `addEventListener`. |
| **Sem opção *Push key* e `overflow: hidden` padrão** | Widget `type: "html"` só tem 5 opções; `HTML_PRELUDE` já abre `<!doctype html>` e impõe `overflow: hidden`. | Enviar apenas fragmento HTML, ler `minhas_tarefas` direto no JS e definir `overflow-y: auto` na lista. |
| **`index shift` entre sync e toque** | `phonebox.run(id, value)` aceita apenas números finitos; índice `0..N` reatribuído pode concluir outro item. | Mapear cada tarefa para um **`seq_id` inteiro monotônico persistente** em `state.json` (com `min: 0`, `max` adequado ao limite de `±1e12`). |
| **Shortcuts são *fire-and-forget*** | `Process.Start` não tem timeout, não captura stdout/stderr e devolve HTTP `500` genérico só se falhar ao iniciar. | Logar saída/erros em arquivo local do `task_action.py`, aplicar timeout interno nas chamadas CLI/API e ressincronizar ao concluir. |
| **Limite de `64 KiB` no push e acesso local por `uid`** | `PushStore.MaxBytes = 64 * 1024`; loopback `127.0.0.1:8765` exige mesmo `uid` via `/proc/net/tcp`. | Truncar títulos longos, limitar quantidade de itens (ex.: 50) e rodar scripts com o mesmo usuário do `phonebox-agent`. |
| **Ambiente mínimo do `cron` e acesso gráfico para `xdg-open`** | `cron` não herda `PATH`, `DISPLAY`, `WAYLAND_DISPLAY` nem `DBUS_SESSION_BUS_ADDRESS`. | Usar **`systemd --user` timer** e verificar que o `phonebox-agent` herda variáveis da sessão gráfica. |
| **Risco de estado em `/tmp` e falha parcial silenciosa** | `/tmp` é compartilhado e não atômico; o rascunho em `plano-remote-tasks-widget.md` retorna `[]` em erro, apagando a lista boa. | Persistir em `~/.local/state/phonebox-tasks/state.json` (`0600`, escrita atômica + `flock`) e preservar o último snapshot válido da fonte que falhou. |

*(Nota sobre o contra-argumento mais forte — "por que não usar `url` apontando para um servidor web local?"*): subir um mini servidor HTTP local adicionaria superfície de rede, CORS e gerenciamento de ciclo de vida extra, sem ganho real frente ao pipeline nativo `push` + `run(id, value)` que já existe e já é autenticado por `uid` no PhoneBox.

## Visão

Se a v1 provar valor no dia a dia, o **Remote Tasks Widget** pode evoluir de um script pessoal para um **kit de referência open source para filas acionáveis no PhoneBox**:

- **Conectores modulares:** isolar a leitura/conclusão de cada serviço em adaptadores simples (Azure DevOps, Google Tarefas, GitHub Issues, Linear, todo.txt/arquivo local), preservando o mesmo contrato de `push` e `seq_id`.
- **Triagem mais útil no desk panel:** data de vencimento, destaque sutil para atrasadas, contador no topo, filtro rápido por origem e uso de `phonebox.attention(true)` dentro de um *Smart Stack* quando houver item crítico vencido.
- **Feedback fechado ao usuário:** usar `POST /api/notify` para confirmar falhas reais (ex.: token Google expirado, erro do Azure CLI) sem depender de abrir logs no terminal, além de um indicador discreto de idade dos dados no rodapé do widget.

## Premissas

Decisões inferidas durante a execução headless para destravar o brief sem interromper o Gil. Devem ser confirmadas ou ajustadas na revisão antes do PRD/arquitetura:

| ID | Seção afetada | Premissa (`[ASSUMPTION]`) | Risco se falsa / Quando revisitar |
|---|---|---|---|
| **PRE-1** | Problema, Quem atende | O principal ponto de atrito do Gil é alternar entre demandas de trabalho no Azure DevOps e tarefas pessoais no Google Tarefas durante o expediente no Linux. | Se houver outras fontes diárias indispensáveis (ex.: GitHub Issues, e-mail) ou se a prioridade for apenas visualização (sem concluir pelo celular), o escopo da v1 muda. Revisitar na validação do brief. |
| **PRE-2** | Quem atende | O projeto será mantido como repositório open source simples, utilizável por terceiros no Linux com PhoneBox, sem compromisso de suporte comercial ou empacotamento `.deb`/`.rpm` na v1. | Baixo risco; define apenas o nível de clareza do README e dos exemplos genéricos (sem caminhos hardcoded). Revisitar antes da publicação v1.0. |
| **PRE-3** | Critérios de sucesso | O prazo de 2 semanas de uso contínuo é um corte razoável para validar utilidade pessoal real do widget. | Baixo risco; critério pessoal ajustável pelo Gil. |
| **PRE-4** | Critérios de sucesso | Intervalo de sincronização de 2 minutos (herdado de [plano-remote-tasks-widget.md](../../plano-remote-tasks-widget.md#L297-L299)) oferece frescor suficiente sem gerar ruído nem bater em limites de API. | Se a latência do `az boards query` for lenta ou gerar consumo perceptível de bateria/CPU, aumentar para 5 min ou desacoplar frequência por fonte. Revisitar na arquitetura. |
| **PRE-5** | Escopo | Na v1, o Google Tarefas lê apenas a lista `@default` e o Azure DevOps consulta apenas work items atribuídos a `@me` não concluídos. | Se o Gil organizar tarefas em várias listas do Google ou múltiplos projetos/orgs no Azure DevOps, precisará configurar múltiplas listas/orgs já na v1. Revisitar antes do PRD/épicos. |
| **PRE-6** | Escopo | A v1 suporta exclusivamente Linux (alinhado ao ambiente do Gil e ao plano inicial). | Baixo risco; macOS/Windows têm caminhos de config, `xdg-open` e agendadores diferentes. Revisitar apenas após v1 estável. |

## Questões em aberto

Dúvidas reais que **não** podem ser respondidas apenas pelos insumos atuais e devem ser decididas pelo Gil antes de congelar o PRD/implementação:

| ID | Questão | Impacto | Dono | Quando revisitar |
|---|---|---|---|---|
| **QA-1** | Qual é o **process template** e o estado exato de conclusão do seu board no Azure DevOps (`Done`, `Closed`, `Resolved` ou outro), e você precisa consultar **mais de um projeto/organização**? | Alto — altera diretamente a query WIQL e o comando `az boards work-item update --state ...` ([plano-remote-tasks-widget.md](../../plano-remote-tasks-widget.md#L46-L54), [#L183-L188](../../plano-remote-tasks-widget.md#L183-L188)). | Gil | Antes do PRD / implementação do conector Azure |
| **QA-2** | No Google Tarefas, você usa apenas a lista padrão (`@default`) ou também listas separadas (ex.: *Compras*, *Pessoal*, *Estudos*)? | Médio — define formato de configuração e subtítulos/badges na fila unificada. | Gil | Antes do PRD / UX |
| **QA-3** | Além de título, origem e estado/subtítulo, você precisa ver **data de vencimento (due date)**, prioridade ou filtro por origem (Trabalho / Pessoal / Todas) já na v1? | Médio — influencia altura do card, UX e tamanho do payload (limite `64 KiB`). | Gil | Etapa de UX (`bmad-agent-ux-designer`) |
| **QA-4** | Qual versão do PhoneBox Agent está instalada no seu Linux e como ela é iniciada (`systemctl --user`, launcher desktop ou manual)? | Alto — valida se `DISPLAY`/`WAYLAND_DISPLAY`/`DBUS_SESSION_BUS_ADDRESS` e `PATH` estão presentes para `xdg-open` e `az` ([phonebox-integracao.md](../research/phonebox-integracao.md#L204), [#L281](../research/phonebox-integracao.md#L281)). | Gil | Antes da arquitetura / primeiro teste real |
| **QA-5** | Em caso de conclusão ou erro (ex.: token OAuth2 do Google expirado), você prefere apenas **atualizar a lista + log local** ou também enviar uma notificação ao celular via `POST /api/notify`? | Baixo/Médio — melhora visibilidade de falhas silenciosas dos shortcuts *fire-and-forget*. | Gil | Etapa de arquitetura / PRD |
| **QA-6** | Você já tem projeto configurado no Google Cloud Console (OAuth2 Desktop) para a Google Tasks API ou o setup inicial fará parte da documentação/checklist do projeto? | Baixo — impacta escopo de documentação e UX de onboarding. | Gil | Etapa de setup / histórias iniciais |
