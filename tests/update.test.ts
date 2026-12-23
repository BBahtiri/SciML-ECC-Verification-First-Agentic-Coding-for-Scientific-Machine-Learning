import { cp, mkdtemp, readFile, rm, unlink, writeFile } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { install } from '../src/core/installer.js'
import { planUpdate, runUpdate } from '../src/core/update.js'

const sourceAssetsPath = path.resolve('assets')
let repoPath: string
let assetsPath: string

beforeEach(async () => {
  repoPath = await mkdtemp(path.join(os.tmpdir(), 'sciml-ecc-update-repo-'))
  assetsPath = await mkdtemp(path.join(os.tmpdir(), 'sciml-ecc-update-assets-'))
  await cp(sourceAssetsPath, assetsPath, { recursive: true })
  await install({
    repoPath,
    profileNames: ['core'],
    harnesses: ['generic'],
    assetsPath,
  })
})

afterEach(async () => {
  await Promise.all([
    rm(repoPath, { recursive: true, force: true }),
    rm(assetsPath, { recursive: true, force: true }),
  ])
})

describe('update engine', () => {
  it('reports unchanged files without writing', async () => {
    const plan = await planUpdate(repoPath, assetsPath)

    expect(new Set(plan.entries.map(({ state }) => state))).toEqual(
      new Set(['unchanged']),
    )
  })

  it('distinguishes local-only, upstream-only, and conflicting changes', async () => {
    const localOnlyPath = installedRule('reproducibility')
    const conflictPath = installedRule('verification-first')
    await writeFile(localOnlyPath, 'local-only\n', 'utf8')
    await writeFile(conflictPath, 'local-conflict\n', 'utf8')
    await writeAssetRule('scientific-python', 'upstream-only\n')
    await writeAssetRule('verification-first', 'upstream-conflict\n')

    const plan = await planUpdate(repoPath, assetsPath)
    const states = new Map(
      plan.entries.map((entry) => [entry.path, entry.state]),
    )

    expect(states.get(relativeRule('reproducibility'))).toBe('local-only')
    expect(states.get(relativeRule('scientific-python'))).toBe('upstream-only')
    expect(states.get(relativeRule('verification-first'))).toBe('conflict')
  })

  it('restores missing files and preserves conflicts as .new', async () => {
    const missingPath = installedRule('scientific-python')
    const conflictPath = installedRule('verification-first')
    await unlink(missingPath)
    await writeFile(conflictPath, 'local-conflict\n', 'utf8')
    await writeAssetRule('verification-first', 'upstream-conflict\n')

    const result = await runUpdate({ repoPath, assetsPath, force: false })

    await expect(readFile(missingPath, 'utf8')).resolves.toContain(
      '# Scientific Python',
    )
    await expect(readFile(conflictPath, 'utf8')).resolves.toBe(
      'local-conflict\n',
    )
    await expect(readFile(`${conflictPath}.new`, 'utf8')).resolves.toBe(
      'upstream-conflict\n',
    )
    expect(result.conflicts).toContain(relativeRule('verification-first'))
  })

  it('refreshes the managed part of AGENTS.md', async () => {
    const agentsPath = path.join(repoPath, 'AGENTS.md')
    const current = await readFile(agentsPath, 'utf8')
    await writeFile(
      agentsPath,
      `# Mine\n\n${current.replace('- `audit-test-suite`\n', '')}`,
      'utf8',
    )

    await runUpdate({ repoPath, assetsPath, force: false })

    await expect(readFile(agentsPath, 'utf8')).resolves.toBe(
      `# Mine\n\n${current}`,
    )
  })

  it('backs up and replaces conflicts when forced', async () => {
    const conflictPath = installedRule('verification-first')
    await writeFile(conflictPath, 'local-conflict\n', 'utf8')
    await writeAssetRule('verification-first', 'upstream-conflict\n')

    const result = await runUpdate({
      repoPath,
      assetsPath,
      force: true,
      now: () => new Date('2026-06-27T12:00:00.000Z'),
    })

    await expect(readFile(conflictPath, 'utf8')).resolves.toBe(
      'upstream-conflict\n',
    )
    await expect(
      readFile(
        path.join(
          repoPath,
          '.sciml-ecc',
          'backups',
          '2026-06-27T12-00-00-000Z',
          relativeRule('verification-first'),
        ),
        'utf8',
      ),
    ).resolves.toBe('local-conflict\n')
    expect(result.backupRoot).toContain('2026-06-27T12-00-00-000Z')
  })
})

function relativeRule(name: string): string {
  return `.sciml-ecc/rules/${name}.md`
}

function installedRule(name: string): string {
  return path.join(repoPath, relativeRule(name))
}

async function writeAssetRule(name: string, content: string): Promise<void> {
  await writeFile(path.join(assetsPath, 'rules', `${name}.md`), content, 'utf8')
}
