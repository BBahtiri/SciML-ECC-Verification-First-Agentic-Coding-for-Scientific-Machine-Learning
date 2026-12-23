import { z } from 'zod'
import { AssetNameSchema } from './profileSchema.js'

/**
 * A runnable defect that reproduces the mutation: the script in the named
 * skill must list `defect` among its seeded defects and show it caught.
 */
export const EvalFixtureSchema = z.object({
  skill: AssetNameSchema,
  script: z.string().regex(/^scripts\/[a-z0-9_]+\.py$/),
  defect: AssetNameSchema,
})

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
    'conservation',
    'symmetry',
    'causality',
    'reporting',
  ]),
  description: z.string().min(1),
  mutation: z.string().min(1),
  expectedFindings: z.array(z.string().min(1)).min(1),
  verificationSignals: z.array(z.string().min(1)).min(1),
  fixture: EvalFixtureSchema.optional(),
})

export type EvalCase = z.infer<typeof EvalCaseSchema>
