import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { install, listSkillFiles } from '../src/core/installer.js'
import { readManifest } from '../src/core/manifest.js'
import { installProfile } from '../src/commands/installProfile.js'

const assetsPath = path.resolve('assets')
let repoPath: string

beforeEach(async () => {
  repoPath = await mkdtemp(path.join(os.tmpdir(), 'sciml-ecc-'))
})

afterEach(async () => {
  await rm(repoPath, { recursive: true, force: true })
})

describe('installer', () => {
  it('creates expected files for a core installation', async () => {
    await install({
      repoPath,
      profileNames: ['core'],
      harnesses: ['generic'],
      assetsPath,
    })

    const manifest = await readManifest(repoPath)
    const agents = await readFile(path.join(repoPath, 'AGENTS.md'), 'utf8')

    expect(manifest.profiles).toEqual(['core'])
    expect(manifest.assets.agents).toContain('sciml-architect')
    expect(agents).toContain('# SciML-ECC Agent Instructions')
  })

  it('installs the scripts and references a skill ships', async () => {
    await install({
      repoPath,
      profileNames: ['math-tutor'],
      harnesses: ['generic'],
      assetsPath,
    })

    const skillRoot = path.join(repoPath, '.sciml-ecc', 'skills', 'explain-fem')
    const manifest = await readManifest(repoPath)

    await expect(
      readFile(path.join(skillRoot, 'scripts', 'check_derivation.py'), 'utf8'),
    ).resolves.toContain('import sympy')
    await expect(
      readFile(path.join(skillRoot, 'references', 'explainer.md'), 'utf8'),
    ).resolves.toContain('## 1. Strong Form')
    expect(manifest.profiles).toEqual(['core', 'physics-ai-core', 'math-tutor'])
    expect(manifest.files.map((file) => file.path)).toContain(
      '.sciml-ecc/skills/explain-fem/scripts/reference_case.py',
    )
  })

  it('lists skill files with SKILL.md first and skips Python caches', async () => {
    const skillRoot = path.join(repoPath, 'assets', 'skills', 'demo')
    await mkdir(path.join(skillRoot, 'scripts', '__pycache__'), {
      recursive: true,
    })
    await mkdir(path.join(skillRoot, 'references'), { recursive: true })
    await writeFile(path.join(skillRoot, 'SKILL.md'), '---\n', 'utf8')
    await writeFile(path.join(skillRoot, 'scripts', 'run.py'), '', 'utf8')
    await writeFile(path.join(skillRoot, 'scripts', 'run.pyc'), '', 'utf8')
    await writeFile(
      path.join(skillRoot, 'scripts', '__pycache__', 'run.cpython-312.pyc'),
      '',
      'utf8',
    )
    await writeFile(path.join(skillRoot, 'references', 'notes.md'), '', 'utf8')

    await expect(
      listSkillFiles(path.join(repoPath, 'assets'), 'demo'),
    ).resolves.toEqual(['SKILL.md', 'references/notes.md', 'scripts/run.py'])
  })

  it('is idempotent', async () => {
    const options = {
      repoPath,
      profileNames: ['core'],
      harnesses: ['generic' as const],
      assetsPath,
    }

    await install(options)
    const firstManifest = await readManifest(repoPath)
    await install(options)
    const secondManifest = await readManifest(repoPath)

    expect(secondManifest.files).toEqual(firstManifest.files)
  })

  it('preserves existing AGENTS.md instructions', async () => {
    await writeFile(
      path.join(repoPath, 'AGENTS.md'),
      '# Existing Instructions\n\nKeep this text.\n',
      'utf8',
    )

    await install({
      repoPath,
      profileNames: ['core'],
      harnesses: ['generic'],
      assetsPath,
    })

    await expect(
      readFile(path.join(repoPath, 'AGENTS.md'), 'utf8'),
    ).resolves.toContain('Keep this text.')
  })

  it('adds a profile to an existing installation', async () => {
    await install({
      repoPath,
      profileNames: ['core'],
      harnesses: ['generic'],
      assetsPath,
    })

    const result = await installProfile(repoPath, 'pinn', assetsPath)

    expect(result.manifest.profiles).toEqual(['core', 'pinn'])
    await expect(
      readFile(
        path.join(
          repoPath,
          '.sciml-ecc',
          'skills',
          'implement-pde-residual',
          'SKILL.md',
        ),
        'utf8',
      ),
    ).resolves.toContain('# Implement PDE Residual')
  })

  it('does not overwrite a locally modified installed asset', async () => {
    const options = {
      repoPath,
      profileNames: ['core'],
      harnesses: ['generic' as const],
      assetsPath,
    }
    await install(options)
    const target = path.join(
      repoPath,
      '.sciml-ecc',
      'rules',
      'verification-first.md',
    )
    await writeFile(target, 'local content\n', 'utf8')

    const result = await install(options)

    await expect(readFile(target, 'utf8')).resolves.toBe('local content\n')
    expect(result.conflicts).toContain('.sciml-ecc/rules/verification-first.md')
  })

  it('writes roles, commands and rules in the form Claude Code and Cursor load', async () => {
    await install({
      repoPath,
      profileNames: ['core'],
      harnesses: ['generic', 'claude', 'cursor'],
      assetsPath,
    })
    const read = (file: string) => readFile(path.join(repoPath, file), 'utf8')

    await expect(read('.claude/agents/sciml-architect.md')).resolves.toMatch(
      /^---\nname: sciml-architect\ndescription: "Design and review .+ Use for .+"\n---\n\n# SciML Architect\n/u,
    )
    await expect(read('.claude/commands/sciml/onboard.md')).resolves.toContain(
      '# `/sciml:onboard`',
    )
    await expect(read('.cursor/rules/verification-first.mdc')).resolves.toMatch(
      /^---\nalwaysApply: true\n---\n\n# Verification First\n/u,
    )
  })

  it.each([
    ['claude', '.claude/skills'],
    ['codex', '.agents/skills'],
    ['cursor', '.agents/skills'],
    ['opencode', '.agents/skills'],
    ['gemini', '.agents/skills'],
    ['windsurf', '.agents/skills'],
    ['continue', '.continue/skills'],
  ] as const)('adds an entry for every skill for %s', async (harness, root) => {
    const { manifest } = await install({
      repoPath,
      profileNames: ['core'],
      harnesses: [harness],
      assetsPath,
    })

    for (const skill of manifest.assets.skills) {
      const entry = await readFile(
        path.join(repoPath, root, skill, 'SKILL.md'),
        'utf8',
      )
      expect(entry).toMatch(
        new RegExp(`^---\\nname: ${skill}\\ndescription: .+\\n---\\n`, 'u'),
      )
      expect(entry).toContain(`.sciml-ecc/skills/${skill}/SKILL.md`)
    }
  })

  it('lists skills, roles and commands in AGENTS.md by their real names', async () => {
    const { manifest } = await install({
      repoPath,
      profileNames: ['physics-ai-core', 'paper-reproduction'],
      harnesses: ['generic'],
      assetsPath,
    })
    const agents = await readFile(path.join(repoPath, 'AGENTS.md'), 'utf8')

    for (const name of [
      ...manifest.assets.skills,
      ...manifest.assets.agents,
      '/sciml:implement-paper',
    ]) {
      expect(agents).toContain(`- \`${name}\``)
    }
  })

  it('exports instructions for Continue, OpenCode, Windsurf, and Gemini', async () => {
    await install({
      repoPath,
      profileNames: ['core'],
      harnesses: ['generic', 'continue', 'opencode', 'windsurf', 'gemini'],
      assetsPath,
    })

    const targets = [
      '.continue/rules/sciml-ecc.md',
      '.opencode/instructions/sciml-ecc.md',
      '.windsurf/rules/sciml-ecc.md',
      'GEMINI.md',
    ]
    for (const target of targets) {
      await expect(
        readFile(path.join(repoPath, target), 'utf8'),
      ).resolves.toContain('SciML-ECC')
    }
  })
})
