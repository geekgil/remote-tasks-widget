<!-- bmad:context -->
<!-- Verified 2026-12-21 against 4ef0986. Managed by bmad-project-context; edits inside this block are replaced on refresh. Keep anything you want preserved outside the markers. -->

## remote-tasks-widget

Local-first Linux bridge and PhoneBox Custom HTML widget unifying Azure DevOps and Google Tasks. Python `>= 3.10` managed with `uv`, zero external JS frameworks. Planning artifacts and the file-based ticket store live in `_bmad-output/`.

## Policy

- Public repository (`MITNC-1.0`): never commit real employer/org/project names, work item IDs, or OAuth files (`credentials.json`, `token.json`); use generic placeholders in code, docs, and tests.
- Keep `config.json`, `state.json`, `state.lock`, `credentials.json`, `token.json`, and `*.log` at mode `0600` inside `0700` directories outside the repo and never under `/tmp`.
- Never add `google-auth-httplib2` (deprecated on PyPI) or `google-api-python-client`; Google Tasks uses `google-auth` + `google-auth-oauthlib` + stdlib `urllib.request`.
- Run `/ponytail-review` before committing story implementations.

## Where things are

- Architecture decisions (`AD-1`..`AD-9`): `_bmad-output/arch-remote-tasks-widget/arch-remote-tasks-widget.md`
- Ticket store (4 epics, 16 stories): `_bmad-output/initiative-remote-tasks-widget/`
- PhoneBox verified integration findings: `_bmad-output/research/phonebox-integracao.md`
- Python package and tests: `src/phonebox_tasks/` and `tests/`
- Google OAuth Desktop setup guide: `docs/google-oauth-setup.md`

## Running and verifying

- Run tests with `uv run --extra dev pytest` — plain `pytest` runs outside `.venv`.
- Check ready tickets with `uv run _bmad/method/scripts/tickets.py --project-root "$PWD" next initiative-remote-tasks-widget`.
- Mark finished stories only via `tickets.py mark`, never by hand-editing leaf story frontmatter.

## Conventions that differ from defaults

- Configuration uses `config.json` (`src/phonebox_tasks/config.py`), not TOML, to stay stdlib-only on Python 3.10.
- PhoneBox shortcut IDs must use hyphens (`abrir-tarefa`, `concluir-tarefa`), never underscores (`Slug()` rewrites `_` to `-`), with `cmd` and `args` split (`UseShellExecute = false`).
- Widget files (`widget/`) must be HTML fragments without `<!DOCTYPE html>`, reading `window.phonebox.on('push', fn)` and unwrapping `entry.data`, overriding `overflow-y: auto`, and building DOM strictly via `createElement`/`textContent`/`addEventListener` (zero `innerHTML`/`onclick` because `W.html` has no CSP).

## Known pitfalls

- Always pass `--detect false` to `az boards` commands and parse `stdout` only; `az` prints auto-detect warnings to `stderr` outside ADO git repos.
- `pytest`'s `tmp_path` lives under `/tmp` and is rejected by `config.load_config` (`INV-7`); use a temp dir under `XDG_RUNTIME_DIR` or `~/.cache` for valid config tests.
- In `src/phonebox_tasks/log_utils.py`, run `_AUTH_HEADER_RE` before `_BEARER_RE` and handle quoted values with spaces/commas separately from unquoted values.
- In `systemd/phonebox-tasks-sync.timer`, use `OnActiveSec=15s` (never `OnBootSec=`); `systemd --user` starts on login (often >30s after boot), which leaves `OnBootSec=` elapsed without firing and stalls `OnUnitActiveSec=2min` in `active (elapsed)` (`Trigger: n/a`).

<!-- /bmad:context -->
