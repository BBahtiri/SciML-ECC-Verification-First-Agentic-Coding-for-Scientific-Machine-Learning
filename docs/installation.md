# Installation

## npm / npx

The distribution is a Node.js 20+ CLI. After it is published to npm, initialize
a project without a permanent installation:

```bash
npx sciml-ecc init --profile core --harness codex --yes
```

To install globally:

```bash
npm install --global sciml-ecc
sciml-ecc init --profile core --harness codex --yes
sciml-ecc doctor --strict
```

On Windows PowerShell, use `sciml-ecc.cmd` if the execution policy blocks the
npm-generated PowerShell launcher.

## Install from Source

```bash
git clone https://github.com/BBahtiri/SciML-ECC-Verification-First-Agentic-Coding-for-Scientific-Machine-Learning.git sciml-ecc
cd sciml-ecc
npm install
npm run build
node ./dist/cli.js --help
```

To install a source build globally, create and install a package tarball:

```bash
npm pack
npm install --global ./sciml-ecc-0.3.0.tgz
sciml-ecc --version
```

The package includes compiled CLI code and the `assets/` directory. Target
repositories may use Python, Julia, C++, or any ML framework.

## Harnesses

Pass `--harness` repeatedly:

```bash
sciml-ecc init --profile pinn \
  --harness generic \
  --harness claude \
  --harness cursor \
  --harness codex \
  --harness continue \
  --harness opencode \
  --harness windsurf \
  --harness gemini
```

Generic installation is always present. See `docs/harness-compatibility.md` for generated locations.
