import {
  mkdir,
  mkdtemp,
  realpath,
  rm,
  symlink,
  writeFile,
} from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { pathToFileURL } from 'node:url'
import { describe, expect, it } from 'vitest'
import { createProgram, isDirectExecution } from '../src/cli.js'

describe('CLI parsing', () => {
  it('lists profiles', async () => {
    let lines: string[] = []
    const program = createProgram({
      cwd: () => process.cwd(),
      log: (line) => {
        lines = [...lines, line]
      },
    })

    await program.parseAsync(['node', 'sciml-ecc', 'list', 'profiles'])

    expect(lines).toContain('core')
    expect(lines).toContain('pinn')
  })

  it('reports invalid list targets', async () => {
    const program = createProgram({
      cwd: () => process.cwd(),
      log: () => undefined,
    })
    program.configureOutput({ writeErr: () => undefined })
    program.commands.forEach((command) =>
      command.configureOutput({ writeErr: () => undefined }),
    )
    program.exitOverride()

    await expect(
      program.parseAsync(['node', 'sciml-ecc', 'list', 'unknown']),
    ).rejects.toThrow()
  })
})

describe('CLI entry point', () => {
  it('runs when npm starts it through a link', async () => {
    const root = await realpath(
      await mkdtemp(path.join(os.tmpdir(), 'sciml-ecc-link-')),
    )

    try {
      const installed = path.join(root, 'installed')
      const linked = path.join(root, 'linked')
      await mkdir(installed)
      await writeFile(path.join(installed, 'cli.js'), '')
      await symlink(installed, linked, 'junction')
      const moduleUrl = pathToFileURL(path.join(installed, 'cli.js')).href

      expect(isDirectExecution(moduleUrl, path.join(linked, 'cli.js'))).toBe(
        true,
      )
      expect(isDirectExecution(moduleUrl, path.join(root, 'other.js'))).toBe(
        false,
      )
      expect(isDirectExecution(moduleUrl, undefined)).toBe(false)
    } finally {
      await rm(root, { recursive: true, force: true })
    }
  })
})
