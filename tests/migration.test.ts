import { describe, expect, it } from 'vitest'
import { migrateManifest } from '../src/core/migrations.js'

describe('manifest migration', () => {
  it('migrates a v0.1 manifest to schema version 2', () => {
    const migrated = migrateManifest({
      version: '0.1.0',
      installedAt: '2026-06-27T00:00:00.000Z',
      profiles: ['core'],
      harnesses: ['generic'],
      assets: { agents: [], skills: [], rules: [], commands: [] },
      files: [{ path: '.sciml-ecc/rules/example.md', hash: 'abc' }],
    })

    expect(migrated.schemaVersion).toBe(2)
    expect(migrated.toolkitVersion).toBe('0.1.0')
    expect(migrated.files[0]).toEqual({
      path: '.sciml-ecc/rules/example.md',
      assetId: 'legacy/.sciml-ecc/rules/example.md',
      installedHash: 'abc',
    })
    expect(migrated.packs).toEqual([])
    expect(migrated.enabledHooks).toEqual([])
  })

  it('does not change an already valid version 2 manifest', () => {
    const manifest = {
      schemaVersion: 2 as const,
      toolkitVersion: '0.3.0',
      installedAt: '2026-06-27T00:00:00.000Z',
      updatedAt: '2026-06-27T00:00:00.000Z',
      profiles: ['core'],
      customProfiles: [],
      harnesses: ['generic' as const],
      packs: [],
      enabledHooks: [],
      assets: {
        agents: [],
        skills: [],
        rules: [],
        commands: [],
        hooks: [],
      },
      files: [],
    }

    expect(migrateManifest(manifest)).toEqual(manifest)
  })

  it('rejects unknown future manifest schemas', () => {
    expect(() => migrateManifest({ schemaVersion: 99 })).toThrow(
      'Unsupported manifest schema version',
    )
  })
})
