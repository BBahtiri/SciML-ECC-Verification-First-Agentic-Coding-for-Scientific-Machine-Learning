import { describe, expect, it } from 'vitest'
import { ManifestSchema } from '../src/schemas/manifestSchema.js'

describe('manifest schema', () => {
  it('accepts a valid installation manifest', () => {
    const result = ManifestSchema.safeParse({
      schemaVersion: 2,
      toolkitVersion: '0.3.0',
      installedAt: '2026-06-27T00:00:00.000Z',
      updatedAt: '2026-06-27T00:00:00.000Z',
      profiles: ['core'],
      customProfiles: [],
      harnesses: ['generic'],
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
    })

    expect(result.success).toBe(true)
  })

  it('rejects unsafe relative file paths', () => {
    const result = ManifestSchema.safeParse({
      schemaVersion: 2,
      toolkitVersion: '0.3.0',
      installedAt: '2026-06-27T00:00:00.000Z',
      updatedAt: '2026-06-27T00:00:00.000Z',
      profiles: ['core'],
      customProfiles: [],
      harnesses: ['generic'],
      packs: [],
      enabledHooks: [],
      assets: {
        agents: [],
        skills: [],
        rules: [],
        commands: [],
        hooks: [],
      },
      files: [
        {
          path: '../outside',
          assetId: 'builtin/example',
          installedHash: 'abc',
        },
      ],
    })

    expect(result.success).toBe(false)
  })
})
