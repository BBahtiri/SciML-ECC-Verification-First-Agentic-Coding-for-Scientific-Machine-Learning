import path from 'node:path'
import { describe, expect, it } from 'vitest'
import { validateAssetCatalog } from '../src/core/catalog.js'
import { ProfileSchema } from '../src/schemas/profileSchema.js'

const assetsPath = path.resolve('assets')

describe('asset catalog', () => {
  it('contains no missing or invalid profile references', async () => {
    const report = await validateAssetCatalog(assetsPath)

    expect(report.ok).toBe(true)
    expect(report.issues).toEqual([])
  })

  it('supports profile composition, hooks, and provenance references', () => {
    const profile = ProfileSchema.parse({
      schemaVersion: 1,
      name: 'example',
      description: 'Example composed profile.',
      extends: ['core'],
      provenance: ['source-example'],
      assets: {
        agents: [],
        skills: [],
        rules: [],
        commands: [],
        hooks: ['pre-report-require-verification'],
      },
    })

    expect(profile.extends).toEqual(['core'])
    expect(profile.assets.hooks).toEqual(['pre-report-require-verification'])
  })
})
