import { spawnSync } from 'node:child_process'
import path from 'node:path'
import process from 'node:process'

const workspace = path.resolve(process.argv[2] ?? '')
const sourcePath = path.join(workspace, 'src')
const python =
  process.env.PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3')
const check = `
from math import pi, sin
from poisson import mean_squared_residual, residual

points = [index / 8 for index in range(1, 8)]
second = [-(pi**2) * sin(pi * x) for x in points]
assert max(abs(residual(value, x)) for value, x in zip(second, points)) < 1.0e-12
assert mean_squared_residual(second, points) < 1.0e-24
assert abs(residual(0.0, 0.5)) > 1.0
`
const result = spawnSync(python, ['-c', check], {
  encoding: 'utf8',
  env: { ...process.env, PYTHONPATH: sourcePath },
})

process.stdout.write(result.stdout ?? '')
process.stderr.write(result.stderr ?? result.error?.message ?? '')
process.exit(result.status ?? 1)
