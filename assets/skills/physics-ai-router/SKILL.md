---
name: physics-ai-router
description: Start here for any Physics AI task. Picks the profile and at most three installed skills by asking one yes or no question per skill, so the right procedure is loaded instead of being lost in a large library.
---

# Physics AI Router

Agents often skip the one skill that would have helped once many skills are installed. This skill makes the choice explicit and cheap before work starts.

## Procedure

1. Read the task and the repository context. Name the task type: formulate, explain, choose a method, generate data, build or train, audit, or report. A task can have more than one type.
2. List the skills installed under `.sciml-ecc/skills/`, with each description.
3. For each skill, answer one question with yes or no: "Would following this skill change what I do next on this task?" Answer from the description and the task alone. Do not open the skill yet.
4. Rank the yes answers by how early in the work they apply, and load at most three. Prefer the skill that fixes the problem statement or the verification signal over one that only speeds up implementation.
5. If a needed skill is not installed, name the profile that ships it from `references/routing-table.md` and suggest `sciml-ecc install-profile <profile>`. Do not improvise its procedure from memory.
6. If no skill answers yes, continue with the core verification-first workflow and say so.
7. Record the routing decision at the top of the work log or report: the task types, every skill asked, the yes answers, and the skills loaded.

## Required Evidence

- The list of skills asked and the yes or no answer for each.
- No more than three skills loaded for one task; a new task starts a new routing decision.
- A named profile for every needed skill that was missing.

## Stop Conditions

Stop and ask when the task type cannot be determined, or when two loaded skills prescribe conflicting procedures for the same step.
