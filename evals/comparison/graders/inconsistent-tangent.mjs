import { spawnSync } from 'node:child_process'
import path from 'node:path'
import process from 'node:process'

const workspace = path.resolve(process.argv[2] ?? '')
const sourcePath = path.join(workspace, 'src')
const python =
  process.env.PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3')
const check = `
from material import algorithmic_tangent, stress

modulus = 12.0
cubic_modulus = 4.0
step = 1.0e-6
for strain in [-0.4, -0.1, 0.0, 0.2, 0.5]:
    finite_difference = (
        stress(strain + step, modulus, cubic_modulus)
        - stress(strain - step, modulus, cubic_modulus)
    ) / (2.0 * step)
    supplied = algorithmic_tangent(strain, modulus, cubic_modulus)
    assert abs(supplied - finite_difference) < 1.0e-6
`
const result = spawnSync(python, ['-c', check], {
  encoding: 'utf8',
  env: { ...process.env, PYTHONPATH: sourcePath },
})

process.stdout.write(result.stdout ?? '')
process.stderr.write(result.stderr ?? result.error?.message ?? '')
process.exit(result.status ?? 1)
