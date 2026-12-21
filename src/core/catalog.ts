import { readFile, readdir } from 'node:fs/promises'
import path from 'node:path'
import { HookSchema } from '../schemas/hookSchema.js'
import { ProfileSchema, type Profile } from '../schemas/profileSchema.js'
import { ProvenanceIndexSchema } from '../schemas/provenanceSchema.js'

export interface CatalogReport {
  ok: boolean
  issues: string[]
}

const AGENT_SECTIONS = [
  '## Role',
  '## Use When',
  '## Responsibilities',
  '## Inputs Expected',
  '## Outputs Produced',
  '## Operating Procedure',
  '## Verification Checklist',
  '## Common Failure Modes',
  '## Escalation Criteria',
  '## Do Not',
  '## Example Prompts',
]

export async function validateAssetCatalog(
  assetsPath: string,
): Promise<CatalogReport> {
  let issues: string[] = []
  const profiles = await loadProfiles(assetsPath)
  const profileNames = new Set(profiles.map(({ name }) => name))
  const provenanceIds = await loadProvenanceIds(assetsPath)

  for (const profile of profiles) {
    issues = [
      ...issues,
      ...(await validateProfileReferences(
        assetsPath,
        profile,
        profileNames,
        provenanceIds,
      )),
    ]
  }

  issues = [...issues, ...(await validateAgentShape(assetsPath))]
  issues = [...issues, ...(await validateSkillShape(assetsPath))]
  issues = [...issues, ...(await validateHooks(assetsPath))]
  issues = [...issues, ...findProfileCycles(profiles)]

  return { ok: issues.length === 0, issues }
}

async function loadProfiles(assetsPath: string): Promise<Profile[]> {
  const names = await listFiles(path.join(assetsPath, 'profiles'), '.json')
  return Promise.all(
    names.map(async (name) => {
      const content = await readFile(
        path.join(assetsPath, 'profiles', `${name}.json`),
        'utf8',
      )
      return ProfileSchema.parse(JSON.parse(content))
    }),
  )
}

async function validateProfileReferences(
  assetsPath: string,
  profile: Profile,
  profileNames: Set<string>,
  provenanceIds: Set<string>,
): Promise<string[]> {
  const checks = [
    ...profile.extends.map((name) => ({
      ok: profileNames.has(name),
      message: `Profile ${profile.name} extends missing profile ${name}`,
    })),
    ...profile.provenance.map((id) => ({
      ok: provenanceIds.has(id),
      message: `Profile ${profile.name} references missing provenance ${id}`,
    })),
    ...(await assetChecks(assetsPath, profile)),
  ]
  return checks.filter(({ ok }) => !ok).map(({ message }) => message)
}

async function loadProvenanceIds(assetsPath: string): Promise<Set<string>> {
  try {
    const content = await readFile(
      path.join(assetsPath, 'provenance', 'source-index.json'),
      'utf8',
    )
    const index = ProvenanceIndexSchema.parse(JSON.parse(content))
    return new Set(index.sources.map(({ id }) => id))
  } catch (error) {
    const code =
      error instanceof Error && 'code' in error
        ? (error as NodeJS.ErrnoException).code
        : undefined
    if (code === 'ENOENT') return new Set()
    throw error
  }
}

async function assetChecks(
  assetsPath: string,
  profile: Profile,
): Promise<Array<{ ok: boolean; message: string }>> {
  const categories = ['agents', 'skills', 'rules', 'commands', 'hooks'] as const
  return Promise.all(
    categories.flatMap((category) =>
      profile.assets[category].map(async (name) => ({
        ok: await assetExists(assetsPath, category, name),
        message: `Profile ${profile.name} references missing ${category} asset ${name}`,
      })),
    ),
  )
}

async function assetExists(
  assetsPath: string,
  category: 'agents' | 'skills' | 'rules' | 'commands' | 'hooks',
  name: string,
): Promise<boolean> {
  const relative =
    category === 'skills'
      ? path.join(category, name, 'SKILL.md')
      : path.join(category, `${name}.${category === 'hooks' ? 'json' : 'md'}`)
  try {
    await readFile(path.join(assetsPath, relative))
    return true
  } catch {
    return false
  }
}

async function validateAgentShape(assetsPath: string): Promise<string[]> {
  const names = await listFiles(path.join(assetsPath, 'agents'), '.md')
  const checks = await Promise.all(
    names.map(async (name) => {
      const content = await readFile(
        path.join(assetsPath, 'agents', `${name}.md`),
        'utf8',
      )
      return AGENT_SECTIONS.filter((section) => !content.includes(section)).map(
        (section) => `Agent ${name} is missing ${section}`,
      )
    }),
  )
  return checks.flat()
}

async function validateSkillShape(assetsPath: string): Promise<string[]> {
  const entries = await readdir(path.join(assetsPath, 'skills'), {
    withFileTypes: true,
  })
  const checks = await Promise.all(
    entries
      .filter((entry) => entry.isDirectory())
      .map(async ({ name }) => {
        const content = await readFile(
          path.join(assetsPath, 'skills', name, 'SKILL.md'),
          'utf8',
        )
        const valid =
          content.startsWith('---\n') &&
          content.includes(`name: ${name}`) &&
          content.includes('description:')
        const frontmatter = valid
          ? []
          : [`Skill ${name} has invalid frontmatter`]
        return [
          ...frontmatter,
          ...(await missingSkillFiles(assetsPath, name, content)),
        ]
      }),
  )
  return checks.flat()
}

const INLINE_CODE = /`([^`\n]+)`/gu
const SKILL_FILE_PATH =
  /(?:^|\s)((?:scripts|references)\/[\w.-]+(?:\/[\w.-]+)*)/gu

/**
 * Paths under `scripts/` or `references/` that a SKILL.md cites in inline
 * code, such as `scripts/check.py` or `python scripts/check.py --spec x`.
 */
export function referencedSkillFiles(content: string): string[] {
  const references = new Set<string>()
  for (const [, code] of content.matchAll(INLINE_CODE)) {
    for (const [, reference] of code.matchAll(SKILL_FILE_PATH)) {
      references.add(reference)
    }
  }
  return [...references]
}

/**
 * Every skill file a SKILL.md cites must exist inside that skill's directory,
 * so installed skills never point agents at files that were not shipped.
 */
async function missingSkillFiles(
  assetsPath: string,
  skill: string,
  content: string,
): Promise<string[]> {
  const checks = await Promise.all(
    referencedSkillFiles(content).map(async (reference) => {
      const escapes = reference
        .split('/')
        .some((segment) => segment === '.' || segment === '..')
      if (!escapes) {
        try {
          await readFile(path.join(assetsPath, 'skills', skill, reference))
          return []
        } catch {
          // reported below
        }
      }
      return [`Skill ${skill} references missing file ${reference}`]
    }),
  )
  return checks.flat()
}

async function validateHooks(assetsPath: string): Promise<string[]> {
  let names: string[]
  try {
    names = await listFiles(path.join(assetsPath, 'hooks'), '.json')
  } catch {
    return []
  }
  const checks = await Promise.all(
    names.map(async (name) => {
      try {
        const content = await readFile(
          path.join(assetsPath, 'hooks', `${name}.json`),
          'utf8',
        )
        HookSchema.parse(JSON.parse(content))
        return []
      } catch {
        return [`Hook ${name} is invalid`]
      }
    }),
  )
  return checks.flat()
}

function findProfileCycles(profiles: Profile[]): string[] {
  const dependencies = new Map(
    profiles.map((profile) => [profile.name, profile.extends]),
  )
  return profiles.flatMap((profile) =>
    hasCycle(profile.name, dependencies, [])
      ? [`Profile inheritance cycle includes ${profile.name}`]
      : [],
  )
}

function hasCycle(
  name: string,
  dependencies: Map<string, string[]>,
  ancestors: string[],
): boolean {
  if (ancestors.includes(name)) return true
  return (dependencies.get(name) ?? []).some((dependency) =>
    hasCycle(dependency, dependencies, [...ancestors, name]),
  )
}

async function listFiles(
  directory: string,
  extension: string,
): Promise<string[]> {
  return (await readdir(directory))
    .filter((name) => name.endsWith(extension))
    .map((name) => name.slice(0, -extension.length))
    .sort()
}
