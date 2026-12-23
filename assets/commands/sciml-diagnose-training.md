# `/sciml:diagnose-training`

Compatibility workflow for the canonical `diagnose-training-collapse` skill.

Reproduce the failure with a fixed seed, test the residual on a known field, log what the skill asks for from step 0 on, and run its `triage.py`. Return the finding, one change with its expected signal, the observed signal, and the causes that could not be excluded.
