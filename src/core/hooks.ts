import { readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { HookSchema, type Hook } from '../schemas/hookSchema.js'
import { AssetNameSchema } from '../schemas/profileSchema.js'
import { assertNoSymbolicLinks } from './fileOps.js'
import { readManifest, writeManifest } from './manifest.js'

export async function setHookEnabled(
  repoPath: string,
  hookName: string,
  enabled: boolean,
): Promise<void> {
  const name = AssetNameSchema.parse(hookName)
  const manifest = await readManifest(repoPath)
  if (!manifest.assets.hooks.includes(name)) {
    throw new Error(`Hook is not installed: ${name}`)
  }
  const enabledHooks = enabled
    ? [...new Set([...manifest.enabledHooks, name])]
    : manifest.enabledHooks.filter((candidate) => candidate !== name)

  await writeManifest(repoPath, {
    ...manifest,
    updatedAt: new Date().toISOString(),
    enabledHooks,
  })
  await renderEnabledHooks(repoPath, enabledHooks)
}

async function renderEnabledHooks(
  repoPath: string,
  enabledHooks: string[],
): Promise<void> {
  const hooks = await Promise.all(
    enabledHooks.map((name) => readInstalledHook(repoPath, name)),
  )
  const content = [
    '# Enabled SciML-ECC Hooks',
    '',
    'These are opt-in agent instructions. SciML-ECC does not execute commands.',
    '',
    ...hooks.flatMap(renderHook),
  ].join('\n')
  const target = path.join(repoPath, '.sciml-ecc', 'enabled-hooks.md')
  await assertNoSymbolicLinks(repoPath, '.sciml-ecc/enabled-hooks.md')
  await writeFile(target, `${content}\n`, 'utf8')
}

async function readInstalledHook(
  repoPath: string,
  name: string,
): Promise<Hook> {
  const source = await readFile(
    path.join(repoPath, '.sciml-ecc', 'hooks', `${name}.json`),
    'utf8',
  )
  return HookSchema.parse(JSON.parse(source))
}

function renderHook(hook: Hook): string[] {
  return [
    `## ${hook.name}`,
    '',
    `Event: ${hook.event}`,
    `Canonical skill: ${hook.action.skill}`,
    '',
    hook.action.message,
    '',
  ]
}
