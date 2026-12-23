# Managed Updates

`sciml-ecc update --dry-run` compares the installed baseline, current local file, and packaged replacement. It reports:

- `unchanged`
- `new`
- `missing`
- `upstream-only`
- `local-only`
- `conflict`
- `orphaned`

`sciml-ecc update` restores missing files and applies upstream-only changes. Local-only changes remain untouched. True conflicts preserve the local file and write the packaged version as `.new`.

`sciml-ecc update --force` first copies locally modified files under `.sciml-ecc/backups/<timestamp>/`, then applies replacements. The manifest is written last. Local override files are never managed.

Files reported as `orphaned` came from an older version and are no longer used. They stay on disk, so delete them yourself.

Run `sciml-ecc doctor --strict` after resolving conflicts.
