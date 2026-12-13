# Contributing to EggAIOS CLI Console

1. **Official CLI Compliance Only:** Never add credential scraping, account sharing, proxy relays, or rate-limit bypass mechanisms.
2. **Local-First & Loopback-Only Security:** Mutating endpoints must remain bound to `127.0.0.1` with strict origin/host validation.
3. **Truthful Telemetry:** Never fabricate quota numbers, test passes, or provider capabilities. Report `null` / `unknown` when official telemetry is unavailable.
4. **Verification Required:** Run `VERIFY.cmd` after code changes and include real test output in your Pull Request.
