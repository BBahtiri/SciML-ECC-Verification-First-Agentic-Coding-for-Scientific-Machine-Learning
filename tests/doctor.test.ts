import { mkdtemp, rm, unlink, writeFile } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { runDoctor } from '../src/commands/doctor.js'
import { install } from '../src/core/installer.js'

const assetsPath = path.resolve('assets')
let repoPath: string

beforeEach(async () => {
  repoPath = await mkdtemp(path.join(os.tmpdir(), 'sciml-ecc-doctor-'))
})

afterEach(async () => {
  await rm(repoPath, { recursive: true, force: true })
})

describe('doctor', () => {
  it('passes after init', async () => {
    await install({
      repoPath,
      profileNames: ['core'],
      harnesses: ['generic'],
      assetsPath,
    })

    const report = await runDoctor(repoPath, assetsPath)

    expect(report.ok).toBe(true)
    expect(report.issues).toEqual([])
  })

  it('detects a missing installed asset', async () => {
    await install({
      repoPath,
      profileNames: ['core'],
      harnesses: ['generic'],
      assetsPath,
    })
    await unlink(
      path.join(repoPath, '.sciml-ecc', 'agents', 'sciml-architect.md'),
    )

    const report = await runDoctor(repoPath, assetsPath)

    expect(report.ok).toBe(false)
    expect(report.issues.join('\n')).toContain('sciml-architect.md')
  })

  it('reports unresolved update conflicts in strict mode', async () => {
    await install({
      repoPath,
      profileNames: ['core'],
      harnesses: ['generic'],
      assetsPath,
    })
    const target = path.join(
      repoPath,
      '.sciml-ecc',
      'rules',
      'verification-first.md.new',
    )
    await writeFile(target, 'pending upstream version\n', 'utf8')

    const report = await runDoctor(repoPath, assetsPath, { strict: true })

    expect(report.ok).toBe(false)
    expect(report.issues.join('\n')).toContain('Unresolved update conflict')
  })
})
