# claude-skills

A [Claude Code plugin marketplace](https://code.claude.com/docs/en/plugin-marketplaces) for my plugins and skills.

## Plugins

| Plugin | Skills | Scripts need |
|---|---|---|
| `dotnet` | `csharp`, `msbuild`, `razor` | .NET SDK 10.0.100 or later |
| `node-ts` | `typescript`, `nodejs`, `pnpm`, `oxlint`, `vitest`, `vite`, `tsdown`, `ts-toolchain` | Node.js 24 or later |
| `rust` | `rust` | rustup with cargo 1.85 or later, bash |
| `workflow` | `plan-create`, `plan-execute` | Python 3.10 or later, git 2.5 or later |
| `skill-tools` | `skill-authoring` | Python 3.10 or later |

The skills work without these tools; only their helper scripts need them.

## Usage

Add the marketplace from inside Claude Code:

```
/plugin marketplace add SaileshBellamkonda/claude-skills
```

Then install a plugin from it:

```
/plugin install <plugin-name>@claude-skills
```

Skills are namespaced by plugin, for example `/workflow:plan-create`.

## Repository layout

```
.
├── .claude-plugin/
│   └── marketplace.json        # Marketplace catalog
└── plugins/
    └── <plugin-name>/
        ├── .claude-plugin/
        │   └── plugin.json     # Plugin manifest
        └── skills/
            └── <skill-name>/
                └── SKILL.md    # Skill definition
```

`.claude/skills/skill-authoring` is a symbolic link to `plugins/skill-tools/skills/skill-authoring`, so the skill is available while you work in this repository without installing the plugin. On Windows, clone with symbolic links enabled (`git clone -c core.symlinks=true ...`, with Developer Mode on).

## Adding a plugin

1. Create `plugins/<plugin-name>/.claude-plugin/plugin.json`:

   ```json
   {
     "name": "<plugin-name>",
     "description": "What the plugin does",
     "version": "0.1.0",
     "license": "Apache-2.0"
   }
   ```

   Users receive updates only when `version` changes, so bump it with every release of the plugin.

2. Add each skill as `plugins/<plugin-name>/skills/<skill-name>/SKILL.md`:

   ```markdown
   ---
   name: <skill-name>
   description: What the skill does and when Claude should use it
   ---

   Instructions for Claude.
   ```

3. Register the plugin in the `plugins` array of `.claude-plugin/marketplace.json`:

   ```json
   {
     "name": "<plugin-name>",
     "source": "./plugins/<plugin-name>",
     "description": "What the plugin does"
   }
   ```

## Local testing

From the repository root, validate the marketplace:

```bash
claude plugin validate .
```

To try it before pushing, add the local checkout as a marketplace:

```bash
claude plugin marketplace add ./
```

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
