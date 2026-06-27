import { spawn } from 'node:child_process'
import { access, cp, mkdir, readFile, rm, writeFile } from 'node:fs/promises'
import path from 'node:path'
import {
  BenchmarkRunSchema,
  BenchmarkSuiteSchema,
  type BenchmarkRun,
  type BenchmarkTrial,
} from '../schemas/benchmarkSchema.js'
import { install } from './installer.js'
import { toPosixPath } from './fileOps.js'

export interface PrepareBenchmarkOptions {
  suitePath: string
  outputPath: string
  assetsPath: string
}

export interface TrialExecutionContext extends BenchmarkTrial {
  workspacePath: string
  graderPath: string
  command: string
  args: string[]
}

export interface TrialExecution {
  passed: boolean
  exitCode: number
  durationMs: number
  stdout: string
  stderr: string
}

export interface BenchmarkTrialResult extends TrialExecution {
  caseId: string
  conditionId: string
  repetition: number
  workspace: string
}

export interface BenchmarkConditionResult {
  conditionId: string
  passed: number
  total: number
  passRate: number
  passAt1: number
  passAtK: number
  passPowerK: number
}

export interface BenchmarkReport {
  schemaVersion: 1
  suiteId: string
  generatedAt: string
  repetitions: number
  conditions: BenchmarkConditionResult[]
  trials: BenchmarkTrialResult[]
}

export type TrialExecutor = (
  context: TrialExecutionContext,
) => Promise<TrialExecution>

export async function prepareBenchmark(
  options: PrepareBenchmarkOptions,
): Promise<BenchmarkRun> {
  const suitePath = path.resolve(options.suitePath)
  const suiteRoot = path.dirname(suitePath)
  const outputPath = path.resolve(options.outputPath)
  await assertPathDoesNotExist(outputPath)

  const suite = BenchmarkSuiteSchema.parse(
    JSON.parse(await readFile(suitePath, 'utf8')),
  )
  let trials: BenchmarkTrial[] = []

  try {
    await mkdir(outputPath, { recursive: true })
    for (const benchmarkCase of suite.cases) {
      const fixturePath = path.resolve(suiteRoot, benchmarkCase.fixture)
      const graderSource = path.resolve(suiteRoot, benchmarkCase.grader)
      const graderTarget = path.join(
        outputPath,
        '_graders',
        `${benchmarkCase.id}${path.extname(benchmarkCase.grader)}`,
      )
      await mkdir(path.dirname(graderTarget), { recursive: true })
      await cp(graderSource, graderTarget)

      for (const condition of suite.conditions) {
        for (
          let repetition = 1;
          repetition <= suite.repetitions;
          repetition += 1
        ) {
          const workspacePath = path.join(
            outputPath,
            'cases',
            benchmarkCase.id,
            condition.id,
            `trial-${String(repetition).padStart(2, '0')}`,
            'workspace',
          )
          await cp(fixturePath, workspacePath, { recursive: true })
          await writeFile(
            path.join(workspacePath, 'TASK.md'),
            `# Benchmark Task\n\n${benchmarkCase.prompt.trim()}\n`,
            'utf8',
          )

          if (condition.mode === 'sciml-ecc') {
            await install({
              repoPath: workspacePath,
              profileNames: [benchmarkCase.profile],
              harnesses: ['codex'],
              assetsPath: options.assetsPath,
            })
          }
          await initializeGitRepository(workspacePath)

          trials = [
            ...trials,
            {
              caseId: benchmarkCase.id,
              conditionId: condition.id,
              repetition,
              workspace: relativeTo(outputPath, workspacePath),
              grader: relativeTo(outputPath, graderTarget),
              graderCommand: benchmarkCase.graderCommand,
            },
          ]
        }
      }
    }

    const run: BenchmarkRun = {
      schemaVersion: 1,
      suiteId: suite.id,
      description: suite.description,
      repetitions: suite.repetitions,
      preparedAt: new Date().toISOString(),
      trials,
    }
    await writeFile(
      path.join(outputPath, 'run.json'),
      `${JSON.stringify(run, null, 2)}\n`,
      'utf8',
    )
    return run
  } catch (error) {
    await rm(outputPath, { recursive: true, force: true })
    throw error
  }
}

export async function readBenchmarkRun(
  runDirectory: string,
): Promise<BenchmarkRun> {
  return BenchmarkRunSchema.parse(
    JSON.parse(
      await readFile(path.join(path.resolve(runDirectory), 'run.json'), 'utf8'),
    ),
  )
}

export async function gradeBenchmark(
  runDirectory: string,
  execute: TrialExecutor = executeTrial,
): Promise<BenchmarkReport> {
  const runPath = path.resolve(runDirectory)
  const run = await readBenchmarkRun(runPath)
  let results: BenchmarkTrialResult[] = []

  for (const trial of run.trials) {
    const workspacePath = path.resolve(runPath, trial.workspace)
    const graderPath = path.resolve(runPath, trial.grader)
    const expanded = trial.graderCommand.map((part) =>
      part
        .replaceAll('{grader}', graderPath)
        .replaceAll('{workspace}', workspacePath),
    )
    const execution = await execute({
      ...trial,
      workspacePath,
      graderPath,
      command: expanded[0],
      args: expanded.slice(1),
    })
    results = [
      ...results,
      {
        caseId: trial.caseId,
        conditionId: trial.conditionId,
        repetition: trial.repetition,
        workspace: trial.workspace,
        ...execution,
      },
    ]
  }

  const report: BenchmarkReport = {
    schemaVersion: 1,
    suiteId: run.suiteId,
    generatedAt: new Date().toISOString(),
    repetitions: run.repetitions,
    conditions: summarizeConditions(results),
    trials: results,
  }
  await writeFile(
    path.join(runPath, 'results.json'),
    `${JSON.stringify(report, null, 2)}\n`,
    'utf8',
  )
  await writeFile(path.join(runPath, 'report.md'), renderReport(report), 'utf8')
  return report
}

async function initializeGitRepository(workspacePath: string): Promise<void> {
  await runRequiredCommand(
    'git',
    ['init', '--quiet', '--initial-branch=benchmark'],
    workspacePath,
  )
  await runRequiredCommand('git', ['add', '.'], workspacePath)
  await runRequiredCommand(
    'git',
    [
      '-c',
      'user.name=SciML-ECC Benchmark',
      '-c',
      'user.email=benchmark@localhost',
      'commit',
      '--quiet',
      '--no-verify',
      '--no-gpg-sign',
      '-m',
      'benchmark seed',
    ],
    workspacePath,
  )
}

async function runRequiredCommand(
  command: string,
  args: string[],
  cwd: string,
): Promise<void> {
  const result = await new Promise<{
    exitCode: number
    stderr: string
  }>((resolve) => {
    let stderr = ''
    let finished = false
    const child = spawn(command, args, {
      cwd,
      shell: false,
      windowsHide: true,
      env: { ...process.env, GIT_TERMINAL_PROMPT: '0' },
    })
    const finish = (exitCode: number, message: string) => {
      if (finished) return
      finished = true
      clearTimeout(timeout)
      resolve({ exitCode, stderr: message })
    }
    const timeout = setTimeout(() => {
      child.kill()
      finish(1, `${stderr}command timed out`)
    }, 10_000)
    child.stderr.on('data', (chunk: Buffer) => {
      stderr = `${stderr}${chunk.toString()}`
    })
    child.on('error', (error) => {
      finish(1, `${stderr}${error.message}`)
    })
    child.on('close', (code) => {
      finish(code ?? 1, stderr)
    })
  })

  if (result.exitCode !== 0) {
    throw new Error(
      `${command} ${args.join(' ')} failed: ${result.stderr.trim()}`,
    )
  }
}

async function executeTrial(
  context: TrialExecutionContext,
): Promise<TrialExecution> {
  const startedAt = performance.now()
  return new Promise((resolve) => {
    let stdout = ''
    let stderr = ''
    const child = spawn(context.command, context.args, {
      cwd: context.workspacePath,
      shell: false,
      windowsHide: true,
    })

    child.stdout.on('data', (chunk: Buffer) => {
      stdout = `${stdout}${chunk.toString()}`
    })
    child.stderr.on('data', (chunk: Buffer) => {
      stderr = `${stderr}${chunk.toString()}`
    })
    child.on('error', (error) => {
      resolve({
        passed: false,
        exitCode: 1,
        durationMs: Math.round(performance.now() - startedAt),
        stdout,
        stderr: `${stderr}${error.message}`,
      })
    })
    child.on('close', (code) => {
      const exitCode = code ?? 1
      resolve({
        passed: exitCode === 0,
        exitCode,
        durationMs: Math.round(performance.now() - startedAt),
        stdout,
        stderr,
      })
    })
  })
}

function summarizeConditions(
  results: BenchmarkTrialResult[],
): BenchmarkConditionResult[] {
  const conditionIds = [
    ...new Set(results.map(({ conditionId }) => conditionId)),
  ]
  return conditionIds.map((conditionId) => {
    const conditionResults = results.filter(
      (result) => result.conditionId === conditionId,
    )
    const caseIds = [...new Set(conditionResults.map(({ caseId }) => caseId))]
    const perCase = caseIds.map((caseId) =>
      conditionResults
        .filter((result) => result.caseId === caseId)
        .sort((left, right) => left.repetition - right.repetition),
    )
    const passed = conditionResults.filter(({ passed }) => passed).length
    return {
      conditionId,
      passed,
      total: conditionResults.length,
      passRate: passed / conditionResults.length,
      passAt1: ratio(perCase.filter((runs) => runs[0]?.passed).length, perCase),
      passAtK: ratio(
        perCase.filter((runs) => runs.some(({ passed }) => passed)).length,
        perCase,
      ),
      passPowerK: ratio(
        perCase.filter((runs) => runs.every(({ passed }) => passed)).length,
        perCase,
      ),
    }
  })
}

function ratio(numerator: number, groups: unknown[]): number {
  return groups.length === 0 ? 0 : numerator / groups.length
}

function renderReport(report: BenchmarkReport): string {
  const rows = report.conditions
    .map(
      (condition) =>
        `| ${condition.conditionId} | ${condition.passed}/${condition.total} | ${percent(condition.passAt1)} | ${percent(condition.passAtK)} | ${percent(condition.passPowerK)} |`,
    )
    .join('\n')

  return `# Benchmark Report: ${report.suiteId}

Repetitions per case: ${report.repetitions}

| Condition | Passed | pass@1 | pass@${report.repetitions} | pass^${report.repetitions} |
| --- | ---: | ---: | ---: | ---: |
${rows}
`
}

function percent(value: number): string {
  return `${(value * 100).toFixed(1)}%`
}

function relativeTo(rootPath: string, targetPath: string): string {
  return toPosixPath(path.relative(rootPath, targetPath))
}

async function assertPathDoesNotExist(targetPath: string): Promise<void> {
  try {
    await access(targetPath)
    throw new Error(`Benchmark run directory already exists: ${targetPath}`)
  } catch (error) {
    if (
      error instanceof Error &&
      'code' in error &&
      (error as NodeJS.ErrnoException).code === 'ENOENT'
    ) {
      return
    }
    throw error
  }
}
