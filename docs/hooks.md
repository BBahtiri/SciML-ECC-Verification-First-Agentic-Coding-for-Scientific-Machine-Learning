# Declarative Hooks

Hooks are opt-in agent instructions. The installer never executes hook commands.

```bash
sciml-ecc hooks list
sciml-ecc hooks enable pre-report-require-verification
sciml-ecc hooks disable pre-report-require-verification
```

Enabled instructions are rendered to `.sciml-ecc/enabled-hooks.md`. All bundled hooks declare `enabledByDefault: false`.

Events cover post-edit testing, pre-report verification, post-training metric summaries, and pre-commit quality checks. Harnesses decide how to present these instructions; installation alone causes no code execution.
