import { readFile } from 'node:fs/promises'
import path from 'node:path'
import type { HarnessName, ManifestFile } from '../schemas/manifestSchema.js'
import type { AssetSelection } from '../schemas/profileSchema.js'

export interface HarnessAdapter {
  name: HarnessName
  detect(repoPath: string): Promise<boolean>
  install(context: InstallContext): Promise<void>
}

export interface InstallContext {
  repoPath: string
  assetsPath: string
  assets: AssetSelection
  write(
    relativePath: string,
    content: string,
  ): Promise<{ file: ManifestFile; conflict: boolean }>
}

export async function installHarnesses(
  harnesses: HarnessName[],
  context: InstallContext,
): Promise<void> {
  const adapters = harnesses
    .filter((name) => name !== 'generic')
    .map((name) => HARNESS_ADAPTERS[name])

  for (const adapter of adapters) {
    await adapter.install(context)
  }
}

const HARNESS_ADAPTERS: Record<
  Exclude<HarnessName, 'generic'>,
  HarnessAdapter
> = {
  claude: {
    name: 'claude',
    detect: async () => false,
    install: async (context) => {
      for (const agent of context.assets.agents) {
        await copyAsset(
          context,
          'agents',
          `${agent}.md`,
          `.claude/agents/${agent}.md`,
        )
      }
      for (const command of context.assets.commands) {
        await copyAsset(
          context,
          'commands',
          `${command}.md`,
          `.claude/commands/${command}.md`,
        )
      }
      await context.write(
        'CLAUDE.md',
        '# SciML-ECC\n\nRead `AGENTS.md` and follow its SciML-ECC verification requirements.\n',
      )
    },
  },
  cursor: {
    name: 'cursor',
    detect: async () => false,
    install: async (context) => {
      for (const rule of context.assets.rules) {
        await copyAsset(
          context,
          'rules',
          `${rule}.md`,
          `.cursor/rules/${rule}.md`,
        )
      }
    },
  },
  codex: {
    name: 'codex',
    detect: async () => false,
    install: async (context) => {
      await context.write(
        '.codex/instructions.md',
        '# SciML-ECC\n\nUse the repository `AGENTS.md` plus the assets under `.sciml-ecc/`.\n',
      )
    },
  },
  continue: instructionAdapter('continue', '.continue/rules/sciml-ecc.md'),
  opencode: instructionAdapter(
    'opencode',
    '.opencode/instructions/sciml-ecc.md',
  ),
  windsurf: instructionAdapter('windsurf', '.windsurf/rules/sciml-ecc.md'),
  gemini: instructionAdapter('gemini', 'GEMINI.md'),
}

function instructionAdapter(
  name: Exclude<HarnessName, 'generic'>,
  targetPath: string,
): HarnessAdapter {
  return {
    name,
    detect: async () => false,
    install: async (context) => {
      await context.write(
        targetPath,
        '# SciML-ECC\n\nRead `AGENTS.md` and use canonical workflows from `.sciml-ecc/skills/`. Require independent verification for scientific claims.\n',
      )
    },
  }
}

async function copyAsset(
  context: InstallContext,
  category: 'agents' | 'commands' | 'rules',
  sourceName: string,
  targetPath: string,
): Promise<void> {
  const content = await readFile(
    path.join(context.assetsPath, category, sourceName),
    'utf8',
  )
  await context.write(targetPath, content)
}
