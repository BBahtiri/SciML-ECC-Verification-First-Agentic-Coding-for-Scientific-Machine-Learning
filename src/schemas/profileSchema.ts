import { z } from 'zod'

export const AssetNameSchema = z
  .string()
  .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, 'must be a kebab-case asset name')

export const AssetSelectionSchema = z.object({
  agents: z.array(AssetNameSchema).default([]),
  skills: z.array(AssetNameSchema).default([]),
  rules: z.array(AssetNameSchema).default([]),
  commands: z.array(AssetNameSchema).default([]),
  hooks: z.array(AssetNameSchema).default([]),
})

export const ProfileSchema = z.object({
  schemaVersion: z.literal(1).default(1),
  name: AssetNameSchema,
  description: z.string().min(1),
  extends: z.array(AssetNameSchema).default([]),
  provenance: z.array(AssetNameSchema).default([]),
  assets: AssetSelectionSchema,
})

export type AssetSelection = z.infer<typeof AssetSelectionSchema>
export type Profile = z.infer<typeof ProfileSchema>
