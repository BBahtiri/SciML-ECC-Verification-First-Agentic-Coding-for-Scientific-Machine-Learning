# Declarative Content Packs

Packs extend the library with agents, canonical skills, rules, command shims, hooks, and custom profile declarations.

```text
my-pack/
  sciml-ecc-pack.json
  assets/
    agents/
    skills/
    rules/
    commands/
    hooks/
  profiles/
```

```bash
sciml-ecc validate-pack ./my-pack
sciml-ecc install-pack ./my-pack
sciml-ecc list-packs
```

Pack manifests are strict schemas. Names are kebab-case, declared files must exist, symbolic links are rejected, collisions are blocked, and an integrity hash is recorded. Packs are data-only: JavaScript entry points, lifecycle scripts, and automatic hook execution are not supported.

Custom profiles contributed by a pack are copied to `.sciml-ecc/profiles/` and recorded in the installation manifest. Pack assets are activated together, so a custom profile functions as documented grouping and provenance for that installed content.
