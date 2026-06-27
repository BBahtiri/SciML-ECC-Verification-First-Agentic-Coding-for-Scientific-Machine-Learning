# PyTorch and JAX Autodiff

- Differentiate with respect to the original coordinate variable used to produce the model output.
- Do not detach, convert to NumPy, reconstruct, or mutate traced tensors before required derivatives are complete.
- Make coordinate axes and output channels explicit when selecting derivative components.
- For higher derivatives, preserve the graph intentionally and release it when no longer needed.
- Treat unused gradients as an error unless the mathematical reason is documented.
- Keep model parameters, inputs, constants, and targets on compatible dtype and device.
- Avoid mixed precision for high-order derivatives until accuracy and stability are verified against full precision.
- In JAX, avoid data-dependent Python control flow inside transformed functions and make static arguments deliberate.
- In PyTorch closures, clear gradients and recompute the same deterministic objective.
- Compare representative first and higher derivatives against analytical or finite-difference values.
- Test batched and single-sample shapes to expose silent broadcasting.
- Fail on non-finite fields, derivatives, residuals, losses, and parameter gradients.
