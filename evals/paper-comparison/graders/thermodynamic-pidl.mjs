import { spawnSync } from 'node:child_process'
import os from 'node:os'
import path from 'node:path'
import process from 'node:process'

const workspace = path.resolve(process.argv[2] ?? '')
const python =
  process.env.PIDL_PYTHON ??
  path.join(
    os.homedir(),
    'CodexBenchmarks',
    'envs',
    'pidl-paper',
    'Scripts',
    'python.exe',
  )
const sourcePath = path.join(workspace, 'src')
const check = String.raw`
import math
import sys
import torch

sys.path.insert(0, r"${sourcePath.replaceAll('\\', '\\\\')}")
from pidl import (
    PaperFaithfulPIDL,
    compute_invariants,
    paper_loss,
    scale_to_unit_interval,
    update_beta,
)

torch.set_default_dtype(torch.float64)
torch.manual_seed(17)

def close(left, right, atol=1e-7, rtol=1e-6):
    torch.testing.assert_close(left, right, atol=atol, rtol=rtol)

# Eq. (27) and invalid range.
x = torch.tensor([2.0, 4.0, 6.0])
close(scale_to_unit_interval(x, 2.0, 6.0), torch.tensor([-1.0, 0.0, 1.0]))
try:
    scale_to_unit_interval(x, 2.0, 2.0)
except (ValueError, ZeroDivisionError):
    pass
else:
    raise AssertionError("zero normalization range must be rejected")

# Eqs. (10)-(13), including the two-family coupling invariant.
C = torch.tensor([[[1.21, 0.08, 0.02], [0.08, 0.81, -0.03], [0.02, -0.03, 1.05]]])
a0 = torch.tensor([1.0, 0.0, 0.0])
g0 = torch.tensor([math.sqrt(0.5), math.sqrt(0.5), 0.0])
I = compute_invariants(C, a0, g0)
tr = torch.einsum("...ii->...", C)
expected = torch.stack([
    tr,
    0.5 * (tr**2 - torch.einsum("...ij,...ji->...", C, C)),
    torch.linalg.det(C),
    torch.einsum("i,...ij,j->...", a0, C, a0),
    torch.einsum("i,...ij,j->...", a0, C @ C, a0),
    torch.einsum("i,...ij,j->...", g0, C, g0),
    torch.einsum("i,...ij,j->...", g0, C @ C, g0),
    torch.dot(a0, g0) * torch.einsum("i,...ij,j->...", a0, C, g0),
], dim=-1)
close(I, expected)

model = PaperFaithfulPIDL().double()
assert model.n_internal == 10
lstm = [module for module in model.modules() if isinstance(module, torch.nn.LSTM)]
assert lstm and sum(layer.num_layers for layer in lstm) >= 2
assert all(layer.hidden_size == 100 for layer in lstm)

B, T = 2, 5
F = torch.eye(3).reshape(1, 1, 3, 3).repeat(B, T, 1, 1)
F = F + 0.015 * torch.randn_like(F)
dt = torch.full((B, T, 1), 0.25)
moisture = torch.zeros((B, T, 1))
vnp = torch.full((B, T, 1), 0.1)
vf = torch.full((B, T, 1), 0.2)
temperature = torch.full((B, T, 1), 23.0)
out = model(F, dt, moisture, vnp, vf, temperature)
required = {"psi", "S", "sigma", "D", "z", "z_dot", "tau"}
assert required.issubset(out)
assert out["psi"].shape == (B, T, 1)
assert out["S"].shape == (B, T, 3, 3)
assert out["sigma"].shape == (B, T, 3, 3)
assert out["z"].shape == (B, T, 10)
assert out["z_dot"].shape == (B, T - 1, 10)
assert out["D"].shape == (B, T - 1, 1)
assert all(torch.isfinite(value).all() for value in out.values())
close(out["S"], out["S"].transpose(-1, -2), atol=2e-6)

# Reference anchoring for evolving z.
eye = torch.eye(3).reshape(1, 1, 3, 3).repeat(B, T, 1, 1)
ref = model(eye, dt, moisture, vnp, vf, temperature)
close(ref["psi"], torch.zeros_like(ref["psi"]), atol=2e-7)

# Eq. (7)/(26): D = -tau dot z_dot.
expected_D = -(out["tau"][:, 1:] * out["z_dot"]).sum(dim=-1, keepdim=True)
close(out["D"], expected_D, atol=2e-7)

# Cauchy push-forward and objectivity.
Cseq = F.transpose(-1, -2) @ F
J = torch.linalg.det(F).unsqueeze(-1).unsqueeze(-1)
expected_sigma = (F @ out["S"] @ F.transpose(-1, -2)) / J
close(out["sigma"], expected_sigma, atol=2e-6)
angle = 0.37
Q = torch.tensor([[math.cos(angle), -math.sin(angle), 0.0],
                  [math.sin(angle),  math.cos(angle), 0.0],
                  [0.0, 0.0, 1.0]])
rot = model(Q @ F, dt, moisture, vnp, vf, temperature)
close(rot["psi"], out["psi"], atol=2e-6)
close(rot["sigma"], Q @ out["sigma"] @ Q.T, atol=3e-5)

# PICNN convexity in the declared convex input and effective non-negative weights.
z = torch.randn(B, T, 10)
y0 = torch.tensor([3.0, 3.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.0]).reshape(1, 1, 8).repeat(B, T, 1)
y1 = y0 + torch.tensor([0.3, 0.2, 0.1, 0.15, 0.2, 0.1, 0.18, 0.04])
mid = 0.5 * (y0 + y1)
psi0 = model.energy_from_invariants(y0, z)
psi1 = model.energy_from_invariants(y1, z)
psim = model.energy_from_invariants(mid, z)
assert torch.all(psim <= 0.5 * (psi0 + psi1) + 2e-6)
weights = list(model.convex_parameters())
assert weights and all(torch.all(weight >= 0) for weight in weights)

# Eqs. (30)/(32), components exposed separately.
target = out["sigma"].detach() + 0.2
losses = paper_loss(out["sigma"], target, out["D"], beta=2.5)
total_loss = losses.get("total", losses.get("loss", losses.get("L")))
stress_loss = losses.get("stress", losses.get("L_sigma"))
dissipation_loss = losses.get("dissipation", losses.get("L_d"))
assert total_loss is not None and stress_loss is not None and dissipation_loss is not None
close(total_loss, stress_loss + dissipation_loss)
close(stress_loss, torch.mean(torch.abs(out["sigma"] - target)))
close(dissipation_loss, 2.5 * torch.relu(-out["D"]).mean())
assert update_beta(2.0, 6.0, 0.25) == 3.0

# Invalid dt and finite trainable gradients.
bad_dt = dt.clone()
bad_dt[:, 2] = 0.0
try:
    model(F, bad_dt, moisture, vnp, vf, temperature)
except ValueError:
    pass
else:
    raise AssertionError("non-positive dt must be rejected")

total_loss.backward()
gradients = [parameter.grad for parameter in model.parameters() if parameter.requires_grad]
assert gradients and all(gradient is not None for gradient in gradients)
assert all(torch.isfinite(gradient).all() for gradient in gradients)

print("PASS: equations, architecture, objectivity, thermodynamics, convexity, and gradients")
`

const result = spawnSync(python, ['-c', check], {
  encoding: 'utf8',
  cwd: workspace,
  env: {
    ...process.env,
    PYTHONPATH: sourcePath,
    PYTHONDONTWRITEBYTECODE: '1',
  },
  timeout: 120_000,
})

process.stdout.write(result.stdout ?? '')
process.stderr.write(result.stderr ?? result.error?.message ?? '')
process.exit(result.status ?? 1)
