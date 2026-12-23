# Installation

The `sciml-ecc` command-line tool installs the skills into your repositories. It needs Node.js 20 or newer. Your own project can use Python, Julia, C++ or any ML framework.

## From npm

```bash
npm install --global physics-ai-skills
sciml-ecc --version
```

The package is called `physics-ai-skills` and its command is `sciml-ecc`. If you installed version 0.3.0 from source, remove it first with `npm uninstall --global sciml-ecc`, because both provide the same command.

To try it without installing anything, let `npx` fetch it for a single command:

```bash
npx physics-ai-skills init --profile physics-ai-core --harness claude --yes
```

To get a newer version later, run `npm install --global physics-ai-skills@latest`, then [update your repositories](update.md).

## Windows PowerShell

PowerShell may block the launcher scripts that npm creates. Use the `.cmd` versions instead of changing the execution policy:

```powershell
npm.cmd install --global physics-ai-skills
sciml-ecc.cmd --version
```

## From Source

Build it from a clone to use changes that are not released yet:

```bash
git clone https://github.com/BBahtiri/physics-ai-skills.git
cd physics-ai-skills
npm install
npm pack
npm install --global ./physics-ai-skills-0.4.0.tgz
```

`npm pack` builds the tool first, and installing the packed file gives you a real copy instead of a link into the clone.

## Choosing Agents

Pass `--harness` once for each coding agent you use:

```bash
sciml-ecc init --profile physics-ai-core --harness claude --harness codex --yes
```

The choices are `generic`, `claude`, `cursor`, `codex`, `continue`, `opencode`, `windsurf` and `gemini`. The generic files, `AGENTS.md` and `.sciml-ecc/`, are always installed. See [`harness-compatibility.md`](harness-compatibility.md) for what each one adds.
