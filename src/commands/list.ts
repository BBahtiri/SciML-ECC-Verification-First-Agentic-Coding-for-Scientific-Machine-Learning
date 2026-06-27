import { readdir } from 'node:fs/promises'
import path from 'node:path'

export const LIST_TARGETS = ['profiles', 'agents', 'skills'] as const
export type ListTarget = (typeof LIST_TARGETS)[number]

export async function listAssets(
  target: ListTarget,
  assetsPath: string,
): Promise<string[]> {
  const entries = await readdir(path.join(assetsPath, target), {
    withFileTypes: true,
  })

  return entries
    .filter((entry) =>
      target === 'skills' ? entry.isDirectory() : entry.isFile(),
    )
    .map((entry) => entry.name.replace(/\.(?:json|md)$/u, ''))
    .sort()
}
