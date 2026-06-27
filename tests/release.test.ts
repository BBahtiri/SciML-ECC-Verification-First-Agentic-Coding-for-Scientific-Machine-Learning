import { execFileSync } from 'node:child_process'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { describe, expect, it } from 'vitest'

const repositoryUrl =
  'https://github.com/BBahtiri/SciML-ECC-Verification-First-Agentic-Coding-for-Scientific-Machine-Learning'

describe('release readiness', () => {
  it('publishes repository metadata for package consumers', async () => {
    const packageJson = JSON.parse(
      await readFile(path.resolve('package.json'), 'utf8'),
    ) as {
      repository?: { type?: string; url?: string }
      homepage?: string
      bugs?: { url?: string }
    }

    expect(packageJson.repository).toEqual({
      type: 'git',
      url: `git+${repositoryUrl}.git`,
    })
    expect(packageJson.homepage).toBe(`${repositoryUrl}#readme`)
    expect(packageJson.bugs).toEqual({ url: `${repositoryUrl}/issues` })
  })

  it('keeps public installation documentation portable', async () => {
    const [readme, installation, fixtureReadme] = await Promise.all([
      readFile(path.resolve('README.md'), 'utf8'),
      readFile(path.resolve('docs/installation.md'), 'utf8'),
      readFile(
        path.resolve('evals/paper-comparison/fixture/README.md'),
        'utf8',
      ),
    ])

    expect(readme).toContain(`git clone ${repositoryUrl}.git`)
    expect(readme).not.toContain('<owner>')
    expect(installation).not.toContain('npm link')
    expect(fixtureReadme).not.toMatch(/[A-Z]:\\Users\\/u)
  })

  it('excludes generated Python cache files from the npm tarball', async () => {
    const packDirectory = await mkdtemp(
      path.join(os.tmpdir(), 'sciml-ecc-pack-test-'),
    )

    try {
      const npmCli = process.env.npm_execpath
      expect(npmCli).toBeTruthy()
      const output = execFileSync(
        process.execPath,
        [
          npmCli as string,
          'pack',
          '--json',
          '--ignore-scripts',
          '--pack-destination',
          packDirectory,
        ],
        { cwd: path.resolve('.'), encoding: 'utf8' },
      )
      const result = JSON.parse(output) as Array<{
        files: Array<{ path: string }>
      }>
      const packedPaths = result[0]?.files.map((file) => file.path) ?? []

      expect(packedPaths).not.toContainEqual(
        expect.stringMatching(/(^|\/)__pycache__(\/|$)|\.py[co]$/u),
      )
    } finally {
      await rm(packDirectory, { recursive: true, force: true })
    }
  })
})
