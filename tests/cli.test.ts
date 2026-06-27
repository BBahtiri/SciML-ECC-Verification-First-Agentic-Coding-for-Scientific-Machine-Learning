import { describe, expect, it } from 'vitest'
import { createProgram } from '../src/cli.js'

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

  it('exposes benchmark preparation and grading commands', () => {
    const program = createProgram()
    const benchmark = program.commands.find(
      (command) => command.name() === 'benchmark',
    )

    expect(benchmark?.commands.map((command) => command.name())).toEqual([
      'prepare',
      'grade',
    ])
  })
})
