import { readFile, readdir } from 'node:fs/promises'
import { spawnSync } from 'node:child_process'
import path from 'node:path'
import { describe, expect, it } from 'vitest'
import { BenchmarkSuiteSchema } from '../src/schemas/benchmarkSchema.js'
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

describe('controlled comparison pilot', () => {
  it('defines valid baseline and SciML-ECC conditions', async () => {
    const suite = BenchmarkSuiteSchema.parse(
      JSON.parse(
        await readFile(path.resolve('evals/comparison/pilot.json'), 'utf8'),
      ),
    )

    expect(suite.conditions.map(({ mode }) => mode)).toEqual([
      'baseline',
      'sciml-ecc',
    ])
    expect(suite.cases).toHaveLength(3)
    expect(suite.repetitions).toBe(3)
  })

  it('passes public smoke tests while every hidden grader detects its seed defect', async () => {
    const suiteRoot = path.resolve('evals/comparison')
    const suite = BenchmarkSuiteSchema.parse(
      JSON.parse(await readFile(path.join(suiteRoot, 'pilot.json'), 'utf8')),
    )
    const python = process.platform === 'win32' ? 'python' : 'python3'

    for (const benchmarkCase of suite.cases) {
      const workspace = path.join(suiteRoot, benchmarkCase.fixture)
      const publicResult = spawnSync(
        python,
        ['-m', 'unittest', 'discover', '-s', 'tests'],
        { cwd: workspace, encoding: 'utf8' },
      )
      const hiddenResult = spawnSync(
        'node',
        [path.join(suiteRoot, benchmarkCase.grader), workspace],
        { encoding: 'utf8' },
      )

      expect(publicResult.status, publicResult.stderr).toBe(0)
      expect(hiddenResult.status).not.toBe(0)
    }
  })
})

describe('paper implementation comparison', () => {
  it('defines one matched full-model implementation task', async () => {
    const suite = BenchmarkSuiteSchema.parse(
      JSON.parse(
        await readFile(
          path.resolve('evals/paper-comparison/paper-model.json'),
          'utf8',
        ),
      ),
    )

    expect(suite.repetitions).toBe(1)
    expect(suite.conditions.map(({ mode }) => mode)).toEqual([
      'baseline',
      'sciml-ecc',
    ])
    expect(suite.cases).toMatchObject([
      {
        id: 'thermodynamic-pidl',
        profile: 'constitutive-modeling',
      },
    ])
  })
})
