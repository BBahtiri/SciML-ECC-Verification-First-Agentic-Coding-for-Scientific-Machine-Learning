import { z } from 'zod'
import { AssetNameSchema } from './profileSchema.js'

export const HookSchema = z.object({
  schemaVersion: z.literal(1),
  name: AssetNameSchema,
  description: z.string().min(1),
  event: z.enum(['post-edit', 'pre-report', 'post-train', 'pre-commit']),
  enabledByDefault: z.literal(false),
  action: z.object({
    type: z.literal('instruction'),
    skill: AssetNameSchema,
    message: z.string().min(1),
  }),
})

export type Hook = z.infer<typeof HookSchema>
