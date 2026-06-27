# Scientific Python

- Separate data, physics, models, losses, training, evaluation, plotting, and configuration when their responsibilities differ.
- Keep mathematical kernels callable and testable without starting training.
- Use type hints where they clarify array/tensor shapes and public interfaces.
- Avoid import-time execution, hidden global state, mutable default arguments, and hardcoded absolute paths.
- Pass configuration and random generators explicitly at system boundaries.
- Record and control seeds for Python, NumPy, and the active ML framework.
- Make dtype and device transitions explicit; do not rely on implicit defaults in numerical kernels.
- Check shapes before operations where broadcasting could silently change semantics.
- Store run outputs under configurable paths and never write into package source directories.
- Keep plotting and report generation outside optimization logic.
- Test equation utilities, transforms, metrics, and data splits independently.
- Preserve dependency locks or environment exports sufficient to recreate a run.
