---
type: epic
title: "Executor de ações seguro (task_action.py)"
parent: "initiative-remote-tasks-widget"
covers:
  - CAP-2
  - CAP-5
  - E03
okrs:
  - OKR-2
  - OKR-4
invariants:
  - INV-3
  - INV-4
  - INV-5
  - INV-6
  - INV-7
  - INV-10
sources:
  - "_bmad-output/initiative-remote-tasks-widget/initiative-remote-tasks-widget.md"
  - "_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md"
  - "_bmad-output/research/phonebox-integracao.md"
companions:
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
after:
  - epic-coletor-estado
refined: true
status: done
risk: high
---

# Executor de ações seguro (`task_action.py`)

## Description

Este épico implementa `url_guard.py`, os métodos `complete()` de `AzureConnector` e `GoogleTasksConnector`, o executor `action.py` e o gancho opcional de notificação `POST /api/notify`. Ele atende às chamadas *fire-and-forget* dos shortcuts `abrir-tarefa` e `concluir-tarefa` do PhoneBox sem shell, prevenindo *index shift*, protocolo arbitrário e vazamento de tokens em logs.

## Outcome

Tocar em uma tarefa abre exatamente a URL `https://` validada no navegador desktop, e tocar em concluir altera exatamente o `seq_id` correspondente na origem, grava *tombstone*, atualiza o painel imediatamente (`OKR-2`) e registra diagnóstico auditável em `action.log`.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| OKR-2 | Toques em concluir que alteram exatamente o item tocado | Não garantido | 100% testes; 0 erros | 100% + *tombstone* auditável em <= 10 s | Idem + desfazer/notify | `test_action.py` + `action.log` | S1, S2, S3 |
| OKR-4 | Dias consecutivos usando o widget no desk panel | 0 dias | >= 7 dias úteis | >= 14 dias | >= 30 dias | Uso contínuo sem falhas silenciosas | S3, S4 |

## Invariants

- **INV-3 — Execução sem shell:** O executor e os shortcuts nunca devem usar shell intermediário (`UseShellExecute = false`, `shell=False`).
- **INV-4 — Parâmetro numérico estrito:** O executor nunca deve aceitar argumento fora de inteiro `0..999999`.
- **INV-5 — Estabilidade de identidade (`seq_id`):** O executor deve resolver estritamente por `seq_id` em `state.json` e abortar se inexistente ou em *tombstone*.
- **INV-6 — Validação estrita de URL:** SE a URL não usar `https://` válido em host da allowlist, ENTÃO o executor deve recusar `xdg-open`, logar e retornar código != 0.
- **INV-7 — Proteção de arquivos sensíveis:** `action.log` e `state.json` permanecem fora do repo e de `/tmp`, com modo `0600`.
- **INV-10 — Compatibilidade estrita de shortcut IDs:** Shortcuts acionando o executor usam exclusivamente `abrir-tarefa` e `concluir-tarefa`.

## Requirements

- **E03-REQ-01 — Validação de argv e `seq_id` (`FR-10`, `INV-4`, `AD-9`):** `action.py` shall aceitar exatamente `open|done` e `seq_id` casando `^[0-9]{1,7}$` dentro de `[0, 999999]`, rejeitando qualquer outra entrada com exit code != 0.
- **E03-REQ-02 — Resolução segura por `seq_id` (`FR-11`, `INV-5`, `AD-4`):** IF `seq_id` for inexistente ou estiver em *tombstone* sob `state.lock`/`flock`, THEN `action.py` shall abortar sem alterar tarefas, logar o motivo e disparar re-sync.
- **E03-REQ-03 — Allowlist estrita de URL (`FR-12`, `INV-6`, `AD-9`):** `url_guard.validate_url` shall exigir esquema `https`, host não vazio na allowlist `security.allowed_url_hosts`, sem userinfo, espaços ou caracteres de controle.
- **E03-REQ-04 — Execução `open` sem shell (`FR-12`, `INV-3`, `AD-9`):** WHEN `action.py` executar `open <seq_id>` com URL validada, `action.py` shall invocar `["xdg-open", validated_url]` com `shell=False` e timeout `10 s`.
- **E03-REQ-05 — Concluir no Azure DevOps (`FR-13`, `INV-3`, `NFR-2`, `AD-6`):** `AzureConnector.complete` shall resolver o estado alvo via `complete_state_by_type` (fallback `default_complete_state: "Closed"`) e executar `az boards work-item update --detect false --id <id> --state <state>` com `shell=False` e timeout `15 s`.
- **E03-REQ-06 — Concluir no Google Tarefas (`FR-14`, `NFR-2`, `AD-7`):** `GoogleTasksConnector.complete` shall enviar `PATCH /tasks/v1/lists/{tasklist_id}/tasks/{real_id}` com `{"status":"completed"}` via `urllib.request` usando o `tasklist_id` real salvo em `state.json` (nunca `@default` hardcoded; timeout `15 s`, refresh `0600`).
- **E03-REQ-07 — Tombstone e re-sync imediato (`FR-15`, `AD-8`):** WHEN `done <seq_id>` concluir com sucesso, `action.py` shall gravar *tombstone* em `state.json`, liberar o lock, publicar estado atualizado rápido (`publish_state`) e executar `run_sync()`.
- **E03-REQ-08 (OKR-2) — Log estruturado *fire-and-forget* (`FR-16`, `NFR-6`):** `action.py` shall gravar cada execução em `action.log` (`0600`, rotação `1 MiB x 3`) com timestamp, ação, `seq_id`, fonte, status, `duration_ms` e erro higienizado.
- **E03-REQ-09 (OKR-4) — Notificações vistosas `/api/notify` (`FR-17`, `NFR-2`, `AD-8`, `OQ-4`):** Com `notifications.enabled = true` por padrão, IF qualquer ação (`done`/`open`) falhar em `action.py` (imediato) OR uma fonte estiver em `auth_expired` em `sync.py` (cooldown anti-spam `6 h` persistido em `state.json`), THEN `payload.py` shall enviar `POST /api/notify` com `{"title", "text", "level": "error", "sound": true, "vibrate": true, "wake": true, "seconds": 12}` (timeout `5 s`, zero credenciais).

## Story Coverage Matrix

| Story | Chunky Vertical Slice | Requirements Covered | Binding Invariants | OKRs Moved |
| --- | --- | --- | --- | --- |
| **S1** | Guarda de URL `url_guard.py` (allowlist `https://`) + chamada `xdg-open` sem shell | E03-REQ-03, E03-REQ-04 | INV-3, INV-6 | OKR-2 |
| **S2** | Métodos `complete()` em `AzureConnector` e `GoogleTasksConnector` | E03-REQ-05, E03-REQ-06 | INV-3, INV-7 | OKR-2 |
| **S3** | Executor `action.py` (argv/`seq_id`, *tombstone*, `publish_state` + `run_sync`, `action.log`) | E03-REQ-01, E03-REQ-02, E03-REQ-07, E03-REQ-08 | INV-3, INV-4, INV-5, INV-7, INV-10 | OKR-2, OKR-4 |
| **S4** | Notificações vistosas `POST /api/notify` (`enabled: true`, `wake`/`sound`/`vibrate`/`seconds: 12`, cooldown 6 h) | E03-REQ-09 | INV-7 | OKR-4 |

## Done when

- `uv run pytest tests/test_url_guard.py tests/test_action.py` (mais testes de `complete()` em `azure`/`google`) passam 100% offline.
- URLs `http://`, `file://`, `javascript:`, com userinfo ou fora da allowlist são recusadas sem chamar `xdg-open` (`INV-6`).
- Concluir `seq_id` inexistente ou em *tombstone* não altera nenhuma tarefa e dispara re-sync (`INV-5`).
- Todas as chamadas `subprocess.run` usam lista de argumentos e `shell=False` (`INV-3`).

## Boundaries

- Non-goal: Desfazer/reabrir tarefa concluída fica para pós-v1 (`arch-remote-tasks-widget.md`).
- Touch point: `xdg-open` e shortcuts `abrir-tarefa`/`concluir-tarefa` configurados em `~/.config/PhoneBox/config.json`.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/initiative-remote-tasks-widget.md`, seções Capabilities e Invariants
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, seções FR-10..FR-17, NFR-1..NFR-6
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-2, AD-4, AD-6, AD-7, AD-8, AD-9
- research — `_bmad-output/research/phonebox-integracao.md`, seção 4 (Shortcuts e execução sem shell)

## Notes

- Decision: 2026-12-21 — **`OQ-1` resolvida (`AD-6`):** estado de conclusão padrão do Azure DevOps é `"Closed"` (`complete_state_by_type` opcional), sempre passando `--detect false`.
- Decision: 2026-12-21 — **`OQ-4` resolvida (`AD-8`):** `notifications.enabled = true` por padrão com `level: "error"`, `sound: true`, `vibrate: true`, `wake: true`, `seconds: 12`; disparo imediato em falha de `done`/`open` e cooldown de `6 h` em `auth_expired`.
