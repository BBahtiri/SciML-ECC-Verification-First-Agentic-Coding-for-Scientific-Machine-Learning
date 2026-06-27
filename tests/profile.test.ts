import path from 'node:path'
import { describe, expect, it } from 'vitest'
import { loadProfile, resolveProfiles } from '../src/core/profile.js'

const assetsPath = path.resolve('assets')

describe('profile loading', () => {
  it('loads and validates a profile', async () => {
    const profile = await loadProfile('pinn', assetsPath)

    expect(profile.name).toBe('pinn')
    expect(profile.assets.skills).toContain('implement-pde-residual')
  })

  it('fails clearly for an unknown profile', async () => {
    await expect(loadProfile('missing', assetsPath)).rejects.toThrow(
      'Unknown profile "missing"',
    )
  })

  it('rejects profile names that could escape the assets directory', async () => {
    await expect(loadProfile('../core', assetsPath)).rejects.toThrow(
      'Invalid profile name',
    )
  })

  it('includes core and de-duplicates assets', async () => {
    const selection = await resolveProfiles(['pinn'], assetsPath)

    expect(selection.profiles.map(({ name }) => name)).toEqual(['core', 'pinn'])
    expect(new Set(selection.assets.rules).size).toBe(
      selection.assets.rules.length,
    )
  })
})
