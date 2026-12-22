---
type: epic
title: "Coletor e estado estável (sync_tasks.py)"
parent: "initiative-remote-tasks-widget"
covers:
  - CAP-1
  - CAP-2
  - CAP-3
  - E01
okrs:
  - OKR-1
  - OKR-2
  - OKR-3
invariants:
  - INV-5
  - INV-7
  - INV-8
  - INV-9
sources:
  - "_bmad-output/initiative-remote-tasks-widget/initiative-remote-tasks-widget.md"
  - "_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md"
  - "_bmad-output/research/phonebox-integracao.md"
companions:
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
after: []
refined: true
status: done
risk: high
---

# Coletor e estado estável (`sync_tasks.py`)

## Description

Este épico implementa o núcleo Python (`phonebox_tasks.config`, `log_utils`, `state`, `connectors.azure`, `connectors.google_tasks`, `payload` e `sync`) que coleta tarefas do Azure DevOps e do Google Tarefas, mantém `state.json` seguro com `seq_id` monotônico e publica o snapshot truncado (`<= 48 KiB`) em `POST http://127.0.0.1:<port>/api/push/<push_key>`.

## Outcome

O coletor sincroniza tarefas de ambas as fontes em `<= 2 min` (`OKR-1`), preserva identidade estável `seq_id` com *tombstone* de 24 h (`OKR-2`) e mantém a fonte saudável visível quando a outra falha (`OKR-3`).

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| OKR-1 | Tempo entre mudança na origem e reflexo no widget | Manual | <= 5 min (>= 95%) | <= 2 min (>= 98%) | <= 60 s (>= 99%) | `generated_at_ms` e `duration_ms` em `sync.log` | S5 |
| OKR-2 | Conclusões que atingem exatamente o item tocado | Não garantido | 100% testes; 0 erros | 100% + *tombstone* auditável | Idem + desfazer | Testes unitários `seq_id` e `tombstone` | S2 |
| OKR-3 | Disponibilidade da fonte saudável em falha parcial | 0% se esvazia | 100% visível + cache | Idem + motivo em log/widget | Idem + `/api/notify` | Injeção de falha em `test_sync_isolation.py` | S5 |

## Invariants

- **INV-5 — Estabilidade de identidade (`seq_id`):** O coletor nunca deve reutilizar `seq_id` ativo ou em *tombstone* menor que 24 h para outra tarefa.
- **INV-7 — Proteção de arquivos sensíveis:** O coletor nunca deve gravar estado, config ou tokens no repositório nem em `/tmp`, mantendo `0600`/`0700`.
- **INV-8 — Preservação de fonte saudável:** SE uma fonte falhar no sync, ENTÃO o coletor não deve apagar itens válidos anteriores dessa fonte nem da fonte saudável.
- **INV-9 — Teto de payload PhoneBox:** O coletor nunca deve enviar JSON maior que `65536` bytes (`64 KiB`, margem `49152` bytes) nem profundidade acima de `32` níveis.

## Requirements

- **E01-REQ-01 — Config única e validação (`FR-25`, `NFR-1`, `NFR-4`, `AD-5`):** O módulo `config.py` shall carregar `config.json` via `$XDG_CONFIG_HOME` ou `PHONEBOX_TASKS_CONFIG` com permissão `0600`/`0700` e recusar caminhos em `/tmp`.
- **E01-REQ-02 — Logs higienizados e rotacionados (`NFR-6`, `AD-9`):** O módulo `log_utils.py` shall gravar JSON-lines em log `0600` rotacionado (`1 MiB x 3`) mascarando tokens e credenciais via `redact_secrets`.
- **E01-REQ-03 — Alocador `seq_id` monotônico (`FR-4`, `AD-4`):** QUANDO surgir nova chave `(source, source_scope, real_id)`, `state.py` shall atribuir `seq_id` inteiro em `0..999999` com *tombstone* de `86400 s` e wrap circular seguro.
- **E01-REQ-04 — Escrita atômica e `flock` (`FR-5`, `NFR-1`, `NFR-2`, `AD-4`):** O módulo `state.py` shall serializar acesso em `state.lock` (`flock`, timeout `5 s`) e gravar `state.json` via arquivo temporário `0600`, `fsync` e `os.replace`.
- **E01-REQ-05 — Coleta Azure DevOps (`FR-1`, `FR-3`, `NFR-2`, `AD-6`):** `AzureConnector.fetch` shall executar `az boards query --detect false` (`--project ""` quando `projects: []`) com `shell=False` e timeout `20 s`, parseando exclusivamente `stdout`, filtrando `include_work_item_types` (padrão `["Task", "Deliverable", "Bug"]`) e `exclude_states`, montando URL com `urllib.parse.quote(System.TeamProject, safe="")` e classificando `auth_expired`/`timeout`/`cli_error`.
- **E01-REQ-06 — Coleta Google Tarefas (`FR-2`, `FR-3`, `NFR-2`, `NFR-8`, `AD-7`):** `GoogleTasksConnector.fetch` shall consultar `GET /tasks/v1/users/@me/lists` e REST v1 via `urllib.request` e `google-auth` (sem `google-auth-httplib2`, timeout `15 s`), com `lists: ["*"]` por padrão, persistindo `tasklist_id`/`list_title` em `state.json`, enviando `group`/`list_title` no push e mantendo `token.json` `0600`.
- **E01-REQ-07 — Payload e truncamento (`FR-6`, `FR-7`, `AD-1`):** `payload.py` shall montar JSON compacto `schema_version: 1` limitado a `49152` bytes, `max_items: 50`, `title: 120` e `subtitle: 80`, marcando `truncated` e `omitted_count`.
- **E01-REQ-08 — Push local resiliente (`FR-6`, `FR-9`, `NFR-2`, `AD-1`):** `payload.py` shall enviar `POST http://127.0.0.1:<port>/api/push/<push_key>` com timeout `5 s` e preservar `state.json` se o PhoneBox estiver inacessível.
- **E01-REQ-09 — Isolamento de falha parcial (`FR-8`, `AD-7`):** SE um conector falhar ou retornar `auth_expired`, ENTÃO `sync.py` shall preservar os itens anteriores, marcar `status` (`error`/`auth_expired`/`stale`) e publicar o payload combinado.
- **E01-REQ-10 (OKR-1) — Métrica de frescor:** WHEN `sync.py` concluir uma rodada, `sync.log` shall registrar `generated_at_ms`, `duration_ms` e `last_ok_at` por fonte.
- **E01-REQ-11 (OKR-3) — Métrica de resiliência:** IF um conector falhar durante `sync.py`, THEN `sync.log` shall registrar `source`, `status`, `error_code` e `preserved_items`.
- **E01-REQ-12 (OKR-2) — Tombstone seguro em sync:** O módulo `state.py` shall gerar *tombstone* apenas quando a coleta da fonte concluir com `status == "ok"` e o item ausente.

## Story Coverage Matrix

| Story | Chunky Vertical Slice | Requirements Covered | Binding Invariants | OKRs Moved |
| --- | --- | --- | --- | --- |
| **S1** | Config `config.json`, logging higienizado e contrato `connectors/base.py` | E01-REQ-01, E01-REQ-02 | INV-7 | OKR-1, OKR-3 |
| **S2** | Estado atômico `state.json`, `state.lock` (`flock`) e alocador `seq_id` + *tombstone* 24 h | E01-REQ-03, E01-REQ-04, E01-REQ-12 | INV-5, INV-7 | OKR-2 |
| **S3** | Conector Azure DevOps (`fetch` via `az boards query` sem shell) | E01-REQ-05 | INV-7 | OKR-1, OKR-3 |
| **S4** | Conector Google Tarefas (`fetch` via `google-auth` + REST `urllib.request`) | E01-REQ-06 | INV-7 | OKR-1, OKR-3 |
| **S5** | Montagem/truncamento de payload `<= 48 KiB`, push HTTP e `sync.py` isolado | E01-REQ-07, E01-REQ-08, E01-REQ-09, E01-REQ-10, E01-REQ-11 | INV-8, INV-9 | OKR-1, OKR-3 |

## Done when

- Todas as 5 stories (`1.1..1.5`) estão concluídas e `uv run pytest` passa 100% offline.
- Nenhum payload gerado excede `49152` bytes (margem sobre `65536` bytes — `INV-9`, `CM-2`).
- Testes de falha parcial (`test_sync_isolation.py`) comprovam preservação de cache e fonte saudável (`INV-8`, `OKR-3`).
- Testes concorrentes (`test_state_seq_id.py`) comprovam zero colisão de `seq_id` e escrita atômica `0600` (`INV-5`, `INV-7`, `OKR-2`).

## Boundaries

- Non-goal: Renderização HTML do widget (pertence a `epic-widget-html`).
- Non-goal: Execução de `open`/`done` e `url_guard.py` (pertencem a `epic-executor-acoes`).
- Non-goal: Fluxo OAuth2 interativo `auth google`, `doctor` e `systemd --user` (pertencem a `epic-setup-docs`).
- Touch point: PhoneBox `PushStore` (`POST /api/push/<push_key>`) — contrato somente leitura em `e6f28406`.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/initiative-remote-tasks-widget.md`, seções Capabilities e Invariants
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, seções FR-1..FR-9, FR-25, NFR-1..NFR-8
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-1, AD-4, AD-5, AD-6, AD-7, AD-9
- research — `_bmad-output/research/phonebox-integracao.md`, seção 3 (Endpoint de Push)

## Notes

- Decision: 2026-12-21 — `OQ-7` resolvida por `AD-4`: `seq_id` em `0..999999`, *tombstone* 24 h e wrap circular seguro.
- Decision: 2026-12-21 — Evitar `google-auth-httplib2` (depreciado) usando `urllib.request` + `google-auth` (`AD-7`).
- Decision: 2026-12-21 — **`OQ-1` resolvida (`AD-6`):** org única, `projects: []` (`--detect false --project ""`) ou filtro via WIQL `[System.TeamProject] IN (...)`, URL com `urllib.parse.quote`, `include_work_item_types: ["Task", "Deliverable", "Bug"]`, `exclude_states: ["Closed", "Done", "Removed"]`, `default_complete_state: "Closed"` e parse exclusivo de `stdout`.
- Decision: 2026-12-21 — **`OQ-2` resolvida (`AD-7`):** `GET /tasks/v1/users/@me/lists` com `lists: ["*"]`, persistência de `tasklist_id`/`list_title` em `state.json` e `group`/`list_title` no payload de push.
- Decision: 2026-12-21 — **`OQ-4` (sync):** persistir `last_auth_notify_at` em `state.json` para cooldown anti-spam de `6 h` em alertas `auth_expired` (resetado ao recuperar).
