# Workspace Architect

[English](./README.en.md) | [简体中文](./README.md)

[![skills.sh](https://skills.sh/b/jnnmia/workspace-architect)](https://skills.sh/jnnmia/workspace-architect)

Workspace Architect is a multi-stage workspace and progressive-context scaffolding tool for AI-assisted **non-engineering workflows** (research, long-form writing, client delivery, operational SOPs, and curated knowledge bases). It enforces L0-L3 progressive context disclosure, source-grounded verification, explicit stage quality gates, and lightweight pointer linking across AI tools.

---

## Table of Contents

- [Why Workspace Architect](#why-workspace-architect)
- [Sister Skill Division (vs. project-architect)](#sister-skill-division-vs-project-architect)
- [Core Mechanics & L0-L3 Layering](#core-mechanics--l0-l3-layering)
- [Built-in Workspace Presets](#built-in-workspace-presets)
- [Supported AI Tool Pointers](#supported-ai-tool-pointers)
- [Installation & Activation](#installation--activation)
- [Usage Guide](#usage-guide)
  - [Mode 1: Interactive AI Dialogue (Skill Mode, Recommended)](#mode-1-interactive-ai-dialogue-skill-mode-recommended)
  - [Mode 2: Standalone Terminal Execution (CLI Mode)](#mode-2-standalone-terminal-execution-cli-mode)
- [Project Topology](#project-topology)
- [Automated Testing](#automated-testing)
- [Contributing](#contributing)
- [Changelog](#changelog)
- [License](#license)

---

## Why Workspace Architect

Long-running non-engineering work often breaks down for three predictable reasons:

1. **Bloated Monolithic Prompts**: Dumping interview transcripts, briefs, and outlines into a single `CLAUDE.md` buries key rules in noise.
2. **Cross-Session Amnesia**: Decisions made during discovery or outlining vanish when starting a fresh session or switching models.
3. **Ungrounded Speculation**: Without `materials/` discipline and stage `Quality Gate` checks, agents fill missing facts with plausible-sounding prose.

Workspace Architect solves this with lean L0 routing, explicit cold-start handoff logs (`STATUS.md`), self-contained stage directories, and read-only structural audits.

---

## Sister Skill Division (vs. project-architect)

| Dimension | [project-architect](https://github.com/jnnmia/project-architect) | Workspace Architect (This Repo) |
|---|---|---|
| **Target Workloads** | Software repositories, CLIs, APIs, libraries | Research, long-form writing, client delivery, SOPs, knowledge bases |
| **Source of Truth** | `.specify/memory/constitution.md` (layering, TDD, security gates) | `CONTEXT.md` + `STATUS.md` + `_workspace/brief.md` + `style-guide.md` |
| **Workflow Structure** | `spec -> plan -> tasks -> implementation` | Staged workspaces `stages/01-...` -> `02-...` with per-stage `outputs/` |
| **Misuse Guardrail** | Refuses full scaffolding for 1-2 throwaway scripts | `inventory` detects code/build manifests and recommends `project-architect` |

---

## Core Mechanics & L0-L3 Layering

| Layer | Location | Responsibility |
|---|---|---|
| **L0 Router & Handoff** | `CONTEXT.md`, `STATUS.md` | Goal summary, stage routing table, active stage, key decisions, next concrete action |
| **L1 Shared Baseline** | `_workspace/brief.md`, `_workspace/style-guide.md` | Audience, in/out-of-scope boundaries, tone, and evidence citation standards |
| **L2 Stage Workbench** | `stages/<stage>/CONTEXT.md`, `stages/<stage>/outputs/` | Stage-scoped `Inputs / Process / Outputs / Quality Gate / Handoff` |
| **L3 Materials & Archive** | `materials/`, `archive/` | Read-only source inputs and archived intermediate artifacts |

---

## Built-in Workspace Presets

| Preset Key | Use Case | Stage Pipeline (`stages/`) |
|---|---|---|
| `general` (default) | General multi-stage knowledge or planning project | `01-intake` -> `02-research` -> `03-draft` -> `04-review` |
| `research` | Market, technical, or policy research | `01-scope` -> `02-sources` -> `03-synthesis` -> `04-report` |
| `writing` | Deep-dive articles, whitepapers, tutorials | `01-outline` -> `02-research` -> `03-draft` -> `04-edit` |
| `delivery` | Client consulting proposals and delivery packages | `01-discovery` -> `02-proposal` -> `03-execution` -> `04-handoff` |
| `knowledge` | Curated team knowledge bases and runbooks | `01-inbox` -> `02-curate` -> `03-publish` |

You can also override presets via `--stages "01-a,02-b"` or append stages dynamically with `add-stage`.

---

## Supported AI Tool Pointers

Confirmed tool files hold only marker-isolated pointers (`<!-- WORKSPACE CONTEXT START/END -->`) while keeping workspace truth in `CONTEXT.md` and `STATUS.md`:

| Tool Key (`--tools`) | Target File | Pointer Payload |
|---|---|---|
| `agents` | `AGENTS.md` | Marker-wrapped relative links to `CONTEXT.md` and `STATUS.md` |
| `claude` | `CLAUDE.md` | Marker-wrapped `@CONTEXT.md` |
| `gemini` | `GEMINI.md` | Marker-wrapped `@./CONTEXT.md` |
| `cursor` | `.cursor/rules/workspace-context.mdc` | Auto-managed YAML frontmatter (`alwaysApply: true`) + relative links |
| `copilot` | `.github/copilot-instructions.md` | Marker-wrapped relative links |

> **Consent Gate**: `--tools` has no default value. Always run read-only `detect` first and confirm target tools with the user before running `link`.

---

## Installation & Activation

### 1. Skills CLI One-Line Install (Recommended)

```bash
# Install into current workspace
npx skills add jnnmia/workspace-architect

# Or install globally
npx skills add jnnmia/workspace-architect -g -y
```

### 2. Manual Git Clone

```bash
git clone https://github.com/jnnmia/workspace-architect.git <SKILLS_DIR>/workspace-architect
```

---

## Usage Guide

### Mode 1: Interactive AI Dialogue (Skill Mode, Recommended)

Paste a prompt describing your non-engineering project:

```text
Please use workspace-architect to set up a multi-stage research workspace for evaluating enterprise AI coding tools over two weeks, ending with an executive decision brief.
```

The agent inspects existing files first (`inventory` + `detect`), confirms your deliverable and tool set one step at a time, initializes L0-L3 folders, and validates the workspace with `audit --strict`.

### Mode 2: Standalone Terminal Execution (CLI Mode)

#### Prerequisites
- Python 3.9+ (standard library only; zero external dependencies).
- Git.

> Run every command from the skill root (holding both `scripts/` and `assets/templates/`), pointing `--dir` at the target workspace.

```bash
# 1. Read-only inventory and tool detection
python scripts/scaffold_workspace.py inventory --dir ./my-research
python scripts/scaffold_workspace.py detect --dir ./my-research

# 2. Initialize staged workspace (supports --preset general/research/writing/delivery/knowledge, --stages, --lang en)
python scripts/scaffold_workspace.py init \
  --dir ./my-research \
  --name "ai-coding-research" \
  --goal "Enterprise AI coding tools research and evaluation" \
  --preset research \
  --lang en

# 3. Dynamically append a new stage and update root CONTEXT.md Stage Route
python scripts/scaffold_workspace.py add-stage \
  --dir ./my-research --name "fact-check" --title "Fact Check"

# 4. Preview pointer linking (--tools is REQUIRED)
python scripts/scaffold_workspace.py link \
  --dir ./my-research --tools "agents,claude" --strict --dry-run

# 5. Apply links and run strict read-only audit
python scripts/scaffold_workspace.py link \
  --dir ./my-research --tools "agents,claude" --strict
python scripts/scaffold_workspace.py audit --dir ./my-research --strict

# 6. Safely remove workspace pointers (supports --dry-run)
python scripts/scaffold_workspace.py unlink --dir ./my-research --tools "claude"
```

#### Exit Codes

| Code | Meaning |
|---|---|
| `0` | Success (including `detect` and `inventory` when no traces exist) |
| `1` | Rule/structural failure: `audit` errors (broken links, missing stage `CONTEXT.md` or required sections, pointer drift/marker corruption, empty `--tools`, or `--strict` alerts for unresolved placeholders, orphan stages, or size budgets), missing `CONTEXT.md` under `link --strict`, invalid stage slugs, unrecognised `--tools` keys, or `detect --fail-if-empty` finding nothing |
| `2` | I/O or argument failure: missing/non-directory `--dir`, path or symlink escaping workspace root, directory collision, non-UTF-8 file encoding, missing template asset, missing required flags, or negative integer arguments |

All generated files use **UTF-8 without BOM and LF line endings**.

---

## Project Topology

```text
workspace-architect/
├── SKILL.md                             # Skill metadata and 5-stage core workflow
├── README.md                            # Chinese documentation
├── README.en.md                         # English documentation
├── LICENSE                              # MIT License
├── CONTRIBUTING.md                      # Contribution and commit guidelines
├── pyproject.toml                       # Metadata and test config (not a pip package)
├── .gitignore                           # Git ignore rules
├── .github/workflows/ci.yml             # Cross-platform GitHub Actions CI
├── scripts/
│   └── scaffold_workspace.py            # Zero-dependency workspace scaffolder & audit CLI
├── references/
│   ├── brownfield-convergence-guide.md  # Brownfield inventory and live/leftover/ghost convergence
│   ├── context-layering-guide.md        # L0-L3 progressive disclosure and handoff protocol
│   ├── tool-pointer-mapping.md          # AI tool pointer targets and marker isolation contract
│   └── workspace-presets.md             # Five built-in presets and custom stage guidance
├── assets/templates/
│   ├── brief-template.en.md             # English workspace brief template
│   ├── brief-template.md                # Chinese workspace brief template
│   ├── context-l0-template.en.md        # English L0 root CONTEXT.md template
│   ├── context-l0-template.md           # Chinese L0 root CONTEXT.md template
│   ├── stage-context-template.en.md     # English stage workbench CONTEXT.md template
│   ├── stage-context-template.md        # Chinese stage workbench CONTEXT.md template
│   ├── status-template.en.md            # English STATUS.md handoff template
│   ├── status-template.md               # Chinese STATUS.md handoff template
│   ├── style-guide-template.en.md       # English style and citation guide template
│   └── style-guide-template.md          # Chinese style and citation guide template
├── tests/
│   └── test_scaffold_workspace.py       # Automated unit test suite
└── examples/
    └── market-research/                 # Working staged research workspace example
```

---

## Automated Testing

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

---

## Contributing

See [CONTRIBUTING.md](./CONTRIBUTING.md). All changes must keep zero runtime dependencies, zero emojis, and accompanying unit tests.

---

## Changelog

| Version | Release Date | Description |
|---|---|---|
| **v0.1.0** | 2026-12-09 | Initial release. Introduces L0-L3 progressive-context scaffolding for non-engineering workflows, 5 built-in presets, `inventory` engineering-redirect guardrail, dynamic `add-stage`, consent-gated `link`/`unlink` pointers, read-only `audit` (broken links, stage contracts, unresolved placeholders, size budgets), and cross-platform unit tests. |

---

## License

Released under the [MIT License](./LICENSE).
