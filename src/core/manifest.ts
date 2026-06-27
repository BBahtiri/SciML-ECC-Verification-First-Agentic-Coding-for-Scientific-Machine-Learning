import { mkdir, readFile, rename, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { ManifestSchema, type Manifest } from '../schemas/manifestSchema.js'
import { assertNoSymbolicLinks } from './fileOps.js'
import { migrateManifest } from './migrations.js'

export const MANIFEST_PATH = '.sciml-ecc/manifest.json'

export async function readManifest(repoPath: string): Promise<Manifest> {
  const manifestPath = path.join(repoPath, MANIFEST_PATH)

  try {
    const source = await readFile(manifestPath, 'utf8')
    return migrateManifest(JSON.parse(source))
  } catch (error) {
    throw new Error(`Cannot read a valid ${MANIFEST_PATH}`, { cause: error })
  }
}

export async function readManifestIfPresent(
  repoPath: string,
): Promise<Manifest | undefined> {
  try {
    return await readManifest(repoPath)
  } catch (error) {
    const cause = error instanceof Error ? error.cause : undefined
    if (
      cause instanceof Error &&
      'code' in cause &&
      (cause as NodeJS.ErrnoException).code === 'ENOENT'
    ) {
      return undefined
    }
    throw error
  }
}

export async function writeManifest(
  repoPath: string,
  manifest: Manifest,
): Promise<void> {
  const validated = ManifestSchema.parse(manifest)
  const manifestPath = path.join(repoPath, MANIFEST_PATH)
  const temporaryPath = `${manifestPath}.tmp`

  await assertNoSymbolicLinks(repoPath, MANIFEST_PATH)
  await assertNoSymbolicLinks(repoPath, `${MANIFEST_PATH}.tmp`)
  await mkdir(path.dirname(manifestPath), { recursive: true })
  await writeFile(
    temporaryPath,
    `${JSON.stringify(validated, null, 2)}\n`,
    'utf8',
  )
  await rename(temporaryPath, manifestPath)
}
