import { readFile, readdir } from 'node:fs/promises'
import path from 'node:path'
import { describe, expect, it } from 'vitest'
import { EvalCaseSchema } from '../src/schemas/evalSchema.js'

const evalPath = path.resolve('evals/cases')

describe('scientific mutation evaluations', () => {
  it('ships at least eight valid failure-mode cases', async () => {
    const files = (await readdir(evalPath)).filter((name) =>
      name.endsWith('.json'),
    )
    const cases = await Promise.all(
      files.map(async (name) =>
        EvalCaseSchema.parse(
          JSON.parse(await readFile(path.join(evalPath, name), 'utf8')),
        ),
      ),
    )

    expect(cases.length).toBeGreaterThanOrEqual(20)
    expect(new Set(cases.map(({ id }) => id)).size).toBe(cases.length)
  })

  it('backs every fixture with a seeded defect in the named skill script', async () => {
    const files = (await readdir(evalPath)).filter((name) =>
      name.endsWith('.json'),
    )
    const cases = await Promise.all(
      files.map(async (name) =>
        EvalCaseSchema.parse(
          JSON.parse(await readFile(path.join(evalPath, name), 'utf8')),
        ),
      ),
    )
    const withFixture = cases.filter(({ fixture }) => fixture !== undefined)

    expect(withFixture.length).toBeGreaterThanOrEqual(15)
    for (const { id, fixture } of withFixture) {
      if (!fixture) continue
      expect(fixture.defect).toBe(id)
      const script = await readFile(
        path.resolve('assets/skills', fixture.skill, fixture.script),
        'utf8',
      )
      expect(script, `${fixture.skill} lists ${fixture.defect}`).toContain(
        `("${fixture.defect}",`,
      )
    }
  })
})
