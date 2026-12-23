import { readFile, readdir } from 'node:fs/promises'
import path from 'node:path'
import { describe, expect, it } from 'vitest'
import { loadProfile, resolveProfiles } from '../src/core/profile.js'
import { ProvenanceIndexSchema } from '../src/schemas/provenanceSchema.js'

const assetsPath = path.resolve('assets')
const expectedProfiles = [
  'atomistic-multiscale',
  'claim-audit',
  'computational-mechanics',
  'constitutive-modeling',
  'fem-ml',
  'fluid-structure',
  'hpc',
  'inverse-problems',
  'math-tutor',
  'molecular-graph-modeling',
  'multiphysics-fracture',
  'paper-reproduction',
  'physics-ai-core',
  'poro-mechanics',
  'solver-data',
  'thermo-mechanics',
  'vpinn',
]

describe('expanded domain profiles', () => {
  it.each(expectedProfiles)('loads the %s profile', async (profileName) => {
    const profile = await loadProfile(profileName, assetsPath)

    expect(profile.name).toBe(profileName)
    expect(totalAssets(profile.assets)).toBeGreaterThan(0)
  })

  it.each(['agents', 'skills', 'rules', 'commands', 'hooks'] as const)(
    'ships all %s through at least one profile',
    async (category) => {
      const names = await readdir(path.join(assetsPath, 'profiles'))
      const profiles = await Promise.all(
        names.map((name) => loadProfile(path.parse(name).name, assetsPath)),
      )
      const shipped = profiles.flatMap(({ assets }) => assets[category])
      const assets = await readdir(path.join(assetsPath, category))

      expect(
        assets
          .map((asset) => path.parse(asset).name)
          .filter((asset) => !shipped.includes(asset)),
      ).toEqual([])
    },
  )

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

  it('builds math-tutor on physics-ai-core and core', async () => {
    const selection = await resolveProfiles(['math-tutor'], assetsPath)
    const profileNames = selection.profiles.map(({ name }) => name)

    expect(profileNames).toEqual(['core', 'physics-ai-core', 'math-tutor'])
    expect(selection.assets.skills).toEqual(
      expect.arrayContaining([
        'physics-ai-router',
        'formulate-physics-problem',
        'explain-fem',
        'explain-pinn-and-vpinn',
        'explain-time-integration',
      ]),
    )
  })

  it('builds solver-data on physics-ai-core with the audit skills', async () => {
    const selection = await resolveProfiles(['solver-data'], assetsPath)
    const profileNames = selection.profiles.map(({ name }) => name)

    expect(profileNames).toEqual(['core', 'physics-ai-core', 'solver-data'])
    expect(selection.assets.skills).toEqual(
      expect.arrayContaining([
        'choose-physics-ai-method',
        'map-to-framework',
        'write-physics-contracts',
        'run-physics-audit',
        'quantify-uncertainty',
        'generate-solver-data',
        'verify-solver-data',
        'verify-solver-run',
      ]),
    )
  })

  it.each(['constitutive-modeling', 'multiphysics-fracture'])(
    'gives %s the physics audit skills',
    async (profileName) => {
      const selection = await resolveProfiles([profileName], assetsPath)

      expect(selection.assets.skills).toEqual(
        expect.arrayContaining([
          'write-physics-contracts',
          'run-physics-audit',
        ]),
      )
    },
  )

  it('builds claim-audit on physics-ai-core with the three claim audits', async () => {
    const selection = await resolveProfiles(['claim-audit'], assetsPath)
    const profileNames = selection.profiles.map(({ name }) => name)

    expect(profileNames).toEqual(['core', 'physics-ai-core', 'claim-audit'])
    expect(selection.assets.skills).toEqual(
      expect.arrayContaining([
        'audit-speedup-claim',
        'audit-residual-claim',
        'audit-rollout-stability',
        'keep-claim-ledger',
        'run-physics-audit',
      ]),
    )
  })

  it('gives fluid-structure the coupling audit and the MOOSE reference solver', async () => {
    const selection = await resolveProfiles(['fluid-structure'], assetsPath)

    expect(selection.assets.skills).toEqual(
      expect.arrayContaining([
        'audit-multiphysics-coupling',
        'explain-multiphysics-coupling',
        'run-moose-solver',
      ]),
    )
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
