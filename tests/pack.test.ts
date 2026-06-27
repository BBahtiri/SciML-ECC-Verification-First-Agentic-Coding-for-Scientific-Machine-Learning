import { mkdtemp, readFile, rm } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { install } from '../src/core/installer.js'
import { installPack, validatePack } from '../src/core/pack.js'
import { readManifest } from '../src/core/manifest.js'
import { planUpdate, runUpdate } from '../src/core/update.js'
import { runDoctor } from '../src/commands/doctor.js'
import { PackSchema } from '../src/schemas/packSchema.js'

const assetsPath = path.resolve('assets')
const packPath = path.resolve('tests/fixtures/valid-pack')
let repoPath: string

beforeEach(async () => {
  repoPath = await mkdtemp(path.join(os.tmpdir(), 'sciml-ecc-pack-'))
  await install({
    repoPath,
    profileNames: ['core'],
    harnesses: ['generic'],
    assetsPath,
  })
})

afterEach(async () => {
  await rm(repoPath, { recursive: true, force: true })
})

describe('declarative packs', () => {
  it('rejects executable pack fields', () => {
    expect(() =>
      PackSchema.parse({
        schemaVersion: 1,
        name: 'unsafe-pack',
        version: '1.0.0',
        description: 'Must not execute.',
        assets: {
          agents: [],
          skills: [],
          rules: [],
          commands: [],
          hooks: [],
        },
        profiles: [],
        scripts: { install: 'node install.js' },
      }),
    ).toThrow()
  })

  it('validates a pack without executing code', async () => {
    const report = await validatePack(packPath)

    expect(report.ok).toBe(true)
    expect(report.issues).toEqual([])
    expect(report.pack.name).toBe('example-pack')
  })

  it('installs pack assets and records integrity', async () => {
    await installPack(repoPath, packPath)

    await expect(
      readFile(
        path.join(
          repoPath,
          '.sciml-ecc',
          'skills',
          'example-pack-skill',
          'SKILL.md',
        ),
        'utf8',
      ),
    ).resolves.toContain('# Example Pack Skill')
    const manifest = await readManifest(repoPath)
    expect(manifest.packs[0]?.name).toBe('example-pack')
    expect(manifest.packs[0]?.integrity).toMatch(/^[a-f0-9]{64}$/u)
    expect(manifest.customProfiles).toContain('example-pack-profile')
    const doctor = await runDoctor(repoPath, assetsPath, { strict: true })
    expect(doctor.issues).toEqual([])
    expect(doctor.ok).toBe(true)
  })

  it('rejects packs that collide with installed assets', async () => {
    await installPack(repoPath, packPath)

    await expect(installPack(repoPath, packPath)).rejects.toThrow(
      'already installed',
    )
  })

  it('preserves installed pack assets across toolkit updates', async () => {
    await installPack(repoPath, packPath)

    const plan = await planUpdate(repoPath, assetsPath)
    const packEntry = plan.entries.find(({ path: filePath }) =>
      filePath.includes('example-pack-skill'),
    )
    expect(packEntry?.state).toBe('unchanged')

    await runUpdate({ repoPath, assetsPath, force: false })
    const manifest = await readManifest(repoPath)
    expect(manifest.packs).toHaveLength(1)
    expect(manifest.assets.skills).toContain('example-pack-skill')
  })
})
