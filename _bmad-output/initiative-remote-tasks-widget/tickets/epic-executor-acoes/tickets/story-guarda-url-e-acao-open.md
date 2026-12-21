---
id: 1
type: story
title: "Guarda de URL (`url_guard.py`) com allowlist `https://` e `xdg-open`"
parent: "epic-executor-acoes"
covers:
  - E03-REQ-03
  - E03-REQ-04
okrs:
  - OKR-2
invariants:
  - INV-3
  - INV-6
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-executor-acoes/epic-executor-acoes.md"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
after:
  - "1.1"
refined: true
hitl: false
risk: high
---

# Guarda de URL (`url_guard.py`) com allowlist `https://` e `xdg-open`

## Description

Esta história implementa `src/phonebox_tasks/url_guard.py`, validando estritamente URLs `https://` contra a allowlist configurável `security.allowed_url_hosts` antes de invocar `xdg-open` sem shell (`shell=False`, timeout `10 s`).

## Requirements

- **E03-REQ-03 — Validação de esquema e sintaxe (`FR-12`, `INV-6`, `AD-9`):** `url_guard.validate_url` shall usar `urllib.parse.urlsplit` e exigir `scheme == "https"` (case-insensitive normalizado), `hostname` não vazio, sem `username`/`password`, sem espaços e sem caracteres de controle (`ord(c) < 32` ou `127`).
- **E03-REQ-03 — Allowlist de hosts (`INV-6`, `AD-9`):** `url_guard.validate_url` shall aceitar apenas hosts que correspondam exatamente ou por curinga de subdomínio (`*.visualstudio.com`) a `security.allowed_url_hosts` (padrão `dev.azure.com`, `*.visualstudio.com`, `tasks.google.com`).
- **E03-REQ-04 — Execução sem shell (`FR-12`, `INV-3`, `AD-9`):** `url_guard.open_url` shall invocar `subprocess.run(["xdg-open", validated_url], shell=False, timeout=10)` somente após aprovação em `validate_url`.
- **E03-REQ-04 — Bloqueio com falha explícita (`INV-6`):** IF `validate_url` rejeitar a URL, THEN `url_guard.open_url` shall abortar sem chamar `xdg-open` e levantar exceção com motivo higienizado.

## Invariants & Boundaries

- Binding invariants: `INV-3` (Execução sem shell), `INV-6` (Validação estrita de URL `https://`).
- Must not change: Rejeitar sempre `http://`, `file://`, `javascript:`, `data:` e `dev.azure.com.evil.com` (bypass de sufixo).

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E03-REQ-03 (ok) | `https://dev.azure.com/org/proj/_workitems/edit/12` e `https://foo.visualstudio.com/...` | URL validada aceita | `pytest tests/test_url_guard.py` |
| E03-REQ-03 (rejeita) | `http://...`, `file:///etc/passwd`, `javascript:alert(1)`, `https://user:pass@dev.azure.com`, `https://dev.azure.com.evil.com` | Todas rejeitadas sem invocar `xdg-open` | `pytest tests/test_url_guard.py` |
| E03-REQ-04 (exec) | URL válida com mock de `subprocess.run` | Chamado `["xdg-open", url]` com `shell=False` e `timeout=10` | `pytest tests/test_url_guard.py` |

Verify: Executar `uv run pytest tests/test_url_guard.py` com 100% de aprovação offline.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-executor-acoes/epic-executor-acoes.md`, seção Requirements
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-9
- prd — `_bmad-output/prd-remote-tasks-widget/prd-remote-tasks-widget.md`, FR-12, INV-3, INV-6

## Notes

- Assumption: Allowlist padrão cobre Azure DevOps Cloud e Google Tarefas (`ARCH-PRE-4`); Azure DevOps Server interno pode ser adicionado via `config.json`.
- Extra check (risco `high`): testar `https://sub.dev.azure.com` vs `https://dev.azure.com.evil.com` e CRLF (`\r\n`) embutido na URL.
