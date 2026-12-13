# EggAIOS CLI Console

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

> **Status: Alpha release candidate `v0.1.3-oss-rc2`** · Windows 10/11 x64 · local-only · [繁體中文](README.zh-TW.md)

**One local dashboard for all your AI coding CLIs.** EggAIOS CLI Console puts the **official CLIs you already
signed in to** (OpenAI Codex CLI, Anthropic Claude Code, Google Antigravity `agy`, xAI Grok CLI) behind a single
web console on `127.0.0.1`: see which CLI is ready and how much quota is left, send the same task to several of
them, let a *second* AI review the first one's code proposal, and keep a shared project memory — so you stop
copy-pasting context between terminals and stop burning tokens on repeated explanations.

![dashboard](docs/screenshots/dashboard-desktop.png)

## What works today (verified by the offline test suite, `VERIFY.cmd`)

- **Unified CLI status & quota view** – detects installed CLIs, login state and official rate-limit windows; shows `unknown` instead of guessing when a vendor does not expose quota.
- **Parallel compare / debate / synthesis** across the CLIs you have.
- **Code proposals in isolated Git worktrees** – allow-listed relative text files only, syntax check, independent second-AI review, diff before merge, one-click revert.
- **Skill Center** – 13 bundled document skills, GitHub catalog search, SHA-256 pinning, license check, quarantine for unreviewed scripts.
- **Project memory** in local SQLite, task history, handoff files.
- **Local-only security model** – loopback bind, Host/Origin checks, JSON-only mutations, CSP, no telemetry. See [SECURITY.md](SECURITY.md).
- **Windows one-click scripts** – `CHECK_ENV`, `INSTALL`, `START`, `STOP`, `VERIFY`, `BACKUP`, `UPDATE`, `ROLLBACK`, `UNINSTALL`.

## Not done yet (honest list)

- Fully autonomous *three-AI* collaboration is **not** part of this project; it is developed separately in [EggAIOS](https://github.com/jay7749/EggAIOS) (Alpha).
- Ollama / OpenRouter adapters: not implemented.
- Gemini CLI personal-account path: disabled (upstream ended it); the UI says so.
- `BACKUP/UPDATE/ROLLBACK` need a `git clone` checkout; a plain ZIP extract can start/stop/verify only.
- Real provider calls need **your own** logged-in CLIs; the test suite uses offline fixtures, not live vendor calls.
- Windows only (uses `msvcrt`, Job Objects, `.cmd` scripts).

## Install & run (Windows)

Prerequisites: Windows 10/11 x64, [Python 3.12 x64](https://www.python.org/downloads/) (with the `py` launcher), [Git](https://git-scm.com/download/win), [Node.js](https://nodejs.org/) (for the pinned Gemini CLI npm package), internet for the first install.

```bat
CHECK_ENV.cmd   REM optional pre-flight
INSTALL.cmd     REM creates .local\venv, installs hash-pinned deps, fetches signed agy/grok CLIs + pinned npm Gemini CLI (needs Node.js)
VERIFY.cmd      REM runs the offline test suite
START.cmd       REM prints http://127.0.0.1:8776 (next free port up to 8825)
STOP.cmd        REM graceful shutdown
```

Sign in to each vendor CLI yourself (`codex login`, `claude`, `agy`, `grok`). Nothing is shared or forwarded.
Everything the app writes lives in `.local\` inside this folder. `UNINSTALL.cmd` removes the venv; delete the folder to remove everything.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `py -3.12` not found | Install Python 3.12 x64 and tick “py launcher”. |
| `START.cmd` says “Startup timed out” | Read `.local\service.log`. Run `STOP.cmd`, then `START.cmd`. |
| “service is already starting or running” | Another instance holds `.local\service.lock`; run `STOP.cmd`. |
| Port busy | The console automatically uses the next free port in 8776–8825; use the URL printed by `START.cmd`. |
| Dashboard Git panel shows an error | Fixed in 0.1.3: inherited `GIT_DIR`/`GIT_WORK_TREE` no longer break `/api/state`. Make sure `git` is on PATH. |
| Provider shows “not ready” | Log in with the vendor CLI first, then press *Refresh*. |
| `BACKUP/UPDATE` refuse to run | ZIP extracts are not Git checkouts; use `git clone`. |

## Security & privacy

Binds to `127.0.0.1` only, no telemetry, no API-key harvesting. Report vulnerabilities privately – see [SECURITY.md](SECURITY.md).

## License

Licensed under the **Apache License 2.0** – see [LICENSE](LICENSE) and [NOTICE](NOTICE). Third-party packages: [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
Vendor names are trademarks of their owners; this project is independent and unaffiliated.
