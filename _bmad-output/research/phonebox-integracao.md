# Pesquisa Técnica: Integração com o PhoneBox (Linux)

> **Escopo:** Verificação factual de todas as afirmações, APIs e suposições de [plano-remote-tasks-widget.md](file:///home/gilvalente/Projects/phonebox-projects/remote-tasks-widget/plano-remote-tasks-widget.md) contra o código-fonte e a documentação real do PhoneBox em `.research/phonebox`.  
> Todos os caminhos relativos abaixo são relativos à raiz de `.research/phonebox`.

---

## 1. Metadados e Resumo Executivo

- **Data da análise:** 2026-12-21
- **Commit do PhoneBox analisado:** `e6f2840675cca0c13f72362a6fc8cea1b89706ad`
- **Veredito sobre a arquitetura base do plano:** **Viável com ajustes obrigatórios.**  
  Não há bloqueador fatal na arquitetura em três camadas (`sync_tasks.py` → `POST /api/push/<key>` → widget **Custom HTML** → `phonebox.run(id, index)` → `task_action.py`). Tanto o endpoint de push local sem autenticação quanto a passagem segura de parâmetro numérico em `phonebox.run(id, value)` existem e funcionam no Linux.  
  **Porém, o código e os passos de configuração escritos no plano NÃO funcionariam como estão** devido a 6 bugs/divergências concretas (sendo 4 bloqueadores em tempo de execução):
  1. O evento DOM `phonebox:data` **não existe** — a API real é `window.phonebox.on('push', fn)`.
  2. `window.phonebox.data.push.<key>` é um envelope `{ data, at, expiresAt }`, não o payload cru — ler `data.items` diretamente retorna `undefined` (o correto é `entry.data.items`).
  3. Os IDs de shortcut `abrir_tarefa` e `concluir_tarefa` são convertidos por `Slug()` para **`abrir-tarefa`** e **`concluir-tarefa`** (`_` não é permitido), e o campo `Id` **não é editável na UI web** (é gerado automaticamente a partir do `label` ao salvar).
  4. Em shortcuts com parâmetro numérico, `cmd` e `args` são campos separados e executados **sem shell** (`UseShellExecute = false`); colocar o comando inteiro no campo `cmd` falha na validação `ShortcutValues.Program()`.
  5. O widget **Custom HTML** (`type: "html"`) **não possui** opção de *Push key* — a chave é referenciada diretamente no JS.
  6. O `HTML_PRELUDE` injeta `overflow: hidden` em `html, body` — sem sobrescrever para `overflow-y: auto`, listas maiores que o card ficam cortadas sem rolagem.

Além disso, o plano contém inconsistência textual (`window.PhoneBox` vs `window.phonebox`), vulnerabilidade de XSS interno no iframe (`innerHTML` sem escape) e risco de *race condition* por uso de índice sequencial `0..N` em vez de identificador estável ou versão de lista.

---

## 2. Como funciona o widget Custom HTML

### 2.1 Nome, tipo e opções no catálogo
No arquivo `agent/PhoneBox.Agent/widgets.json:54`, o widget é registrado assim:
- **`type`:** `"html"`
- **`category`:** `"Web & data"`
- **`name`:** `"Custom HTML"`
- **Dimensões padrão:** `w: 3, h: 2, minW: 1, minH: 1`
- **Opções disponíveis (apenas 5):**
  - `html` (`textarea`): HTML com `<style>` e `<script>`
  - `url` (`text`): endereço `http`/`https` exibido no lugar do HTML
  - `transparent` (`bool`, padrão `false`): remove fundo/borda/sombra do card (`.w-html.bare-html` em `android/app/src/main/assets/www/style.css:1488`)
  - `swipe` (`bool`, padrão `false`): permite que swipe horizontal troque de página
  - `spectrum` (`bool`, padrão `false`): envia 48 bandas de áudio a ~15 fps (`HTML_SPECTRUM_GAP = 62` ms em `android/app/src/main/assets/www/widgets/pc.js:55`)

**Importante:** Não existe opção `pushKey` / *Push key* no widget `html`. A opção `key` (*Key (`POST /api/push/<key>`)*) existe apenas no widget **Pushed value** (`type: "push"`, `agent/PhoneBox.Agent/widgets.json:78`).

### 2.2 Renderização, `srcdoc`, `sandbox` e CSP
Implementado em `W.html` (`android/app/src/main/assets/www/widgets/pc.js:125-190`):
- Quando `o.url` não é uma URL `http(s)`, o widget cria um `<iframe class="html-frame">` (`widgets/pc.js:134`) com:
  - `sandbox="allow-scripts"` (`widgets/pc.js:135`) — **sem** `allow-same-origin`, `allow-forms`, `allow-modals` ou `allow-downloads` (estes existem apenas no modo `webFrame()` para URLs externas, `widgets/pc.js:79`).
  - `referrerpolicy="no-referrer"` (`widgets/pc.js:136`).
  - **Nenhuma meta tag/header CSP é injetada** pelo `W.html` (diferente do sistema de plugins `W.plugin` em `android/app/src/main/assets/www/widgets/plugin.js:125`, que aplica `PLUGIN_CSP`). Logo, o comentário no plano de que o widget não tem acesso à rede externa não é garantido por CSP no `Custom HTML` — o isolamento real é contra o **painel, o agente local e o telefone** (origem opaca pelo `sandbox`, sem `allow-same-origin`).
- No Android, `window.Android` é injetado em **todos** os frames da WebView (`android/app/src/main/java/net/oxog/phonebox/deskpanel/MainActivity.kt:677, 1319`), mas as chamadas nativas exigem uma chave secreta que só o painel principal possui (`android/app/src/main/assets/www/main.js:95`).
- O conteúdo é carregado via `frame.srcdoc` **precedido por `HTML_PRELUDE`** (`widgets/pc.js:29-51, 140`):
  ```js
  frame.srcdoc = HTML_PRELUDE.replace('__PB_FRAME__', token) + (o.html || '');
  ```
  O `HTML_PRELUDE` já inclui `<!doctype html>`, `<meta charset="utf-8">`, `<meta name="viewport" ...>`, `<meta name="color-scheme" content="dark">`, um `<style>` base (`html,body{margin:0;height:100%;background:transparent;color:#eef2f6;font-family:Roboto,"Segoe UI",system-ui,sans-serif;overflow:hidden}`) e o `<script>` que define `window.phonebox`.
- CSS do host: `.w-html { padding: 0; }` e `.html-frame { width: 100%; height: 100%; border: 0; display: block; background: transparent; }` (`style.css:1487, 1572`).

### 2.3 API JavaScript exposta (`window.phonebox`)
A global é **`window.phonebox`** (tudo em minúsculo), definida em `widgets/pc.js:31-38`:

| Propriedade / Método | Assinatura / Comportamento real | Fonte |
|---|---|---|
| `phonebox.data` | Objeto com o último valor recebido de cada `kind`: `state`, `push`, `weather`, `work`, `quotas` (e `spectrum` se `o.spectrum === true`). | `widgets/pc.js:31, 51, 52` |
| `phonebox.on(kind, fn)` | Registra callback para `kind`. Se `data[kind]` já existir (`!== undefined`), chama `fn(data[kind])` **imediatamente** no registro. | `widgets/pc.js:32` |
| `phonebox.run(id)` | Sem segundo argumento (ou `undefined`/`null`), envia `{ phonebox: 'run', id: String(id), frame: token }` ao painel, que dispara `POST /api/run/<id>`. | `widgets/pc.js:33, 166-167` |
| `phonebox.run(id, value)` | Converte `v = Number(v)`; ignora silenciosamente se `!isFinite(v)`. Aplica *throttle* no cliente de **`VALUE_GAP = 300` ms** por `id` (sempre envia o valor mais recente e faz *flush* no `pagehide`). O painel também serializa e aplica fila compartilhada por `id` (`runValue`/`pumpValue`), arredondando para até 12 casas decimais (`+value.toFixed(12)`), e chama `POST /api/run/<id>?value=<num>`. | `widgets/pc.js:28, 33-36, 50, 95-123, 168` |
| `phonebox.goto(page)` | Pede ao painel para trocar de página (id, número 1-based, `'next'`/`'prev'`). | `widgets/pc.js:37, 170` |
| `phonebox.attention(on)` | Em um *Smart Stack*, pede para mostrar/liberar este card (`on === true`). | `widgets/pc.js:38, 172` |

- **Filtro de IDs no painel:** `widgets/pc.js:166` verifica `(cfg.shortcuts || []).some((s) => s.id === m.id)`. Se `m.id` não existir exatamente igual em `cfg.shortcuts`, a chamada é **descartada silenciosamente** (sem toast e sem erro no iframe).
- **Retentativa e erros de `run(id, value)`:** Se o agente responder `429`, o painel tenta mais uma vez após 1 segundo (a menos que um valor mais novo chegue); em `400` ou segundo `429`, exibe toast `panel.valueRefused` (*The PC refused this number*); em outros erros, `panel.pcNoAnswer` (`widgets/pc.js:119-121`; confirmado em `tools/ui-tests/html-run-value.spec.js:80-96, 156-161`).
- **Nota sobre `0`:** `phonebox.run('abrir-tarefa', 0)` funciona normalmente, pois `0` não é `undefined`/`null` e `Number(0)` é finito (`widgets/pc.js:33`).

### 2.4 Eventos e formato exato de `push`
- **Não existe evento DOM `phonebox:data`.** O painel envia `frame.contentWindow?.postMessage({ phonebox: 'data', kind, value: D[kind] }, '*')` (`widgets/pc.js:146`), e o `HTML_PRELUDE` intercepta esse `message`, valida `e.source === parent && m && m.phonebox === 'data'`, salva `data[m.kind] = m.value` e chama os callbacks registrados via `phonebox.on(m.kind, fn)` (`widgets/pc.js:51`).
- No evento `load` do iframe, o painel envia imediatamente todos os `HTML_KINDS` já disponíveis (`widgets/pc.js:156-160`).
- **Formato exato de `phonebox.data.push` (e do argumento de `phonebox.on('push', fn)`):**  
  `loadPush()` carrega `D.push = r.items || {}` a partir de `GET /api/push` (`android/app/src/main/assets/www/main.js:5716-5722`).  
  Cada chave em `D.push` aponta para um `PushItem` serializado em camelCase (`agent/PhoneBox.Agent/PushStore.cs:7`, `Program.cs:107, 916`):
  ```json
  {
    "minhas_tarefas": {
      "data": {
        "items": [
          { "index": 0, "source": "azure", "title": "...", "subtitle": "..." }
        ]
      },
      "at": 1700000000000,
      "expiresAt": null
    }
  }
  ```
  (Confirmado também no exemplo oficial `docs/watch-notification-page.json:16`: `if (x.data) { ... }` e em `main.js:2499`: `const d = item.data;`.)
- **Atualizações incrementais:** Quando uma chave muda via evento SSE/stream `push`, `applyPushChange()` (`main.js:2482-2495`) atualiza `D.push[d.key] = d.item` usando `Object.defineProperty` (protegendo contra `__proto__`) e dispara `emit('push')`, que reenvia `D.push` completo ao iframe (`widgets/pc.js:146, 184`).

### 2.5 Limitações importantes do Custom HTML
- **Scroll:** `HTML_PRELUDE` define `html,body{...overflow:hidden}` (`widgets/pc.js:30`). É obrigatório sobrescrever (`overflow-y: auto` no container ou `body`) para listas roláveis.
- **Gestos e swipe:** Com `swipe: false` (padrão), gestos horizontais ficam com o widget. Com `swipe: true`, o prelude ignora swipes que começam em `input, textarea, select, [contenteditable]`, em elementos com `touch-action` restritivo ou com `overflow-x: auto/scroll` e `scrollWidth > clientWidth`, ou quando o listener chama `preventDefault()` (`widgets/pc.js:41-49`).
- **Handlers inline (`onclick="..."`):** Funcionam em `W.html` porque não há CSP bloqueando `'unsafe-inline'`, mas `addEventListener` é mais limpo e evita riscos com XSS/interpolação.
- **Segurança/XSS:** Como o `HTML_PRELUDE` não impõe CSP, qualquer `innerHTML` com dados externos não escapados (títulos de tarefas do Azure DevOps ou Google Tarefas) permite injeção de HTML/JS dentro do iframe, podendo acionar `phonebox.run(...)`, `phonebox.goto(...)` ou `phonebox.attention(...)`. Use `textContent` / `createElement` (como faz `docs/watch-notification-page.json:16`).
- **Documento duplicado:** Como `HTML_PRELUDE` já abre `<!doctype html>`, o HTML do widget deve conter apenas o fragmento (`<style>`, markup e `<script>`), não outro `<!DOCTYPE html><html><head>...`.

---

## 3. Como funciona o endpoint de Push

### 3.1 Rotas e métodos exatos
Definidos em `agent/PhoneBox.Agent/Program.cs:916-926`:
- `GET /api/push` → `{ "version": <long>, "items": { "<key>": { "data": ..., "at": <ms>, "expiresAt": <ms|null> } } }`
- `GET /api/push/{key}` → retorna o `PushItem` ou `404`
- `POST /api/push/{key}` e `PUT /api/push/{key}` (aceita `?ttl=<segundos>` opcional) → `{ "ok": true, "key": "<key>", "version": <long> }` ou `400 { "error": "..." }`
- `DELETE /api/push/{key}` → `200` ou `404`
- `DELETE /api/push` → limpa todas as chaves (`200`)

Outras rotas de webhook relacionadas (`Program.cs:928-960`): `POST /api/notify`, `POST /api/goto/{page}`, `POST /api/goto/next`, `POST /api/goto/prev`, `POST /api/refresh`.

### 3.2 Formato da chave e do payload
- **Regex da chave (`PushStore.cs:133, 405`):** `^[A-Za-z0-9_.\-]{1,64}$`.  
  *(Nota: `minhas_tarefas` é uma chave **válida** para push — diferente dos IDs de shortcut, que não aceitam `_`!)*
- **Payload arbitrário (`PushStore.cs:370-403`):**
  - Se `?value=` estiver na query string, ele tem prioridade sobre o corpo (`PushStore.cs:372`).
  - Se `Content-Type` contiver `"json"`, o corpo é parseado como **JSON arbitrário** (objeto, array, número, booleano, string, `null`) (`PushStore.cs:386-390`).
  - Caso contrário, é parseado como texto: número finito vira número JSON, `"true"`/`"false"` viram booleanos, resto vira string (`PushStore.cs:397-403`).
  - **Não há esquema obrigatório** no armazenamento. Campos como `value`, `title`, `sub`, `items`, `progress`, `level` são convenções interpretadas pelo widget **Pushed value** (`pushView` em `main.js:2498-2515` e `docs/GUIDE.md:1612-1618`).
  - Se o objeto JSON contiver `"ttl": <int>` e `?ttl=` não for passado na query, esse valor é usado como TTL em segundos (`PushStore.cs:168-169`).

### 3.3 Limites, rate limit, persistência e TTL
- **Tamanho máximo por valor:** `MaxBytes = 64 * 1024` (64 KiB) — verificado tanto via `Content-Length` quanto lendo o stream (protege requisições *chunked*) (`PushStore.cs:47, 373-383`).
- **Profundidade máxima de JSON:** `MaxDepth = 32` níveis de objetos/arrays (`PushStore.cs:52, 165, 307-314`).
- **Máximo de chaves simultâneas:** `MaxItems = 200` (chaves expiradas são purgadas antes da checagem) (`PushStore.cs:53, 166, 180`).
- **Rate limit:** **Não há rate limit** no endpoint `/api/push/{key}` (apenas em `/api/run/{id}?value=...`).
- **Fila de eventos em memória:** `MaxEvents = 50` eventos; `Since(seq)` retorna apenas eventos com até 60 s (`60_000` ms) (`PushStore.cs:78, 244-251, 257-264`). Eventos `"push"` são descartados antes de notificações/goto se a fila encher, pois o telefone refaz `GET /api/push` ao detectar quebra na cadeia `baseVersion`.
- **Persistência em disco:** Sobrevive a reinicializações! Salvo com *debounce* de `SaveDelayMs = 2000` ms (com retry exponencial até `30_000` ms) em `data.json` no mesmo diretório de `config.json` (Linux: `~/.config/PhoneBox/data.json`), com permissão **`0600`** via `AppPaths.WriteAllTextPrivate` (`PushStore.cs:43, 79-80, 99, 343-367`, `AppPaths.cs:19-22, 114, 168-173`). Itens `Transient` (criados por regras temporárias) não são persistidos.
- **TTL:** Opcional, via `?ttl=<segundos>` ou propriedade `"ttl"` no objeto JSON. Valores expirados são removidos por `PurgeExpired()` quando `Version`, `Snapshot()` ou `Get()` são acessados (`PushStore.cs:125-148, 267-286`).

### 3.4 Porta padrão, autenticação, localhost vs rede, CORS e CSRF
- **Porta local padrão:** **`8765`**, bind apenas em `IPAddress.Loopback` (`127.0.0.1`) (`agent/PhoneBox.Agent/AgentEndpoint.cs:12`, `Program.cs:96`, `config.default.linux.json:24`). Configurável via `"port"` em `config.json` (exige restart) ou `--port`.
- **Porta Wi-Fi/LAN opcional:** **`8766`** (HTTPS com certificado *self-signed*, desligada por padrão: `LanConfig.Enabled = false`, `agent/PhoneBox.Agent/Config.cs:826-827`).
- **Acesso local (`127.0.0.1:8765`):**
  - **Sem token/senha** para processos da mesma conta (ex.: `requests.post` / `curl`) (`docs/GUIDE.md:1629`).
  - **Isolamento por usuário no Linux (`LocalPeer.cs:21-22, 331-351`):** Antes de parsear HTTP, o Kestrel verifica `/proc/net/tcp` (e `tcp6`) e só aceita conexões cujo `uid` dono do socket seja o mesmo do agente ou `root` (`uid == 0`). Outras contas locais têm a conexão abortada antes do HTTP (`Program.cs:96-97`).
  - **DNS rebinding / CSRF / CORS (`RequestGate.cs:199-208`, `BrowserGuard.cs:12-18`):** Não há `UseCors` liberando origens externas. Na porta local:
    - `Host` deve ser `127.0.0.1` ou `localhost`.
    - Se houver header `Origin`, ele deve estar em `http://127.0.0.1:{Port}` ou `http://localhost:{Port}` (ou extensão de câmera explicitamente permitida).
    - `Sec-Fetch-Site: cross-site` ou `same-site` em chamadas `/api/*` é bloqueado com `403`.
    - Ferramentas CLI (`curl`, Python `requests`) não enviam `Origin` nem `Sec-Fetch-Site`, então funcionam diretamente.
- **Acesso via rede/Tailscale (`https://<host>:8766`):** Requer `lan.enabled = true`, `origin == ""`, e **webhook token** separado (`lan.webhookToken`, gerado em `Config.cs:2531`) via `Authorization: Bearer <token>` ou `?token=<token>` (`Lan.cs:326-344`). Esse token abre apenas endpoints de webhook (`/api/push`, `/api/notify`, `/api/goto`, `/api/refresh`, ponte Copilot), nunca a API do telefone.

---

## 4. Como funcionam os Shortcuts (Atalhos)

### 4.1 Configuração, campos e geração de ID
- Armazenados em `"shortcuts"` no `~/.config/PhoneBox/config.json` (`agent/PhoneBox.Agent/Config.cs:1916-1976`).
- Campos relevantes de `Shortcut`:
  - `id` (`string`)
  - `label` (`string`), `icon` (`string`), `color` (`string`, padrão `"#6b7280"`)
  - `cmd` (`string`): executável (nome no `PATH` ou caminho), endereço (`https:...`) ou comando `builtin:...`
  - `args` (`string?`): argumentos separados de `cmd`
  - `cwd` (`string?`): diretório de trabalho opcional
  - `toggle` (`bool`), `stateKey`, `offCmd`, `offArgs`, `longPress`, `subPage`, `steps`, `cycle`
  - `value` (`ShortcutValue?`): `{ "min": double, "max": double (padrão 100), "step": double (padrão 1) }`
- **Restrição crítica de ID (`Config.cs:2563-2582, 3164-3168`):**
  ```csharp
  private static string Slug(string s) => NonSlug().Replace(s.ToLowerInvariant()..., "-").Trim('-');
  [GeneratedRegex("[^a-z0-9]+")]
  private static partial Regex NonSlug();
  ```
  Qualquer caractere fora de `[a-z0-9]` — **incluindo `_` (underscore)** — é substituído por `-`! Logo:
  - `abrir_tarefa` → **`abrir-tarefa`**
  - `concluir_tarefa` → **`concluir-tarefa`**
- **UI web (`agent/PhoneBox.Agent/settings.html:7736`):** O campo `Id` é apenas leitura (`s.id ? h('code', {}, s.id) : h('span', { class: 'hint' }, t('s.k.genOnSave'))`). Para um atalho novo, o ID é gerado automaticamente de `Slug(s.Label)` ao salvar. Para usar um ID específico (ex.: `abrir-tarefa`), é necessário editar `config.json` diretamente (usando hífen, nunca underscore) ou copiar o ID gerado pela UI para o widget.

### 4.2 Parâmetro numérico / `value` e `{value}`
Implementado em `agent/PhoneBox.Agent/ShortcutValues.cs`:
- **Quem pode receber `value` (`ShortcutValues.cs:20-21`):** Apenas shortcuts com `!s.Toggle`, `s.Cmd` não vazio e não iniciado por `builtin:`. Long press também recusa `value` (`Program.cs:2752`).
- **Limites da faixa (`Config.cs:1974-1975`, `ShortcutValues.cs:27-33, 57-58`):**
  - `min` e `max` dentro de `±1e12`, até `6` casas decimais (se `max < min`, inverte).
  - `step >= 1e-6` (padrão `1`).
- **Validação da entrada (`ShortcutValues.cs:67-99, 103-106`):**
  - Regex estrita: `^-?[0-9]{1,15}(\.[0-9]{1,12})?$` (sem `+`, notação científica, espaços, separadores de milhar, `NaN` ou `Infinity`).
  - Verifica `n >= min && n <= max` e `(n - min) % step == 0` usando `decimal` (exato).
  - Reconstrói o texto do número com `CultureInfo.InvariantCulture`, sem zeros à direita (`"0.############################"`).
- **Regras para `{value}` (`ShortcutValues.cs:74-90, 108-161`):**
  - Para um **programa**, `{value}` **NÃO** pode estar em `cmd` (`ShortcutValues.cs:76-77`).
  - Em `args`, `{value}` **deve ser um argumento isolado, sem aspas** (`open {value}` funciona; `--idx={value}` e `"{value}"` são recusados com HTTP `400`).
  - Não pode haver aspas abertas em `args`.
  - Se `{value}` não estiver presente em `args`, o número é adicionado como último argumento (`ShortcutValues.cs:159`).
  - Se o shortcut for chamado **sem** número (ex.: clique em tecla, regra, macro), `{value}` é omitido (`ShortcutValues.cs:156`).
  - Para um **endereço** (`https:`, etc., exceto `file:`), `{value}` deve estar no próprio `cmd` (`ShortcutValues.cs:84-88, 276-277`).
- **Rate limit no servidor (`ShortcutValues.cs:295-325`, `Program.cs:2754-2755`):**
  - **`ValueRateGate.PerSecond = 4`** execuções por segundo por `id` de shortcut (retorna HTTP `429`).

### 4.3 Execução no Linux
Implementado em `agent/PhoneBox.Agent/Shortcuts.cs:421-470`:
- **Com `value` configurado (`sc.Value is not null`):**
  - `ShortcutValues.Program(sc.Cmd, sc.Cwd)` (`ShortcutValues.cs:236-262`) resolve `sc.Cmd` (caminho com expansão de `~` via `Shortcuts.Home`, relativo a `sc.Cwd`, ou busca em `PATH`) exigindo `File.Exists(path) && access(path, X_OK) == 0`.
  - Executa **diretamente, sem shell**:
    ```csharp
    psi = new ProcessStartInfo(program) { UseShellExecute = false };
    foreach (var arg in ShortcutValues.Arguments(sc.Args, value)) psi.ArgumentList.Add(Home(arg));
    ```
    (`Shortcuts.cs:427-428`). Note que `cmd` **não** é dividido por espaços: `"python3 /caminho/script.py"` em `cmd` **falha**, pois não existe arquivo executável com esse nome literal. O correto é `cmd: "python3"` (ou `"/usr/bin/python3"`) e `args: "/home/USER/.../task_action.py open {value}"`.
  - **Diretório de trabalho:** `psi.WorkingDirectory = Home(sc.Cwd)` apenas se `sc.Cwd` estiver definido (`Shortcuts.cs:439`).
  - **Variáveis de ambiente:** Herda o ambiente do processo `phonebox-agent` (via systemd user service ou launcher desktop). `PATH`, `DISPLAY`, `WAYLAND_DISPLAY` e `DBUS_SESSION_BUS_ADDRESS` precisam estar presentes para `az` e `xdg-open` funcionarem.
  - **Timeout, saída e erros:** `Process.Start(psi)` é *fire-and-forget* (`Shortcuts.cs:468`): **não há timeout**, não captura stdout/stderr e não aguarda código de saída. Somente exceções ao iniciar o processo são capturadas, gerando log de aviso no agente e resposta HTTP `500` genérica ao telefone (`"The shortcut failed. The agent log on the computer has the details."`, `Program.cs:2757, 2764-2767`).
- **Sem `value` configurado (`sc.Value is null`):**
  - Usa `new ProcessStartInfo(Home(sc.Cmd), Home(sc.Args ?? "")) { UseShellExecute = true }` (`Shortcuts.cs:424`). No Linux, com `UseShellExecute = true`, nomes ausentes podem acabar sendo repassados pelo .NET ao `xdg-open` (`Shortcuts.cs:461`).
- **Expansão de `~`:** `Shortcuts.Home()` (`Shortcuts.cs:502-503`) expande `~` no início ou após espaço (` ~/`).

### 4.4 Segurança (`command injection` via `{value}`)
**Protegido pelo PhoneBox.** No fluxo `phonebox.run(id, value)` → `POST /api/run/{id}?value=` → `Shortcuts.Start`:
- O texto enviado pelo telefone **nunca** chega à linha de comando.
- O agente valida com regex estrita + `decimal`, verifica `min`/`max`/`step`, formata o número ele mesmo (`CheckedValue`) e o passa como item separado em `ArgumentList` com `UseShellExecute = false`.
- Único cuidado: se `min < 0`, valores como `-5` poderiam ser interpretados como flag CLI pelo programa alvo (`docs/GUIDE.md:568`). O plano acerta ao usar `min: 0`.

---

## 5. Suporte a Linux do PhoneBox Agent

- **Instalação e serviço:** Pacotes `.deb` e `.rpm` (`x64`/`arm64`) em `/usr/lib/phonebox` (`phonebox-agent`), com unidade systemd de usuário (`systemctl --user enable --now phonebox`), ou via `setup.sh` (`docs/GUIDE.md:976-1025`).
- **Caminhos de arquivos (`AppPaths.cs:19-35`):**
  - Configurações (`config.json`) e push persistido (`data.json`): **`~/.config/PhoneBox/`** (ou `$XDG_CONFIG_HOME/PhoneBox`).
  - Logs (`agent.log`) e instalação via script (`app/`): **`~/.local/share/PhoneBox/`** (ou `$XDG_DATA_HOME/PhoneBox`).
  - Permissões: `config.json`, `config.json.bak` e `data.json` são criados/restringidos com **`0600`** (`AppPaths.cs:114-124, 168-173`).
- **Porta padrão:** `127.0.0.1:8765` (`AgentEndpoint.cs:12`, `config.default.linux.json:24`), protegida por verificação de `uid` via `/proc/net/tcp` (`LocalPeer.cs:331-351`).
- **Diferenças e limitações conhecidas no Linux:**
  - `tray`: não há ícone de bandeja real no Linux — apenas loga a URL `http://127.0.0.1:8765` (`agent/PhoneBox.Agent/Unix/Tray.cs:7`).
  - `builtin:lock`: usa `loginctl lock-session` com fallback para `xdg-screensaver lock` (`Shortcuts.cs:35`).
  - `builtin:monitor-off`: suportado em X11 (`xset dpms force off`), KDE Plasma Wayland (`kscreen-doctor -platform wayland --dpms off`) e GNOME Wayland (`busctl --user ... PowerSaveMode`); outros compositores Wayland retornam erro (`Shortcuts.cs:512-526`).
  - Atalhos padrão usam apps GNOME (`gnome-calculator`, etc.), com *stand-ins* para outros desktops quando o comando falta (`Shortcuts.cs:487-499`, `docs/GUIDE.md:1026-1064`).
  - Áudio / Spectrum / Control Deck dependem de `pactl` (PulseAudio ou PipeWire via `pipewire-pulse`); `xdg-open` abre URLs e arquivos (`config.default.linux.json:233`, `docs/GUIDE.md:49-67`).
  - Sem auto-update para pacotes `.deb`/`.rpm` (`docs/GUIDE.md:1001-1004`).
  - `App console` e `Computer time` são apenas Windows; `Phone bridge` (clipboard/notificações do celular) é apenas macOS (`docs/INTEGRATION-GUIDE.md:218-220`).

---

## 6. Tabela de Divergências (`plano-remote-tasks-widget.md` vs Código Real)

| Aspecto | O plano diz | O código real diz | Fonte (arquivo:linha) | Impacto / Ajuste necessário |
|---|---|---|---|---|
| **Global JS no texto** | Widget lê `window.PhoneBox` (PascalCase) | A API exposta é `window.phonebox` (tudo minúsculo). *(O próprio HTML do plano na linha 272 usa `window.phonebox`.)* | `android/app/src/main/assets/www/widgets/pc.js:31`; `plano-remote-tasks-widget.md:8` | Baixo no código (já usa minúsculo), mas corrigir documentação/PRD para `window.phonebox`. |
| **Evento de atualização de dados** | `window.addEventListener("phonebox:data", (e) => { ... e.detail.push.minhas_tarefas ... })` | **Esse evento não existe.** O painel envia `postMessage({ phonebox: 'data', kind, value })` e o prelude invoca callbacks registrados via `window.phonebox.on('push', fn)`. | `android/app/src/main/assets/www/widgets/pc.js:32, 51, 146` | **BLOQUEADOR.** O widget nunca atualizará dinamicamente. Substituir por `phonebox.on('push', (pushMap) => ...)`. |
| **Estrutura de `phonebox.data.push.<key>`** | `render(data)` lê `data.items` diretamente | Cada entrada em `D.push` é um `PushItem` em camelCase: `{ data: { items: [...] }, at: <ms>, expiresAt: <ms\|null> }`. | `agent/PhoneBox.Agent/PushStore.cs:7`; `Program.cs:107, 916`; `main.js:2499, 5722`; `docs/watch-notification-page.json:16` | **BLOQUEADOR.** `data.items` é sempre `undefined` (widget fica vazio). Ler `entry && entry.data && entry.data.items`. |
| **IDs dos shortcuts** | IDs `abrir_tarefa` e `concluir_tarefa` criados pelo painel web | `Slug()` substitui `[^a-z0-9]+` por `-` (`abrir_tarefa` → **`abrir-tarefa`**, `concluir_tarefa` → **`concluir-tarefa`**). Além disso, o campo `Id` é **somente leitura** na UI web (gerado do `label` ao salvar). | `agent/PhoneBox.Agent/Config.cs:2563-2582, 3164-3168`; `agent/PhoneBox.Agent/settings.html:7736` | **BLOQUEADOR.** `phonebox.run("abrir_tarefa", idx)` é descartado silenciosamente em `pc.js:166`. Usar hífens (`abrir-tarefa`, `concluir-tarefa`) e definir via `config.json` (ou copiar o ID gerado pela UI). |
| **Comando vs Argumentos do shortcut** | Campo "Comando" único: `python3 /home/.../task_action.py open {value}` | `cmd` e `args` são **campos separados**. Com `value`, o agente executa `cmd` diretamente via `UseShellExecute = false` e exige que `cmd` exista como executável no `PATH` ou disco. | `agent/PhoneBox.Agent/Shortcuts.cs:425-428`; `ShortcutValues.cs:236-262`; `settings.html:7856` | **BLOQUEADOR.** Colocar tudo em `cmd` falha na checagem e no start. Separar `cmd: "python3"` (ou `/usr/bin/python3`) e `args: "/home/.../task_action.py open {value}"`. |
| **Opção *Push key* no widget Custom HTML** | "defina a *Push key* como `minhas_tarefas`" no widget **Custom HTML** | O widget `type: "html"` **não tem** opção `key` / *Push key* (apenas `html`, `url`, `transparent`, `swipe`, `spectrum`). A opção `key` pertence ao widget `push` (*Pushed value*). | `agent/PhoneBox.Agent/widgets.json:54, 78` | Médio (confusão de setup). Remover essa instrução e ler a chave diretamente no JS do widget. |
| **Isolamento de rede do Custom HTML** | Roda em sandbox "sem acesso direto à rede externa" | `sandbox="allow-scripts"` + `referrerpolicy="no-referrer"`, **sem CSP** injetada em `W.html`. Isola contra o painel, agente e telefone, mas não bloqueia rede externa por CSP. | `android/app/src/main/assets/www/widgets/pc.js:135-140` | Baixo/informativo (o widget não precisa de rede externa). Corrigir descrição no PRD/arquitetura para não prometer CSP inexistente. |
| **Documento HTML completo + `overflow: hidden`** | `widget_tasks.html` inicia com `<!DOCTYPE html><html><head>...` e não define `overflow-y: auto` | `HTML_PRELUDE` já é concatenado antes de `o.html` com `<!doctype html>` e `html,body{...overflow:hidden}`. | `android/app/src/main/assets/www/widgets/pc.js:29-30, 140` | Médio (UI). Remover wrapper `<!DOCTYPE html><html><head>` e adicionar `overflow-y: auto` no container da lista para permitir rolagem. |
| **Renderização via `innerHTML` sem escape** | Interpola `${item.title}` e `${item.subtitle}` direto em `innerHTML` e usa `onclick="..."` inline | Sem CSP no `W.html`, HTML/JS vindo de títulos externos executa no iframe e pode chamar `window.phonebox.run(...)`. Exemplo oficial usa `textContent`. | `android/app/src/main/assets/www/widgets/pc.js:135-140`; `docs/watch-notification-page.json:16` | Alto (segurança). Substituir por `document.createElement` + `textContent` + `addEventListener`. |
| **Armazenamento de estado em `/tmp`** | `STATE_FILE = "/tmp/phonebox_tasks.json"` escrito com `open(..., "w")` | PhoneBox mantém seus próprios dados em `~/.config/PhoneBox/` com modo `0600` e escrita atômica (`.tmp` + `rename`). | `agent/PhoneBox.Agent/AppPaths.cs:19-22, 168-173`; `PushStore.cs:349-351` | Médio (segurança/confiabilidade). Mover estado para `~/.local/state/phonebox-tasks/` (ou `~/.config/...`) com `0600` e escrita atômica. |
| **Chave de push `minhas_tarefas` e porta `8765`** | `POST http://127.0.0.1:8765/api/push/minhas_tarefas` sem token | **Confere!** Rota, porta padrão, regex (`_` permitido em push keys) e acesso loopback mesmo-uid sem token batem exatamente. | `Program.cs:96, 918`; `AgentEndpoint.cs:12`; `PushStore.cs:405`; `LocalPeer.cs:347` | Nenhum ajuste necessário. |
| **Faixa numérica e `{value}`** | `min: 0`, `max: 999`, `step: 1`, `{value}` no final de `args` | **Confere!** Limites dentro de `±1e12`, `{value}` isolado e sem aspas, sem shell, 4 req/s por shortcut (300 ms no cliente). | `ShortcutValues.cs:27-33, 67-161, 297`; `widgets/pc.js:28` | Nenhum ajuste na regra numérica (apenas separar `cmd`/`args` e usar ID com hífen). |

---

## 7. Riscos e Recomendações para o PRD / Arquitetura

1. **Corrigir imediatamente o contrato do widget (bloqueadores):**
   - Trocar `window.addEventListener("phonebox:data", ...)` por `window.phonebox.on("push", (pushMap) => { ... })`.
   - Ler `pushMap?.minhas_tarefas?.data` (e também `window.phonebox.data?.push?.minhas_tarefas?.data` na inicialização, com guarda defensiva caso `entry.data` não exista).
   - Usar apenas fragmento HTML (`<style>`, `<div>`, `<script>`) e definir `overflow-y: auto` + `touch-action: pan-y` (caso `swipe` seja ativado no futuro) na lista de tarefas.
   - Remover a menção a *Push key* nas opções do widget **Custom HTML**.

2. **Corrigir IDs e execução dos shortcuts (bloqueadores):**
   - Padronizar IDs sem underscore: `abrir-tarefa` e `concluir-tarefa` (ou `task-open` / `task-done`).
   - Documentar os dois campos separados (`cmd` e `args`) e fornecer snippet pronto para `~/.config/PhoneBox/config.json`, já que a UI web gera o ID a partir do label e não permite editá-lo diretamente.
   - Preferir caminho absoluto para o interpretador (`/usr/bin/python3` ou python do venv) para evitar falhas quando o serviço systemd tiver `PATH` reduzido.

3. **Eliminar risco de concluir a tarefa errada (*index shift* / *race condition*):**
   - Como `sync_tasks.py` roda periodicamente e `phonebox.run(id, value)` só aceita números finitos, se a lista for reindexada entre o usuário olhar o celular e tocar no checkbox, `index = 0` pode apontar para **outra tarefa**.
   - **Recomendação:** Em vez de índice posicional `0, 1, 2...` reatribuído a cada sync, atribuir a cada tarefa um **ID inteiro monotônico persistente** (`seq_id`) no arquivo de estado local (mapeando `seq_id -> {source, real_id, url, ...}`, mantendo histórico recente ou limpando só após expiração). Assim, mesmo após vários syncs, `seq_id = 42` sempre aponta para a mesma tarefa (e se ela já não existir, `task_action.py` falha com segurança sem alterar outra!).
   - Ainda melhor para UX: como `Shortcut` não tem retorno de erro visível ao widget (execução é *fire-and-forget* no `Process.Start`), o `task_action.py` deve logar erros em arquivo próprio e, após concluir (ou se detectar tarefa inexistente), acionar `sync_tasks.py` para atualizar o estado real no celular — opcionalmente enviando um `POST /api/notify` em caso de falha ou conclusão.

4. **Segurança (XSS e arquivo de estado):**
   - Construir o DOM com `document.createElement` + `textContent` + `addEventListener` (zero `innerHTML` com dados de tarefas, zero `onclick` inline).
   - Salvar o estado fora de `/tmp`, em `~/.local/state/phonebox-tasks/state.json` (ou `$XDG_STATE_HOME`), com permissão `0600` e escrita atômica (arquivo temporário + `os.replace`) + *file lock* (`fcntl.flock`) se `sync_tasks.py` e `task_action.py` puderem rodar ao mesmo tempo.
   - Validar o esquema de URL em `task_action.py` (`https://` ou `http://`) antes de passar para `xdg-open`, evitando que um dado corrompido dispare handlers de protocolo inesperados.

5. **Ambiente Linux (`cron` vs `systemd --user`):**
   - `cron` roda com ambiente mínimo (`PATH` limitado, sem `DBUS_SESSION_BUS_ADDRESS`/`DISPLAY`/`WAYLAND_DISPLAY`). Usar **`systemd --user` timer** ou definir `PATH` e caminho absoluto do Python/Azure CLI explicitamente.
   - Para `task_action.py` (filho do `phonebox-agent`), garantir que `xdg-open` tenha acesso à sessão gráfica do usuário (o que normalmente ocorre quando o agente roda via `systemctl --user` com sessão logada ou pelo launcher desktop).

6. **Escala e tamanho de payload:**
   - Respeitar o limite de **`64 KiB`** (`PushStore.MaxBytes`) em `POST /api/push/minhas_tarefas` — truncar títulos longos e limitar a quantidade de tarefas enviadas ao widget (ex.: top 50 tarefas) garante que o payload fique bem abaixo de 64 KiB mesmo com centenas de itens no Azure/Google.
