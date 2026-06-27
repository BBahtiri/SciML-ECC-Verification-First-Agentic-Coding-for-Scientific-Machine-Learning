import { z } from 'zod'
import { AssetNameSchema, AssetSelectionSchema } from './profileSchema.js'

export const PackSchema = z
  .object({
    schemaVersion: z.literal(1),
    name: AssetNameSchema,
    version: z.string().regex(/^\d+\.\d+\.\d+$/u),
    description: z.string().min(1),
    assets: AssetSelectionSchema,
    profiles: z.array(AssetNameSchema),
  })
  .strict()

export type Pack = z.infer<typeof PackSchema>
