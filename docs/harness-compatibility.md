# Harness Compatibility

Generic mode is the compatibility baseline and always installs `AGENTS.md` plus `.sciml-ecc/`.

| Harness             | Export                                                  |
| ------------------- | ------------------------------------------------------- |
| Generic / AGENTS.md | Managed instructions and all assets under `.sciml-ecc/` |
| Claude Code         | `CLAUDE.md`, `.claude/agents/`, `.claude/commands/`     |
| Cursor              | `.cursor/rules/`                                        |
| OpenAI Codex        | `AGENTS.md`, `.codex/instructions.md`                   |
| Continue            | `.continue/rules/sciml-ecc.md`                          |
| OpenCode            | `.opencode/instructions/sciml-ecc.md`                   |
| Windsurf            | `.windsurf/rules/sciml-ecc.md`                          |
| Gemini CLI          | `GEMINI.md`                                             |

Other tools can consume the generic assets. Harness files are generated from the canonical catalog and are not independent workflow sources.
