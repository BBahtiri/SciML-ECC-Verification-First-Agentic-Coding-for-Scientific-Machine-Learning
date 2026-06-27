import path from 'node:path'
import { z } from 'zod'
import { AssetNameSchema } from './profileSchema.js'

const RelativeBenchmarkPathSchema = z
  .string()
  .min(1)
  .refine(
    (value) =>
      !path.isAbsolute(value) &&
      !value.split(/[\\/]/u).some((segment) => segment === '..'),
    'must stay inside the benchmark directory',
  )

export const BenchmarkConditionSchema = z.object({
  id: AssetNameSchema,
  mode: z.enum(['baseline', 'sciml-ecc']),
})

export const BenchmarkCaseSchema = z.object({
  id: AssetNameSchema,
  profile: AssetNameSchema,
  prompt: z.string().min(1),
  fixture: RelativeBenchmarkPathSchema,
  grader: RelativeBenchmarkPathSchema,
  graderCommand: z
    .array(z.string().min(1))
    .min(2)
    .refine(
      (command) =>
        command.some((part) => part.includes('{grader}')) &&
        command.some((part) => part.includes('{workspace}')),
      'must reference {grader} and {workspace}',
    ),
})

export const BenchmarkSuiteSchema = z
  .object({
    schemaVersion: z.literal(1),
    id: AssetNameSchema,
    description: z.string().min(1),
    repetitions: z.number().int().min(1).max(10),
    conditions: z.array(BenchmarkConditionSchema).min(2),
    cases: z.array(BenchmarkCaseSchema).min(1),
  })
  .superRefine((suite, context) => {
    addDuplicateIssues(
      suite.conditions.map(({ id }) => id),
      'conditions',
      context,
    )
    addDuplicateIssues(
      suite.cases.map(({ id }) => id),
      'cases',
      context,
    )
  })

export const BenchmarkTrialSchema = z.object({
  caseId: AssetNameSchema,
  conditionId: AssetNameSchema,
  repetition: z.number().int().positive(),
  workspace: RelativeBenchmarkPathSchema,
  grader: RelativeBenchmarkPathSchema,
  graderCommand: z.array(z.string().min(1)).min(2),
})

export const BenchmarkRunSchema = z.object({
  schemaVersion: z.literal(1),
  suiteId: AssetNameSchema,
  description: z.string().min(1),
  repetitions: z.number().int().positive(),
  preparedAt: z.string().datetime(),
  trials: z.array(BenchmarkTrialSchema).min(1),
})

export type BenchmarkSuite = z.infer<typeof BenchmarkSuiteSchema>
export type BenchmarkTrial = z.infer<typeof BenchmarkTrialSchema>
export type BenchmarkRun = z.infer<typeof BenchmarkRunSchema>

function addDuplicateIssues(
  values: string[],
  field: 'conditions' | 'cases',
  context: z.RefinementCtx,
): void {
  const duplicates = values.filter(
    (value, index) => values.indexOf(value) !== index,
  )
  for (const duplicate of new Set(duplicates)) {
    context.addIssue({
      code: z.ZodIssueCode.custom,
      path: [field],
      message: `duplicate identifier: ${duplicate}`,
    })
  }
}
