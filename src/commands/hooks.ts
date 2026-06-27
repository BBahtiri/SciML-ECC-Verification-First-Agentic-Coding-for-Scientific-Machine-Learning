import { setHookEnabled } from '../core/hooks.js'
import { readManifest } from '../core/manifest.js'

export async function listHooks(
  repoPath: string,
): Promise<Array<{ name: string; enabled: boolean }>> {
  const manifest = await readManifest(repoPath)
  return manifest.assets.hooks.map((name) => ({
    name,
    enabled: manifest.enabledHooks.includes(name),
  }))
}

export { setHookEnabled }
