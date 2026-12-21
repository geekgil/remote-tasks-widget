---
title: "Remote Tasks Widget — Architecture Spine"
template: arch-spine
label: "Architecture Spine"
version: 1.1.0
category: delivery
status: final
created: "2026-12-21"
updated: "2026-12-21"
license: "MITNC-1.0"
stakes: "hobby / personal use"
language: "pt-BR"
altitude: "standalone / iniciativa enxuta (remote-tasks-widget)"
sources:
  - "../../plano-remote-tasks-widget.md"
  - "../research/phonebox-integracao.md"
  - "../brief-remote-tasks-widget/brief-remote-tasks-widget.md"
  - "../prd-remote-tasks-widget/prd-remote-tasks-widget.md"
  - "../ux-remote-tasks-widget/ux-remote-tasks-widget.md"
  - "../ux-remote-tasks-widget/EXPERIENCE.md"
  - "../ux-remote-tasks-widget/DESIGN.md"
  - "../../docs/google-oauth-setup.md"
---

# Remote Tasks Widget — Architecture Spine

> **Status:** `final` (todas as questões `OQ-1`..`OQ-7` resolvidas e ambiente Linux mapeado; licença **`MITNC-1.0`** em [LICENSE](../../LICENSE); guia Google OAuth2 em [docs/google-oauth-setup.md](../../docs/google-oauth-setup.md)).  
> **Base factual:** Contrato do PhoneBox verificado contra o commit `e6f2840675cca0c13f72362a6fc8cea1b89706ad` em [phonebox-integracao.md](../research/phonebox-integracao.md#L10-L12).  
> **Escopo de rigor:** Stakes `hobby / personal use` — arquitetura enxuta, sem serviços extras, sem banco de dados e sem abstrações especulativas, fixando apenas os contratos onde `E01..E04` poderiam divergir de forma incompatível.

## Índice

- [Contexto e invariantes herdadas](#contexto-e-invariantes-herdadas)
- [Radar de acoplamento](#radar-de-acoplamento)
- [Paradigma de design e fronteiras](#paradigma-de-design-e-fronteiras)
- [Fronteiras de IA e componentes probabilísticos](#fronteiras-de-ia-e-componentes-probabilísticos)
- [Invariantes e decisões arquiteturais](#invariantes-e-decisões-arquiteturais)
- [Convenções de consistência](#convenções-de-consistência)
- [Stack](#stack)
- [Estrutura do repositório e operação](#estrutura-do-repositório-e-operação)
- [Índice de contratos](#índice-de-contratos)
- [Mapa de capacidades](#mapa-de-capacidades)
- [Decisões explicitamente adiadas](#decisões-explicitamente-adiadas)
- [Premissas](#premissas)
- [Questões em aberto](#questões-em-aberto)

---

## Contexto e invariantes herdadas

Este spine governa os quatro épicos enxutos (`E01..E04`) definidos no [PRD](../prd-remote-tasks-widget/prd-remote-tasks-widget.md#L270-L300), derivado do [Brief](../brief-remote-tasks-widget/brief-remote-tasks-widget.md), da especificação UX ([ux-remote-tasks-widget.md](../ux-remote-tasks-widget/ux-remote-tasks-widget.md), [EXPERIENCE.md](../ux-remote-tasks-widget/EXPERIENCE.md), [DESIGN.md](../ux-remote-tasks-widget/DESIGN.md)) e da pesquisa factual do PhoneBox ([phonebox-integracao.md](../research/phonebox-integracao.md)).

- **Não há `arch-enterprise` pai** nem código de produção prévio no repositório (apenas planejamento e pesquisa em `_bmad-output/` e `.research/phonebox`).
- **OKRs vinculantes** ([PRD — OKRs](../prd-remote-tasks-widget/prd-remote-tasks-widget.md#L56-L78)):
  - **Frescor da fila (`OKR-1`):** `Passable` ≤ 5 min (≥ 95%) · `Good` ≤ 2 min (≥ 98%).
  - **Precisão de ação (`OKR-2`):** `Passable` 100% em testes de corrida e 0 conclusões erradas · `Good` *tombstone* auditável + atualização ≤ 10 s.
  - **Continuidade parcial (`OKR-3`):** `Passable` fonte saudável 100% visível + cache da fonte com falha · `Good` motivo resumido visível no widget e em log.
  - **Adoção pessoal (`OKR-4`):** `Passable` ≥ 7 dias úteis · `Good` ≥ 14 dias consecutivos.
  - **Instalação limpa (`OKR-5`):** `Passable` ≤ 30 min · `Good` ≤ 15 min com script de verificação.
  - **Contramétricas:** `CM-1` = 0 erros `429`/quota por dia; `CM-2` = payload push sempre `<= 65536` bytes.
- **Invariantes herdadas** ([PRD — Invariantes](../prd-remote-tasks-widget/prd-remote-tasks-widget.md#L98-L111)): isolamento de credenciais (`INV-1`), renderização sem XSS (`INV-2`), execução sem shell (`INV-3`), parâmetro numérico estrito (`INV-4`), estabilidade de `seq_id` (`INV-5`), validação estrita de URL `https://` (`INV-6`), proteção `0600`/`0700` fora do repo e de `/tmp` (`INV-7`), preservação de fonte saudável (`INV-8`), teto de `64 KiB` / `32` níveis (`INV-9`) e IDs de shortcut em `[a-z0-9-]` (`INV-10`).
- **Substantivos compartilhados:** `TaskItem`, `seq_id`, `SourceStatus`, `PushItem`, shortcut de ação (`abrir-tarefa`, `concluir-tarefa`) e `config.json` ([PRD — Substantivos](../prd-remote-tasks-widget/prd-remote-tasks-widget.md#L175-L185)).

### Resolução das divergências factuais do PhoneBox

Todas as seis divergências encontradas em [phonebox-integracao.md](../research/phonebox-integracao.md#L237-L252) (mais riscos de segurança e concorrência) ficam formalmente fechadas pelas decisões abaixo:

| Divergência original | Realidade no PhoneBox (`e6f28406`) | Decisão vinculante |
|---|---|---|
| Global `window.PhoneBox` | Global é `window.phonebox` (minúsculo) | [AD-1](#ad-1--contrato-exato-de-push-e-eventos-com-o-phonebox) |
| Evento `phonebox:data` | Evento não existe; usa `window.phonebox.on('push', fn)` | [AD-1](#ad-1--contrato-exato-de-push-e-eventos-com-o-phonebox) |
| Payload cru em `data.push.<key>` | Envelope `{ data, at, expiresAt }` | [AD-1](#ad-1--contrato-exato-de-push-e-eventos-com-o-phonebox) |
| Shortcuts `abrir_tarefa` / `concluir_tarefa` | `Slug()` troca `_` por `-`; `Id` é somente leitura na UI | [AD-2](#ad-2--shortcuts-slugificados-execução-sem-shell-e-fila-fifo-no-widget) |
| `cmd` único com comando + args | `cmd` e `args` separados, `UseShellExecute = false` | [AD-2](#ad-2--shortcuts-slugificados-execução-sem-shell-e-fila-fifo-no-widget) |
| Opção *Push key* no widget Custom HTML | `type: "html"` não tem opção `key`; ler no JS | [AD-3](#ad-3--compatibilidade-com-html_prelude-e-sandbox-sem-csp) |
| `<!DOCTYPE html>` + sem `overflow-y: auto` | `HTML_PRELUDE` injeta doctype e `overflow: hidden` | [AD-3](#ad-3--compatibilidade-com-html_prelude-e-sandbox-sem-csp) |
| `innerHTML` e `onclick` inline | `W.html` não injeta CSP (risco de XSS chamar `phonebox.run`) | [AD-9](#ad-9--segurança-no-widget-e-no-executor) |
| `/tmp/phonebox_tasks.json` e índice `0..N` | Inseguro e sujeito a *index shift* | [AD-4](#ad-4--estado-local-atômico-em-xdg_state_home-e-alocador-seq_id) |

---

## Radar de acoplamento

Varredura das notas *Saved for this epic* do [PRD](../prd-remote-tasks-widget/prd-remote-tasks-widget.md#L274-L300):

| Sinal transversal | Épicos acoplados | Contrato que o governa |
|---|---|---|
| Schema de `config.json` (Azure `projects`/`include_work_item_types`/`default_complete_state: "Closed"`, Google `lists: ["*"]`, `notifications.enabled: true`) | E01, E03, E04 | [AD-5](#ad-5--formato-único-de-configuração-configjson-e-isolamento-de-segredos) |
| Schema de `state.json`, `seq_id`, `tasklist_id`/`list_title`, cooldown 6 h de `auth_expired`, *tombstone* 24 h e `flock` | E01, E03 | [AD-4](#ad-4--estado-local-atômico-em-xdg_state_home-e-alocador-seq_id) |
| Envelope `PushItem` + payload único `minhas_tarefas` (`<= 48 KiB`) alimentando múltiplas instâncias (`WIDGET_CONFIG`) | E01, E02 | [AD-1](#ad-1--contrato-exato-de-push-e-eventos-com-o-phonebox), [AD-3](#ad-3--compatibilidade-com-html_prelude-e-sandbox-sem-csp) |
| Notificação vistosa `POST /api/notify` (`enabled: true`, `wake`/`sound`/`vibrate`/`seconds: 12`, cooldown 6 h) | E01, E03 | [AD-8](#ad-8--agendamento-systemd---user-e-execução-filha-do-phonebox-agent) |
| Variáveis de sessão gráfica (**COSMIC Wayland**) + guia [docs/google-oauth-setup.md](../../docs/google-oauth-setup.md) | E03, E04 | [AD-7](#ad-7--conectores-desacoplados-e-isolamento-de-falhas-parciais), [AD-8](#ad-8--agendamento-systemd---user-e-execução-filha-do-phonebox-agent) |

---

## Paradigma de design e fronteiras

**Paradigma:** arquitetura local-first em **três camadas unidirecionais com estado em arquivo único** (CLI/daemon agendado → estado local JSON com *lock* → agente PhoneBox local → WebView *sandboxed*), sem servidor HTTP próprio, sem broker e sem processo residente além do `phonebox-agent` já existente.

- **Direção de dependência:** `cli`/`sync`/`action` → `core` (config, state, payload, url_guard, logging) ← `connectors` (`azure`, `google`). O widget `widget_tasks.html` é um consumidor passivo isolado em `srcdoc` que só fala com o host por `window.phonebox`.
- **Dono dos dados:**
  - Serviços externos (Azure DevOps / Google Tarefas) são a fonte da verdade das tarefas.
  - `state.json` é a fonte da verdade do mapeamento `seq_id → {source, source_scope, real_id, url}`, *tombstones* e status de saúde das fontes.
  - `PhoneBox.Agent` (`PushStore` / `~/.config/PhoneBox/data.json`) é a fonte da verdade do último `PushItem` entregue ao celular.
- **Auth e isolamento:** nenhum token, cookie ou comando de shell atravessa o `PhoneBox.Agent` rumo ao WebView. A fronteira HTTP local (`127.0.0.1:8765`) é isolada por `uid` no kernel Linux (`LocalPeer` via `/proc/net/tcp`).
- **Observabilidade (evidência dos OKRs):** logs JSON-line higienizados em `~/.local/state/phonebox-tasks/` (`sync.log`, `action.log`) com `generated_at`, duração, `source`, `status`, `error_code`, `seq_id` e `payload_bytes`, alimentando a medição de `OKR-1`, `OKR-2`, `OKR-3` e `CM-2`.

```mermaid
flowchart LR
    subgraph Cloud["Serviços externos"]
        ADO["Azure DevOps (CLI az)"]
        GT["Google Tarefas (REST v1 + OAuth2)"]
    end

    subgraph XDG["Arquivos privados do usuário (0700 / 0600)"]
        CFG["$XDG_CONFIG_HOME/phonebox-tasks/\nconfig.json · credentials.json · token.json"]
        ST["$XDG_STATE_HOME/phonebox-tasks/\nstate.json · state.lock"]
        LOG["$XDG_STATE_HOME/phonebox-tasks/\nsync.log · action.log"]
    end

    subgraph Host["Desktop Linux (mesmo uid)"]
        TMR["systemd --user timer (2 min)\n(fallback: cron)"] --> SYNC["phonebox-tasks sync"]
        SYNC --> CORE["core (config, state, payload, log)"]
        SYNC --> AZC["AzureConnector"] --> ADO
        SYNC --> GTC["GoogleTasksConnector"] --> GT
        CORE <--> CFG
        CORE <--> ST
        CORE --> LOG
        SYNC -- "POST 127.0.0.1:8765/api/push/minhas_tarefas\n(<= 48 KiB margem / 64 KiB teto)" --> AGENT["PhoneBox.Agent"]
        AGENT -- "UseShellExecute=false\ncmd + args separados" --> ACT["phonebox-tasks action"]
        ACT --> CORE
        ACT --> AZC
        ACT --> GTC
        ACT -- "xdg-open (https:// allowlist)" --> BR["Navegador"]
        ACT -. "re-sync não bloqueante (flock)" .-> SYNC
    end

    subgraph Phone["Android WebView (sandbox allow-scripts, sem CSP)"]
        W["widget_tasks.html\n(fragmento + DOM seguro + FIFO 350 ms)"]
    end

    AGENT -- "postMessage kind='push'\n{data, at, expiresAt}" --> W
    W -- "phonebox.run('abrir-tarefa'|'concluir-tarefa', seq_id)" --> AGENT
```

---

## Fronteiras de IA e componentes probabilísticos

*Não aplicável.* O runtime do **Remote Tasks Widget** é 100% determinístico e não utiliza LLM, RAG, embeddings nem loops agênticos.

---

## Invariantes e decisões arquiteturais

Cada decisão abaixo fecha um ponto real de divergência ou trade-off e foi verificada contra `OKR-1..OKR-5` e `INV-1..INV-10`.

### AD-1 — Contrato exato de push e eventos com o PhoneBox
- **Binds:** `E01`, `E02`, `all`
- **Prevents:** widget vazio ou congelado por leitura do evento inexistente `phonebox:data`, erro de unwrap do `PushItem`, ou HTTP `400` por estouro de limite do `PushStore`.
- **Rule:**
  1. O coletor publica via `POST http://127.0.0.1:<port>/api/push/<push_key>` (padrão `port = 8765`, `push_key = "minhas_tarefas"`, validada contra `^[A-Za-z0-9_.\-]{1,64}$`, `Content-Type: application/json`, sem header de auth).
  2. O corpo serializado em UTF-8 compacto (`separators=(",", ":")`) deve ter `<= 49152` bytes (48 KiB — margem de 75% sobre `PushStore.MaxBytes = 65536`), profundidade `<= 4` níveis (teto real: `32`) e usar apenas 1 chave (teto real: `200`). Se exceder `49152` bytes ou `max_items = 50`, trunca títulos (`120` chars), subtítulos (`80` chars) e descarta itens excedentes marcando `truncated: true` e `omitted_count`.
  3. O widget lê o estado inicial em `window.phonebox.data && window.phonebox.data.push && window.phonebox.data.push[PUSH_KEY]` e assina atualizações com `window.phonebox.on('push', handlePush)`.
  4. Todo acesso ao payload passa pelo unwrap defensivo do envelope camelCase `{ data, at, expiresAt }`: `const payload = entry && entry.data;`.
- **Why:** alinha diretamente ao código real do PhoneBox (`PushStore.cs`, `Program.cs:916`, `widgets/pc.js:31-51`, `main.js:5722`) e garante `INV-9` e `CM-2`.

### AD-2 — Shortcuts slugificados, execução sem shell e fila FIFO no widget
- **Binds:** `E02`, `E03`, `E04`
- **Prevents:** descarte silencioso de chamadas em `pc.js:166` (underscore inválido), falha de `ShortcutValues.Program()` (comando + args juntos) e perda de toques rápidos em checkboxes diferentes (`VALUE_GAP = 300 ms`).
- **Rule:**
  1. Os IDs de shortcut são exatamente `abrir-tarefa` e `concluir-tarefa` (regex `[a-z0-9-]+`, sem `_`), configurados via snippet em `~/.config/PhoneBox/config.json` (pois o campo `Id` é somente leitura na UI web).
  2. Cada shortcut separa `cmd` (caminho absoluto do Python do venv, ex.: `/home/<user>/.local/share/phonebox-tasks/venv/bin/python`) e `args` (`-m phonebox_tasks.cli action open {value}` ou `done {value}`), com `{value}` isolado e sem aspas, `toggle: false`, `value: { "min": 0, "max": 999999, "step": 1 }`. O PhoneBox executa com `UseShellExecute = false`.
  3. No widget, toda chamada a `window.phonebox.run(id, seqId)` passa por uma **fila FIFO por `id` com espaçamento mínimo de `350 ms`** (margem sobre `VALUE_GAP = 300 ms` e abaixo de `ValueRateGate.PerSecond = 4`).
  4. Toques repetidos em `abrir-tarefa` para o mesmo `seq_id` têm cooldown de `600 ms`. Toques em `concluir-tarefa` travam o `seq_id` em estado otimista (`completing`) por `15 s` até confirmação via push ou reversão com aviso.
- **Why:** elimina silent drop em toques consecutivos (`q.v` sobrescrito no `HTML_PRELUDE`), protege `INV-3`, `INV-4`, `INV-10` e `NFR-3`.

### AD-3 — Compatibilidade com `HTML_PRELUDE`, múltiplas instâncias e sandbox sem CSP
- **Binds:** `E02`, `E04` (resolve **`OQ-3`** e **`UX-OQ-2`**)
- **Prevents:** HTML duplicado, lista cortada sem scroll, conflito de gesto com troca de página e documentação incorreta sobre opção *Push key*.
- **Rule:**
  1. Confirmado no código-fonte do PhoneBox (`widgets.json` + `widgets/pc.js`): o widget `Custom HTML` (`type: "html"`) **não é singleton** e aceita múltiplas instâncias independentes no painel. Um **único backend** (`sync.py`, `state.json` com `seq_id` global, chave `minhas_tarefas`, shortcuts `abrir-tarefa`/`concluir-tarefa`) alimenta quantas instâncias o usuário posicionar (ex.: 2 cards lado a lado no Galaxy Tab S6 Lite landscape).
  2. Os fragmentos contêm apenas `<style>`, markup e `<script>`, sem `<!DOCTYPE html>`, `<html>` ou `<head>`.
  3. No topo do `<script>`, o objeto `WIDGET_CONFIG` controla a variante: `{ source: "all" | "azure" | "google", groupBy: "auto" | "list" | "type" | "none", title: "auto" }`, entregando 3 variantes prontas:
     - `widget/widget_tasks.html` (unificado `all`);
     - `widget/widget_azure.html` (só `azure`);
     - `widget/widget_google.html` (só `google`, agrupado por listas).
  4. Banners de erro/status filtram apenas a(s) fonte(s) daquela instância. Cabeçalhos de seção por categoria/lista (`24–26 px`, ex.: `ESTUDOS (2)`) são **colapsáveis ao toque** para preservar altura em telas paisagem (~360–412 dp).
  5. O CSS sobrescreve o `overflow: hidden` do `HTML_PRELUDE` com `.rt-root { display: flex; flex-direction: column; height: 100%; overflow: hidden; }` e `.rt-list { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior-y: contain; touch-action: pan-y; }`.
  6. Caso o usuário habilite `swipe: true`, altera apenas `touch-action` para `pan-x pan-y` `[ASSUMPTION: ARCH-PRE-1]`.
  7. A constante `PUSH_KEY = "minhas_tarefas"` fica declarada no topo do script (pois o widget `type: "html"` não possui opção `key` / *Push key*).
- **Why:** segue `widgets/pc.js:29-51`, `widgets.json:54`, `EXPERIENCE.md` e resolve `OQ-3`/`UX-OQ-2` sem duplicar backend nem chaves de push.

### AD-4 — Estado local atômico em `$XDG_STATE_HOME` e alocador `seq_id`
- **Binds:** `E01`, `E03` (resolve formalmente **`OQ-7`** do PRD)
- **Prevents:** corrupção de estado por escrita concorrente (`sync` vs `action`), exposição em `/tmp` e conclusão da tarefa errada por *index shift*.
- **Rule:**
  1. Estado reside em `${XDG_STATE_HOME:-$HOME/.local/state}/phonebox-tasks/state.json`, dentro de diretório criado com `0700` e arquivo com `0600`.
  2. Toda leitura-modificação-escrita adquire `fcntl.flock(LOCK_EX)` em `state.lock` (arquivo separado `0600`, para que o inode nunca mude com `os.replace`) usando retry com polling de `50 ms` até timeout de `5 s`.
  3. Escrita é sempre atômica: cria arquivo temporário no mesmo diretório (`tempfile.NamedTemporaryFile(dir=state_dir, delete=False)`), aplica `os.fchmod(fd, 0o600)`, faz `flush()` + `os.fsync(fd)`, fecha e executa `os.replace(tmp_path, state_path)`. Em exceção, remove o temporário no `finally`.
  4. **Alocador `seq_id` (resolução de `OQ-7`):** faixa fixa `0..999999` (`MAX_SEQ_ID = 999999`), janela mínima de *tombstone* de `86400 s` (`24 h`).
     - Cada nova chave lógica `(source, source_scope, real_id)` recebe o cursor `next_seq_id` e incrementa `next_seq_id = (next_seq_id + 1) % (MAX_SEQ_ID + 1)`.
     - Antes de reutilizar um candidato, o alocador purga *tombstones* com `now - deleted_at >= 86400` e verifica que o candidato não está em `items` (ativos) nem em `tombstones` (recentes). Se colidir, avança circularmente pulando ocupados. Se todos os `1_000_000` slots estiverem ocupados, falha explicitamente sem sobrescrever nada.
  5. Um item só vira *tombstone* quando `done` confirma sucesso na origem **ou** quando o conector correspondente completa uma coleta com `status == "ok"` e o item não aparece mais na resposta. Falhas de coleta nunca geram *tombstone*.
  6. Cada item Google persiste `tasklist_id` e `list_title` em `state.json` (garantindo que `complete()` atualize a tarefa na lista real e não em `@default`), e cada fonte mantém `last_auth_notify_at` (epoch s) em `state.json` para o cooldown anti-spam de `6 h` (`AD-8`), resetado assim que a fonte volta a `ok`.
- **Why:** mesmo com 100 novas tarefas/dia, o primeiro wrap leva ~27 anos; o uso de `state.lock` separado evita a falha clássica de `flock` sobre um arquivo substituído por `os.replace`. Atende `INV-5`, `INV-7`, `OKR-2`.

### AD-5 — Formato único de configuração (`config.json`) e isolamento de segredos
- **Binds:** `E01`, `E03`, `E04`
- **Prevents:** divergência entre `config.toml` e `config.json`, dependência extra de TOML em Python 3.10 e vazamento de tokens OAuth.
- **Trade-off avaliado:**

| Critério | `config.json` (escolhido) | `config.toml` (descartado) |
|---|---|---|
| Stdlib Python `>= 3.10` | Leitura e escrita nativas (`json`) | `tomllib` só existe em Python `>= 3.11` e é somente leitura |
| Consistência com o ecossistema | Mesmo formato de PhoneBox (`config.json`, `data.json`), `state.json`, `credentials.json` e `token.json` | Dois formatos distintos de configuração para o usuário editar |
| Comentários inline | Não suporta (mitigado por `config.example.json` + README) | Suporta nativamente (`#`) |
| Validação de esquema | Simples (dicts validados em `core/config.py`) | Igual |

- **Rule:**
  1. Adotar um único formato: **`config.json`** em `${XDG_CONFIG_HOME:-$HOME/.config}/phonebox-tasks/config.json` (override opcional via `--config` ou `PHONEBOX_TASKS_CONFIG`), em diretório `0700` e arquivo `0600`.
  2. Segredos OAuth (`credentials.json`, `token.json`) ficam no mesmo diretório privado `0700` (ou caminhos explícitos validados fora do repo Git e fora de `/tmp`), com permissão `0600` aplicada na gravação/refresh do token e aviso/falha se `credentials.json` ou `token.json` tiver permissão de grupo/outros (`mode & 0o077 != 0` gera alerta em log ou recusa em modo estrito `[ASSUMPTION: ARCH-PRE-2]`).
  3. O validador em `core/config.py` verifica tipos, faixas (`sync_interval_s >= 60`, `max_items <= 200`, `push_key` regex), e recusa caminhos dentro de `/tmp`.
- **Why:** mantém zero dependência de parser, cumpre `FR-25`, `INV-7` e `NFR-4` (`Python >= 3.10`) sem misturar formatos.

### AD-6 — Interface mínima de conectores e estratégia `AzureConnector`
- **Binds:** `E01`, `E03`
- **Prevents:** acoplamento forte entre orquestração e SDKs externos, além de PATs em texto claro desnecessários no disco.
- **Trade-off avaliado (Azure DevOps):**

| Critério | CLI `az boards` (primária escolhida) | REST API + PAT (alternativa pós-v1) |
|---|---|---|
| Credenciais | Reaproveita sessão/SSO/MFA do `az login` (zero PAT no repo/config) | Exige gerar, guardar e rotacionar PAT em `0600` |
| Latência típica | Maior (~1–3 s de cold start por chamada) | Baixa (~150–400 ms) |
| Dependência | Binário `az` + extensão `azure-devops` já instalados | Apenas HTTP stdlib/`requests` |

- **Rule:**
  1. Ambos os conectores implementam o protocolo mínimo `TaskConnector`: `fetch() -> list[FetchedTask]` e `complete(task: StoredTask) -> None` (sem hierarquia abstrata nem plugin loader dinâmico).
  2. `AzureConnector` é implementado via `subprocess.run([cli_path, "boards", ...], shell=False, capture_output=True, text=True, timeout=...)` com `timeout = 20 s` (query) e `15 s` (update). **Sempre passar `--detect false`** (e `--project ""` quando `projects: []` para consultar todos os projetos da organização) e **parsear exclusivamente `stdout`**, pois o `az` emite `WARNING: Auto-detect was enabled...` fora de um repositório git do ADO.
  3. **Filtro e estado padrão (`OQ-1`):** organização única (`https://sua-org.visualstudio.com` ou `https://dev.azure.com/sua-org`), filtro opcional `projects: ["Meu Projeto"]` via WIQL `[System.TeamProject] IN (...)`, `include_work_item_types: ["Task", "Deliverable", "Bug"]` por padrão (excluindo containers macro), `exclude_states: ["Closed", "Done", "Removed"]` e estado de conclusão padrão **`default_complete_state: "Closed"`** (com `complete_state_by_type` opcional para templates Scrum/`Done`).
  4. **URL de abertura por item:** construída dinamicamente usando `System.TeamProject` com `urllib.parse.quote(project, safe="")` no formato `{org_url}/{encoded_project}/_workitems/edit/{id}`, suportando projetos com espaços e múltiplos projetos na mesma organização.
  5. `stderr` do `az` é sanitizado e classificado: strings contendo `az login`, `AADSTS`, `TF400813`, `401` ou `Unauthorized` mapeiam para `error_code = "auth_expired"`; `TimeoutExpired` mapeia para `"timeout"`; demais falhas mapeiam para `"cli_error"`.
- **Why:** mais seguro e rápido de configurar no fluxo corporativo existente do Gil; REST API com PAT fica registrada em [Decisões explicitamente adiadas](#decisões-explicitamente-adiadas) caso a latência do `az` incomode no uso real (`CM-1`/`OKR-1`).

### AD-7 — `GoogleTasksConnector` via OAuth2 Desktop + REST direto e isolamento de falhas
- **Binds:** `E01`, `E03`
- **Prevents:** abertura acidental de navegador em execução headless (`systemd`/shortcut), dependência depreciada `google-auth-httplib2` e apagamento da fila boa em falha parcial.
- **Trade-off avaliado (Google Tasks client):**
  - `google-api-python-client` + `google-auth-httplib2`: adiciona descoberta dinâmica e puxa `google-auth-httplib2` (explicitamente depreciado no PyPI).
  - **`google-auth` + `google-auth-oauthlib` + chamadas REST diretas com `urllib.request` (escolhido)** `[ASSUMPTION: ARCH-PRE-3]`: mantém o fluxo oficial OAuth2 Desktop e o refresh automático de credenciais, elimina discovery docs e o pacote depreciado, garante `timeout=15` determinístico em cada request e torna o mock em `pytest` trivial (3 endpoints REST: `GET /tasks/v1/users/@me/lists`, `GET /tasks/v1/lists/{id}/tasks` e `PATCH /tasks/v1/lists/{id}/tasks/{taskId}`).
- **Rule:**
  1. Fluxo OAuth2 interativo só executa via subcomando explícito **`phonebox-tasks auth google`**, nunca dentro de `sync` ou `action` (passo a passo completo em [docs/google-oauth-setup.md](../../docs/google-oauth-setup.md)). Ao salvar ou atualizar `token.json` após refresh, usa escrita atômica com permissão `0600`.
  2. **Múltiplas listas (`OQ-2`):** `GoogleTasksConnector.fetch()` consulta `GET /tasks/v1/users/@me/lists` e sincroniza todas as listas selecionadas em `google.lists` (padrão `["*"]` = todas as listas do usuário, ou lista explícita de nomes/IDs). Cada item persiste `tasklist_id` e `list_title` em `state.json` (para que `complete()` atualize o `tasklist_id` real, nunca `@default` hardcoded) e envia `group` / `list_title` no payload de push.
  3. Em `sync` e `action`, se `token.json` não existir, estiver corrompido ou o refresh retornar `RefreshError`/`invalid_grant`/`401`, o conector levanta `ConnectorAuthError("auth_expired")` sem travar nem abrir navegador.
  4. **Isolamento de falhas parciais:** `sync` executa cada conector habilitado dentro de `try/except` independente. Quando um conector falha:
     - mantém intactos os itens ativos anteriores daquele conector em `state.json`;
     - atualiza `sources.<nome>.status` para `"auth_expired"` ou `"error"` (mantendo `last_ok_at` original);
     - segue normalmente para o outro conector e publica o payload combinado ao PhoneBox.
  5. Se a idade desde `last_ok_at` de uma fonte saudável ultrapassar `3 * sync_interval_s` sem sucesso, `status` muda para `"stale"`.
- **Why:** reduz dependências, evita travamentos headless e cumpre `INV-8`, `FR-8`, `OKR-3`.

### AD-8 — Agendamento `systemd --user` e execução filha do `PhoneBox.Agent`
- **Binds:** `E01`, `E03`, `E04`
- **Prevents:** falhas silenciosas de `PATH`/`DISPLAY`/`WAYLAND_DISPLAY`, corrida entre `cron` e suspensão do notebook e perda de diagnóstico no *fire-and-forget* do PhoneBox.
- **Rule:**
  1. **Primário recomendado:** unidade `systemd --user` (`phonebox-tasks-sync.service` tipo `oneshot` + `phonebox-tasks-sync.timer` com `OnBootSec=30s`, `OnUnitActiveSec=2min`, `Persistent=true`, `AccuracySec=15s`, `TimeoutStartSec=45s`). O service define `PATH` explícito incluindo `~/.local/bin:/usr/local/bin:/usr/bin:/bin` e logs estruturados vão tanto para `sync.log` quanto para `journalctl --user -u phonebox-tasks-sync.service`.
  2. **Fallback documentado:** entrada `crontab` com `PATH`, `XDG_CONFIG_HOME`, `XDG_STATE_HOME` e caminho absoluto do Python do venv (sem depender de variáveis de sessão gráfica, pois `sync` não usa `xdg-open`).
  3. **Executor (`phonebox-tasks action`) como filho do `phonebox-agent`:** herda `DISPLAY`, `WAYLAND_DISPLAY`, `DBUS_SESSION_BUS_ADDRESS` e `PATH` do agente. Como o `Process.Start` do PhoneBox é *fire-and-forget* (sem timeout e sem capturar stdout/stderr), o executor aplica timeouts internos (`flock` 5 s, Azure/Google 15 s, push/notify 5 s) e grava cada tentativa em `action.log` (`0600`, rotação `1 MiB x 3`).
  4. **Re-sync pós-ação:** após `done` com sucesso (ou ao receber `seq_id` em *tombstone*), o executor chama `run_sync()` diretamente no mesmo processo **após liberar o lock** — evitando fork extra e garantindo que `action` aguarde no máximo o tempo de um sync para refletir o novo estado (alternativa: `systemctl --user start --no-block phonebox-tasks-sync.service` se `phonebox-tasks` quiser retornar imediatamente). **Padrão escolhido:** chamada síncrona a `run_sync()` dentro do próprio `task_action` após gravar *tombstone* (e opcionalmente push imediato otimista do estado local antes do sync completo? Não precisa — `state.json` já marcou *tombstone*, basta um `publish_state()` rápido `< 50 ms` antes de `run_sync()` ou `run_sync()` direto sob timeout total de `25 s`, satisfazendo `OKR-2 Good`: atualização `<= 10 s`!).
  5. **Notificações vistosas via `POST /api/notify` (`OQ-4`):** `notifications.enabled = true` por padrão no `config.json`. Usa todas as propriedades de destaque suportadas por `handleNotify()` (`main.js:2530-2571`):
     ```json
     {"title": "...", "text": "...", "level": "error", "sound": true, "vibrate": true, "wake": true, "seconds": 12}
     ```
     (toast vermelho de `12 s`, som forçado mesmo com `notifySound` global desligado, vibração dupla intensa `'0,90,90,90,90,160'`, acorda tela noturna por `30 s` + `undim()` e registra no histórico de notas do PhoneBox). Disparo **imediato** em qualquer falha de ação do usuário (`action.py` `done`/`open`) e disparo com **cooldown anti-spam de `6 h`** em `sync.py` para `auth_expired` (persistido em `state.json` e resetado ao recuperar).
  6. **Ambiente Linux mapeado localmente (`OQ-5`):** `PhoneBoxAgent 0.11.8` em `~/.local/share/PhoneBox/app/PhoneBoxAgent`, gerenciado por `systemd --user` (`~/.config/systemd/user/phonebox.service`, `After=graphical-session.target`), porta `8765` (`lan.enabled: true`), sessão gráfica **COSMIC Wayland** (`WAYLAND_DISPLAY=wayland-1`, `DISPLAY=:1`, `DBUS_SESSION_BUS_ADDRESS` e `PATH` completos herdados pelos shortcuts). `az` CLI `2.94.1` + extensão `azure-devops 1.0.11`.
- **Why:** `publish_state()` imediato + `sync` garante feedback visual em < 1 s mesmo se uma das nuvens estiver lenta, sem complexidade de fila IPC.

### AD-9 — Segurança no widget e no executor
- **Binds:** `E02`, `E03`, `E04`
- **Prevents:** XSS dentro do iframe sem CSP (acionando `window.phonebox.run`), execução de protocolo arbitrário via `xdg-open`, injeção de flags/shell e vazamento de segredos em logs.
- **Rule:**
  1. **Widget (`INV-2`):** proibido usar `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, `new Function` ou atributos inline `on*`. Todo nó DOM nasce via `document.createElement`, textos via `textContent` e eventos via `addEventListener`.
  2. **Validação de `seq_id` (`INV-4`):** widget verifica `Number.isInteger(seqId) && seqId >= 0 && seqId <= 999999`; executor valida `sys.argv` com exatamente 2 args (`open|done` e `^[0-9]{1,7}$` dentro de `[0, 999999]`).
  3. **Allowlist estrita de URL antes de `xdg-open` (`INV-6`):** `url_guard.validate_url(raw_url, allowed_hosts)` exige:
     - parsing via `urllib.parse.urlsplit` sem exceção;
     - `scheme == "https"` (exato, case-insensitive normalizado);
     - `hostname` não vazio, sem `username`/`password`, sem caracteres de controle (`ord(c) < 32` ou `127`) e sem espaços;
     - `hostname` correspondendo à allowlist configurável `security.allowed_url_hosts` (padrão: `["dev.azure.com", "*.visualstudio.com", "tasks.google.com"]` `[ASSUMPTION: ARCH-PRE-4]`). Qualquer falha registra motivo em `action.log` e encerra com exit code != 0 sem chamar `xdg-open`.
  4. **Execução (`INV-3`):** `subprocess.run(["xdg-open", validated_url], shell=False, timeout=10)`.
  5. **Sanitização de logs (`NFR-6`):** filtro `redact_secrets(text)` mascara padrões `Bearer ...`, `token`, `refresh_token`, `access_token`, `client_secret`, `webhookToken` e `Authorization` antes de gravar em `sync.log`, `action.log` ou em `error_summary` (truncado em `90` chars) enviado ao widget.
- **Why:** fecha o vetor de XSS no `W.html` sem CSP e protege contra URLs malformadas vindas de fontes externas.

---

## Convenções de consistência

| Preocupação | Convenção |
|---|---|
| **Nomes de arquivos / módulos** | `snake_case` em Python (`sync.py`, `url_guard.py`); `kebab-case` nos IDs de shortcut (`abrir-tarefa`, `concluir-tarefa`) e unidades systemd (`phonebox-tasks-sync.service`). |
| **Chave de push** | `minhas_tarefas` (padrão configurável; `_` permitido em push keys, proibido em shortcut IDs). |
| **IDs internos** | `seq_id` inteiro `0..999999` (`int` no JSON); chave lógica de deduplicação `(source, source_scope, real_id)` como string `"{source}:{scope}:{real_id}"`. |
| **Datas / timestamps** | ISO 8601 UTC (`2026-12-21T15:30:00Z`) para leitura humana/logs + `generated_at_ms` (epoch ms UTC) para cálculo direto de obsolescência no JS sem ambiguidade de timezone. |
| **Envelope de erro interno** | `ConnectorError(code, summary)` com `code` em `{"auth_expired", "timeout", "http_error", "cli_error", "invalid_payload"}` e `summary` higienizado `<= 90` chars. |
| **Logging e rotação** | JSON-line UTF-8 via `logging.handlers.RotatingFileHandler(maxBytes=1_048_576, backupCount=3)` em `$XDG_STATE_HOME/phonebox-tasks/{sync,action}.log` (`0600`). |
| **Permissões** | Diretórios de config/state: `0700`; arquivos sensíveis (`config.json`, `state.json`, `state.lock`, `credentials.json`, `token.json`, `*.log`): `0600`. |
| **Configuração** | Arquivo único `config.json`; nunca ler env vars ad-hoc para segredos quando houver arquivo `0600`. Flags CLI explícitas: `--config`, `--dry-run`. |
| **Subcomandos CLI** | Entrada única `python -m phonebox_tasks.cli` com `sync`, `action <open|done> <seq_id>`, `auth google` e `doctor` (checagem de ambiente/permissões/PhoneBox). |
| **Contratos de versão** | Campo `"schema_version": 1` tanto em `state.json` quanto no payload de push. |

---

## Stack

Versões verificadas em `2026-12-21` no ambiente local e no PyPI:

| Componente | Versão | Uso / Justificativa |
|---|---|---|
| **Python** | `3.12.3` (local) · suporte `>= 3.10` | Runtime dos coletores e executor; `urllib`, `json`, `fcntl`, `subprocess`, `logging` da stdlib. |
| **uv** | instalado em `~/.local/bin/uv` | Gerenciador rápido de venv e dependências (fallback: `python3 -m venv` + `pip`). |
| **google-auth** | `2.63.7` (PyPI, `>=2.35,<3`) | Carregamento, validação e refresh automático de credenciais OAuth2 Desktop. |
| **google-auth-oauthlib** | `1.6.0` (PyPI, `>=1.2,<2`) | Fluxo explícito `phonebox-tasks auth google` (`InstalledAppFlow`). |
| **Azure CLI (`az`)** | `2.94.1` (`azure-devops 1.0.11`) | `AzureConnector` sem PAT em texto claro (`--detect false`, parse apenas `stdout`). |
| **PhoneBox.Agent** | `0.11.8` (`~/.local/share/PhoneBox/app/PhoneBoxAgent`; ref. código `e6f28406`) | Host local (`127.0.0.1:8765`, `lan.enabled: true`), `systemd --user` (`phonebox.service`), `COSMIC Wayland`. |
| **systemd --user** | nativo do Linux | Agendamento primário (`timer` + `service`), com fallback documentado para `cron`. |
| **xdg-open** | `xdg-utils` do host | Abertura de URLs `https://` validadas no navegador padrão. |
| **pytest** | `9.2.0` (PyPI, dev) | Testes unitários offline (conectores com mocks, `seq_id`, lock, payload, URL guard). |
| **Node.js** | `24.24.0` (local, dev) | Checagem estática e testes `node --test` da lógica JS pura do widget (zero `npm install`!). |

> *Nota sobre `google-auth-httplib2` (`0.4.4`):* marcado como depreciado no PyPI; não é declarado nem instalado graças ao uso direto de REST + `urllib.request` em `GoogleTasksConnector` ([AD-7](#ad-7--googletasksconnector-via-oauth2-desktop--rest-direto-e-isolamento-de-falhas)).

---

## Estrutura do repositório e operação

### Árvore de diretórios mínima

```text
remote-tasks-widget/
├── pyproject.toml                       # Metadados, deps mínimas (google-auth, google-auth-oauthlib) e dev (pytest)
├── src/
│   └── phonebox_tasks/
│       ├── __init__.py
│       ├── cli.py                       # Subcomandos: sync, action, auth google, doctor
│       ├── config.py                    # Carregamento/validação de config.json e checagem de permissões
│       ├── state.py                     # state.json (0600), state.lock (flock), escrita atômica, alocador seq_id
│       ├── payload.py                   # Montagem, truncamento <= 48 KiB e POST /api/push/<key> (+ /api/notify opcional)
│       ├── url_guard.py                 # Allowlist https:// + host + sanitização antes de xdg-open
│       ├── log_utils.py                 # RotatingFileHandler (1 MiB x 3, 0600) + redact_secrets
│       ├── sync.py                      # Orquestração isolada dos conectores + atualização do estado/push
│       ├── action.py                    # Execução open|done + tombstone + publish/re-sync imediato
│       └── connectors/
│           ├── __init__.py
│           ├── base.py                  # Protocol TaskConnector, FetchedTask, ConnectorError
│           ├── azure.py                 # AzureConnector (CLI az boards, mapeamento WorkItemType)
│           └── google_tasks.py          # GoogleTasksConnector (OAuth2 Desktop + REST v1 via urllib)
├── widget/
│   ├── widget_tasks.html                # Variante unificada (source: "all", groupBy: "auto")
│   ├── widget_azure.html                # Variante só Azure DevOps (source: "azure")
│   └── widget_google.html               # Variante só Google Tarefas (source: "google", groupBy: "list")
├── config/
│   ├── config.example.json              # Template comentado por chaves/README (sem segredos)
│   └── phonebox-shortcuts.example.json  # Snippet pronto para ~/.config/PhoneBox/config.json
├── systemd/
│   ├── phonebox-tasks-sync.service      # Unit oneshot com PATH explícito e TimeoutStartSec=45s
│   └── phonebox-tasks-sync.timer        # Timer 2 min com Persistent=true
├── scripts/
│   └── install.sh                       # Cria venv, dirs 0700, copia templates (sem sobrescrever config) e checa doctor
└── tests/
    ├── test_state_seq_id.py             # Alocador monotônico, tombstone 24 h, wrap circular, flock/concorrência
    ├── test_payload.py                  # Margem 48 KiB, truncamento, envelope schema_version, HTTP mock
    ├── test_url_guard.py                # Rejeição file://, javascript:, http://, userinfo, hosts fora da allowlist
    ├── test_log_redact.py               # Garante zero vazamento de tokens em logs/error_summary
    ├── test_azure_connector.py          # Mock subprocess az, WorkItemType->state, detecção auth_expired
    ├── test_google_connector.py         # Mock REST v1, refresh token 0600, invalid_grant -> auth_expired
    ├── test_sync_isolation.py           # Falha parcial preserva cache e fonte saudável (INV-8)
    ├── test_action.py                   # Validação argv/seq_id, tombstone, open/done, re-sync
    └── widget_check.test.mjs            # node --test: proíbe innerHTML/onclick/phonebox:data e testa envelope/FIFO/stale
```

*(Nota: em `widget/widget_tasks.html`, o fragmento colado no PhoneBox continua 100% autocontido; o teste `widget_check.test.mjs` analisa e exercita o `<script>` extraído diretamente de `widget_tasks.html` para evitar duplicação entre `widget_core.js` e o arquivo real!)*

### Entidades principais (ER)

```mermaid
erDiagram
    CONFIG ||--o{ GOOGLE_LIST : configures
    CONFIG ||--o{ AZURE_STATE_MAP : maps
    STATE ||--o{ SOURCE_STATUS : tracks
    STATE ||--o{ STORED_TASK : holds
    STATE ||--o{ TOMBSTONE : retains_24h
    STORED_TASK ||--|| PUSH_TASK_ITEM : projects_to
    STATE ||--|| PUSH_PAYLOAD : emits
    PUSH_PAYLOAD ||--|| PHONEBOX_ENVELOPE : wrapped_by

    CONFIG {
        string push_key
        int phonebox_port
        int sync_interval_s
        int max_items
    }
    SOURCE_STATUS {
        string source
        string status
        string last_ok_at
        string error_code
    }
    STORED_TASK {
        int seq_id PK
        string logical_key UK
        string source
        string real_id
        string url
    }
    TOMBSTONE {
        int seq_id PK
        string logical_key
        int deleted_at_epoch
    }
    PUSH_PAYLOAD {
        int schema_version
        int generated_at_ms
        bool truncated
        int omitted_count
    }
```

### Operação, empacotamento e estratégia de testes

- **Instalação (`scripts/install.sh`):** cria `.venv` via `uv` (ou `python3 -m venv` + `pip`), instala pacote em modo editable (`uv pip install -e .`), cria `${XDG_CONFIG_HOME:-~/.config}/phonebox-tasks/` e `${XDG_STATE_HOME:-~/.local/state}/phonebox-tasks/` com `chmod 0700`, copia `config.example.json` apenas se `config.json` não existir (`chmod 0600`), renderiza templates `systemd --user` com o caminho absoluto do repo/venv e executa `phonebox-tasks doctor`.
- **Execução do `doctor`:** valida versão Python, existência e modo `0600` dos arquivos, alcance de `127.0.0.1:<port>/api/push`, presença do `az` e `token.json`, presença de `DISPLAY`/`WAYLAND_DISPLAY`/`DBUS_SESSION_BUS_ADDRESS` no ambiente do `phonebox-agent` e presença dos shortcuts `abrir-tarefa` / `concluir-tarefa` em `~/.config/PhoneBox/config.json`.
- **Variáveis de ambiente exigidas:**
  - `systemd --user` (`sync`): `PATH` explícito, `XDG_CONFIG_HOME`, `XDG_STATE_HOME` (opcional).
  - `phonebox-agent` (`action`): `PATH`, `DISPLAY` e/ou `WAYLAND_DISPLAY`, `DBUS_SESSION_BUS_ADDRESS` (verificado via `systemctl --user show-environment`).
- **Estratégia de testes (CI/local 100% offline):**
  1. `uv run pytest` — cobre todos os módulos Python com mocks de `subprocess` e `urllib`, testes reais de `multiprocessing`/`threading` para `fcntl.flock` e escrita atômica, fuzzing de tamanho de payload `> 64 KiB`, e payload com strings hostis (`<img src=x onerror=...>`).
  2. `node --test tests/widget_check.test.mjs` — extrai o `<script>` e CSS de `widget/widget_tasks.html`, verifica estaticamente ausência de `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `onclick=`, `<!DOCTYPE`, `phonebox:data` e `window.PhoneBox`, confirma presença de `overflow-y: auto` e `window.phonebox.on('push'`, e executa em VM simulada (`node:vm`) os fluxos críticos (unwrap `{ data, at, expiresAt }`, fila FIFO `350 ms` com dois cliques rápidos, cálculo `stale` e proteção `seq_id`).
- **Orçamento operacional:** zero custo recorrente; 1 coleta a cada 2 min = ~720 req/dia por origem (bem abaixo das cotas gratuitas da Google Tasks API e Azure DevOps — `CM-1`).

---

## Índice de contratos

Os payloads detalhados serão refinados/validados diretamente nos módulos donos em `src/phonebox_tasks/`; abaixo está a âncora canônica entre épicos:

| Contrato | Status | Épico dono | Caminho / Endpoint canônico |
|---|---|---|---|
| **Push HTTP (`minhas_tarefas`)** | Fechado (v1) | E01 → E02 | `POST http://127.0.0.1:8765/api/push/minhas_tarefas` · schema `{ schema_version, generated_at, generated_at_ms, sync_interval_s, sources, truncated, omitted_count, items }` |
| **Envelope PhoneBox (`PushItem`)** | Externo (read-only) | PhoneBox `e6f28406` | `window.phonebox.data.push.<key>` → `{ data, at, expiresAt }` |
| **Shortcuts PhoneBox** | Fechado (v1) | E03 / E04 | `~/.config/PhoneBox/config.json` → `abrir-tarefa`, `concluir-tarefa` (`value: { min: 0, max: 999999, step: 1 }`) |
| **Estado local (`state.json`)** | Fechado (v1) | E01 ↔ E03 | `$XDG_STATE_HOME/phonebox-tasks/state.json` (`0600`) + `state.lock` |
| **Configuração (`config.json`)** | Fechado (v1) | E01 / E03 / E04 | `$XDG_CONFIG_HOME/phonebox-tasks/config.json` (`0600`) · template em `config/config.example.json` |
| **Fragmento Custom HTML** | Fechado (v1) | E02 | `widget/widget_tasks.html` (compatível com `HTML_PRELUDE`, `overflow-y: auto`, `touch-action: pan-y`) |

### Snippet de referência — Shortcuts do PhoneBox

```json
{
  "id": "abrir-tarefa",
  "label": "Abrir tarefa",
  "cmd": "/home/USER/remote-tasks-widget/.venv/bin/python",
  "args": "-m phonebox_tasks.cli action open {value}",
  "value": { "min": 0, "max": 999999, "step": 1 }
},
{
  "id": "concluir-tarefa",
  "label": "Concluir tarefa",
  "cmd": "/home/USER/remote-tasks-widget/.venv/bin/python",
  "args": "-m phonebox_tasks.cli action done {value}",
  "value": { "min": 0, "max": 999999, "step": 1 }
}
```

### Exemplo mínimo — `config.json`

```json
{
  "schema_version": 1,
  "phonebox": { "host": "127.0.0.1", "port": 8765, "push_key": "minhas_tarefas" },
  "sync": { "interval_s": 120, "max_items": 50, "title_max_chars": 120, "subtitle_max_chars": 80 },
  "security": { "allowed_url_hosts": ["dev.azure.com", "*.visualstudio.com", "tasks.google.com"] },
  "notifications": { "enabled": true, "auth_cooldown_s": 21600, "wake": true, "sound": true, "vibrate": true, "seconds": 12 },
  "azure": {
    "enabled": true,
    "organization_url": "https://dev.azure.com/sua-org",
    "projects": [],
    "cli_path": "az",
    "include_work_item_types": ["Task", "Deliverable", "Bug"],
    "exclude_states": ["Closed", "Done", "Removed"],
    "default_complete_state": "Closed",
    "complete_state_by_type": {}
  },
  "google": {
    "enabled": true,
    "credentials_file": "credentials.json",
    "token_file": "token.json",
    "lists": ["*"]
  }
}
```

---

## Mapa de capacidades

| Épico | Capacidade (`PRD`) | Módulos / arquivos donos | Decisões / convenções |
|---|---|---|---|
| **E01** | `CAP-1`, `CAP-2`, `CAP-3` | `config.py`, `state.py`, `payload.py`, `sync.py`, `log_utils.py`, `connectors/*` | `AD-1`, `AD-4`, `AD-5`, `AD-6`, `AD-7`, `INV-5`, `INV-7`, `INV-8`, `INV-9` |
| **E02** | `CAP-3`, `CAP-4` | `widget/widget_tasks.html`, `tests/widget_check.test.mjs` | `AD-1`, `AD-2`, `AD-3`, `AD-9`, `INV-1`, `INV-2`, `INV-4`, `INV-10` |
| **E03** | `CAP-2`, `CAP-5` | `action.py`, `url_guard.py`, `state.py`, `connectors/*` | `AD-2`, `AD-4`, `AD-5`, `AD-6`, `AD-7`, `AD-8`, `AD-9`, `INV-3`, `INV-4`, `INV-6` |
| **E04** | `CAP-6` | `cli.py` (`doctor`, `auth`), `systemd/*`, `config/*`, `scripts/install.sh`, `tests/*`, `README.md` | `AD-2`, `AD-3`, `AD-5`, `AD-8`, `OKR-5` |

---

## Decisões explicitamente adiadas

| Item adiado | Dono | Gatilho para revisitar |
|---|---|---|
| **Azure DevOps via REST API + PAT** (substituindo/complementando CLI `az`) | E01 / pós-v1 | Se o cold start do `az boards` ultrapassar `5 s` por sync ou causar timeouts recorrentes. |
| **Acesso remoto LAN/Tailscale HTTPS (`8766` + `webhookToken`)** | Pós-v1 | Se o PhoneBox passar a rodar fora do host loopback local. |
| **Ação de desfazer/reabrir tarefa concluída** | E03 / pós-v1 | Se houver pedido após 2 semanas de uso real (`OKR-4`). |
| **Exibição de `due_date` e filtros inline no widget** | E02 / pós-v1 | Resolvido via múltiplas instâncias independentes (`WIDGET_CONFIG`, `OQ-3`); `due_date` fica para pós-v1. |
| **Suporte a Windows/macOS** | Pós-v1 | Após v1.0 Linux estável (`PRD-PRE-2`). |
| **Tema claro (*Paper*) no widget** | E02 / pós-v1 | Se o Gil alternar o tema do PhoneBox de escuro para claro (`UX-PRE-1`). |

---

## Premissas

Todas as inferências adotadas sem confirmação direta do Gil estão consolidadas abaixo:

| ID | Seção | Premissa (`[ASSUMPTION]`) | Impacto se falsa / Quando revisitar |
|---|---|---|---|
| **ARCH-PRE-1** | `AD-3` | `swipe: false` é o padrão no widget `Custom HTML`, logo `touch-action: pan-y` prioriza rolagem vertical sem conflitar com troca de página. | Baixo; se o Gil usar `swipe: true`, basta ajustar CSS para `pan-x pan-y`. |
| **ARCH-PRE-2** | `AD-5` | Arquivos sensíveis (`credentials.json`, `token.json`) com bit de permissão para grupo/outros devem gerar alerta explícito (e correção `0600` no `doctor`/escrita). | Baixo; protege contra vazamento acidental em máquinas multiusuário. |
| **ARCH-PRE-3** | `AD-7` | Chamar os 2 endpoints da Google Tasks REST API v1 via `urllib.request` com `google-auth` (evitando `google-api-python-client` e o depreciado `google-auth-httplib2`) é mais simples, enxuto e fácil de testar. | Baixo; se precisar de muitos endpoints futuros do Google, trocar pelo client oficial sem mudar a interface `TaskConnector`. |
| **ARCH-PRE-4** | `AD-9` | A allowlist padrão de hosts (`dev.azure.com`, `*.visualstudio.com`, `tasks.google.com`) cobre os links reais do Gil; Azure DevOps Server interno poderá ser adicionado em `security.allowed_url_hosts`. | Baixo/Médio; basta incluir o domínio corporativo no `config.json`. |

---

## Questões em aberto — Todas resolvidas

Todas as questões do [PRD](../prd-remote-tasks-widget/prd-remote-tasks-widget.md) foram fechadas em `2026-12-21`:

| ID | Status | Resolução consolidada |
|---|---|---|
| **OQ-1** | **Resolvida** | Organização única (`https://sua-org.visualstudio.com` ou `https://dev.azure.com/sua-org`), `projects: []` (`--detect false --project ""`) ou filtro `projects: ["Meu Projeto"]`; URL por item com `urllib.parse.quote`; conclusão padrão **`"Closed"`**; `include_work_item_types: ["Task", "Deliverable", "Bug"]`; `exclude_states: ["Closed", "Done", "Removed"]`; parse apenas `stdout` (`AD-6`). |
| **OQ-2** | **Resolvida** | `GET /tasks/v1/users/@me/lists` com `lists: ["*"]`, `tasklist_id` + `list_title` em `state.json`, `group`/`list_title` no payload (`AD-7`) e seções colapsáveis no widget (`AD-3`). |
| **OQ-3** | **Resolvida** | `Custom HTML` não é singleton: 1 backend alimenta `widget_tasks.html`, `widget_azure.html` e `widget_google.html` via `WIDGET_CONFIG` (`AD-3`). |
| **OQ-4** | **Resolvida** | `notifications.enabled = true` com `level: "error"`, `sound: true`, `vibrate: true`, `wake: true`, `seconds: 12`; imediato em `action.py` e cooldown de `6 h` em `sync.py` para `auth_expired` (`AD-8`). |
| **OQ-5** | **Resolvida** | `PhoneBoxAgent 0.11.8` (`systemd --user`, `After=graphical-session.target`, porta `8765`, `lan.enabled: true`), **COSMIC Wayland** (`WAYLAND_DISPLAY=wayland-1`, `DISPLAY=:1`, `DBUS_SESSION_BUS_ADDRESS`, `PATH`), `az 2.94.1` + `azure-devops 1.0.11` (`AD-8`). |
| **OQ-6** | **Resolvida** | Guia completo em [docs/google-oauth-setup.md](../../docs/google-oauth-setup.md) (`AD-7`). |
| **OQ-7** | **Resolvida** | `seq_id` `0..999999`, *tombstone* `24 h` e wrap circular seguro (`AD-4`). |
