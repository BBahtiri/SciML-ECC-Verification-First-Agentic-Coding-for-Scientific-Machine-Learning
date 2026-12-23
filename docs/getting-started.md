# Getting Started

## Prerequisites

Install the `sciml-ecc` tool as described in [`installation.md`](installation.md). It needs Node.js 20 or newer. Some skills ship Python scripts; each one says what it needs.

## Initialize a Repository

From the target repository:

```bash
sciml-ecc init
```

Interactive use asks for a profile and harnesses. CI and scripts can use explicit non-interactive options:

```bash
sciml-ecc init --profile pinn --harness generic --yes
```

The PINN profile includes core assets. Generic support is always installed through `AGENTS.md` and `.sciml-ecc/`.

## Validate

```bash
sciml-ecc doctor --strict
```

Doctor validates the manifest, installed profiles, tracked assets, hashes, `AGENTS.md`, catalog, and unresolved update conflicts.

## First Workflow

Ask the coding agent to run `/sciml:onboard`, inspect its repository map, then use `/sciml:plan` for a scoped change. Require `/sciml:verify` before accepting a scientific claim.

## Local Changes

Put repository-specific instructions in `.sciml-ecc/local-rules.md`. If an installed asset is edited, a later install preserves it and writes the proposed version as `filename.new`. Use `--force` only after reviewing the difference.

Preview toolkit updates with `sciml-ecc update --dry-run`. Install declarative extensions with `sciml-ecc validate-pack <path>` followed by `sciml-ecc install-pack <path>`.
