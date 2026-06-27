import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { describe, expect, it } from 'vitest'
import { loadProfile, resolveProfiles } from '../src/core/profile.js'
import { ProvenanceIndexSchema } from '../src/schemas/provenanceSchema.js'

const assetsPath = path.resolve('assets')
const expectedProfiles = [
  'atomistic-multiscale',
  'computational-mechanics',
  'constitutive-modeling',
  'fem-ml',
  'hpc',
  'inverse-problems',
  'molecular-graph-modeling',
  'multiphysics-fracture',
  'paper-reproduction',
  'vpinn',
]

describe('expanded domain profiles', () => {
  it.each(expectedProfiles)('loads the %s profile', async (profileName) => {
    const profile = await loadProfile(profileName, assetsPath)

    expect(profile.name).toBe(profileName)
    expect(totalAssets(profile.assets)).toBeGreaterThan(0)
  })

  it('gives every expanded profile a provenance reference', async () => {
    const profiles = await Promise.all(
      expectedProfiles.map((name) => loadProfile(name, assetsPath)),
    )

    expect(profiles.every(({ provenance }) => provenance.length > 0)).toBe(true)
  })

  it('ships a valid provenance index with unique source ids', async () => {
    const source = await readFile(
      path.join(assetsPath, 'provenance', 'source-index.json'),
      'utf8',
    )
    const index = ProvenanceIndexSchema.parse(JSON.parse(source))
    const ids = index.sources.map(({ id }) => id)

    expect(new Set(ids).size).toBe(ids.length)
  })

  it('resolves inherited profiles into one de-duplicated asset graph', async () => {
    const selection = await resolveProfiles(
      ['constitutive-modeling'],
      assetsPath,
    )
    const profileNames = selection.profiles.map(({ name }) => name)

    expect(profileNames).toEqual(['core', 'fem-ml', 'constitutive-modeling'])
    expect(selection.assets.skills).toContain(
      'verify-thermodynamic-consistency',
    )
    expect(new Set(selection.assets.skills).size).toBe(
      selection.assets.skills.length,
    )
  })
})

function totalAssets(assets: {
  agents: string[]
  skills: string[]
  rules: string[]
  commands: string[]
  hooks: string[]
}): number {
  return Object.values(assets).reduce(
    (total, values) => total + values.length,
    0,
  )
}
