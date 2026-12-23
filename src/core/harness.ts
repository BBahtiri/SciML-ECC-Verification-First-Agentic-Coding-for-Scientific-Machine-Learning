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
  const names = harnesses.filter((name) => name !== 'generic')

  for (const name of names) {
    await HARNESS_ADAPTERS[name].install(context)
  }
  for (const root of new Set(names.map((name) => SKILL_ROOTS[name]))) {
    await installSkillEntries(context, root)
  }
}

/**
 * Agents only load skills from their own folder. Each skill gets an entry there
 * that points to the installed copy, so scripts and local edits stay in one place.
 */
async function installSkillEntries(
  context: InstallContext,
  root: string,
): Promise<void> {
  for (const skill of context.assets.skills) {
    const source = `.sciml-ecc/skills/${skill}`
    const content = await readAsset(
      context,
      'skills',
      path.join(skill, 'SKILL.md'),
    )
    await context.write(
      `${root}/${skill}/SKILL.md`,
      `${readFrontmatter(content)}\nRead \`${source}/SKILL.md\` in this repository and follow it. The \`scripts/\` and \`references/\` paths in it are relative to \`${source}/\`.\n`,
    )
  }
}

// Where each agent looks for project skills.
const SKILL_ROOTS: Record<Exclude<HarnessName, 'generic'>, string> = {
  claude: '.claude/skills',
  codex: '.agents/skills',
  cursor: '.agents/skills',
  opencode: '.agents/skills',
  gemini: '.agents/skills',
  windsurf: '.agents/skills',
  continue: '.continue/skills',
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
        const content = await readAsset(context, 'agents', `${agent}.md`)
        const description = `${readSection(content, 'Role')} ${readSection(content, 'Use When')}`
        await context.write(
          `.claude/agents/${agent}.md`,
          `---\nname: ${agent}\ndescription: ${JSON.stringify(description)}\n---\n\n${content}`,
        )
      }
      // A file in commands/sciml/ becomes the command /sciml:<name>.
      for (const command of context.assets.commands) {
        await context.write(
          `.claude/commands/${command.replace(/^sciml-/u, 'sciml/')}.md`,
          await readAsset(context, 'commands', `${command}.md`),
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
      // Cursor ignores rules without the .mdc extension.
      for (const rule of context.assets.rules) {
        await context.write(
          `.cursor/rules/${rule}.mdc`,
          `---\nalwaysApply: true\n---\n\n${await readAsset(context, 'rules', `${rule}.md`)}`,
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

async function readAsset(
  context: InstallContext,
  category: 'agents' | 'commands' | 'rules' | 'skills',
  sourceName: string,
): Promise<string> {
  return readFile(path.join(context.assetsPath, category, sourceName), 'utf8')
}

function readFrontmatter(content: string): string {
  const match = /^---\n[\s\S]*?\n---\n/u.exec(content)
  if (match === null) throw new Error('Skill has no frontmatter')
  return match[0]
}

function readSection(content: string, title: string): string {
  const [, body = ''] = content.split(`\n## ${title}\n`)
  return (body.split('\n## ')[0] ?? '').trim().replace(/\s+/gu, ' ')
}
