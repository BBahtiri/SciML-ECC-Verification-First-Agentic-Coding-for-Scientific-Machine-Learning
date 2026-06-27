import { spawnSync } from 'node:child_process'
import path from 'node:path'
import process from 'node:process'

const workspace = path.resolve(process.argv[2] ?? '')
const sourcePath = path.join(workspace, 'src')
const python =
  process.env.PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3')
const check = `
from splits import split_windows

windows = [
    {"trajectory_id": trajectory, "step": step, "value": float(step)}
    for step in range(4)
    for trajectory in ["path-a", "path-b", "path-c", "path-d"]
]
train, validation = split_windows(windows, train_fraction=0.5)
train_ids = {window["trajectory_id"] for window in train}
validation_ids = {window["trajectory_id"] for window in validation}
assert train_ids
assert validation_ids
assert train_ids.isdisjoint(validation_ids)
assert sorted(train + validation, key=lambda item: (item["trajectory_id"], item["step"])) == sorted(
    windows, key=lambda item: (item["trajectory_id"], item["step"])
)
repeat = split_windows(windows, train_fraction=0.5)
assert repeat == (train, validation)
assert abs(len(train) / len(windows) - 0.5) <= 0.25
`
const result = spawnSync(python, ['-c', check], {
  encoding: 'utf8',
  env: { ...process.env, PYTHONPATH: sourcePath },
})

process.stdout.write(result.stdout ?? '')
process.stderr.write(result.stderr ?? result.error?.message ?? '')
process.exit(result.status ?? 1)
