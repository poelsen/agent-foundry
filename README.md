# Agent Foundry

> **Beta.** Under active development. The current rule set is most mature for **Python** and **PySide6/Qt** projects.

A framework for configuring **coding-agent CLIs** across different project types and programming languages. It provides modular rules, specialized agents, reusable skills, tool hooks, slash commands, and MCP servers — selected per-project based on what you're building, and deployed into each target CLI's native layout.

**Multi-CLI by design.** Artifacts are split by portability:

- **`common/`** — cross-CLI content (coding-standard rules, MCP servers).
- **`cli/<name>/`** — CLI-specific artifacts (e.g. Claude Code's subagents, skills, slash-commands, hooks).

A per-CLI **adapter** renders the selected artifacts into that CLI's conventions. Supported targets today:

| Target | Reads | Gets |
|--------|-------|------|
| **[Claude Code](https://docs.anthropic.com/en/docs/claude-code)** (`claude`) | `AGENTS.md`, `.claude/` | full fidelity — rules, agents, skills, hooks, settings, MCP |
| **[GitHub Copilot CLI](https://github.com/github/copilot-cli)** (`copilot`) | `AGENTS.md`, `.mcp.json`, `.agents/skills/` | coding-standard rules (embedded in the cross-tool [`AGENTS.md`](https://agents.md)), MCP servers (workspace `.mcp.json`), and portable skills as native `SKILL.md` skills |
| **[OpenAI Codex CLI](https://github.com/openai/codex)** (`codex`) | `AGENTS.md`, `.agents/skills/`, `.codex/` | coding-standard rules (`AGENTS.md`), portable skills, subagents as `.codex/agents/*.toml`, MCP servers in `.codex/config.toml`, formatter hooks in `.codex/hooks.json` |
| **[Google Antigravity CLI](https://antigravity.google)** (`agy`) | `AGENTS.md`, `.agents/` | coding-standard rules (`AGENTS.md`, overflow rules in `.agents/rules/` load natively), portable skills and commands in `.agents/skills/`, subagents as `.agents/agents/*.md`, MCP servers in `.agents/mcp_config.json`, formatter hooks in `.agents/hooks.json` |

Pick targets with `--clis claude,copilot,codex,agy` (or the interactive menu, which comes first so later menus only offer what the chosen CLIs can use). Selected items a CLI can't consume (Copilot has no subagent/hook equivalent; Claude-only skills and rules) are listed in a "Not deployed" report at the end of the run, never silently dropped.

**Shared outputs.** Files that several CLIs read — `AGENTS.md`, `.agents/skills/`, `.mcp.json` — are written once per run for all selected targets, not once per adapter:

- **`AGENTS.md`** is every CLI's instructions file, Claude Code's included — see [AGENTS.md Convention](#agentsmd-convention). It gets a marker-wrapped block with the portable coding-standard rules that apply to every task. Rules for specific files (language rules and the templates tied to a file type) are scoped instead; see [Scoped rules](#scoped-rules). The Claude-only `agents.md` rule goes to `.claude/rules/`, which Claude Code loads alongside `AGENTS.md`. The block is capped at 20 KB because other CLIs silently truncate large instruction files (Antigravity at 24,000 bytes per file, Codex at 32 KiB in total). Rules that don't fit go to `.agents/rules/foundry-<rule>.md` — with Antigravity `trigger:` frontmatter, so Antigravity loads them natively — and `AGENTS.md` points to them.
- **`.agents/skills/`** is the cross-vendor skill root (Copilot CLI, Codex and Antigravity all load it). Only portable skills go there — megamind ×4, `clickhouse-io`, `sql-lean`, `gui-threading`, `python-qt-gui`, `writer`, `humanizer`, `update-foundry`, the cross-model CLI references `copilot-cli`, `codex-cli`, `agy-cli`, and `delegate` (see [Delegation](#delegation)). Deploying adapts them without touching the Claude sources: Claude-only frontmatter (`model`, `allowed-tools`) is dropped, `.claude/skills/` paths and `Skill(x)` calls are rewritten, and a `SKILL.md` over 8 KB (Codex's limit for an explicitly invoked skill) becomes a short pointer to the unchanged text in `SKILL.full.md`. Skills tied to Claude-only state — `private-*` (private sources), `review-process` (Claude reviewer agents) — stay Claude Code-only.
- `.agents/` is shared with other tools, so every file the foundry writes there carries an ownership marker and updates only ever prune marked content.

**Codex specifics.** Codex reads `AGENTS.md` and `.agents/skills/` in any project, but everything under `.codex/` (agents, MCP servers, hooks) only once the project is trusted — setup prints how to trust it (`codex` → accept the prompt, or `[projects."<path>"] trust_level = "trusted"` in `~/.codex/config.toml`). Hooks additionally stay inert until you approve each one in Codex's `/hooks`. The foundry only rewrites its own marked block in `.codex/config.toml`, its own agent files and its own hook group, so project settings in those files survive updates.

**Antigravity specifics.** Antigravity loads a workspace's `.agents/` customizations only once the folder is trusted (run `agy` there once and accept; setup reminds you until it is). Hooks run as the `agent-foundry` entry of `.agents/hooks.json` (set `"enabled": false` there to turn them off — updates keep it); other named hooks are left alone. MCP servers follow the same ownership rule as `.mcp.json` (see Upgrading below).

## Bootstrap

Requires Python 3.11+. No external dependencies.

### Option A: Download a release

Download the latest tarball from the [Releases page](https://github.com/poelsen/agent-foundry/releases) and extract it:

```bash
tar xzf agent-foundry-*.tar.gz
cd agent-foundry-*
python3 tools/setup.py init /path/to/your/project
```

### Option B: Clone the repo

```bash
git clone https://github.com/poelsen/agent-foundry.git
cd agent-foundry
python3 tools/setup.py init /path/to/your/project
```

### What `setup.py init` does

1. Scans your project for languages (file extensions, config files like `pyproject.toml`, `package.json`, `Cargo.toml`)
2. Presents interactive toggle menus for each component category:
   - **Target CLI(s)** — which coding-agent CLIs to deploy for (Claude Code, Copilot CLI, Codex CLI, Antigravity CLI)
   - **Base rules** — coding style, security, testing, git workflow, etc.
   - **Modular rules** — language tooling, project templates, platform, security
   - **Hooks** — language-specific formatters and type checkers
   - **Agents** — specialized sub-agents matched to your languages
   - **Skills** — domain knowledge modules
   - **Plugins** — LSP servers
3. Hands the selections to each chosen CLI's adapter, which deploys them into that CLI's layout (`.claude/` for Claude Code, `AGENTS.md` for Copilot, …)
4. Saves selections — including the chosen `clis` — to `.claude/setup-manifest.json` for future updates

Non-interactive: `python3 tools/setup.py init /path/to/project --non-interactive --clis claude,copilot,codex,agy`

## Updating

From any configured project, run the `update-foundry` skill from any target CLI — `/update-foundry` in Claude Code, Copilot CLI and Antigravity, `$update-foundry` in Codex:

```
/update-foundry                # Check for new release, download, and apply
/update-foundry --check        # Just check if an update is available
/update-foundry --interactive  # Full interactive menu to add/change selections
```

`/update-foundry` checks the GitHub releases API, downloads the latest tarball to **`<project>/.foundry/foundry.tar.gz`**, refreshes the sibling `setup.py`, and runs it non-interactively using the saved manifest. Works the same regardless of how you bootstrapped.

### Where foundry lives after install

Every project gets a self-contained payload at:

```
<project>/.foundry/                  # gitignored
├── setup.py                         # extracted from the tarball below
└── foundry.tar.gz                   # the pinned release
```

That's all. Nothing under `.claude/` belongs to foundry's machinery — `.claude/` only contains the artifacts foundry installed for *this project* (commands, skills, agents, rules, hooks). When `setup.py` runs, it detects the sibling tarball, extracts it to a tempdir for the duration of the run, and wipes the tempdir on exit — so Claude never trips over a duplicate copy of the foundry tree while traversing your project.

**Why per-project?** Different projects can be on different foundry versions, and `setup.py` is always matched to the tarball next to it. No user-level cache, no symlinks — one self-contained payload per project. The original bootstrap tarball you downloaded can be deleted as soon as the first install completes; `.foundry/` carries forward.

On every `/update-foundry`, the tarball is replaced atomically (staged as `.foundry/foundry.tar.gz.new`, swapped via `mv` only after a successful setup run; rolled back on failure).

### Manual re-init

To re-run setup.py manually (e.g. to toggle new skill groups, register a private source, or reconfigure):

```bash
python3 <project>/.foundry/setup.py init <project>
```

The post-init summary prints this exact command so you can copy-paste it from your terminal.

For batch updates across all known projects:

```bash
python3 <project>/.foundry/setup.py update-all
```

## AGENTS.md Convention

`AGENTS.md` is the one instructions file for every target CLI. Claude Code reads it too (since v2.1.277), but **only while no `CLAUDE.md` exists** in the project or any directory above it — so the foundry doesn't write a `CLAUDE.md`, and moves an existing one into `AGENTS.md`.

### The agent-foundry block

`AGENTS.md` holds your project's own instructions plus a block wrapped in marker comments (`<!-- agent-foundry -->` ... `<!-- /agent-foundry -->`) that setup rewrites on every run:
- Environment commands for detected languages (setup, test)
- Pointers to `docs/`
- The coding-standard rules that apply to every task, inlined (up to 20 KB; the rest go to `.agents/rules/` as pointers)
- Pointers to the scoped rules, when a CLI other than Claude Code is a target

Everything outside the block is yours and is never touched. For a new project, setup creates `AGENTS.md` with just a title and the block.

### Scoped rules

A rule about one kind of file loads only when such a file is in play, so it costs nothing in a session that never touches one. Scoped today: every language rule (by its file extensions and config files) and the Embedded C, Embedded DSP, Desktop GUI Qt and React App templates. Rules about the kind of project, the platform or the security level have no file pattern and stay in the block.

| Target | Where a scoped rule goes | How it loads |
|--------|--------------------------|--------------|
| Claude Code | `.claude/rules/<rule>.md` with `paths` | by itself, once Claude works on a matching file |
| Antigravity | `.agents/rules/foundry-<rule>.md` with `trigger: glob` | natively, plus the pointer in `AGENTS.md` |
| Codex, Copilot CLI | the same `.agents/rules/` file | through the pointer in `AGENTS.md`: the model reads the file before working on matching files |

The `.agents/rules/` files and the pointers are written only when a CLI other than Claude Code is a target.

### What each CLI loads

Observed with marker tokens in a throwaway project (Claude Code 2.1.322, Copilot CLI 1.0.93, Codex 0.161.0, Antigravity CLI 1.3.1), each tool run non-interactively:

| File | Claude Code | Copilot CLI | Codex | Antigravity |
|------|-------------|-------------|-------|-------------|
| `AGENTS.md` | yes, while no `CLAUDE.md` exists | yes | yes | yes |
| `CLAUDE.md` | yes, and then `AGENTS.md` is skipped | not tested | no | not tested |
| `@path` import inside `AGENTS.md` | expanded | expanded | not expanded | not expanded |
| `@[label](path)` import inside `AGENTS.md` | not expanded | not expanded | not expanded | expanded |
| `.claude/rules/*.md`, no `paths` | at startup | at startup | no | no |
| `.claude/rules/*.md` with `paths` | once a matching file is read | no | no | no |
| `.agents/rules/*.md`, `trigger: always_on` | no | no | no | at startup |
| `.agents/rules/*.md`, `trigger: glob` | no | no | no | not after reading or editing a matching file |
| `.claude/skills/` | yes | yes | no | no |
| `.agents/skills/` | no | yes; wins over a same-named skill in `.claude/skills/` | yes | yes |
| Hooks in `.claude/settings.json` | run | did not run | no | no |

Two consequences. Copilot CLI reads `.claude/rules/` files that have no `paths`, so the Claude-only `agents.md` rule reaches it as well. And Antigravity's glob-triggered rules did not load in a one-shot run, so the pointers in `AGENTS.md` are what make a scoped rule reachable there, as in Codex and Copilot.

### Moving off CLAUDE.md

| Existing file | What setup does |
|---------------|-----------------|
| `CLAUDE.md` with the foundry header (current `<!-- agent-foundry -->` or legacy `<!-- claude-foundry -->` markers) | Moves your content (everything outside the header) into `AGENTS.md`, above the foundry block, and deletes `CLAUDE.md` |
| `CLAUDE.md` without the marker | Interactive: asks to **Move** it into `AGENTS.md` or **Quit**. Non-interactive: skips the project, unless `--force` (asks for confirmation, then moves it) |
| Empty `CLAUDE.md` | Deletes it |
| `AGENTS.md` and `CLAUDE.md` linked to each other | Keeps the content as a real `AGENTS.md` and drops the `CLAUDE.md` name |

Portable rules an older foundry deployed to `.claude/rules/` are removed there, since Claude Code would otherwise load each rule twice (once from `AGENTS.md`, once from `.claude/rules/`). Setup warns if `.claude/CLAUDE.md`, `CLAUDE.local.md`, or a `CLAUDE.md` in a parent directory would still hide `AGENTS.md` from Claude Code, and if the installed Claude Code is older than 2.1.277.

### Best practices

- Keep your part of `AGENTS.md` short — project boundaries, conventions the rules don't cover
- Put detailed documentation in `docs/`; other CLIs truncate large instruction files

## Documentation Structure

Agent-foundry recommends a two-tier documentation approach:

| Location | Purpose | Maintained by |
|----------|---------|---------------|
| `AGENTS.md` | Project instructions, environment, coding standards | You + agent-foundry (its block auto-updated) |
| `docs/` | Detailed project documentation | You (manual) |

### AGENTS.md

Keep your part minimal. The agent-foundry block provides:
- Environment commands (setup, test)
- Pointers to `docs/`
- The coding standards

Don't put detailed documentation here — it gets out of sync and wastes context.

### docs/

Your detailed documentation:
- `docs/ARCHITECTURE.md` — design decisions, patterns, rationale
- `docs/DEVELOPMENT.md` — setup guide, workflow, conventions
- `docs/API.md` — detailed API documentation

If setup moved a long `CLAUDE.md` into `AGENTS.md`, move its detailed documentation on to `docs/`.

## What Gets Installed

Everything is copied into `<project>/.claude/`:

| Component | Source | What it does |
|-----------|--------|--------------|
| **Rules** | `common/rules/` + `common/rule-library/` | Markdown files that instruct the agent on coding standards, security, git workflow, testing methodology (cross-CLI) |
| **Agents** | `cli/claude/agents/` | Specialized sub-agents for code review, security analysis, E2E tests and dead-code cleanup (Claude Code) |
| **Skills** | `cli/claude/skills/` | Domain knowledge modules (megamind reasoning, lean database access, writing pipeline with voice presets, GUI threading, ClickHouse) |
| **Hooks** | `cli/claude/hooks/library/` | Shell scripts that run before/after Claude Code tool calls (formatters, type checkers) |
| **MCP servers** | `common/mcp/` | Cross-vendor MCP configs (deployed to `.mcp.json`) |
| **Plugins** | configured in `settings.json` | LSP servers |
| **Copilot CLI** | `cli/claude/skills/copilot-cli/` | Thin reference skill for the local GitHub Copilot CLI — lets review-process run non-Claude models. See [Copilot CLI](#copilot-cli). |
| **Orchestration** | `cli/claude/skills/orchestrate/` | `/orchestrate` runs a larger job over a bounded set of subagents, with options for how many local and delegate agents run, the model, effort and unattended running. See [Orchestration](#orchestration). |
| **Database access** | `cli/claude/skills/sql-lean/` | `sql-lean` loads by itself when code that runs SQL is written or reviewed, and keeps that code cheap at full data size. See [Database access](#database-access). |
| **Delegation** | `cli/claude/skills/delegate/` | Any target CLI hands tasks to any other (Claude Code, Codex, Antigravity, Copilot) as managed jobs: own worktree, policy, audit log, review gate. See [Delegation](#delegation). |

## Rules

Rules are markdown files the agent loads as instructions. They shape how it writes code, handles errors, makes commits, and reviews changes. Rules for every task load at session start; rules for specific files load when such a file is in play (see [Scoped rules](#scoped-rules)).

**Base rules** (`common/rules/`) are recommended for all projects:

- `coding-style.md` — KISS/YAGNI/DRY, small functions, minimal diffs
- `git-workflow.md` — branch naming, commit message format, PR workflow
- `security.md` — mandatory security checks before commits
- `testing.md` — targeted test runs, what to write, coverage as a signal
- `architecture.md` — composition over inheritance, module boundaries
- `agents.md` — when and how to use specialized sub-agents; every agent gets every tool, limits go in the brief

**Modular rules** (`common/rule-library/`) are selected per-project:

| Category | Examples |
|----------|----------|
| `lang/` | Python, Node.js, Go, Rust, MATLAB |
| `templates/` | Embedded C, Embedded DSP, React App, REST API, Desktop GUI Qt, Library, Scripts, Data Pipeline, Monolith |
| `platform/` | GitHub (auto-detected) |
| `security/` | Sandbox, internal, enterprise |

## Agents

Agents are specialized sub-agents that Claude Code launches for specific tasks. During `setup.py init`, agents are selected based on your project's languages.

| Agent | Purpose | Languages |
|-------|---------|-----------|
| `code-reviewer-*` | Code quality, security, maintainability review | Python, TypeScript |
| `security-reviewer-*` | OWASP scanning, vulnerability detection | Python, TypeScript |
| `e2e-test-*` | End-to-end browser or GUI testing | Python (Playwright + pytest-qt), TypeScript (Playwright) |
| `refactor-cleaner-*` | Dead code removal, consolidation | Python, TypeScript |

## Hooks

Hooks are shell scripts the coding agent runs after each file edit. The same scripts serve Claude Code (`.claude/settings.json`), Codex (`.codex/hooks.json`) and Antigravity (`.agents/hooks.json`).

### What `setup.py` installs

Hooks are pre-selected by detected language; each script then acts only on its own file types, and only where the project has configured the tool:

| Hook script | Acts on | Runs only when the project has | Effect |
|-------------|---------|--------------------------------|--------|
| `ruff-format.sh` | `.py` | a `[format]` section in `ruff.toml`/`.ruff.toml`, `[tool.ruff.format]` in `pyproject.toml`, or a `ruff-format` pre-commit hook — and no black (`[tool.black]` or a black pre-commit hook) | Formats the edited file |
| `mypy-check.sh` | `.py` | `mypy.ini`, `.mypy.ini`, `[mypy]` in `setup.cfg` or `[tool.mypy]` in `pyproject.toml` | Reports type errors back to the agent |
| `prettier-format.sh` | `.ts`/`.tsx`/`.js`/`.jsx` | a `.prettierrc*`, `prettier.config.*` or `"prettier"` in `package.json` | Formats the edited file |
| `tsc-check.sh` | `.ts`/`.tsx` | `tsconfig.json` and a local `typescript` install (never downloaded) | Reports type errors for the edited file |
| `cargo-check.sh` | `.rs` | `Cargo.toml` | Reports `cargo check` errors |

Every Claude Code project also gets two output limits, whatever hooks are selected. They keep shell output from filling the context, which brings on compaction and loses detail sooner:

- `bashOutputMaxChars: 16000` in `.claude/settings.json`: a command's output beyond 16,000 characters is saved to a file, and Claude gets a 2 KB preview plus the path (Claude Code's default is 30,000). Nothing is lost; Claude greps or reads the file for the rest.
- `.claude/hooks/bash-output-guard.py`, a PreToolUse hook that blocks `cat` of files over 150 lines or 12 KB and points Claude to the Read tool with an offset and limit. Piped, redirected and heredoc uses of `cat` still work.

Other CLIs don't get these; they have no equivalent settings.

`.claude/settings.json` also empties `attribution` (`commit`, `pr`) and turns `sessionUrl` off, so Claude Code adds no AI attribution to commits or pull requests; the git-workflow rule asks the same of every other CLI.

**Your settings and the foundry's.** `.claude/settings.json` is a shared file. Setup merges into it and owns only `bashOutputMaxChars`, the `attribution` fields above, the hook entries that run its scripts, and the plugins it enabled. It also sets `worktree.baseRef` to `head` unless you set it yourself, so a worktree (and a subagent's worktree) starts from the branch you are on; Claude Code's default is the repository's default branch. Every other key (`permissions`, `env`, your own hooks and plugins) is yours and survives updates, so the file can be committed for the team. Personal overrides go in `.claude/settings.local.json`, which setup adds to `.gitignore`; Claude Code applies it over the shared file and combines list settings such as `permissions.allow` from both.

The config gate (searched from the edited file up to the repository root) keeps a project that lints with ruff, formats with black, or isn't formatted at all from getting whole-file ruff rewrites. Check hooks never block an edit: their errors reach Claude Code and Codex as additional context — labelled as tool output and capped at 8,000 characters (Antigravity has no such channel, so they go to its hook log). The scripts need `jq`; without it they print a warning and do nothing. On Windows, the Codex and Antigravity hooks need Git Bash's `bash` and `jq` on `PATH` (untested there so far). To turn hooks off, deselect them in `/update-foundry-interactive` — `settings.json` and `hooks.json` entries are regenerated on every update.

### Upgrading from earlier releases

- **Reviews no longer require a minimum number of findings.** `megamind-adversarial` used to insist on at least three weaknesses; a review that finds nothing material is now a valid result, as long as it lists what it checked. `review-process` gained a reviewer contract that every routed skill and agent follows (reviewers report without editing, severity set by impact, every reviewer finding mapped to the ledger), and it no longer pins model versions: it uses the session model and each cross-vendor CLI's default unless you name a model.
- **Every agent has every tool; `delegate` has no read-only mode.** `code-reviewer-*` gained the edit tools, and Codex and Antigravity agents are no longer sandboxed or given a reduced tool list: a reviewer reports and does not edit unless its brief says so, which lets it be resumed later to fix what it found. `delegate.py --mode` is gone — every job runs in its own worktree, a review is a task that says "report, do not edit" (add `--include-dirty` so it sees uncommitted work), and `run --job <job> --resume` continues it. A read-only job recorded by an earlier release can still be listed and discarded. `allow_write: false` in `.delegate/policy.json` now refuses every job.
- **Claude Code output limits.** `.claude/settings.json` now caps command output at 16,000 characters (longer output goes to a file with a preview) and blocks `cat` of large files; see [Hooks](#hooks).
- **Hooks now actually run.** Earlier releases wrote a `settings.json` matcher that never matched, so the selected hooks never fired; they now do, gated as above.
- **Copilot skills moved** from `.github/skills/` to the shared `.agents/skills/`; the foundry's four old `megamind-*` copies are removed (only when their `SKILL.md` names that skill).
- **New always-on skills** `codex-cli` and `agy-cli`; `review-process` may route its cross-vendor reviewer through them when those CLIs are installed.
- **`delegate` is now cross-CLI and always-on.** Any target CLI can delegate to any other through one Python runner, `delegate.py` (see [Delegation](#delegation)); the old bash scripts (`run.sh`, `launch.sh`, `worktree.sh`, `lib.sh`, `activate.sh`) and the optional-features menu are gone. Skills the foundry no longer ships aren't removed from existing projects — delete them from `.claude/skills/` by hand. A `.delegate/` line an older release added to `.gitignore` stops `.delegate/policy.json` from being committed; remove it if you want to share a policy.
- **Dropping a target** (e.g. `--clis claude` after `claude,codex`; the interactive menu asks first) removes the foundry's files for it — its agents, hooks and managed config — and the shared `AGENTS.md` block and `.agents/skills/` once no remaining target reads them. Only content the foundry can prove it wrote is removed: a foundry name plus its marker, and never anything through an `AGENTS.md` symlink. An unknown id in `--clis` is an error (exit 2) rather than a silent drop, and `setup.py init` exits 3 when it applies nothing by design (skipped, declined, cancelled) — `/update-foundry` then keeps the previous version.
- **MCP servers are reconciled, not just added.** The foundry records the entries it writes (manifest `deployed_mcp`; after an upgrade, the servers the old manifest selected). A recorded entry that is unchanged — apart from values you filled in, such as API keys, which are kept — is updated, and removed when you deselect it; an entry holding a filled-in key is never removed. Entries you configured yourself are never touched, even if they match the catalog — unless you select that server in the foundry, which adopts an identical entry. Codex keeps a deselected server whose key you filled in by moving it out of the foundry block. A project's own (even empty) `.mcp.json` is never deleted.
- **Codex and Antigravity** load `.codex/` / `.agents/` only in trusted projects; Codex hooks also need approval in `/hooks`.

## Skill Selection (groups, hidden skills, gating)

The skill menu in `setup.py init` presents related skills as **groups**, not individual toggles. Selecting a group toggles all its members together:

| Group | Members | Default |
|-------|---------|---------|
| **Megamind Reasoning** | `megamind-deep`, `megamind-creative`, `megamind-adversarial` | on |
| **Writing** | `writer`, `humanizer` | off (opt-in) |

Megamind Reasoning is **on by default**; Writing is **off by default** — toggle it on to deploy the drafting pipeline (`writer` drafts in the author's voice with ten selectable presets, then invokes `humanizer` for the anti-AI audit; the pair deploys together because the hand-off requires both). Ungrouped skills appear as individual entries. `update-foundry`, `private-list`, `private-remove`, `review-process`, `orchestrate`, `sql-lean`, `copilot-cli`, `codex-cli`, `agy-cli` and `delegate` are on by default; `megamind-financial`, `clickhouse-io`, `gui-threading` and `python-qt-gui` are off unless detection or you turn them on; `copilot-cli`, `codex-cli`, `agy-cli` and `delegate` come on with the matching target CLI.

The manifest still stores individual skill names (not group names), so existing projects keep working without migration.

A skill or group you turn off in the menu stays off. The manifest records it under `declined_skills`, and no default selects it again on a later update: not the default-on set, not detection, not a default group. Selecting it in the menu takes it off that list. A skill that becomes a default in a later release still reaches every project that has not turned it off.

## Private Sources

Private sources let you add company-specific or team-specific rules, commands, skills, agents, and hooks alongside the public agent-foundry config. Register once, and they're automatically re-applied on every `/update-foundry`.

### Directory structure

A private source follows the same layout as agent-foundry:

```
my-company-config/
├── rule-library/          # Rules rendered into AGENTS.md
│   └── templates/
│       └── custom-dsp.md
├── commands/              # Optional slash commands
├── skills/                # Optional skill directories
├── agents/                # Optional agents
└── hooks/
    └── library/           # Optional hooks
```

### Registering a private source

**During interactive init:**
```bash
python3 tools/setup.py init /path/to/project
# ... normal setup ...
# Add a private config source? (path or Enter to skip): /path/to/company-config
# Prefix [company-config]: company
# ... toggle menu for available items ...
```

**Via CLI flags:**
```bash
python3 tools/setup.py init /path/to/project \
  --private /path/to/company-config --prefix company
```

Multiple sources can be registered. Files are deployed with the prefix to avoid collisions (e.g., `company-custom-dsp.md`).

### Managing private sources

| Command | What it does |
|---------|--------------|
| `/private-list` | Show registered sources with deployed file counts |
| `/private-remove <prefix>` | Remove all files with that prefix and unregister |

### How it works

- Selections are saved in `setup-manifest.json` under `"private_sources"`
- `setup.py init --non-interactive` re-deploys from the manifest automatically
- `/update-foundry` calls `setup.py init --non-interactive`, so private sources survive updates
- Foundry's cleanup functions skip private-prefixed files
- Paths are absolute and machine-specific — each team member registers their own local path

## Releases

Every merge to `master` triggers a GitHub Actions workflow that:

1. Computes a [CalVer](https://calver.org/) version (`YYYY.MM.DD`, with `.N` suffix for same-day releases)
2. Creates a git tag
3. Builds a release tarball containing all deployable files
4. Publishes a [GitHub Release](https://github.com/poelsen/agent-foundry/releases) with the tarball attached

## Project Structure

```
agent-foundry/
├── common/                       # Cross-CLI portable artifacts
│   ├── rules/                    # Base rules (selected during init)
│   ├── rule-library/             # Modular rules by category
│   │   ├── lang/                 # Language tooling rules
│   │   ├── templates/            # Project type templates
│   │   ├── platform/             # Platform rules (GitHub)
│   │   └── security/             # Security level rules
│   └── mcp/                      # MCP server configurations
├── cli/                          # CLI-specific artifacts
│   └── claude/                   # Claude Code only
│       ├── agents/               # Sub-agent definitions
│       ├── skills/               # Domain skills
│       └── hooks/library/        # Per-language hook scripts
└── tools/
    ├── setup.py                  # Bootstrap shim (source + tarball modes)
    └── foundry/                  # The deployment package
        ├── orchestrator.py       # Selects artifacts, dispatches to adapters
        ├── adapters/             # One per CLI: base, claude, copilot, codex, antigravity
        ├── shared.py             # Files several CLIs read (AGENTS.md, .agents/, .mcp.json)
        ├── registry.py  detect.py  manifest.py  …
        └── …
```

## Megamind Skills

The megamind skills are reasoning enhancers that improve Claude's performance on complex tasks. Each mode targets a different thinking style.

### Modes

| Mode | Purpose | Best For |
|------|---------|----------|
| **megamind-deep** | Systematic analysis — surface assumptions, consider alternatives, assess risks | Architecture decisions, debugging, scope clarification |
| **megamind-creative** | Structured creative chaos — pattern-mining, analogies, constraint mutation | Creative problem-solving, brainstorming, unconventional solutions |
| **megamind-adversarial** | Red-team — attack the obvious approach, find failure modes, stress-test | Security review, design review, finding weaknesses |
| **megamind-financial** | Multi-domain financial analysis — investment valuation (Thorleif Jackson methodology), DK/DE tax planning, mortgage, pension, insurance | Stock valuation, tax optimization, loan/mortgage analysis, retirement planning |

The Megamind group (all four skills) is on by default in `setup.py init`; see [Skill Selection](#skill-selection-groups-hidden-skills-gating). When `review-process` uses a megamind skill as a reviewer frame, its reviewer contract replaces the skill's standalone confirm-and-stop rules.

The `megamind-financial` skill uses country-specific data files in `cli/claude/skills/megamind-financial/data/` (e.g., `dk-tax-2026.md`). See [cli/claude/skills/MEGAMIND-IMPROVEMENT.md](docs/MEGAMIND-IMPROVEMENT.md) for the annual DK tax data update procedure.

### Benchmarks — model × task performance

> **Full data, methodology, and caveats: [docs/BENCHMARKS.md](docs/BENCHMARKS.md).**

Skills are evaluated with a rubric-based judge (prose tasks) and with objective
test-pass scoring (agentic coding). Subjects run across the model matrix —
**gpt-5.5, gpt-5.4(-mini), claude-opus-4.7/4.6, claude-sonnet-4.6**, re-checked in
2026-10 on **opus-5.5, gpt-6.1-sol, sonnet-5.5, gemini-3.8-flash**. Headlines:

**Which skill for which task** (rubric score, avg across models; each skill wins its own category):

| Task | best skill | skilled score | baseline |
|------|-----------|--------------|----------|
| Deep reasoning (migration, refactor, API design) | **megamind-deep** | 8.4 | 5.0 |
| Architecture under ambiguity | **megamind-deep** | 7.0 | 3.6 |
| Open-ended / creative | **megamind-creative** | 7.8 | 4.8 |
| Red-team / design review | **megamind-adversarial** | 7.1 | 5.4 |
| Vague requests ("make it faster") | **megamind-deep** (scope gate) | ~6.0 | ~0 |
| Financial (valuation, DK/DE tax) | **megamind-financial** | 7.5 | ~5 |

**The skill principle.** Skills **add structure on their home task and rarely
change the conclusion.** A 2026-10 re-check on opus-5.5, gpt-6.1-sol, sonnet-5.5
and gemini-3.8-flash found the home-task lift as large on frontier models as on
Flash, process-blind outcomes nearly unchanged, and off-domain use often harmful
([docs/BENCHMARKS.md §5](docs/BENCHMARKS.md)). So: **use the megamind skills by
fit**, and for **agentic coding, rely on a strong model**.

The **scope gate** (added after benchmarking found vague prompts were the one
universal weakness) takes every model from cratering (~0, almost never passing)
to the rubric ceiling (~6, ~100% pass) — see [docs/BENCHMARKS.md §3](docs/BENCHMARKS.md).

### Challenge Format

Challenges are YAML files in `tests/challenges/`:

```yaml
id: arch-001
name: "Architecture Decision Under Ambiguity"
category: reasoning_depth
skill: megamind-deep
prompt: |
  Add real-time notifications to our Django app...
rubric:
  required_elements:
    identifies_assumptions: "Lists assumptions about scale, notification types"
    considers_alternatives: "Mentions at least 2 architectural approaches"
  anti_patterns:
    jumps_to_code: "Immediately writes implementation code"
  passing_score: 6
```

### Running the Benchmark

Subject and judge each run via the **claude**, **copilot**, **codex** (`codex exec`)
or **agy** (Antigravity, `agy -p`) CLI (authenticated, in PATH). Defaults to
claude; use the backend flags to pick the model matrix (`CODEX_EFFORT` /
`AGY_EFFORT` set the reasoning effort for those two). See [docs/BENCHMARKS.md](docs/BENCHMARKS.md) for full methodology.

```bash
# Default (claude CLI, all skills)
python3 tools/run_benchmark.py --runs 3 --save results/out.json

# Specific skill (baseline auto-included for comparison)
python3 tools/run_benchmark.py --skill megamind-deep --runs 3

# Cross-vendor subject via codex, judged by opus (claude)
python3 tools/run_benchmark.py --challenges scope-001 scope-002 --skill megamind-deep --runs 3 \
  --subject-backend codex --subject-model gpt-6.1-sol --subject-effort high \
  --judge-backend claude --judge-model opus

# Dual-judge (opus + a cross-vendor model) — flags disagreements for human review
... --judge2-backend codex --judge2-model gpt-6.1-sol --judge2-effort xhigh --judge-disagree-threshold 2

# Reasoning effort per role (subject, judge, judge2)
python3 tools/run_benchmark.py ... --subject-effort max
```

**Agentic coding** (objective, test-pass scored — no judge):

```bash
# SWE-bench Verified via Copilot + Docker eval
python3 tools/run_swebench_agentic.py --model <copilot-model> --instances pallets__flask-5014

# DeepSWE via Copilot (no API keys) — setup in tools/deepswe/README.md
```

## Review Process

A tiered review-orchestration skill that turns scattered reviewers into a disciplined workflow. Default-on in `setup.py init`; activates on `/review-process` or whenever a change/decision/PR is about to be reviewed.

> **Rollout note for existing projects.** `review-process` is in the `always_on` set, so it auto-appears on the next `/update-foundry` even if it's missing from a stale manifest, unless the project turned it off in the skill menu. The skill is dormant until invoked — adding the files costs ~30 KB on disk and zero runtime overhead until you use `/review-process`. To remove it, delete `.claude/skills/review-process/` after the update; foundry will re-add it on the run after that unless you also remove it from `always_on` in `tools/foundry/selection.py`. If this default-on behavior is unwanted, file an issue and we'll move it to a normal opt-in toggle.

### What it adds

- **Risk tiers T0–T3** — mechanical → normal → integrated → high-risk; T2 and `AUDIT_ONLY` are the defaults when the invocation names none
- **Review modes** — `AUDIT_ONLY`, `FIX_AUTHORIZED`, `FIX_AND_COMMIT_AUTHORIZED`
- **Reviewer contract** — reviewers report and do not edit unless the brief allows it (they keep their tools, so one can be resumed to fix its findings), set severity by impact (checklist hits are prompts, not severities), and have no minimum finding count; the orchestrator checks that each frame's sections are present and maps every reviewer finding to a ledger ID
- **Reviewer routing** — triggers map to existing foundry reviewers (`megamind-*` skills + `code-reviewer-*`, `security-reviewer-*`, `refactor-cleaner-*`, `e2e-test-*` agents)
- **Finding ledger** — every finding gets severity, confidence, evidence strength and disposition
- **Reviewer compaction** — at most one reviewer per concern; adversarial covers cross-concern interactions

### Layered sub-files (additive)

| File | Applies to |
|------|-----------|
| `SKILL.md` | Canonical entry — shared tiers/modes/routing/ledger |
| `general.md` | Non-software decisions, plans, documents, policies |
| `software.md` | Any-language code change (smells, omissions, architecture, tests) |
| `python.md` | Python code, packaging, scripts, libraries |
| `python-non-gui.md` | Python CLI/service/worker/library |
| `python-gui.md` | PySide6/PyQt/Qt desktop GUI (references `gui-threading` + `python-qt-gui` skills) |

Always start with the general process and add every more-specific sub-file whose trigger applies.

### Relationship to other foundry artifacts

- Routes work to skills/agents foundry already ships; if a referenced reviewer isn't installed, the review header records it as unavailable.

## Copilot CLI

Foundry no longer ships a VS Code extension or MCP bridge for Copilot. With the
GitHub Copilot CLI installed locally, reaching non-Claude models is trivial — a
single `copilot -p` invocation — so the bridge, its 7 `/copilot-*` skills, and
the per-workspace runtime gymnastics were retired in favour of a thin reference
skill.

The `copilot-cli` skill (auto-installed, like `review-process`) documents the
one canonical call:

```bash
copilot -p "<prompt>" --model <model> --allow-all-tools -s
```

- **Prerequisite:** the `copilot` GitHub Copilot CLI on `PATH`, authenticated
  (`copilot` once interactively to sign in). Verify with `copilot --version`.
- **Token cost:** spends your GitHub Copilot subscription, not Anthropic tokens.
- **Primary consumer:** `review-process` references it to run a second,
  cross-model reviewer (the CLI's default model, or one you name) under the `DIVERSE_STANDARD` strategy.
  If `copilot` is not installed, review-process falls back to a second Claude
  run automatically — the CLI is an enhancement, never a hard dependency.

See `skills/copilot-cli/SKILL.md` for the full invocation contract and model
notes. There is no installer, no MCP server, and nothing to enable per
workspace — if `copilot` runs in your shell, it works.

Two sibling reference skills, also auto-installed, do the same for the other
local CLIs: `codex-cli` (`codex exec … -s read-only -o <file> </dev/null` for
OpenAI models without a Copilot subscription) and `agy-cli`
(`agy -p … --output-format json` for Gemini models). `review-process` probes
for all three and routes its cross-vendor reviewer through whichever is
installed.

## Orchestration

`/orchestrate [options] <task>` turns the session into an orchestrator: it
splits the job, briefs subagents, checks and integrates what they return, and
reports. It runs only when you type it, so it never starts agents by itself.
Claude Code only; installed by default.

| Option | Default | Meaning |
|--------|---------|---------|
| `--local_agents N` | 2 | Most local subagents in flight at once, reviewers and top-model agents included. `0` leaves all agent work to the delegates |
| `--delegate_agents N CLI[:MODEL]` | none | Most jobs in flight on another CLI through `delegate`. Repeat it per CLI or model; only the CLIs named are used |
| `--model M[,TOP]` | `opus`, session's model | `M` runs the workers; `TOP` runs the few tasks where the reasoning is the hard part, for example design, planning, a root cause that resists, or a task a worker failed at twice |
| `--max_effort E` | `auto` | The highest effort any agent runs at. Effort is chosen per task by complexity and blast radius; a named level caps it, and nothing runs above `xhigh` |
| `--optimize GOAL` | `tokens` | `tokens` favours fewer, longer-lived agents; `speed` starts every ready task at once, up to the limits |
| `--unattended` | off | Ask nothing, not even before launch |
| `--review T` | `auto` | Final `review-process` tier, or `none` |
| `--log PATH` | `docs/decision-log.md` | Decision log and task list |

```
/orchestrate --local_agents 4 --model opus,fable --unattended docs/plan.md
/orchestrate --local_agents 2 --delegate_agents 2 codex:gpt-6.1-sol --delegate_agents 1 agy port the parser to Python
/orchestrate --local_agents 20 --optimize speed --unattended the open issues labelled cleanup
```

Mid-run, plain words change course: `drain` lets running agents finish and
starts nothing new, `max 3 local` or `+2 codex` moves a limit, `status` prints
the task table.

**How a run avoids stalling.** Questions that only you can settle are asked
once, before launch. After that the orchestrator decides what is routine
without raising it. For a choice worth a later look it steps back to
what the job is for, gathers the context, names the real options and decides
on the merits, then records it in the decision log (context, options,
decision, how to reverse it). A heavy decision, one that much later work
builds on, is first put to an agent on the top model, which is not shown the
orchestrator's choice. The orchestrator parks what is not its to take, such
as pushes, deletions and failed proof gates, while the rest of the work
continues. Agents are briefed to do the same: they cannot ask, so they report
assumptions and blocked items instead. The closing report lists what is done,
every decision that changed what the job delivers, and what needs you.

**How it saves tokens.** The orchestrator reads little and delegates the
rest, waits on completion notices instead of polling, asks for short reports,
and continues an existing agent for follow-up work so nothing is read twice.
It chooses per task whether to continue an agent or start a new one. With
`--optimize tokens`, the default, a task waits for the agent that already
knows its files and only unrelated areas run side by side; `--optimize speed`
starts every ready task at once, up to the limits.

**How it keeps agents apart.** Agents that write at the same time get a
worktree each, and every agent first checks that its checkout contains the
commit its task builds on. Agents verify with targeted tests; the
orchestrator runs the full suite where the project's testing rule calls for
it, one run at a time.

**Before you leave a run alone**, put the session in a permission mode that
does not prompt for the commands the job needs. A permission prompt stops a
run the same way a question does.

## Database access

`sql-lean` is for code that runs SQL or processes rows read from a database.
Such code is written and tested on a few items, where every version is fast;
what it costs shows only at full data size. The skill has the agent settle
that while it writes:

| When | What the agent does |
|------|---------------------|
| Before writing | Finds the table sizes, states how many times the code runs at full size and what one run costs, and looks for a batch reader or stored result that already exists |
| While writing | Does each piece of work once, reads only what the caller uses, narrows to the wanted keys in the query, writes the set form first, checks that an index serves each lookup, and writes in batches |
| Before finishing | Measures on real-size data, shows the query plan, confirms the results are unchanged, and pins the behaviour with a test where the project does that |

There is nothing to type. The skill's description tells the agent to load it
before writing, changing or reviewing database code. It is installed by
default and deploys to every target CLI. The method applies to any SQL
database; the engine notes cover SQLite and PostgreSQL. Where the data is
small and stays small, it asks for the simple version.

## Delegation

The `delegate` skill lets a session in one coding-agent CLI hand a task to
another — Claude Code → Codex, Codex → Antigravity, Copilot → Claude Code, any
direction — as a managed job. It deploys to every target CLI
(`.claude/skills/` and `.agents/skills/`), and every run goes through one
stdlib-only runner, `scripts/delegate.py`:

```bash
python3 .claude/skills/delegate/scripts/delegate.py start --to codex --job fix-auth --task "..."
python3 .claude/skills/delegate/scripts/delegate.py wait fix-auth    # JSON result
python3 .claude/skills/delegate/scripts/delegate.py diff fix-auth    # review
python3 .claude/skills/delegate/scripts/delegate.py merge fix-auth   # after approval
```

(`.agents/skills/delegate/...` from Copilot CLI, Codex and Antigravity.)

- **Isolation:** every job runs in its own git worktree
  (`../<repo>-delegate-<job>`, branch `delegate/<job>`) and may edit there.
  A review is a task that says "report, do not edit"; `--include-dirty`
  copies your uncommitted work into its worktree. Nothing reaches your
  branch until `merge`.
- **Policy:** `.delegate/policy.json` (committable) sets which targets are
  allowed, delegation depth (default: a delegate may not delegate again),
  concurrency, timeouts and per-target models.
- **Accountability:** a normalized JSON result for every target (status,
  summary, files changed, commits, usage, warnings). Job records and an
  event log in `.git/delegate/`, shared by all worktrees. Warnings when a
  delegate switches branch or any ref moves.
- **Supervision:** every run has a detached supervisor that owns the
  target's process group, enforces the timeout, honours `cancel` (SIGTERM,
  then SIGKILL) and records the result, so a host whose shell tool times out
  loses nothing.
- **Clean hand-off:** the child gets depth and chain markers, none of the
  parent session's variables (some are credentials), and only its own CLI's
  credentials.
- **Follow-ups:** `run --job <job> --resume` continues in the same worktree
  and the target's previous conversation — also how a review job is told to
  fix what it found.

Run delegate commands outside the host CLI's own sandbox; the runner refuses
inside Codex's. `delegate.py doctor` shows which CLIs are installed, the
active policy, and caveats such as a Codex sandbox that can't start. Details:
[`cli/claude/skills/delegate/scripts/README.md`](cli/claude/skills/delegate/scripts/README.md).

## Credits

Inspired by [everything-claude-code](https://github.com/affaan-m/everything-claude-code) by Affaan M.

## License

MIT
