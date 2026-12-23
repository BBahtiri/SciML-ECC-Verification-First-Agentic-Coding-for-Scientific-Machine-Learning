import { access } from 'node:fs/promises'
import path from 'node:path'
import { describe, expect, it } from 'vitest'

const examples = [
  'vpinn-weak-form',
  'fem-ml-reference',
  'constitutive-modeling',
  'neural-operator',
  'physics-ai-explainers',
  'physics-audit',
  'multiphysics-coupling',
  'claim-audits',
  'verification-scripts',
]

describe('expanded examples', () => {
  it.each(examples)(
    '%s includes documentation and automated tests',
    async (name) => {
      const root = path.resolve('examples', name)

      await expect(
        access(path.join(root, 'README.md')),
      ).resolves.toBeUndefined()
      await expect(
        access(path.join(root, 'pyproject.toml')),
      ).resolves.toBeUndefined()
      await expect(access(path.join(root, 'tests'))).resolves.toBeUndefined()
    },
  )
})
