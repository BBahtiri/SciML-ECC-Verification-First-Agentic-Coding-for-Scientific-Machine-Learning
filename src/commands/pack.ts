import { installPack, validatePack } from '../core/pack.js'
import { readManifest } from '../core/manifest.js'

export async function listPacks(
  repoPath: string,
): Promise<Array<{ name: string; version: string }>> {
  const manifest = await readManifest(repoPath)
  return manifest.packs.map(({ name, version }) => ({ name, version }))
}

export { installPack, validatePack }
