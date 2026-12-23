import { checkbox, select } from '@inquirer/prompts'
import type { HarnessName } from '../schemas/manifestSchema.js'
import { install, type InstallResult } from '../core/installer.js'
import { listAssets } from './list.js'

export interface InitCommandOptions {
  repoPath: string
  assetsPath: string
  profiles: string[]
  harnesses: HarnessName[]
  yes: boolean
  force: boolean
}

export async function runInit(
  options: InitCommandOptions,
): Promise<InstallResult> {
  const interactive = process.stdin.isTTY && !options.yes
  const profiles =
    options.profiles.length > 0
      ? options.profiles
      : interactive
        ? [
            await select({
              message: 'Profile to install',
              choices: (await listAssets('profiles', options.assetsPath)).map(
                (name) => ({ name, value: name }),
              ),
              default: 'core',
            }),
          ]
        : ['core']
  const harnesses =
    options.harnesses.length > 0
      ? options.harnesses
      : interactive
        ? await checkbox<HarnessName>({
            message: 'Harnesses to target',
            choices: [
              { name: 'Generic AGENTS.md', value: 'generic', checked: true },
              { name: 'Claude Code', value: 'claude' },
              { name: 'Cursor', value: 'cursor' },
              { name: 'OpenAI Codex', value: 'codex' },
              { name: 'Continue', value: 'continue' },
              { name: 'OpenCode', value: 'opencode' },
              { name: 'Windsurf', value: 'windsurf' },
              { name: 'Gemini CLI', value: 'gemini' },
            ],
            required: true,
          })
        : ['generic' as const]

  return install({
    repoPath: options.repoPath,
    profileNames: profiles,
    harnesses,
    assetsPath: options.assetsPath,
    force: options.force,
  })
}
