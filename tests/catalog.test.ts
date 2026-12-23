import { cp, mkdtemp, readdir, readFile, rm, writeFile } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { describe, expect, it } from 'vitest'
import {
  referencedSkillFiles,
  validateAssetCatalog,
} from '../src/core/catalog.js'
import { ProfileSchema } from '../src/schemas/profileSchema.js'

const assetsPath = path.resolve('assets')

describe('asset catalog', () => {
  it('contains no missing or invalid profile references', async () => {
    const report = await validateAssetCatalog(assetsPath)

    expect(report.ok).toBe(true)
    expect(report.issues).toEqual([])
  })

  it.each([
    ['skills', 'docs/skills.md'],
    ['profiles', 'docs/profiles.md'],
  ])('documents all %s in %s', async (kind, document) => {
    const names = (await readdir(path.join(assetsPath, kind))).map((name) =>
      name.replace(/\.json$/u, ''),
    )
    const content = await readFile(path.resolve(document), 'utf8')

    expect(names.filter((name) => !content.includes(`\`${name}\``))).toEqual([])
  })

  it('supports profile composition, hooks, and provenance references', () => {
    const profile = ProfileSchema.parse({
      schemaVersion: 1,
      name: 'example',
      description: 'Example composed profile.',
      extends: ['core'],
      provenance: ['source-example'],
      assets: {
        agents: [],
        skills: [],
        rules: [],
        commands: [],
        hooks: ['pre-report-require-verification'],
      },
    })

    expect(profile.extends).toEqual(['core'])
    expect(profile.assets.hooks).toEqual(['pre-report-require-verification'])
  })

  it('finds skill file references inside inline code', () => {
    const content = [
      'Run `python scripts/check.py --spec x.json` first.',
      'Read `references/guide.md` and `scripts/check.py`.',
      'Ignore `src/scripts/train.py` and plain scripts/other.py text.',
    ].join('\n')

    expect(referencedSkillFiles(content)).toEqual([
      'scripts/check.py',
      'references/guide.md',
    ])
  })

  it('reports a skill that cites a file it does not ship', async () => {
    const root = await mkdtemp(path.join(os.tmpdir(), 'sciml-ecc-catalog-'))
    try {
      const copied = path.join(root, 'assets')
      await cp(assetsPath, copied, { recursive: true })
      await writeFile(
        path.join(copied, 'skills', 'explain-fem', 'SKILL.md'),
        '---\nname: explain-fem\ndescription: Test.\n---\n\nRun `python scripts/missing.py`.\n',
        'utf8',
      )

      const report = await validateAssetCatalog(copied)

      expect(report.ok).toBe(false)
      expect(report.issues).toContain(
        'Skill explain-fem references missing file scripts/missing.py',
      )
    } finally {
      await rm(root, { recursive: true, force: true })
    }
  })
})
