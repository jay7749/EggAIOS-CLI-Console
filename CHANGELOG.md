# Changelog

## [0.1.3-oss-rc2] - 2026-12-13
### Fixed
- `/api/state` returned HTTP 400 when `GIT_DIR`/`GIT_WORK_TREE`/`GIT_INDEX_FILE` leaked in from the launching environment (reproduced with `GIT_DIR` set). All Git calls now drop inherited `GIT_*` variables and pin `safe.directory` to the managed project; the dashboard degrades to a Git error note instead of failing the whole state call. 3 regression tests added.
- `BACKUP/UPDATE/ROLLBACK` now give a clear message in a non-Git ZIP extract.
### Changed
- License finalized as **Apache-2.0** (`LICENSE`, `NOTICE`, SPDX headers, `THIRD_PARTY_LICENSES.md`).
- Public package no longer contains machine-specific evidence (hardware, live quota, account screenshots, local paths). Old `ACCEPTANCE.md` replaced by `docs/ACCEPTANCE.md`.
- Bilingual README, SECURITY policy, troubleshooting.

## [0.1.2-oss-rc1] - 2026-12-09 (Pre-Release Open-Source Candidate)
### Added
- Clean open-source export from verified `v0.1.2` (`6ea29f5`) baseline with zero personal runtime state.
- English `README.md`, bilingual `README.zh-TW.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `.env.example`, and GitHub Issue/PR templates.
- `CHECK_ENV.cmd` environment preflight checker and `UNINSTALL.cmd` safe uninstall helper.
### Security & Privacy
- De-identified `evidence/environment.json` and `ACCEPTANCE.md` local paths.
- Removed live machine screenshots containing local Windows hostname from public evidence directory.

## [0.1.2] - 2026-11-24
- Kept Antigravity text chats independent of shell verification.

## [0.1.1] - 2026-11-24
- Displayed verified Antigravity plan tier and weekly quota windows in Agent Connections.

## [0.1.0] - 2026-11-24
- Initial verified Windows local release with 5 official CLI adapters, quarantined Skill Center, isolated Git worktree proposals, independent AI review, and 34 offline automated tests.
