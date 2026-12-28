# Third-party material

`allowmine/lists.py` is a rewrite in Python of the safe-command lists and argument checks of four projects. It is modified code, not the upstream
code, and it is **not** covered by the MIT license of the rest of this archive. Each part stays under the license of its source:

| Part of `lists.py` | Source | License |
|---|---|---|
| `codex`, `CODEX` | openai/codex at 42c80385, `is_safe_command.rs`. Copyright 2025 OpenAI | Apache-2.0, `licenses/codex-Apache-2.0.txt` |
| `qwen`, `QWEN*` | QwenLM/qwen-code at c147580e, `shellReadOnlyChecker.ts`. Copyright 2025 Google LLC, Copyright 2025 Qwen | Apache-2.0, `licenses/qwen-code-Apache-2.0.txt` |
| `roo` | RooCodeInc/Roo-Code at b867ec91, default `allowedCommands`. Copyright 2025 Roo Code, Inc. | Apache-2.0, `licenses/roo-code-Apache-2.0.txt` |
| `crush`, `CRUSH_*`, the Crush part of `CODE_RUNNERS` | charmbracelet/crush at cac8b605, `internal/agent/tools/safe.go`. Copyright 2025-2026 Charmbracelet, Inc. | FSL-1.1-MIT, `licenses/crush-FSL-1.1-MIT.md` |

FSL-1.1-MIT is not an open-source license: it excludes competing commercial use until two years after release, when the code becomes MIT. The port is
included here for non-commercial research. The additions to `CODE_RUNNERS` marked in the file are ours (MIT).

The GTFOBins catalogue (GPL-3.0) and the two collections of agent runs (CC BY 4.0) are downloaded by the user and are not copied here.
