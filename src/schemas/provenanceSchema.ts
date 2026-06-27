import { z } from 'zod'
import { AssetNameSchema } from './profileSchema.js'

const PublicUrlSchema = z
  .string()
  .url()
  .refine((value) => ['https:', 'http:'].includes(new URL(value).protocol), {
    message: 'source URL must use HTTP or HTTPS',
  })

export const ProvenanceSourceSchema = z.object({
  id: AssetNameSchema,
  type: z.enum(['publication', 'repository', 'documentation', 'standard']),
  title: z.string().min(1),
  url: PublicUrlSchema,
  accessedAt: z.string().date(),
  license: z.string().min(1),
  domains: z.array(AssetNameSchema),
  evidence: z.array(z.string().min(1)),
})

export const ProvenanceIndexSchema = z.object({
  schemaVersion: z.literal(1),
  sources: z.array(ProvenanceSourceSchema),
})

export type ProvenanceSource = z.infer<typeof ProvenanceSourceSchema>
