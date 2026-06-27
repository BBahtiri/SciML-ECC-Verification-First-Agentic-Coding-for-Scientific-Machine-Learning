import path from 'node:path'
import { z } from 'zod'
import { AssetNameSchema, AssetSelectionSchema } from './profileSchema.js'

const relativeSafePath = z
  .string()
  .min(1)
  .refine(
    (value) =>
      !path.isAbsolute(value) &&
      !value.split(/[\\/]/u).some((segment) => segment === '..'),
    'must stay inside the target repository',
  )

export const HarnessNameSchema = z.enum([
  'generic',
  'claude',
  'cursor',
  'codex',
  'continue',
  'opencode',
  'windsurf',
  'gemini',
])

export const ManifestFileSchema = z.object({
  path: relativeSafePath,
  assetId: z.string().min(1),
  installedHash: z.string().min(1),
})

export const PackInstallationSchema = z.object({
  name: AssetNameSchema,
  version: z.string().regex(/^\d+\.\d+\.\d+$/u),
  source: z.string().min(1),
  integrity: z.string().min(1),
})

export const ManifestSchema = z.object({
  schemaVersion: z.literal(2),
  toolkitVersion: z.string().regex(/^\d+\.\d+\.\d+$/u),
  installedAt: z.string().datetime(),
  updatedAt: z.string().datetime(),
  profiles: z.array(AssetNameSchema).min(1),
  customProfiles: z.array(AssetNameSchema),
  harnesses: z.array(HarnessNameSchema).min(1),
  packs: z.array(PackInstallationSchema),
  enabledHooks: z.array(AssetNameSchema),
  assets: AssetSelectionSchema,
  files: z.array(ManifestFileSchema),
})

export const LegacyManifestSchema = z.object({
  version: z.string().regex(/^\d+\.\d+\.\d+$/u),
  installedAt: z.string().datetime(),
  profiles: z.array(AssetNameSchema).min(1),
  harnesses: z.array(HarnessNameSchema).min(1),
  assets: z.object({
    agents: z.array(AssetNameSchema).default([]),
    skills: z.array(AssetNameSchema).default([]),
    rules: z.array(AssetNameSchema).default([]),
    commands: z.array(AssetNameSchema).default([]),
  }),
  files: z.array(
    z.object({
      path: relativeSafePath,
      hash: z.string().min(1),
    }),
  ),
})

export type HarnessName = z.infer<typeof HarnessNameSchema>
export type Manifest = z.infer<typeof ManifestSchema>
export type ManifestFile = z.infer<typeof ManifestFileSchema>
