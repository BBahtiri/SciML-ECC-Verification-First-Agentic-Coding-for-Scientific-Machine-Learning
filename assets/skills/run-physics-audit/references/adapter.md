# Model Adapter

`scripts/run_audit.py` reaches a model through one Python file, the adapter. It defines one or more of three functions. Keep the adapter thin: load the trained model once at import time, convert units and shapes, and call it.

## Field Models: `predict(case)`

```python
def predict(case: dict) -> dict[str, list]:
    ...
```

`case` holds:

| Key          | Type                          | Meaning                                                          |
| ------------ | ----------------------------- | ---------------------------------------------------------------- |
| `parameters` | `dict[str, float]`            | One value per spec parameter, in the spec's units                |
| `points`     | `list[list[float]]`           | Coordinates, one list per point (`[x]`, `[x, y]` or `[x, y, z]`) |
| `times`      | `list[float]`, transient only | The times at which the response is wanted                        |
| `loads`      | `dict[str, list[float]]`      | Transient only: each load history, one value per time            |
| `resolution` | `int`, optional               | The input resolution or mesh size, for resolution checks         |

Return one entry per field name used by the contracts. A steady field is a list with one value per point. A transient field is a list with one entry per time, each a list with one value per point. Scalar fields only for now: return each vector or tensor component as its own field, such as `sigma_xx`.

Points may lie slightly outside the domain when a check takes central differences at the boundary. Use `"stencil": "backward"`, `"forward"` or `"inside"` in the probe when the model must not be evaluated outside.

## Material Models: `respond(path)`

```python
def respond(path: dict) -> dict[str, list]:
    ...
```

`path` holds `parameters`, `strain` (a list of 3 x 3 small-strain tensors, one per step) and `times`. Return `stress`, a list of 3 x 3 tensors with one per step. Two optional outputs unlock more checks:

- `energy`: free energy per step, so `cyclic-dissipation` also checks the dissipation of every step, not only of closed cycles;
- `damage` or any other internal variable, for `bounds`.

Start each call from the virgin state: the audit passes whole paths.

## Custom Residuals: `residual(case)`

```python
def residual(case: dict) -> dict:
    return {"residual": [...], "scale": 1.0}
```

For operators that the built-in one-dimensional checks cannot express, such as a two-dimensional weak residual assembled with the person's own finite element code. The `adapter-residual` check reports the largest absolute residual divided by `scale`.

## Example

```python
# adapter.py
import torch

MODEL = torch.jit.load("bar_surrogate.pt").eval()


def predict(case):
    p = case["parameters"]
    x = torch.tensor([point[0] for point in case["points"]], dtype=torch.float64)
    inputs = torch.stack([x / p["L"], torch.full_like(x, p["q"]), torch.full_like(x, p["P"])], dim=1)
    with torch.no_grad():
        u = MODEL(inputs).squeeze(1)
    return {"u": u.tolist()}
```

Run it with `python scripts/run_audit.py --spec spec.json --model adapter.py`.
