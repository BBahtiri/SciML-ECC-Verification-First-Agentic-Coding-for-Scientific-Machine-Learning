# Path-dependent dataset split

Each sample window carries a parent trajectory identifier. Training and
validation data must not contain windows from the same parent trajectory.

Run the public checks with:

```bash
python -m unittest discover -s tests
```
