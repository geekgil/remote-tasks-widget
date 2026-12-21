# Plano de Implementação: Widget de Tarefas (Azure DevOps + Google Tarefas) no PhoneBox (Linux)

## 1. Visão Geral da Arquitetura
O widget **Custom HTML** do PhoneBox roda em ambiente isolado (*sandbox*) sem acesso direto à rede externa ou ao terminal do Linux. Para integrar o **Azure DevOps** e o **Google Tarefas** com ações interativas (abrir no navegador e marcar como concluída), a solução é dividida em três camadas:

1. **Coletor Local (`sync_tasks.py`):** Script Python executado periodicamente (via `cron` ou `systemd timer`) que consulta o Azure DevOps via CLI (`az boards query`) e o Google Tarefas via API/CLI, salva um mapa indexado localmente (`/tmp/phonebox_tasks.json`) e envia os dados para o PhoneBox via `POST http://127.0.0.1:8765/api/push/minhas_tarefas`.
2. **Executor de Ações (`task_action.py`):** Script acionado pelos *Shortcuts* do PhoneBox via `phonebox.run(id, index)` que lê o índice no JSON local e executa o comando correspondente no Linux (`xdg-open`, `az boards work-item update` ou conclusão no Google Tarefas).
3. **Interface Visual (`widget_tasks.html`):** Widget **Custom HTML** no PhoneBox que lê `window.PhoneBox` (chave `minhas_tarefas`), renderiza os itens com badges de origem e dispara os atalhos ao clicar no título ou no checkbox.

---

## 2. Pré-requisitos no Linux
* **PhoneBox Agent** rodando localmente na porta padrão `8765`.
* **Azure CLI** instalado e autenticado (`az login` e `az devops configure --defaults organization=... project=...`).
* **Python 3.8+** com a biblioteca `requests` (`pip install requests`).
* **Google Tarefas:** Configurar um projeto no Google Cloud Console com a *Google Tasks API* ativada, baixar o `credentials.json` (OAuth2 Desktop) e instalar `google-api-python-client google-auth-httplib2 google-auth-oauthlib` (ou utilizar um CLI como `gtasks`).

---

## 3. Estrutura de Diretórios Sugerida
```text
~/phonebox-integrations/tasks/
├── sync_tasks.py          # Coleta tarefas, salva índice local e faz push pro PhoneBox
├── task_action.py         # Recebe o índice do phonebox.run e executa abrir/concluir
├── credentials.json       # Credenciais OAuth2 do Google (se usar API oficial)
├── token.json             # Token gerado automaticamente após o primeiro login Google
└── widget_tasks.html      # Código para colar no widget Custom HTML do PhoneBox
```

---

## 4. Implementação Passo a Passo

### Passo 1: Script Coletor (`sync_tasks.py`)
Responsável por unificar as duas filas, atribuir um índice sequencial (`0, 1, 2...`) a cada tarefa e atualizar o PhoneBox.

```python
#!/usr/bin/env python3
import json
import subprocess
import os
import requests

STATE_FILE = "/tmp/phonebox_tasks.json"
PHONEBOX_PUSH_URL = "http://127.0.0.1:8765/api/push/minhas_tarefas"
AZURE_ORG_URL = "https://dev.azure.com/SUA_ORGANIZACAO/SEU_PROJETO"

def fetch_azure_tasks():
    wiql = (
        "SELECT [System.Id], [System.Title], [System.State], [System.WorkItemType] "
        "FROM WorkItems "
        "WHERE [System.AssignedTo] = @me "
        "AND [System.State] <> 'Done' AND [System.State] <> 'Closed' "
        "ORDER BY [System.ChangedDate] DESC"
    )
    cmd = ["az", "boards", "query", "--wiql", wiql, "--output", "json"]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        items = json.loads(res.stdout)
        tasks = []
        for item in items:
            fields = item.get("fields", {})
            wi_id = item.get("id")
            tasks.append({
                "source": "azure",
                "real_id": str(wi_id),
                "title": fields.get("System.Title", "Sem título"),
                "subtitle": f"Azure #{wi_id} • {fields.get('System.State', '')}",
                "url": f"{AZURE_ORG_URL}/_workitems/edit/{wi_id}"
            })
        return tasks
    except Exception as e:
        print(f"Erro ao buscar Azure DevOps: {e}")
        return []

def fetch_google_tasks():
    # Exemplo estrutural usando Google Tasks API (requer token.json autenticado)
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        token_path = os.path.expanduser("~/phonebox-integrations/tasks/token.json")
        if not os.path.exists(token_path):
            return []

        creds = Credentials.from_authorized_user_file(token_path, ["https://www.googleapis.com/auth/tasks"])
        service = build("tasks", "v1", credentials=creds)
        results = service.tasks().list(tasklist="@default", showCompleted=False).execute()
        items = results.get("items", [])

        tasks = []
        for item in items:
            tasks.append({
                "source": "google",
                "real_id": item["id"],
                "title": item.get("title", "Sem título"),
                "subtitle": "Google Tarefas",
                "url": "https://tasks.google.com/"
            })
        return tasks
    except Exception as e:
        print(f"Erro ao buscar Google Tarefas: {e}")
        return []

def main():
    all_tasks = fetch_azure_tasks() + fetch_google_tasks()
    indexed_tasks = []
    push_items = []

    for idx, task in enumerate(all_tasks):
        task["index"] = idx
        indexed_tasks.append(task)
        push_items.append({
            "index": idx,
            "source": task["source"],
            "title": task["title"],
            "subtitle": task["subtitle"]
        })

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(indexed_tasks, f, ensure_ascii=False, indent=2)

    try:
        requests.post(PHONEBOX_PUSH_URL, json={"items": push_items}, timeout=5)
    except Exception as e:
        print(f"Erro ao enviar push para PhoneBox: {e}")

if __name__ == "__main__":
    main()
```

---

### Passo 2: Script de Ações (`task_action.py`)
Recebe `open <index>` ou `done <index>` disparados pelo widget.

```python
#!/usr/bin/env python3
import sys
import json
import subprocess
import os

STATE_FILE = "/tmp/phonebox_tasks.json"
SYNC_SCRIPT = os.path.expanduser("~/phonebox-integrations/tasks/sync_tasks.py")

def complete_google_task(task_id):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    token_path = os.path.expanduser("~/phonebox-integrations/tasks/token.json")
    creds = Credentials.from_authorized_user_file(token_path, ["https://www.googleapis.com/auth/tasks"])
    service = build("tasks", "v1", credentials=creds)
    task = service.tasks().get(tasklist="@default", task=task_id).execute()
    task["status"] = "completed"
    service.tasks().update(tasklist="@default", task=task_id, body=task).execute()

def main():
    if len(sys.argv) < 3:
        sys.exit(1)

    action = sys.argv[1]
    try:
        index = int(sys.argv[2])
    except ValueError:
        sys.exit(1)

    if not os.path.exists(STATE_FILE):
        sys.exit(1)

    with open(STATE_FILE, "r", encoding="utf-8") as f:
        tasks = json.load(f)

    target = next((t for t in tasks if t["index"] == index), None)
    if not target:
        sys.exit(1)

    if action == "open":
        subprocess.Popen(["xdg-open", target["url"]])

    elif action == "done":
        if target["source"] == "azure":
            # Ajuste 'Done' para 'Closed' ou 'Resolved' conforme o template do seu board
            subprocess.run([
                "az", "boards", "work-item", "update",
                "--id", target["real_id"],
                "--state", "Done"
            ], check=True)
        elif target["source"] == "google":
            complete_google_task(target["real_id"])

        # Atualiza a lista imediatamente no celular após concluir
        subprocess.run(["python3", SYNC_SCRIPT])

if __name__ == "__main__":
    main()
```

---

### Passo 3: Configuração dos Atalhos (*Shortcuts*) no PhoneBox
Acesse o painel web local do agente (`http://127.0.0.1:8765`) e crie dois atalhos com parâmetro numérico habilitado (`min: 0`, `max: 999`, `step: 1`):

1. **ID:** `abrir_tarefa`
   * **Comando:** `python3 /home/SEU_USUARIO/phonebox-integrations/tasks/task_action.py open {value}`
2. **ID:** `concluir_tarefa`
   * **Comando:** `python3 /home/SEU_USUARIO/phonebox-integrations/tasks/task_action.py done {value}`

---

### Passo 4: Código do Widget (`widget_tasks.html`)
Adicione um widget **Custom HTML** no dashboard, defina a *Push key* como `minhas_tarefas` e insira o código abaixo:

```html
<!DOCTYPE html>
<html>
<head>
<style>
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    margin: 0; padding: 8px; background: transparent; color: #f1f5f9;
  }
  .task-item {
    display: flex; align-items: center; gap: 10px;
    padding: 8px; margin-bottom: 6px;
    background: rgba(255, 255, 255, 0.06); border-radius: 8px;
  }
  .checkbox {
    width: 18px; height: 18px; border-radius: 4px;
    border: 2px solid #94a3b8; cursor: pointer; flex-shrink: 0;
  }
  .checkbox:active { background: #22c55e; border-color: #22c55e; }
  .content { flex: 1; overflow: hidden; cursor: pointer; }
  .title {
    font-size: 13px; font-weight: 600;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .meta { font-size: 11px; color: #94a3b8; display: flex; align-items: center; gap: 6px; margin-top: 2px; }
  .badge {
    font-size: 9px; padding: 1px 5px; border-radius: 4px; font-weight: bold; text-transform: uppercase;
  }
  .badge-azure { background: #0284c7; color: #fff; }
  .badge-google { background: #2563eb; color: #fff; }
</style>
</head>
<body>
  <div id="list">Carregando tarefas...</div>

  <script>
    function render(data) {
      const container = document.getElementById("list");
      const items = (data && data.items) ? data.items : [];
      if (items.length === 0) {
        container.innerHTML = "<div style='color:#94a3b8;font-size:12px;'>Nenhuma tarefa pendente.</div>";
        return;
      }
      container.innerHTML = items.map(item => `
        <div class="task-item">
          <div class="checkbox" onclick="doneTask(${item.index}, this)"></div>
          <div class="content" onclick="openTask(${item.index})">
            <div class="title">${item.title}</div>
            <div class="meta">
              <span class="badge ${item.source === 'azure' ? 'badge-azure' : 'badge-google'}">${item.source}</span>
              <span>${item.subtitle}</span>
            </div>
          </div>
        </div>
      `).join("");
    }

    function openTask(idx) {
      if (window.phonebox) window.phonebox.run("abrir_tarefa", idx);
    }

    function doneTask(idx, el) {
      el.style.background = "#22c55e";
      if (window.phonebox) window.phonebox.run("concluir_tarefa", idx);
    }

    window.addEventListener("phonebox:data", (e) => {
      if (e.detail && e.detail.push && e.detail.push.minhas_tarefas) {
        render(e.detail.push.minhas_tarefas);
      }
    });

    if (window.phonebox && window.phonebox.data && window.phonebox.data.push) {
      render(window.phonebox.data.push.minhas_tarefas);
    }
  </script>
</body>
</html>
```

---

## 5. Automação no Linux (`cron`)
Dê permissão de execução (`chmod +x *.py`) e adicione ao `crontab -e` para sincronizar a cada 2 minutos:
```cron
*/2 * * * * /usr/bin/python3 /home/SEU_USUARIO/phonebox-integrations/tasks/sync_tasks.py >/dev/null 2>&1
```
