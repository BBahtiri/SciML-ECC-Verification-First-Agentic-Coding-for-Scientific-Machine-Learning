import { describe, expect, it } from 'vitest'
import { ProvenanceSourceSchema } from '../src/schemas/provenanceSchema.js'

describe('provenance schema', () => {
  it('accepts a neutral bibliographic source record', () => {
    const source = ProvenanceSourceSchema.parse({
      id: 'source-example',
      type: 'publication',
      title: 'Example scientific publication',
      url: 'https://example.org/paper',
      accessedAt: '2026-06-27',
      license: 'metadata-only',
      domains: ['constitutive-modeling'],
      evidence: ['Independent reference comparisons are required.'],
    })

    expect(source.id).toBe('source-example')
  })

  it('rejects private filesystem locations as source URLs', () => {
    expect(() =>
      ProvenanceSourceSchema.parse({
        id: 'source-example',
        type: 'repository',
        title: 'Private source',
        url: 'file:///private/repository',
        accessedAt: '2026-06-27',
        license: 'unknown',
        domains: [],
        evidence: [],
      }),
    ).toThrow()
  })
})
