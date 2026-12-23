# Installation

The `sciml-ecc` command-line tool installs the skills into your repositories. It needs Node.js 20 or newer. Your own project can use Python, Julia, C++ or any ML framework.

## From Source

The package is not on npm yet, so build it from a clone:

```bash
git clone https://github.com/BBahtiri/physics-ai-skills.git
cd physics-ai-skills
npm install
npm pack
npm install --global ./sciml-ecc-0.3.0.tgz
sciml-ecc --version
```

`npm pack` builds the tool first, and installing the packed file gives you a real copy instead of a link into the clone.

To run it without a global installation, build it and call it by path:

```bash
npm run build
node /path/to/physics-ai-skills/dist/cli.js --help
```

## Windows PowerShell

PowerShell may block the launcher scripts that npm creates. Use the `.cmd` versions instead of changing the execution policy:

```powershell
git clone https://github.com/BBahtiri/physics-ai-skills.git
cd physics-ai-skills
npm.cmd install
npm.cmd pack
npm.cmd install --global .\sciml-ecc-0.3.0.tgz
sciml-ecc.cmd --version
```

## Choosing Agents

Pass `--harness` once for each coding agent you use:

```bash
sciml-ecc init --profile physics-ai-core --harness claude --harness codex --yes
```

The choices are `generic`, `claude`, `cursor`, `codex`, `continue`, `opencode`, `windsurf` and `gemini`. The generic files, `AGENTS.md` and `.sciml-ecc/`, are always installed. See [`harness-compatibility.md`](harness-compatibility.md) for what each one adds.
