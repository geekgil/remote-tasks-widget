---
id: 1
type: story
title: "Configuração única, logging higienizado e contrato base de conectores"
parent: "epic-coletor-estado"
covers:
  - E01-REQ-01
  - E01-REQ-02
okrs:
  - OKR-1
  - OKR-3
invariants:
  - INV-7
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-coletor-estado/epic-coletor-estado.md"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
  - "_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md"
after: []
refined: true
hitl: false
risk: medium
---

# Configuração única, logging higienizado e contrato base de conectores

## Description

Esta história cria o esqueleto do pacote Python (`pyproject.toml`, `src/phonebox_tasks/`), o carregamento validado de `config.json` (`0600`/`0700`, sem `/tmp`), o logger JSON-line rotacionado com sanitização de segredos e o protocolo mínimo `TaskConnector` usado pelos conectores e pelo executor.

## Requirements

- **E01-REQ-01 — Config única e validação (`FR-25`, `NFR-1`, `NFR-4`, `AD-5`):** O módulo `config.py` shall carregar `config.json` respeitando `$XDG_CONFIG_HOME` e override via `PHONEBOX_TASKS_CONFIG` ou flag `--config`.
- **E01-REQ-01 — Validação de esquema (`FR-25`, `AD-5`):** `config.py` shall validar `sync.interval_s >= 60`, `sync.max_items <= 200`, `phonebox.push_key` contra `^[A-Za-z0-9_.\-]{1,64}$`, defaults Azure (`projects: []`, `include_work_item_types: ["Task", "Deliverable", "Bug"]`, `exclude_states: ["Closed", "Done", "Removed"]`, `default_complete_state: "Closed"`), Google (`lists: ["*"]`) e `notifications` (`enabled: true`, `auth_cooldown_s: 21600`, `wake: true`, `sound: true`, `vibrate: true`, `seconds: 12`).
- **E01-REQ-01 — Segurança de caminhos (`INV-7`, `AD-5`):** IF o caminho de estado, config ou token residir em `/tmp`, THEN `config.py` shall recusar o carregamento com erro explícito.
- **E01-REQ-01 — Permissões privadas (`NFR-1`, `AD-5`):** IF `config.json`, `credentials.json` ou `token.json` expuser permissão para grupo ou outros (`mode & 0o077 != 0`), THEN `config.py` shall registrar alerta explícito em log.
- **E01-REQ-02 — Rotação e modo `0600` (`NFR-6`, `AD-9`):** O módulo `log_utils.py` shall gravar JSON-lines via `RotatingFileHandler` (`1048576` bytes, `3` backups) aplicando modo `0600` no arquivo e `0700` no diretório.
- **E01-REQ-02 — Sanitização de segredos (`NFR-6`, `AD-9`):** `log_utils.redact_secrets` shall mascarar `Bearer`, `access_token`, `refresh_token`, `client_secret`, `webhookToken` e `Authorization` antes de gravar logs ou resumos de erro.
- **E01-REQ-02 — Contrato base de conectores (`AD-6`, `AD-7`):** `connectors/base.py` shall definir o protocolo `TaskConnector` (`fetch`, `complete`), `FetchedTask` (com `group`/`list_title`/`tasklist_id` opcionais) e `ConnectorError(code, summary <= 90 chars)`.

## Invariants & Boundaries

- Binding invariants: `INV-7` (Proteção de arquivos sensíveis — `0700`/`0600` fora do repo e de `/tmp`).
- Must not change: `pyproject.toml` declara apenas `google-auth` e `google-auth-oauthlib` em runtime (sem `google-auth-httplib2`, depreciado no PyPI) e `pytest` em dev; suporte Python `>= 3.10`.

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E01-REQ-01 (válido) | `config.json` `0600` válido via `PHONEBOX_TASKS_CONFIG` | Objeto config carregado com defaults (`port=8765`, `push_key="minhas_tarefas"`) | `pytest tests/test_config.py` |
| E01-REQ-01 (`/tmp`) | Config apontando estado ou token para `/tmp/foo.json` | Exceção de validação recusando caminho em `/tmp` | `pytest tests/test_config.py` |
| E01-REQ-01 (perm) | Arquivo `credentials.json` com modo `0644` | Aviso registrado sem imprimir conteúdo do segredo | `pytest tests/test_config.py` |
| E01-REQ-02 (redact) | Mensagem contendo `Bearer secret123` e `"refresh_token":"abc"` | Saída mascarada sem nenhum valor sensível e arquivo criado com `0600` | `pytest tests/test_log_redact.py` |

Verify: Executar `uv run pytest tests/test_config.py tests/test_log_redact.py` com 100% de aprovação offline.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-coletor-estado/epic-coletor-estado.md`, seção Requirements
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-5, AD-6, AD-7, AD-9, Stack e Árvore de diretórios
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, FR-25, NFR-1, NFR-4, NFR-6, NFR-8

## Notes

- Decision: 2026-12-21 — Alerta de permissão `mode & 0o077 != 0` segue `ARCH-PRE-2`; licença do projeto definida como `MITNC-1.0` (`LICENSE`).
- Decision: 2026-12-21 — Defaults de `config.json` refletem `OQ-1` (`Closed`, `include_work_item_types`), `OQ-2` (`lists: ["*"]`) e `OQ-4` (`notifications.enabled = true`).
