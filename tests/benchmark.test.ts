import { spawnSync } from 'node:child_process'
import { mkdtemp, readFile, rm, writeFile, mkdir } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  gradeBenchmark,
  prepareBenchmark,
  readBenchmarkRun,
} from '../src/core/benchmark.js'
import { BenchmarkSuiteSchema } from '../src/schemas/benchmarkSchema.js'

const assetsPath = path.resolve('assets')
let temporaryPath: string

beforeEach(async () => {
  temporaryPath = await mkdtemp(path.join(os.tmpdir(), 'sciml-benchmark-'))
})

afterEach(async () => {
  await rm(temporaryPath, { recursive: true, force: true })
})

describe('benchmark suite schema', () => {
  it('rejects duplicate case and condition identifiers', () => {
    const result = BenchmarkSuiteSchema.safeParse({
      schemaVersion: 1,
      id: 'pilot',
      description: 'Controlled comparison',
      repetitions: 1,
      conditions: [
        { id: 'baseline', mode: 'baseline' },
        { id: 'baseline', mode: 'sciml-ecc' },
      ],
      cases: [
        {
          id: 'sign-error',
          profile: 'pinn',
          prompt: 'Fix the scientific defect.',
          fixture: 'fixtures/sign-error',
          grader: 'graders/sign-error.mjs',
          graderCommand: ['node', '{grader}', '{workspace}'],
        },
        {
          id: 'sign-error',
          profile: 'pinn',
          prompt: 'Fix the scientific defect.',
          fixture: 'fixtures/sign-error',
          grader: 'graders/sign-error.mjs',
          graderCommand: ['node', '{grader}', '{workspace}'],
        },
      ],
    })

    expect(result.success).toBe(false)
  })
})

describe('benchmark preparation', () => {
  it('creates identical task workspaces and installs SciML-ECC only for treatment', async () => {
    const suitePath = await createSuite(1)
    const outputPath = path.join(temporaryPath, 'run')

    await prepareBenchmark({ suitePath, outputPath, assetsPath })

    const run = await readBenchmarkRun(outputPath)
    const baseline = run.trials.find(
      ({ conditionId }) => conditionId === 'baseline',
    )
    const treatment = run.trials.find(
      ({ conditionId }) => conditionId === 'sciml-ecc',
    )

    expect(run.trials).toHaveLength(2)
    expect(baseline).toBeDefined()
    expect(treatment).toBeDefined()
    await expect(
      readFile(
        path.join(outputPath, treatment!.workspace, 'AGENTS.md'),
        'utf8',
      ),
    ).resolves.toContain('SciML-ECC')
    await expect(
      readFile(path.join(outputPath, baseline!.workspace, 'AGENTS.md'), 'utf8'),
    ).rejects.toMatchObject({ code: 'ENOENT' })
    await expect(
      readFile(path.join(outputPath, baseline!.workspace, 'TASK.md'), 'utf8'),
    ).resolves.toBe(
      await readFile(
        path.join(outputPath, treatment!.workspace, 'TASK.md'),
        'utf8',
      ),
    )
    const baselineStatus = spawnSync('git', ['status', '--short'], {
      cwd: path.join(outputPath, baseline!.workspace),
      encoding: 'utf8',
    })
    const treatmentStatus = spawnSync('git', ['status', '--short'], {
      cwd: path.join(outputPath, treatment!.workspace),
      encoding: 'utf8',
    })
    expect(baselineStatus.status).toBe(0)
    expect(treatmentStatus.status).toBe(0)
    expect(baselineStatus.stdout).toBe('')
    expect(treatmentStatus.stdout).toBe('')
  })

  it('refuses to overwrite an existing run directory', async () => {
    const suitePath = await createSuite(1)
    const outputPath = path.join(temporaryPath, 'run')
    await mkdir(outputPath)

    await expect(
      prepareBenchmark({ suitePath, outputPath, assetsPath }),
    ).rejects.toThrow('already exists')
  })
})

describe('benchmark grading', () => {
  it('reports pass@1, pass@k, and pass^k by condition', async () => {
    const suitePath = await createSuite(3)
    const outputPath = path.join(temporaryPath, 'run')
    await prepareBenchmark({ suitePath, outputPath, assetsPath })
    const execute = vi.fn(async ({ conditionId, repetition }) => ({
      passed: conditionId === 'sciml-ecc' || repetition === 2,
      exitCode: conditionId === 'sciml-ecc' || repetition === 2 ? 0 : 1,
      durationMs: 10,
      stdout: '',
      stderr: '',
    }))

    const report = await gradeBenchmark(outputPath, execute)

    expect(report.conditions).toEqual([
      {
        conditionId: 'baseline',
        passed: 1,
        total: 3,
        passRate: 1 / 3,
        passAt1: 0,
        passAtK: 1,
        passPowerK: 0,
      },
      {
        conditionId: 'sciml-ecc',
        passed: 3,
        total: 3,
        passRate: 1,
        passAt1: 1,
        passAtK: 1,
        passPowerK: 1,
      },
    ])
    expect(execute).toHaveBeenCalledTimes(6)
    await expect(
      readFile(path.join(outputPath, 'report.md'), 'utf8'),
    ).resolves.toContain('| sciml-ecc | 3/3 | 100.0% | 100.0% | 100.0% |')
  })
})

async function createSuite(repetitions: number): Promise<string> {
  const suiteRoot = path.join(temporaryPath, 'suite')
  const fixturePath = path.join(suiteRoot, 'fixtures', 'sign-error')
  const graderPath = path.join(suiteRoot, 'graders')
  await mkdir(path.join(fixturePath, 'src'), { recursive: true })
  await mkdir(graderPath, { recursive: true })
  await writeFile(path.join(fixturePath, 'src', 'model.py'), 'BUG = True\n')
  await writeFile(path.join(graderPath, 'sign-error.mjs'), 'process.exit(1)\n')

  const suitePath = path.join(suiteRoot, 'pilot.json')
  await writeFile(
    suitePath,
    JSON.stringify({
      schemaVersion: 1,
      id: 'pilot',
      description: 'Controlled comparison',
      repetitions,
      conditions: [
        { id: 'baseline', mode: 'baseline' },
        { id: 'sciml-ecc', mode: 'sciml-ecc' },
      ],
      cases: [
        {
          id: 'sign-error',
          profile: 'pinn',
          prompt: 'Fix the scientific defect.',
          fixture: 'fixtures/sign-error',
          grader: 'graders/sign-error.mjs',
          graderCommand: ['node', '{grader}', '{workspace}'],
        },
      ],
    }),
  )
  return suitePath
}
