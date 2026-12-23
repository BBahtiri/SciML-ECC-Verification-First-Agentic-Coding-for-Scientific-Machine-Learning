import { mkdir, readFile, readdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import type {
  HarnessName,
  Manifest,
  ManifestFile,
} from '../schemas/manifestSchema.js'
import type { AssetSelection } from '../schemas/profileSchema.js'
import { assertNoSymbolicLinks, installFile } from './fileOps.js'
import { installHarnesses } from './harness.js'
import { readManifestIfPresent, writeManifest } from './manifest.js'
import { resolveProfiles } from './profile.js'
import { TOOLKIT_VERSION } from './version.js'

const MANAGED_START = '<!-- BEGIN SCIML-ECC -->'
const MANAGED_END = '<!-- END SCIML-ECC -->'

export interface InstallOptions {
  repoPath: string
  profileNames: string[]
  harnesses: HarnessName[]
  assetsPath: string
  force?: boolean
}

export interface InstallResult {
  manifest: Manifest
  conflicts: string[]
}

export async function install(options: InstallOptions): Promise<InstallResult> {
  const previousManifest = await readManifestIfPresent(options.repoPath)
  const previousFiles = new Map(
    previousManifest?.files.map((file) => [file.path, file]) ?? [],
  )
  const requestedProfiles = unique([
    ...(previousManifest?.profiles ?? []),
    ...options.profileNames,
  ])
  const selection = await resolveProfiles(requestedProfiles, options.assetsPath)
  const harnesses = unique([
    'generic' as const,
    ...(previousManifest?.harnesses ?? []),
    ...options.harnesses,
  ])
  let files: ManifestFile[] = []
  let conflicts: string[] = []

  const write = async (relativePath: string, content: string) => {
    const previousFile = previousFiles.get(relativePath)
    const result = await installFile(
      options.repoPath,
      relativePath,
      content,
      previousFile,
      `builtin/${relativePath}`,
      options.force,
    )
    files = [...files, result.file]
    if (result.conflict) conflicts = [...conflicts, result.file.path]
    return result
  }

  await installAssets(options.assetsPath, selection.assets, write)
  await installLocalRules(options.repoPath)
  await installAgentsFile(
    options.repoPath,
    selection.profiles.map(({ name }) => name),
    selection.assets,
  )
  await installHarnesses(harnesses, {
    repoPath: options.repoPath,
    assetsPath: options.assetsPath,
    assets: selection.assets,
    write,
  })

  const manifest: Manifest = {
    schemaVersion: 2,
    toolkitVersion: TOOLKIT_VERSION,
    installedAt: previousManifest?.installedAt ?? new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    profiles: selection.profiles.map(({ name }) => name),
    customProfiles: previousManifest?.customProfiles ?? [],
    harnesses,
    packs: previousManifest?.packs ?? [],
    enabledHooks: previousManifest?.enabledHooks ?? [],
    assets: selection.assets,
    files: uniqueFiles(files),
  }
  await writeManifest(options.repoPath, manifest)

  return { manifest, conflicts: unique(conflicts) }
}

async function installAssets(
  assetsPath: string,
  assets: AssetSelection,
  write: (
    relativePath: string,
    content: string,
  ) => Promise<{ file: ManifestFile; conflict: boolean }>,
): Promise<void> {
  for (const agent of assets.agents) {
    await copy(
      assetsPath,
      'agents',
      `${agent}.md`,
      `.sciml-ecc/agents/${agent}.md`,
      write,
    )
  }
  for (const skill of assets.skills) {
    for (const file of await listSkillFiles(assetsPath, skill)) {
      await copy(
        assetsPath,
        'skills',
        path.join(skill, file),
        `.sciml-ecc/skills/${skill}/${file}`,
        write,
      )
    }
  }
  for (const rule of assets.rules) {
    await copy(
      assetsPath,
      'rules',
      `${rule}.md`,
      `.sciml-ecc/rules/${rule}.md`,
      write,
    )
  }
  for (const command of assets.commands) {
    await copy(
      assetsPath,
      'commands',
      `${command}.md`,
      `.sciml-ecc/commands/${command}.md`,
      write,
    )
  }
  for (const hook of assets.hooks) {
    await copy(
      assetsPath,
      'hooks',
      `${hook}.json`,
      `.sciml-ecc/hooks/${hook}.json`,
      write,
    )
  }
}

const IGNORED_SKILL_ENTRIES = new Set(['__pycache__', '.pytest_cache'])
const IGNORED_SKILL_EXTENSIONS = ['.pyc', '.pyo']

/**
 * Lists every file a skill ships, as POSIX paths relative to the skill
 * directory. SKILL.md always comes first; supporting `references/` and
 * `scripts/` files follow in sorted order. Generated Python caches are skipped.
 */
export async function listSkillFiles(
  assetsPath: string,
  skill: string,
): Promise<string[]> {
  const root = path.join(assetsPath, 'skills', skill)
  const files = await walk(root, '')
  const supporting = files.filter((file) => file !== 'SKILL.md').sort()
  return ['SKILL.md', ...supporting]
}

async function walk(root: string, relative: string): Promise<string[]> {
  const entries = await readdir(path.join(root, relative), {
    withFileTypes: true,
  })
  const nested = await Promise.all(
    entries
      .filter((entry) => !IGNORED_SKILL_ENTRIES.has(entry.name))
      .map(async (entry) => {
        const child = relative ? `${relative}/${entry.name}` : entry.name
        if (entry.isDirectory()) return walk(root, child)
        if (!entry.isFile()) return []
        if (IGNORED_SKILL_EXTENSIONS.some((ext) => entry.name.endsWith(ext)))
          return []
        return [child]
      }),
  )
  return nested.flat()
}

async function copy(
  assetsPath: string,
  category: string,
  sourceName: string,
  targetPath: string,
  write: (
    relativePath: string,
    content: string,
  ) => Promise<{ file: ManifestFile; conflict: boolean }>,
): Promise<void> {
  const content = await readFile(
    path.join(assetsPath, category, sourceName),
    'utf8',
  )
  await write(targetPath, content)
}

async function installLocalRules(repoPath: string): Promise<void> {
  const localRulesPath = path.join(repoPath, '.sciml-ecc', 'local-rules.md')
  await assertNoSymbolicLinks(repoPath, '.sciml-ecc/local-rules.md')
  try {
    await readFile(localRulesPath)
  } catch (error) {
    if (
      !(
        error instanceof Error &&
        'code' in error &&
        (error as NodeJS.ErrnoException).code === 'ENOENT'
      )
    ) {
      throw error
    }
    await mkdir(path.dirname(localRulesPath), { recursive: true })
    await writeFile(
      localRulesPath,
      '# Local SciML-ECC Rules\n\nAdd repository-specific instructions here. This file is never overwritten.\n',
      'utf8',
    )
  }
}

export async function installAgentsFile(
  repoPath: string,
  profiles: string[],
  assets: AssetSelection,
): Promise<void> {
  const agentsPath = path.join(repoPath, 'AGENTS.md')
  await assertNoSymbolicLinks(repoPath, 'AGENTS.md')
  const current = await readOptionalText(agentsPath)
  const managed = renderAgentsBlock(profiles, assets)
  const next = replaceManagedBlock(current, managed)

  if (next !== current) {
    await writeFile(agentsPath, next, 'utf8')
  }
}

function renderAgentsBlock(profiles: string[], assets: AssetSelection): string {
  const list = (items: string[]) =>
    items.map((item) => `- \`${item}\``).join('\n')
  const router = assets.skills.includes('physics-ai-router')
    ? ' Start with `physics-ai-router` when you are not sure which one fits.'
    : ''

  return `${MANAGED_START}
# SciML-ECC Agent Instructions

This repository uses SciML-ECC: agentic coding workflows for scientific machine learning.

## Core Principle

Do not treat code execution, decreasing loss, or plausible plots as proof of correctness. Scientific machine learning changes require independent verification.

## Installed Profiles

${list(profiles)}

## Skills

Before a task that one of these covers, read \`.sciml-ecc/skills/<name>/SKILL.md\` and follow it.${router}

${list(assets.skills)}

## Agent Roles

Each role is described in \`.sciml-ecc/agents/<name>.md\`.

${list(assets.agents)}

## Standard Workflow

1. Map the physics, data, model, training, evaluation, and reporting flow.
2. State mathematical and numerical assumptions.
3. Make small, testable changes.
4. Add or update an independent verification check.
5. Report evidence, limitations, and unresolved risks.

## Verification Requirements

Use at least one relevant signal: analytical or manufactured solution, trusted numerical reference, boundary-condition error, residual norm, conservation check, gradient check, convergence study, or repeated-seed evidence.

## Commands

The steps of \`/sciml:<name>\` are in \`.sciml-ecc/commands/sciml-<name>.md\`.

${list(assets.commands.map((command) => command.replace(/^sciml-/u, '/sciml:')))}

Project-specific rules belong in \`.sciml-ecc/local-rules.md\`. Detailed assets are under \`.sciml-ecc/\`.
${MANAGED_END}`
}

function replaceManagedBlock(current: string, managed: string): string {
  const startIndex = current.indexOf(MANAGED_START)
  const endIndex = current.indexOf(MANAGED_END)

  if (startIndex >= 0 && endIndex > startIndex) {
    return `${current.slice(0, startIndex)}${managed}${current.slice(
      endIndex + MANAGED_END.length,
    )}`
  }

  const separator = current.trim().length === 0 ? '' : '\n\n'
  return `${current.trimEnd()}${separator}${managed}\n`
}

async function readOptionalText(filePath: string): Promise<string> {
  try {
    return await readFile(filePath, 'utf8')
  } catch (error) {
    if (
      error instanceof Error &&
      'code' in error &&
      (error as NodeJS.ErrnoException).code === 'ENOENT'
    ) {
      return ''
    }
    throw error
  }
}

function unique<T>(values: T[]): T[] {
  return [...new Set(values)]
}

function uniqueFiles(files: ManifestFile[]): ManifestFile[] {
  return [...new Map(files.map((file) => [file.path, file])).values()].sort(
    (left, right) => left.path.localeCompare(right.path),
  )
}
