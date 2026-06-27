import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { fileExists, hashFile } from '../core/fileOps.js'
import { readManifest } from '../core/manifest.js'
import { resolveProfiles } from '../core/profile.js'
import { validateAssetCatalog } from '../core/catalog.js'
import { ProfileSchema } from '../schemas/profileSchema.js'
import type { Manifest } from '../schemas/manifestSchema.js'

export interface DoctorReport {
  ok: boolean
  issues: string[]
}

export interface DoctorOptions {
  strict?: boolean
}

export async function runDoctor(
  repoPath: string,
  assetsPath: string,
  options: DoctorOptions = {},
): Promise<DoctorReport> {
  let issues: string[] = []
  let manifest

  try {
    manifest = await readManifest(repoPath)
  } catch (error) {
    return {
      ok: false,
      issues: [error instanceof Error ? error.message : String(error)],
    }
  }

  try {
    const expected = await resolveProfiles(manifest.profiles, assetsPath)
    for (const category of ['agents', 'skills', 'rules', 'commands'] as const) {
      if (
        !containsMembers(expected.assets[category], manifest.assets[category])
      ) {
        issues = [
          ...issues,
          `Manifest ${category} do not match installed profiles`,
        ]
      }
    }
  } catch {
    issues = [
      ...issues,
      'One or more installed profiles are unavailable or invalid',
    ]
  }

  let seenPaths: string[] = []
  for (const file of manifest.files) {
    if (seenPaths.includes(file.path)) {
      issues = [...issues, `Duplicate manifest file: ${file.path}`]
      continue
    }
    seenPaths = [...seenPaths, file.path]
    const targetPath = path.join(repoPath, file.path)
    if (!(await fileExists(targetPath))) {
      issues = [...issues, `Missing installed asset: ${file.path}`]
      continue
    }
    if ((await hashFile(targetPath)) !== file.installedHash) {
      issues = [...issues, `Locally modified installed asset: ${file.path}`]
    }
    if (options.strict && (await fileExists(`${targetPath}.new`))) {
      issues = [...issues, `Unresolved update conflict: ${file.path}.new`]
    }
  }

  const agentsPath = path.join(repoPath, 'AGENTS.md')
  if (!(await fileExists(agentsPath))) {
    issues = [...issues, 'Missing AGENTS.md']
  } else {
    const agentsContent = await readFile(agentsPath, 'utf8')
    if (
      !agentsContent.includes('<!-- BEGIN SCIML-ECC -->') ||
      !agentsContent.includes('.sciml-ecc/local-rules.md')
    ) {
      issues = [
        ...issues,
        'AGENTS.md does not contain the managed SciML-ECC instructions',
      ]
    }
  }

  if (
    !(await fileExists(path.join(repoPath, '.sciml-ecc', 'local-rules.md')))
  ) {
    issues = [...issues, 'Missing .sciml-ecc/local-rules.md']
  }

  if (options.strict) {
    const catalog = await validateAssetCatalog(assetsPath)
    issues = [...issues, ...catalog.issues.map((issue) => `Catalog: ${issue}`)]
    issues = [...issues, ...(await validateCustomProfiles(repoPath, manifest))]
    for (const hook of manifest.enabledHooks) {
      if (!manifest.assets.hooks.includes(hook)) {
        issues = [...issues, `Enabled hook is not installed: ${hook}`]
      }
    }
  }

  return { ok: issues.length === 0, issues }
}

async function validateCustomProfiles(
  repoPath: string,
  manifest: Manifest,
): Promise<string[]> {
  const checks = await Promise.all(
    manifest.customProfiles.map(async (name) => {
      try {
        const content = await readFile(
          path.join(repoPath, '.sciml-ecc', 'profiles', `${name}.json`),
          'utf8',
        )
        const profile = ProfileSchema.parse(JSON.parse(content))
        return profile.name === name
          ? []
          : [`Custom profile filename differs from declared name: ${name}`]
      } catch {
        return [`Invalid custom profile: ${name}`]
      }
    }),
  )
  return checks.flat()
}

function containsMembers(required: string[], installed: string[]): boolean {
  return required.every((value) => installed.includes(value))
}
