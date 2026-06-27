import { z } from 'zod'
import { AssetNameSchema } from './profileSchema.js'

export const EvalCaseSchema = z.object({
  schemaVersion: z.literal(1),
  id: AssetNameSchema,
  profile: AssetNameSchema,
  category: z.enum([
    'mathematics',
    'autodiff',
    'data-leakage',
    'thermodynamics',
    'deployment',
    'coupling',
    'generalization',
  ]),
  description: z.string().min(1),
  mutation: z.string().min(1),
  expectedFindings: z.array(z.string().min(1)).min(1),
  verificationSignals: z.array(z.string().min(1)).min(1),
})

export type EvalCase = z.infer<typeof EvalCaseSchema>
