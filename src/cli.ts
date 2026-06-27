#!/usr/bin/env node

import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { Command, Option } from 'commander'
import { runDoctor } from './commands/doctor.js'
import { runInit } from './commands/init.js'
import { installProfile } from './commands/installProfile.js'
import { LIST_TARGETS, listAssets, type ListTarget } from './commands/list.js'
import { executeUpdate } from './commands/update.js'
import { listHooks, setHookEnabled } from './commands/hooks.js'
import { installPack, listPacks, validatePack } from './commands/pack.js'
import { gradeBenchmark, prepareBenchmark } from './core/benchmark.js'
import {
  HarnessNameSchema,
  type HarnessName,
} from './schemas/manifestSchema.js'
import { TOOLKIT_VERSION } from './core/version.js'

interface ProgramDependencies {
  cwd(): string
  log(message: string): void
  assetsPath?: string
}

const defaultAssetsPath = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  '..',
  'assets',
)

export function createProgram(
  dependencies: ProgramDependencies = {
    cwd: () => process.cwd(),
    log: console.log,
  },
): Command {
  const assetsPath = dependencies.assetsPath ?? defaultAssetsPath
  const program = new Command()
    .name('sciml-ecc')
    .description('Agentic coding workflows for scientific machine learning.')
    .version(TOOLKIT_VERSION)

  program
    .command('init')
    .description('Initialize SciML-ECC in a repository')
    .option(
      '-p, --profile <name>',
      'profile to install; repeat to install multiple',
      collect,
      [],
    )
    .addOption(
      new Option(
        '-H, --harness <name>',
        'target harness; repeat to install multiple',
      )
        .choices(HarnessNameSchema.options)
        .argParser(collect)
        .default([]),
    )
    .option('-y, --yes', 'accept non-interactive defaults', false)
    .option('--force', 'replace locally modified managed assets', false)
    .action(
      async (options: {
        profile: string[]
        harness: string[]
        yes: boolean
        force: boolean
      }) => {
        const result = await runInit({
          repoPath: dependencies.cwd(),
          assetsPath,
          profiles: options.profile,
          harnesses: options.harness.map(parseHarness),
          yes: options.yes,
          force: options.force,
        })
        printInstallResult(result, dependencies.log)
      },
    )

  program
    .command('list')
    .description('List available profiles, agents, or skills')
    .addArgument(program.createArgument('<target>').choices([...LIST_TARGETS]))
    .action(async (target: ListTarget) => {
      for (const name of await listAssets(target, assetsPath)) {
        dependencies.log(name)
      }
    })

  program
    .command('install-profile')
    .description('Add a profile to an existing installation')
    .argument('<profile>')
    .option('--force', 'replace locally modified managed assets', false)
    .action(async (profile: string, options: { force: boolean }) => {
      const result = await installProfile(
        dependencies.cwd(),
        profile,
        assetsPath,
        options.force,
      )
      printInstallResult(result, dependencies.log)
    })

  program
    .command('doctor')
    .description('Validate the current SciML-ECC installation')
    .option('--strict', 'also validate catalog and pending conflicts', false)
    .action(async (options: { strict: boolean }) => {
      const report = await runDoctor(dependencies.cwd(), assetsPath, options)
      if (report.ok) {
        dependencies.log('SciML-ECC installation is healthy.')
        return
      }
      report.issues.forEach((issue) => dependencies.log(`- ${issue}`))
      process.exitCode = 1
    })

  program
    .command('update')
    .description('Safely update installed SciML-ECC assets')
    .option('--dry-run', 'classify changes without writing files', false)
    .option('--force', 'back up and replace locally modified assets', false)
    .action(async (options: { dryRun: boolean; force: boolean }) => {
      const result = await executeUpdate({
        repoPath: dependencies.cwd(),
        assetsPath,
        dryRun: options.dryRun,
        force: options.force,
      })
      const entries = 'plan' in result ? result.plan.entries : result.entries
      for (const entry of entries) {
        dependencies.log(`${entry.state}: ${entry.path}`)
      }
      if ('conflicts' in result && result.conflicts.length > 0) {
        dependencies.log(`Conflicts preserved: ${result.conflicts.length}`)
      }
    })

  program
    .command('install-pack')
    .description('Install a validated declarative content pack')
    .argument('<path>')
    .action(async (packPath: string) => {
      await installPack(dependencies.cwd(), path.resolve(packPath))
      dependencies.log(`Installed pack from ${packPath}`)
    })

  program
    .command('validate-pack')
    .description('Validate a declarative content pack')
    .argument('<path>')
    .action(async (packPath: string) => {
      const report = await validatePack(path.resolve(packPath))
      report.issues.forEach((issue) => dependencies.log(`- ${issue}`))
      dependencies.log(report.ok ? 'Pack is valid.' : 'Pack is invalid.')
      if (!report.ok) process.exitCode = 1
    })

  program
    .command('list-packs')
    .description('List installed content packs')
    .action(async () => {
      for (const pack of await listPacks(dependencies.cwd())) {
        dependencies.log(`${pack.name}@${pack.version}`)
      }
    })

  const hooks = program.command('hooks').description('Manage opt-in hooks')
  hooks.command('list').action(async () => {
    for (const hook of await listHooks(dependencies.cwd())) {
      dependencies.log(`${hook.enabled ? 'enabled' : 'disabled'}: ${hook.name}`)
    }
  })
  hooks
    .command('enable')
    .argument('<name>')
    .action(async (name: string) => {
      await setHookEnabled(dependencies.cwd(), name, true)
      dependencies.log(`Enabled hook: ${name}`)
    })
  hooks
    .command('disable')
    .argument('<name>')
    .action(async (name: string) => {
      await setHookEnabled(dependencies.cwd(), name, false)
      dependencies.log(`Disabled hook: ${name}`)
    })

  const benchmark = program
    .command('benchmark')
    .description('Prepare and grade controlled SciML-ECC comparisons')
  benchmark
    .command('prepare')
    .description('Create isolated baseline and SciML-ECC trial repositories')
    .requiredOption('-s, --suite <path>', 'benchmark suite JSON')
    .requiredOption('-o, --output <path>', 'new output directory')
    .action(async (options: { suite: string; output: string }) => {
      const outputPath = path.resolve(dependencies.cwd(), options.output)
      const run = await prepareBenchmark({
        suitePath: path.resolve(dependencies.cwd(), options.suite),
        outputPath,
        assetsPath,
      })
      dependencies.log(
        `Prepared ${run.trials.length} isolated trials at ${outputPath}`,
      )
    })
  benchmark
    .command('grade')
    .description('Run hidden graders and write results.json plus report.md')
    .requiredOption('-r, --run <path>', 'prepared benchmark directory')
    .action(async (options: { run: string }) => {
      const runPath = path.resolve(dependencies.cwd(), options.run)
      const report = await gradeBenchmark(runPath)
      for (const condition of report.conditions) {
        dependencies.log(
          `${condition.conditionId}: ${condition.passed}/${condition.total} passed`,
        )
      }
      dependencies.log(`Report written to ${path.join(runPath, 'report.md')}`)
    })

  return program
}

function collect(value: string, previous: string[]): string[] {
  return [...previous, value]
}

function parseHarness(value: string): HarnessName {
  return HarnessNameSchema.parse(value)
}

function printInstallResult(
  result: Awaited<ReturnType<typeof runInit>>,
  log: (message: string) => void,
): void {
  log('SciML-ECC initialized.')
  log(`Installed profiles: ${result.manifest.profiles.join(', ')}`)
  log(`Installed harnesses: ${result.manifest.harnesses.join(', ')}`)
  if (result.conflicts.length > 0) {
    log(
      'Preserved local changes; new versions were written with a .new suffix:',
    )
    result.conflicts.forEach((file) => log(`- ${file}`))
  }
  log('Next: run /sciml:onboard, then use /sciml:verify before claims.')
}

const isDirectExecution =
  process.argv[1] !== undefined &&
  import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href

if (isDirectExecution) {
  try {
    await createProgram().parseAsync()
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error))
    process.exitCode = 1
  }
}
