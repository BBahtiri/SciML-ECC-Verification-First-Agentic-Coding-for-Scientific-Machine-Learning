# Supported Agents

`sciml-ecc init` always installs `AGENTS.md` and `.sciml-ecc/`, which hold the instructions and every skill, role, rule and command. `--harness` adds the files that one coding agent loads by itself.

| Agent              | `--harness` | Added files                                                                  |
| ------------------ | ----------- | ---------------------------------------------------------------------------- |
| Any with AGENTS.md | `generic`   | None                                                                         |
| Claude Code        | `claude`    | `CLAUDE.md`, `.claude/skills/`, `.claude/agents/`, `.claude/commands/sciml/` |
| Cursor             | `cursor`    | `.agents/skills/`, `.cursor/rules/`                                          |
| OpenAI Codex       | `codex`     | `.agents/skills/`, `.codex/instructions.md`                                  |
| Continue           | `continue`  | `.continue/skills/`, `.continue/rules/sciml-ecc.md`                          |
| OpenCode           | `opencode`  | `.agents/skills/`, `.opencode/instructions/sciml-ecc.md`                     |
| Windsurf           | `windsurf`  | `.agents/skills/`, `.windsurf/rules/sciml-ecc.md`                            |
| Gemini CLI         | `gemini`    | `.agents/skills/`, `GEMINI.md`                                               |

The entries in the skill folders are short. They carry the name and description that the agent needs to choose a skill, and point to the full skill in `.sciml-ecc/skills/`. Edit the full skill there, not the entry.

The slash commands `/sciml:<name>` exist in Claude Code. Other agents follow the same steps when you ask for them by name.

We checked that Claude Code, Codex, OpenCode and Gemini CLI list every installed skill. The folders for Cursor, Continue and Windsurf follow their documentation and are not tested.
