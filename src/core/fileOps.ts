import { createHash } from 'node:crypto'
import { access, lstat, mkdir, readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import type { ManifestFile } from '../schemas/manifestSchema.js'

export interface InstallFileResult {
  file: ManifestFile
  conflict: boolean
}

export async function installFile(
  repoPath: string,
  relativePath: string,
  content: string,
  previousFile: ManifestFile | undefined,
  assetId: string,
  force = false,
): Promise<InstallFileResult> {
  const normalizedPath = toPosixPath(relativePath)
  const targetPath = resolveInside(repoPath, normalizedPath)
  await assertNoSymbolicLinks(repoPath, normalizedPath)
  const nextHash = hashContent(content)
  const currentContent = await readIfPresent(targetPath)
  const currentHash =
    currentContent === undefined ? undefined : hashContent(currentContent)
  const canReplace =
    force ||
    currentContent === undefined ||
    currentHash === nextHash ||
    currentHash === previousFile?.installedHash

  if (!canReplace) {
    await assertNoSymbolicLinks(repoPath, `${normalizedPath}.new`)
    await writeText(`${targetPath}.new`, content)
    return {
      file: previousFile ?? {
        path: normalizedPath,
        assetId,
        installedHash: nextHash,
      },
      conflict: true,
    }
  }

  if (currentHash !== nextHash) {
    await writeText(targetPath, content)
  }

  return {
    file: {
      path: normalizedPath,
      assetId,
      installedHash: nextHash,
    },
    conflict: false,
  }
}

export async function fileExists(filePath: string): Promise<boolean> {
  try {
    await access(filePath)
    return true
  } catch {
    return false
  }
}

export async function hashFile(filePath: string): Promise<string> {
  return hashContent(await readFile(filePath))
}

export function hashContent(content: string | Buffer): string {
  return createHash('sha256').update(content).digest('hex')
}

export function resolveInside(rootPath: string, relativePath: string): string {
  const resolvedRoot = path.resolve(rootPath)
  const resolvedTarget = path.resolve(resolvedRoot, relativePath)
  const relativeTarget = path.relative(resolvedRoot, resolvedTarget)

  if (
    relativeTarget === '..' ||
    relativeTarget.startsWith(`..${path.sep}`) ||
    path.isAbsolute(relativeTarget)
  ) {
    throw new Error(`Path escapes target repository: ${relativePath}`)
  }

  return resolvedTarget
}

export function toPosixPath(filePath: string): string {
  return filePath.split(path.sep).join('/')
}

async function readIfPresent(filePath: string): Promise<string | undefined> {
  try {
    return await readFile(filePath, 'utf8')
  } catch (error) {
    if (
      error instanceof Error &&
      'code' in error &&
      (error as NodeJS.ErrnoException).code === 'ENOENT'
    ) {
      return undefined
    }
    throw error
  }
}

async function writeText(filePath: string, content: string): Promise<void> {
  await mkdir(path.dirname(filePath), { recursive: true })
  await writeFile(filePath, content, 'utf8')
}

export async function assertNoSymbolicLinks(
  rootPath: string,
  relativePath: string,
): Promise<void> {
  const segments = relativePath.split('/').filter(Boolean)
  let currentPath = path.resolve(rootPath)

  for (const segment of segments) {
    currentPath = path.join(currentPath, segment)
    try {
      const stats = await lstat(currentPath)
      if (stats.isSymbolicLink()) {
        throw new Error(
          `Refusing to write through symbolic link: ${relativePath}`,
        )
      }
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
}
