# How to verify this release yourself

1. `CHECK_ENV.cmd` → all `[OK]`.
2. `INSTALL.cmd` → installs into `.local\venv` only (no system change, no registry, no admin).
3. `VERIFY.cmd` → must print `PASS <n> tests, 0 failed`. Offline fixtures only – no vendor calls.
4. `START.cmd` → open the printed URL; `STOP.cmd`; repeat start/stop/start – `/api/state` must stay HTTP 200 (also with `GIT_DIR` set in the environment).
5. `UNINSTALL.cmd` → removes `.local\venv`; deleting the folder removes everything else.

Release-time evidence (commands, outputs, scan reports, SHA-256) is attached to each GitHub Release, not stored in the source tree.
