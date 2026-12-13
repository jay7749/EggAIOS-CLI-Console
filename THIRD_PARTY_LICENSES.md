# Third-party licenses / 第三方授權清單

Nothing below is bundled in the source ZIP. Each package is installed into `.local/venv` by `INSTALL.cmd`
(`pip install --only-binary=:all: --require-hashes -r requirements.lock`). Full license texts shipped by the
packages are in [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES). License data = package metadata (importlib.metadata), checked 2026-12-13.

| Package | Version | License (SPDX) |
|---|---|---|
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| certifi | 2026.11.20 | MPL-2.0 (unmodified, not redistributed here) |
| click | 8.5.1 | BSD-3-Clause |
| fastapi | 0.165.0 | MIT |
| greenlet | 3.5.6 | MIT AND PSF-2.0 |
| h11 | 0.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.28.1 | BSD-3-Clause |
| idna | 3.20 | BSD-3-Clause |
| opentelemetry-api | 1.45.2 | Apache-2.0 |
| playwright | 1.65.2 | Apache-2.0 (only used by optional `tools/check_*` browser checks) |
| pydantic / pydantic_core | 2.14.4 / 2.50.5 | MIT |
| PyYAML | 6.0.4 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| typing_extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |
| uvicorn | 0.54.0 | BSD-3-Clause |

No GPL/AGPL/LGPL/SSPL or non-commercial dependency was found. All are compatible with Apache-2.0 distribution.

## Installed at the user's request by INSTALL.cmd (not bundled)
- `@google/gemini-cli` 0.71.1 (npm, Apache-2.0) into `.local/node_modules`; `agy.exe` (Google LLC) and `grok.exe` (X Corp.) downloaded from the vendors' official URLs with pinned SHA-256 + Authenticode check, under the vendors' own terms.

## Project content
- Source code, `web/` UI, `tools/`, `tests/`, `docs/screenshots/`: original work, Apache-2.0. No third-party fonts, icons, images or CDN assets (the CSS font stack uses fonts already installed on the user's system).
- `skills/egg-*` (13 skills): original documents, Apache-2.0 (the files themselves are hash-pinned in `SKILLS_REGISTRY.json`).
- `SOURCES.md` and `evidence/source-audit.json` only *link to and describe* nine third-party repositories; none of their code is included.
- `evidence/*-help.txt`: captured `--help` output of vendor CLIs, kept as factual interface references.
