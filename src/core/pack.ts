import { lstat, readFile, readdir } from 'node:fs/promises'
import path from 'node:path'
import type { ManifestFile } from '../schemas/manifestSchema.js'
import { PackSchema, type Pack } from '../schemas/packSchema.js'
import { ProfileSchema } from '../schemas/profileSchema.js'
import { hashContent, installFile } from './fileOps.js'
import { readManifest, writeManifest } from './manifest.js'

export interface PackReport {
  ok: boolean
  issues: string[]
  pack: Pack
  integrity: string
}

export async function validatePack(packPath: string): Promise<PackReport> {
  await assertNoPackSymlinks(packPath, packPath)
  const source = await readFile(
    path.join(packPath, 'sciml-ecc-pack.json'),
    'utf8',
  )
  const pack = PackSchema.parse(JSON.parse(source))
  let issues: string[] = []

  for (const descriptor of assetDescriptors(pack)) {
    try {
      await readFile(path.join(packPath, descriptor.sourcePath))
    } catch {
      issues = [...issues, `Missing pack asset: ${descriptor.sourcePath}`]
    }
  }
  for (const profileName of pack.profiles) {
    try {
      const profileSource = await readFile(
        path.join(packPath, 'profiles', `${profileName}.json`),
        'utf8',
      )
      const profile = ProfileSchema.parse(JSON.parse(profileSource))
      if (profile.name !== profileName) {
        issues = [...issues, `Profile filename differs from ${profile.name}`]
      }
    } catch {
      issues = [...issues, `Invalid pack profile: ${profileName}`]
    }
  }

  return {
    ok: issues.length === 0,
    issues,
    pack,
    integrity: await hashPack(packPath, pack),
  }
}

export async function installPack(
  repoPath: string,
  packPath: string,
): Promise<void> {
  const report = await validatePack(packPath)
  if (!report.ok) throw new Error(report.issues.join('\n'))
  const manifest = await readManifest(repoPath)
  if (manifest.packs.some(({ name }) => name === report.pack.name)) {
    throw new Error(`Pack "${report.pack.name}" is already installed`)
  }
  const profileCollision = report.pack.profiles.find((name) =>
    manifest.customProfiles.includes(name),
  )
  if (profileCollision !== undefined) {
    throw new Error(
      `Pack profile collides with installed profile: ${profileCollision}`,
    )
  }
  assertNoCollisions(manifest.assets, report.pack)

  const previousFiles = new Map(manifest.files.map((file) => [file.path, file]))
  let installedFiles: ManifestFile[] = []
  for (const descriptor of assetDescriptors(report.pack)) {
    const content = await readFile(
      path.join(packPath, descriptor.sourcePath),
      'utf8',
    )
    const result = await installFile(
      repoPath,
      descriptor.targetPath,
      content,
      previousFiles.get(descriptor.targetPath),
      `pack/${report.pack.name}/${descriptor.category}/${descriptor.name}`,
    )
    installedFiles = [...installedFiles, result.file]
  }
  for (const profileName of report.pack.profiles) {
    const content = await readFile(
      path.join(packPath, 'profiles', `${profileName}.json`),
      'utf8',
    )
    const targetPath = `.sciml-ecc/profiles/${profileName}.json`
    const result = await installFile(
      repoPath,
      targetPath,
      content,
      previousFiles.get(targetPath),
      `pack/${report.pack.name}/profiles/${profileName}`,
    )
    installedFiles = [...installedFiles, result.file]
  }

  await writeManifest(repoPath, {
    ...manifest,
    updatedAt: new Date().toISOString(),
    packs: [
      ...manifest.packs,
      {
        name: report.pack.name,
        version: report.pack.version,
        source: `local:${path.basename(path.resolve(packPath))}`,
        integrity: report.integrity,
      },
    ],
    customProfiles: [
      ...new Set([...manifest.customProfiles, ...report.pack.profiles]),
    ],
    assets: mergeAssets(manifest.assets, report.pack.assets),
    files: [...manifest.files, ...installedFiles].sort((left, right) =>
      left.path.localeCompare(right.path),
    ),
  })
}

function assetDescriptors(pack: Pack): Array<{
  category: keyof Pack['assets']
  name: string
  sourcePath: string
  targetPath: string
}> {
  return (['agents', 'skills', 'rules', 'commands', 'hooks'] as const).flatMap(
    (category) =>
      pack.assets[category].map((name) => {
        const sourcePath =
          category === 'skills'
            ? path.join('assets', category, name, 'SKILL.md')
            : path.join(
                'assets',
                category,
                `${name}.${category === 'hooks' ? 'json' : 'md'}`,
              )
        return {
          category,
          name,
          sourcePath,
          targetPath: `.sciml-ecc/${sourcePath.replace(/^assets[\\/]/u, '')}`,
        }
      }),
  )
}

function assertNoCollisions(installed: Pack['assets'], pack: Pack): void {
  for (const category of [
    'agents',
    'skills',
    'rules',
    'commands',
    'hooks',
  ] as const) {
    const collision = pack.assets[category].find((name) =>
      installed[category].includes(name),
    )
    if (collision !== undefined) {
      throw new Error(
        `Pack asset collides with installed ${category}: ${collision}`,
      )
    }
  }
}

function mergeAssets(
  installed: Pack['assets'],
  added: Pack['assets'],
): Pack['assets'] {
  return {
    agents: [...installed.agents, ...added.agents],
    skills: [...installed.skills, ...added.skills],
    rules: [...installed.rules, ...added.rules],
    commands: [...installed.commands, ...added.commands],
    hooks: [...installed.hooks, ...added.hooks],
  }
}

async function hashPack(packPath: string, pack: Pack): Promise<string> {
  const paths = [
    'sciml-ecc-pack.json',
    ...assetDescriptors(pack).map(({ sourcePath }) => sourcePath),
    ...pack.profiles.map((name) => path.join('profiles', `${name}.json`)),
  ].sort()
  const content = await Promise.all(
    paths.map(async (relativePath) => {
      const value = await readFile(path.join(packPath, relativePath))
      return `${relativePath}\0${hashContent(value)}`
    }),
  )
  return hashContent(content.join('\n'))
}

async function assertNoPackSymlinks(
  rootPath: string,
  currentPath: string,
): Promise<void> {
  const stats = await lstat(currentPath)
  if (stats.isSymbolicLink()) {
    throw new Error(
      `Pack contains a symbolic link: ${path.relative(rootPath, currentPath)}`,
    )
  }
  if (!stats.isDirectory()) return
  const entries = await readdir(currentPath)
  for (const entry of entries) {
    await assertNoPackSymlinks(rootPath, path.join(currentPath, entry))
  }
}
