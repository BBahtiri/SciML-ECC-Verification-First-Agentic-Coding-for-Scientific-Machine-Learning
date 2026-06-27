import {
  LegacyManifestSchema,
  ManifestSchema,
  type Manifest,
} from '../schemas/manifestSchema.js'

export function migrateManifest(input: unknown): Manifest {
  const schemaVersion = readSchemaVersion(input)
  if (schemaVersion === 2) return ManifestSchema.parse(input)
  if (schemaVersion !== undefined) {
    throw new Error(`Unsupported manifest schema version: ${schemaVersion}`)
  }

  const legacy = LegacyManifestSchema.parse(input)
  return ManifestSchema.parse({
    schemaVersion: 2,
    toolkitVersion: legacy.version,
    installedAt: legacy.installedAt,
    updatedAt: legacy.installedAt,
    profiles: legacy.profiles,
    customProfiles: [],
    harnesses: legacy.harnesses,
    packs: [],
    enabledHooks: [],
    assets: { ...legacy.assets, hooks: [] },
    files: legacy.files.map((file) => ({
      path: file.path,
      assetId: `legacy/${file.path}`,
      installedHash: file.hash,
    })),
  })
}

function readSchemaVersion(input: unknown): number | undefined {
  if (typeof input !== 'object' || input === null) return undefined
  const value = Reflect.get(input, 'schemaVersion')
  return typeof value === 'number' ? value : undefined
}
