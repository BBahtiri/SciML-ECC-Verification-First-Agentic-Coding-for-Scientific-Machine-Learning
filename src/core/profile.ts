import { readFile } from 'node:fs/promises'
import path from 'node:path'
import {
  AssetNameSchema,
  AssetSelectionSchema,
  ProfileSchema,
  type AssetSelection,
  type Profile,
} from '../schemas/profileSchema.js'

export interface ResolvedProfiles {
  profiles: Profile[]
  assets: AssetSelection
}

export async function loadProfile(
  profileName: string,
  assetsPath: string,
): Promise<Profile> {
  const validatedName = AssetNameSchema.safeParse(profileName)
  if (!validatedName.success) {
    throw new Error(`Invalid profile name "${profileName}"`)
  }
  const profilePath = path.join(
    assetsPath,
    'profiles',
    `${validatedName.data}.json`,
  )

  try {
    const source = await readFile(profilePath, 'utf8')
    const profile = ProfileSchema.parse(JSON.parse(source))
    if (profile.name !== validatedName.data) {
      throw new Error(
        `Profile filename and declared name differ: ${validatedName.data}`,
      )
    }
    return profile
  } catch (error) {
    if (isMissingFileError(error)) {
      throw new Error(`Unknown profile "${profileName}"`, { cause: error })
    }
    throw new Error(`Invalid profile "${profileName}"`, { cause: error })
  }
}

export async function resolveProfiles(
  requestedProfileNames: string[],
  assetsPath: string,
): Promise<ResolvedProfiles> {
  const profileNames = unique(
    requestedProfileNames.includes('core')
      ? requestedProfileNames
      : ['core', ...requestedProfileNames],
  )
  const profileTrees = await Promise.all(
    profileNames.map((profileName) =>
      loadProfileTree(profileName, assetsPath, []),
    ),
  )
  const profiles = uniqueProfiles(profileTrees.flat())

  return {
    profiles,
    assets: AssetSelectionSchema.parse({
      agents: unique(profiles.flatMap(({ assets }) => assets.agents)),
      skills: unique(profiles.flatMap(({ assets }) => assets.skills)),
      rules: unique(profiles.flatMap(({ assets }) => assets.rules)),
      commands: unique(profiles.flatMap(({ assets }) => assets.commands)),
      hooks: unique(profiles.flatMap(({ assets }) => assets.hooks)),
    }),
  }
}

async function loadProfileTree(
  profileName: string,
  assetsPath: string,
  ancestors: string[],
): Promise<Profile[]> {
  if (ancestors.includes(profileName)) {
    throw new Error(`Profile inheritance cycle includes "${profileName}"`)
  }
  const profile = await loadProfile(profileName, assetsPath)
  const inherited = await Promise.all(
    profile.extends.map((parentName) =>
      loadProfileTree(parentName, assetsPath, [...ancestors, profileName]),
    ),
  )
  return [...inherited.flat(), profile]
}

function uniqueProfiles(profiles: Profile[]): Profile[] {
  return [
    ...new Map(profiles.map((profile) => [profile.name, profile])).values(),
  ]
}

function unique(values: string[]): string[] {
  return [...new Set(values)]
}

function isMissingFileError(error: unknown): boolean {
  return (
    error instanceof Error &&
    'code' in error &&
    (error as NodeJS.ErrnoException).code === 'ENOENT'
  )
}
