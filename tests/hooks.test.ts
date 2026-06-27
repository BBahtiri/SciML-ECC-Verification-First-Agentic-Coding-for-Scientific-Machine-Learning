import { mkdtemp, readFile, rm } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { setHookEnabled } from '../src/core/hooks.js'
import { install } from '../src/core/installer.js'
import { readManifest } from '../src/core/manifest.js'

const assetsPath = path.resolve('assets')
let repoPath: string

beforeEach(async () => {
  repoPath = await mkdtemp(path.join(os.tmpdir(), 'sciml-ecc-hooks-'))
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

describe('declarative hooks', () => {
  it('installs hooks disabled by default', async () => {
    const manifest = await readManifest(repoPath)

    expect(manifest.assets.hooks).toContain('pre-report-require-verification')
    expect(manifest.enabledHooks).toEqual([])
  })

  it('enables a hook as instructions without executing commands', async () => {
    await setHookEnabled(repoPath, 'pre-report-require-verification', true)

    const manifest = await readManifest(repoPath)
    expect(manifest.enabledHooks).toEqual(['pre-report-require-verification'])
    await expect(
      readFile(path.join(repoPath, '.sciml-ecc', 'enabled-hooks.md'), 'utf8'),
    ).resolves.toContain('review-sciml-pr')
  })
})
