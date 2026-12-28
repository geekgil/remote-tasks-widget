# Remote Tasks Widget (PhoneBox + Linux)

Ponte local-first em Linux e widget **Custom HTML** para o [PhoneBox](https://github.com/ersinkoc/phonebox) que unifica tarefas do **Azure DevOps** e do **Google Tarefas**, permitindo visualizar listas agrupadas, abrir itens no navegador do PC (`xdg-open`) e concluir tarefas diretamente pelo celular ou tablet — **sem expor nenhuma credencial no WebView**.

## Recursos principais

- **Múltiplas instâncias com um único backend:** coloque 1 card unificado ou 2 cards lado a lado no layout do PhoneBox (ex.: Azure DevOps à esquerda e Google Tarefas à direita em paisagem) usando o mesmo daemon e a mesma chave de push (`minhas_tarefas`):
  - [widget/widget_tasks.html](widget/widget_tasks.html) — fila unificada (`source: "all"`)
  - [widget/widget_azure.html](widget/widget_azure.html) — apenas Azure DevOps (`source: "azure"`)
  - [widget/widget_google.html](widget/widget_google.html) — apenas Google Tarefas agrupado por listas colapsáveis (`source: "google"`)
- **Identidade estável (`seq_id`):** mapa monotônico `0..999999` com *tombstone* de `24 h`, escrita atômica (`0600`) e `fcntl.flock` em `state.lock`, eliminando o bug de *index shift* em cliques concorrentes.
- **Isolamento de falhas e notificações vistosas:** se uma fonte falhar, a outra continua normal na tela; erros críticos de ação (`open`/`done`) e `auth_expired` (com cooldown de `6 h`) disparam alertas via `POST /api/notify` (`wake`, `sound`, `vibrate`, `seconds: 12`).
- **Segurança por padrão:** DOM 100% construído via `createElement`/`textContent`/`addEventListener` (zero `innerHTML`/`onclick`), allowlist estrita `https://` antes de `xdg-open`, execução sem shell (`UseShellExecute = false`), e arquivos sensíveis em `0600`/`0700` fora do repositório e fora de `/tmp`.

---

## Pré-requisitos (Linux)

- **PhoneBox Agent** rodando localmente em `http://127.0.0.1:8765` (ex.: `systemctl --user status phonebox.service`).
- **Python `>= 3.10`** e [`uv`](https://docs.astral.sh/uv/) (ou `python3 -m venv` + `pip`).
- **Azure DevOps (opcional):** Azure CLI (`az`) + extensão `azure-devops` autenticados via `az login`.
- **Google Tarefas (opcional):** credencial OAuth2 Desktop (`credentials.json`) gerada no Google Cloud Console — siga o guia passo a passo em [docs/google-oauth-setup.md](docs/google-oauth-setup.md) *(incluindo a dica de publicar o app para evitar expiração de 7 dias no modo Testing)*.

---

## Instalação rápida

```bash
git clone https://github.com/geekgil/remote-tasks-widget.git
cd remote-tasks-widget
./scripts/install.sh
```

O instalador é **idempotente** e aceita flags (`./scripts/install.sh --help`):
- cria/atualiza `.venv` (via `uv sync`, com fallback para `python3 -m venv` + `pip`);
- cria `~/.config/phonebox-tasks/` e `~/.local/state/phonebox-tasks/` com permissão `0700`;
- copia [config/config.example.json](config/config.example.json) para `~/.config/phonebox-tasks/config.json` (`0600`) **apenas se ainda não existir** (nunca sobrescreve `config.json` ou `token.json`);
- instala as units `systemd --user` em `~/.config/systemd/user/`;
- faz *upsert* seguro (backup `.bak` + modo `0600`) dos 3 shortcuts (`abrir-tarefa`, `concluir-tarefa`, `reordenar-categoria`) em `~/.config/PhoneBox/config.json` e reinicia `phonebox.service` se houver mudança (pule com `--no-shortcuts`);
- ativa/reinicia automaticamente `phonebox-tasks-sync.timer` quando `config.json` já estiver configurado (ou force com `--enable` / pule com `--no-enable`);
- executa `phonebox-tasks doctor` e mostra os próximos passos.

---

## Configuração passo a passo

### 1. Editar `~/.config/phonebox-tasks/config.json` (`0600`)

Use apenas sua organização real localmente (nunca commite dados corporativos ou tokens):

```json
{
  "phonebox": { "host": "127.0.0.1", "port": 8765, "push_key": "minhas_tarefas" },
  "sync": { "interval_s": 120, "max_items": 50 },
  "azure": {
    "enabled": true,
    "org_url": "https://sua-org.visualstudio.com",
    "projects": [],
    "include_work_item_types": ["Task", "Deliverable", "Bug"],
    "exclude_states": ["Closed", "Done", "Removed"],
    "default_complete_state": "Closed",
    "complete_state_by_type": {},
    "cli_path": "az"
  },
  "google": { "enabled": true, "lists": ["*"] },
  "notifications": {
    "enabled": true, "auth_cooldown_s": 21600,
    "wake": true, "sound": true, "vibrate": true, "seconds": 12
  },
  "security": {
    "allowed_url_hosts": ["dev.azure.com", "*.visualstudio.com", "tasks.google.com"]
  }
}
```

- `azure.projects: []` consulta todos os projetos da organização (passando `--detect false --project ""`). Para restringir, liste ex.: `["Meu Projeto"]`.
- `google.lists: ["*"]` puxa todas as suas listas/categorias do Google Tarefas (ou informe nomes/IDs explícitos, ex.: `["@default", "Estudos"]`).

### 2. Autenticar Azure DevOps e Google Tarefas

```bash
# Azure DevOps
az login

# Google Tarefas (após salvar ~/.config/phonebox-tasks/credentials.json com chmod 600)
# Guia completo: docs/google-oauth-setup.md
.venv/bin/phonebox-tasks auth google
```

### 3. Configurar os shortcuts no PhoneBox (`~/.config/PhoneBox/config.json`)

O `./scripts/install.sh` já adiciona/atualiza automaticamente os 3 shortcuts abaixo (preservando demais shortcuts e chaves, com backup em `config.json.bak` e modo `0600`) e reinicia o `phonebox.service`. Use `--no-shortcuts` se preferir editar manualmente:

> [!IMPORTANT]
> **Detalhes reais do PhoneBox (evitam horas de debug):**
> 1. O campo `Id` de shortcuts é **somente leitura** na UI web e o PhoneBox slugifica caracteres com hífen (`-`), nunca underscore (`_`). Os IDs precisam ser exatamente **`abrir-tarefa`**, **`concluir-tarefa`** e **`reordenar-categoria`**.
> 2. Com parâmetro numérico `value`, o PhoneBox executa **sem shell** (`UseShellExecute = false`): **`cmd` e `args` devem ficar separados** e `{value}` precisa ser um token isolado **sem aspas**.

Caso configure manualmente, adicione os objetos de [config/phonebox-shortcuts.example.json](config/phonebox-shortcuts.example.json) ao array `"shortcuts"` do `~/.config/PhoneBox/config.json`, ajustando `"cmd"` para o caminho absoluto do `.venv/bin/python`, e reinicie o serviço do PhoneBox (`systemctl --user restart phonebox.service`).

### 4. Colar o widget **Custom HTML** no painel do PhoneBox

> [!NOTE]
> O widget **Custom HTML** (`type: "html"`) **não possui** opção *Push key* na interface do PhoneBox — a chave `minhas_tarefas` já está configurada diretamente no `<script>` dos fragmentos.

1. Abra `http://127.0.0.1:8765/` → **Layout** → adicione um ou mais widgets **Custom HTML**.
2. Cole o conteúdo inteiro do fragmento desejado (sem adicionar `<!DOCTYPE html>`):
   - [widget/widget_tasks.html](widget/widget_tasks.html) (unificado)
   - [widget/widget_azure.html](widget/widget_azure.html) (só Azure DevOps)
   - [widget/widget_google.html](widget/widget_google.html) (só Google Tarefas, agrupado por listas)
3. Recomendado manter `swipe: false` para priorizar rolagem vertical (`touch-action: pan-y`). Se você ativar `swipe: true` no widget para trocar de página arrastando para o lado, troque `touch-action: pan-y;` por `touch-action: pan-x pan-y;` no CSS do fragmento.

### 5. Ativar sincronização automática (`systemd --user` ou fallback `cron`)

```bash
# Valide tudo antes
.venv/bin/phonebox-tasks doctor

# Teste um sync manual
.venv/bin/phonebox-tasks sync

# Ative o timer (a cada 2 min, persistente pós-boot)
systemctl --user enable --now phonebox-tasks-sync.timer
systemctl --user list-timers phonebox-tasks-sync.timer
```

**Fallback via `crontab -e`** (caso não use `systemd --user`):

```cron
PATH=/home/SEU_USUARIO/.local/bin:/usr/local/bin:/usr/bin:/bin
XDG_CONFIG_HOME=/home/SEU_USUARIO/.config
XDG_STATE_HOME=/home/SEU_USUARIO/.local/state
*/2 * * * * /home/SEU_USUARIO/Projects/remote-tasks-widget/.venv/bin/python -m phonebox_tasks.cli sync >/dev/null 2>&1
```

---

## Desinstalação

```bash
# Modo interativo seguro: desativa/remove units systemd, os 3 shortcuts do PhoneBox e estado/logs;
# em terminal interativo, pergunta se também deseja apagar config/credenciais e .venv
./scripts/uninstall.sh

# Remove tudo sem perguntas (inclui ~/.config/phonebox-tasks e .venv)
./scripts/uninstall.sh --purge --yes

# Preserva os shortcuts no ~/.config/PhoneBox/config.json
./scripts/uninstall.sh --no-shortcuts
```

O desinstalador funciona mesmo se `.venv` ou `systemd --user` não estiverem presentes. Por fim, remova o card **Custom HTML** manualmente em `http://127.0.0.1:8765/` → **Layout**.

---

## Troubleshooting (Linux)

- **`xdg-open` não abre o navegador ao tocar na tarefa:** o `action` roda como filho do `phonebox.service`. Verifique se o serviço herda `DISPLAY`, `WAYLAND_DISPLAY`, `DBUS_SESSION_BUS_ADDRESS` e `PATH` (`phonebox-tasks doctor` checa esses itens).
- **Logs locais (`0600`, rotação `1 MiB x 3`):**
  - `~/.local/state/phonebox-tasks/sync.log`
  - `~/.local/state/phonebox-tasks/action.log`
  - `journalctl --user -u phonebox-tasks-sync.service -n 50`
- **Erro `invalid_grant` após 7 dias no Google Tarefas:** publique o app para *In production* no Google Auth Platform conforme [docs/google-oauth-setup.md](docs/google-oauth-setup.md) e rode `.venv/bin/phonebox-tasks auth google`.

---

## Testes offline

Toda a suíte roda 100% offline (sem internet e sem PhoneBox ativo):

```bash
uv run --extra dev pytest && node --test tests/test_widget.mjs
```

---

## Planejamento, Processo e Licença

- Resumo da concepção e ADRs: [_bmad-output/00-LEIA-PRIMEIRO.md](_bmad-output/00-LEIA-PRIMEIRO.md)
- Processo: **BMAD Method v7** (`core-tools` + `method`) + **Ponytail** (`/ponytail-review`).
- Licença: [MITNC-1.0](LICENSE) (`LicenseRef-MITNC-1.0`).
