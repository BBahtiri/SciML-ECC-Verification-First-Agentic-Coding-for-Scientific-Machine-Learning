import type { InstallResult } from '../core/installer.js'
import { install } from '../core/installer.js'
import { readManifest } from '../core/manifest.js'

export async function installProfile(
  repoPath: string,
  profileName: string,
  assetsPath: string,
  force = false,
): Promise<InstallResult> {
  const manifest = await readManifest(repoPath)
  return install({
    repoPath,
    profileNames: [...manifest.profiles, profileName],
    harnesses: manifest.harnesses,
    assetsPath,
    force,
  })
}
