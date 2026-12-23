import { copyFile, mkdir, mkdtemp, readFile, rm } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import type { Manifest, ManifestFile } from '../schemas/manifestSchema.js'
import { fileExists, hashFile, installFile, resolveInside } from './fileOps.js'
import { install, installAgentsFile } from './installer.js'
import { readManifest, writeManifest } from './manifest.js'
import { TOOLKIT_VERSION } from './version.js'

export type UpdateState =
  | 'unchanged'
  | 'new'
  | 'missing'
  | 'upstream-only'
  | 'local-only'
  | 'conflict'
  | 'orphaned'

export interface UpdateEntry {
  path: string
  state: UpdateState
  previous?: ManifestFile
  desired?: ManifestFile
  desiredContent?: string
}

export interface UpdatePlan {
  entries: UpdateEntry[]
  desiredManifest: Manifest
}

export interface UpdateOptions {
  repoPath: string
  assetsPath: string
  force: boolean
  now?: () => Date
}

export interface UpdateResult {
  plan: UpdatePlan
  conflicts: string[]
  backupRoot?: string
}

export async function planUpdate(
  repoPath: string,
  assetsPath: string,
): Promise<UpdatePlan> {
  const currentManifest = await readManifest(repoPath)
  const desired = await buildDesiredInstallation(
    currentManifest,
    assetsPath,
    repoPath,
  )
  const entries = await classifyFiles(
    repoPath,
    currentManifest.files,
    desired.manifest.files,
    desired.contents,
  )
  return { entries, desiredManifest: desired.manifest }
}

export async function runUpdate(options: UpdateOptions): Promise<UpdateResult> {
  const currentManifest = await readManifest(options.repoPath)
  const plan = await planUpdate(options.repoPath, options.assetsPath)
  const modified = plan.entries.filter(({ state }) =>
    ['local-only', 'conflict'].includes(state),
  )
  const backupRoot =
    options.force && modified.length > 0
      ? await backupFiles(
          options.repoPath,
          modified,
          (options.now ?? (() => new Date()))(),
        )
      : undefined
  const applied = await applyEntries(options, plan.entries)
  await installAgentsFile(
    options.repoPath,
    plan.desiredManifest.profiles,
    plan.desiredManifest.assets,
  )
  const now = (options.now ?? (() => new Date()))().toISOString()

  await writeManifest(options.repoPath, {
    ...plan.desiredManifest,
    toolkitVersion: TOOLKIT_VERSION,
    installedAt: currentManifest.installedAt,
    updatedAt: now,
    customProfiles: currentManifest.customProfiles,
    packs: currentManifest.packs,
    enabledHooks: currentManifest.enabledHooks,
    files: applied.files,
  })

  return {
    plan,
    conflicts: applied.conflicts,
    ...(backupRoot === undefined ? {} : { backupRoot }),
  }
}

async function buildDesiredInstallation(
  manifest: Manifest,
  assetsPath: string,
  repoPath: string,
): Promise<{ manifest: Manifest; contents: Map<string, string> }> {
  const temporaryRepo = await mkdtemp(
    path.join(os.tmpdir(), 'sciml-ecc-update-desired-'),
  )
  try {
    const result = await install({
      repoPath: temporaryRepo,
      profileNames: manifest.profiles,
      harnesses: manifest.harnesses,
      assetsPath,
    })
    const pairs = await Promise.all(
      result.manifest.files.map(async (file) => [
        file.path,
        await readFile(resolveInside(temporaryRepo, file.path), 'utf8'),
      ]),
    )
    const packFiles = manifest.files.filter(({ assetId }) =>
      assetId.startsWith('pack/'),
    )
    const packPairs = await Promise.all(
      packFiles.map(async (file): Promise<[string, string] | undefined> => {
        const target = resolveInside(repoPath, file.path)
        return (await fileExists(target))
          ? [file.path, await readFile(target, 'utf8')]
          : undefined
      }),
    )
    const contents = new Map([
      ...(pairs as Array<[string, string]>),
      ...packPairs.filter(
        (pair): pair is [string, string] => pair !== undefined,
      ),
    ])
    return {
      manifest: {
        ...result.manifest,
        customProfiles: manifest.customProfiles,
        packs: manifest.packs,
        assets: mergeSelections(result.manifest.assets, manifest.assets),
        files: [...result.manifest.files, ...packFiles],
      },
      contents,
    }
  } finally {
    await rm(temporaryRepo, { recursive: true, force: true })
  }
}

function mergeSelections(
  desired: Manifest['assets'],
  installed: Manifest['assets'],
): Manifest['assets'] {
  const merge = (left: string[], right: string[]) => [
    ...new Set([...left, ...right]),
  ]
  return {
    agents: merge(desired.agents, installed.agents),
    skills: merge(desired.skills, installed.skills),
    rules: merge(desired.rules, installed.rules),
    commands: merge(desired.commands, installed.commands),
    hooks: merge(desired.hooks, installed.hooks),
  }
}

async function classifyFiles(
  repoPath: string,
  previousFiles: ManifestFile[],
  desiredFiles: ManifestFile[],
  desiredContents: Map<string, string>,
): Promise<UpdateEntry[]> {
  const previous = new Map(previousFiles.map((file) => [file.path, file]))
  const desired = new Map(desiredFiles.map((file) => [file.path, file]))
  const paths = [...new Set([...previous.keys(), ...desired.keys()])].sort()

  return Promise.all(
    paths.map(async (filePath) => {
      const previousFile = previous.get(filePath)
      const desiredFile = desired.get(filePath)
      const targetPath = resolveInside(repoPath, filePath)
      const currentHash = (await fileExists(targetPath))
        ? await hashFile(targetPath)
        : undefined
      return {
        path: filePath,
        state: classifyState(previousFile, desiredFile, currentHash),
        ...(previousFile === undefined ? {} : { previous: previousFile }),
        ...(desiredFile === undefined
          ? {}
          : {
              desired: desiredFile,
              desiredContent: desiredContents.get(filePath),
            }),
      }
    }),
  )
}

function classifyState(
  previous: ManifestFile | undefined,
  desired: ManifestFile | undefined,
  currentHash: string | undefined,
): UpdateState {
  if (desired === undefined) return 'orphaned'
  if (previous === undefined) return 'new'
  if (currentHash === undefined) return 'missing'
  const localChanged = currentHash !== previous.installedHash
  const upstreamChanged = desired.installedHash !== previous.installedHash
  if (!localChanged && !upstreamChanged) return 'unchanged'
  if (!localChanged && upstreamChanged) return 'upstream-only'
  if (localChanged && !upstreamChanged) return 'local-only'
  if (currentHash === desired.installedHash) return 'unchanged'
  return 'conflict'
}

async function applyEntries(
  options: UpdateOptions,
  entries: UpdateEntry[],
): Promise<{ files: ManifestFile[]; conflicts: string[] }> {
  let files: ManifestFile[] = []
  let conflicts: string[] = []

  for (const entry of entries) {
    if (entry.state === 'orphaned') continue
    if (entry.state === 'local-only' && !options.force) {
      if (entry.previous !== undefined) files = [...files, entry.previous]
      continue
    }
    if (entry.state === 'unchanged') {
      if (entry.desired !== undefined) files = [...files, entry.desired]
      continue
    }
    if (entry.desired === undefined || entry.desiredContent === undefined) {
      throw new Error(`Update entry has no desired content: ${entry.path}`)
    }

    const result = await installFile(
      options.repoPath,
      entry.path,
      entry.desiredContent,
      entry.previous,
      entry.desired.assetId,
      options.force,
    )
    files = [...files, result.file]
    if (result.conflict) conflicts = [...conflicts, entry.path]
  }

  return {
    files: [...files].sort((left, right) =>
      left.path.localeCompare(right.path),
    ),
    conflicts,
  }
}

async function backupFiles(
  repoPath: string,
  entries: UpdateEntry[],
  now: Date,
): Promise<string> {
  const timestamp = now.toISOString().replace(/[:.]/gu, '-')
  const backupRoot = path.join(repoPath, '.sciml-ecc', 'backups', timestamp)

  for (const entry of entries) {
    const source = resolveInside(repoPath, entry.path)
    if (!(await fileExists(source))) continue
    const target = resolveInside(backupRoot, entry.path)
    await mkdir(path.dirname(target), { recursive: true })
    await copyFile(source, target)
  }

  return backupRoot
}
