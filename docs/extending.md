# Adding Your Own Skills

## Repository-Local Assets

Add an agent at `.sciml-ecc/agents/my-agent.md`, a skill at `.sciml-ecc/skills/my-skill/SKILL.md`, or a rule at `.sciml-ecc/rules/my-rule.md`. Keep local persistent instructions in `.sciml-ecc/local-rules.md`.

## Bundled Agent

Use the required headings: Role, Use When, Responsibilities, Inputs Expected, Outputs Produced, Operating Procedure, Verification Checklist, Common Failure Modes, Escalation Criteria, Do Not, and Example Prompts.

## Bundled Skill

Give the skill kebab-case frontmatter, a trigger-specific description, required inputs, ordered procedure, output contract, checks, and stop criteria.

## Bundled Profile

Create `assets/profiles/<name>.json` matching the profile schema. Every referenced asset must exist. Add profile-loader and installer tests.

## Community Pack

Create a strict `sciml-ecc-pack.json`, place declared assets under `assets/`, and optional profile declarations under `profiles/`. Validate it with `sciml-ecc validate-pack <path>`. Packs are declarative and cannot run installation code.

## Harness Adapter

Implement the `HarnessAdapter` interface in `src/core/harness.ts`. A harness export must preserve user-authored content and route through tracked file installation so local modifications are protected.

Custom profiles distributed by a pack are installed under `.sciml-ecc/profiles/` and recorded in the manifest. See `docs/packs.md`.
