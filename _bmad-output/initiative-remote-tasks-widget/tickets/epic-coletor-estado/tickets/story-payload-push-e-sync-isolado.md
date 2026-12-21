---
id: 5
type: story
title: "Payload truncado (`<= 48 KiB`), push HTTP e orquestração `sync.py`"
parent: "epic-coletor-estado"
covers:
  - E01-REQ-07
  - E01-REQ-08
  - E01-REQ-09
  - E01-REQ-10
  - E01-REQ-11
okrs:
  - OKR-1
  - OKR-3
invariants:
  - INV-8
  - INV-9
context:
  - "_bmad-output/initiative-remote-tasks-widget/tickets/epic-coletor-estado/epic-coletor-estado.md"
  - "_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md"
  - "_bmad-output/research/phonebox-integracao.md"
after:
  - 2
  - 3
  - 4
refined: true
hitl: false
risk: high
---

# Payload truncado (`<= 48 KiB`), push HTTP e orquestração `sync.py`

## Description

Esta história implementa `src/phonebox_tasks/payload.py` (montagem compacta `schema_version: 1`, truncamento `<= 49152` bytes e `POST http://127.0.0.1:<port>/api/push/<push_key>`) e `src/phonebox_tasks/sync.py` (execução isolada dos conectores, preservação em falha parcial, estado `stale` e telemetria estruturada em `sync.log`).

## Requirements

- **E01-REQ-07 — Schema e truncamento `<= 48 KiB` (`FR-6`, `FR-7`, `INV-9`, `AD-1`):** `payload.py` shall gerar JSON compacto contendo `schema_version: 1`, `generated_at`, `generated_at_ms`, `sync_interval_s`, `sources`, `truncated`, `omitted_count` e `items` (incluindo `group` e `list_title` para agrupamento nas variantes do widget).
- **E01-REQ-07 — Orçamento de tamanho (`FR-7`, `INV-9`, `AD-1`):** IF o payload exceder `49152` bytes ou `max_items` (`50`), THEN `payload.py` shall truncar `title` (`120`), `subtitle` (`80`) e remover itens excedentes marcando `truncated: true` e `omitted_count`.
- **E01-REQ-08 — Push local sem token (`FR-6`, `FR-9`, `NFR-2`, `AD-1`):** `payload.py` shall enviar `POST http://127.0.0.1:<port>/api/push/<push_key>` (`Content-Type: application/json`, timeout `5 s`, sem auth) e manter `state.json` íntegro se o PhoneBox estiver inacessível.
- **E01-REQ-09 — Isolamento de falha parcial (`FR-8`, `INV-8`, `AD-7`):** IF um conector falhar ou retornar `auth_expired`, THEN `sync.py` shall preservar os itens válidos anteriores, marcar `sources.<f>.status` (`error`/`auth_expired`/`stale`) e publicar o payload combinado.
- **E01-REQ-10 (OKR-1) — Métrica de frescor:** WHEN `sync.py` concluir uma execução, `sync.log` shall registrar `generated_at_ms`, `duration_ms` e `last_ok_at` por fonte.
- **E01-REQ-11 (OKR-3) — Métrica de resiliência:** IF um conector falhar, THEN `sync.py` shall registrar `source`, `status`, `error_code`, `payload_bytes` e `preserved_items` em `sync.log`.

## Invariants & Boundaries

- Binding invariants: `INV-8` (Preservação de fonte saudável), `INV-9` (Teto de payload PhoneBox `<= 65536` bytes e profundidade `<= 32`).
- Must not change: Nenhum segredo (`token.json`, URL autenticada) entra no payload enviado ao PhoneBox (`INV-1`).

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E01-REQ-07 (teto) | 120 tarefas com títulos de 500 chars multibyte UTF-8 | Payload UTF-8 final `<= 49152` bytes, `truncated=true`, `omitted_count > 0` | `pytest tests/test_payload.py` |
| E01-REQ-08 (offline) | `ConnectionRefusedError` em `127.0.0.1:8765` | `state.json` permanece atualizado localmente e erro é registrado em `sync.log` | `pytest tests/test_payload.py` |
| E01-REQ-09 (parcial) | Azure `ok` (2 itens) e Google `auth_expired` (tinha 3 itens) | Payload mantém 2 itens Azure + 3 cache Google, `sources.google.status="auth_expired"` | `pytest tests/test_sync_isolation.py` |
| E01-REQ-10/11 (logs) | Execução com falha simulada | `sync.log` contém JSON-line com `duration_ms`, `error_code` e `preserved_items=3` | `pytest tests/test_sync_isolation.py` |

Verify: Executar `uv run pytest tests/test_payload.py tests/test_sync_isolation.py` com 100% de aprovação offline.

## References

- parent — `_bmad-output/initiative-remote-tasks-widget/tickets/epic-coletor-estado/epic-coletor-estado.md`, seção Requirements
- architecture — `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`, AD-1, AD-7 e Índice de contratos
- research — `_bmad-output/research/phonebox-integracao.md`, seção 3 (Endpoint de Push e limites `64 KiB`)

## Notes

- Extra check (risco `high`): testar payload com caracteres UTF-8 de 4 bytes (emojis) garantindo que o teto seja medido em **bytes UTF-8** (`len(raw.encode("utf-8"))`), não em caracteres.
- Decision: 2026-12-21 — **`OQ-4` (sync):** quando uma fonte estiver em `auth_expired`, `sync.py` respeita cooldown anti-spam de `6 h` (`last_auth_notify_at` em `state.json`, resetado ao recuperar).
