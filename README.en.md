# Workspace Architect

[English](./README.en.md) | [简体中文](./README.md)

[![skills.sh](https://skills.sh/b/jnnmia/workspace-architect)](https://skills.sh/jnnmia/workspace-architect)

Workspace Architect is a multi-stage workspace and progressive-context scaffolding tool for AI-assisted **non-engineering workflows** (research, long-form writing, client delivery, operational SOPs, and curated knowledge bases). It enforces L0-L3 progressive context disclosure, source-grounded verification, explicit stage quality gates, and lightweight marker-isolated pointer linking across AI tools.

---

## Table of Contents

- [Why Workspace Architect](#why-workspace-architect)
- [Sister Skill Division vs project-architect](#sister-skill-division-vs-project-architect)
- [Core Mechanics and L0-L3 Layering](#core-mechanics-and-l0-l3-layering)
- [Built-in Workspace Presets](#built-in-workspace-presets)
- [Supported AI Tool Pointers](#supported-ai-tool-pointers)
- [Installation and Activation](#installation-and-activation)
- [Usage Guide](#usage-guide)
  - [Mode 1: Interactive AI Dialogue Skill Mode Recommended](#mode-1-interactive-ai-dialogue-skill-mode-recommended)
  - [Mode 2: Standalone Terminal Execution CLI Mode](#mode-2-standalone-terminal-execution-cli-mode)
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

Workspace Architect solves this with lean L0 routing, explicit cold-start handoff logs (`STATUS.md`), self-contained stage playbooks, and read-only structural audits.

---

## Sister Skill Division (vs. project-architect)

| Dimension | [project-architect](https://github.com/jnnmia/project-architect) | Workspace Architect (This Repo) |
|---|---|---|
| **Target Workloads** | Software repositories, CLIs, APIs, libraries | Research, long-form writing, client delivery, SOPs, knowledge bases |
| **Source of Truth** | `.specify/memory/constitution.md` (layering, TDD, security gates) | `CONTEXT.md` + `STATUS.md` + `_workspace/brief.md` + `style-guide.md` |
| **Workflow Structure** | `spec -> plan -> tasks -> implementation` | Staged workspaces `stages/01-...` -> `02-...` with per-stage `outputs/` |
| **Boundary Markers** | `<!-- RULES START -->` ... `<!-- RULES END -->` | `<!-- WORKSPACE CONTEXT START -->` ... `<!-- WORKSPACE CONTEXT END -->` |
| **Misuse Guardrail** | Refuses full scaffolding for 1-2 throwaway scripts | `inventory` detects code/build manifests and recommends `project-architect` |

---

## Core Mechanics and L0-L3 Layering

| Layer | Location | Responsibility |
|---|---|---|
| **L0 Router & Handoff** | `CONTEXT.md`, `STATUS.md` | Goal summary, stage routing table, active stage, key decisions, next concrete action |
| **L1 Shared Baseline** | `_workspace/brief.md`, `_workspace/style-guide.md` | Deliverable format, audience, scope boundaries, tone, and evidence citation rules |
| **L2 Stage Workbench** | `stages/<stage>/CONTEXT.md`, `stages/<stage>/outputs/` | Stage-scoped `Inputs / Process / Outputs / Quality Gate / Handoff` |
| **L3 Materials & Archive** | `materials/`, `archive/` | Read-only primary inputs and confirmed archived intermediate artifacts |

### Dual-Mode Adoption and Walk Test
- **Four-way Mode Routing**: `inventory` classifies directories into `one-shot` (`<= 2` files, answer in chat without heavy scaffolding), `greenfield` (empty directory full setup), `brownfield` (`live / leftover / ghost` asset classification and user-approved convergence), or `engineering-redirect` (hands software codebases back to `project-architect`).
- **Cold-Start Walk Test**: `audit --strict` checks broken links, `STATUS.md` active-stage integrity, anti-ghost-progress enforcement (requiring `[x]` checked stages to hold actual deliverables under `outputs/`), 4 separate stage `##` headings, and size budgets.

### Hybrid Marker Coexistence and Non-Invasive Diff
`workspace-architect` exclusively manages `<!-- WORKSPACE CONTEXT START/END -->`, which stays orthogonal to `project-architect`'s `<!-- RULES START/END -->` and preserves all existing user notes intact:

```diff
 # Researcher Notes
 - Cite original file paths under materials/ or mark [UNVERIFIED].

+<!-- WORKSPACE CONTEXT START -->
+## Workspace Navigation (Linked)
+Before acting in this workspace, you MUST read the root L0 hub [CONTEXT.md](CONTEXT.md) and handoff log [STATUS.md](STATUS.md), then load only the active stage `CONTEXT.md`.
+<!-- WORKSPACE CONTEXT END -->
```

---

## Built-in Workspace Presets

| Preset Key | Use Case | Stage Pipeline (`stages/`) |
|---|---|---|
| `general` (default) | General multi-stage knowledge or planning project | `01-intake` -> `02-research` -> `03-draft` -> `04-review` |
| `research` | Market, technical, or policy research | `01-scope` -> `02-sources` -> `03-synthesis` -> `04-report` |
| `writing` | Deep-dive articles, whitepapers, tutorials | `01-outline` -> `02-research` -> `03-draft` -> `04-edit` |
| `delivery` | Client consulting proposals and delivery packages | `01-discovery` -> `02-proposal` -> `03-execution` -> `04-handoff` |
| `knowledge` | Curated team knowledge bases and runbooks | `01-inbox` -> `02-curate` -> `03-publish` |

You can override presets via `--stages "01-collect,02-draft"` (letters, digits, `-`, and `_` supported; duplicate numeric prefixes rejected) or append stages later with `add-stage` (which updates both `CONTEXT.md` and `STATUS.md`).

---

## Supported AI Tool Pointers

Fully aligned with sister skill `project-architect`, supporting 15 major international and Chinese AI assistants plus 7 official standard aliases. Confirmed tool files hold only marker-isolated pointers (`<!-- WORKSPACE CONTEXT START/END -->`) while keeping workspace truth in `CONTEXT.md` and `STATUS.md`:

| Tool Key (`--tools`) | Target File | Pointer Payload |
|---|---|---|
| `agents` | `AGENTS.md` | Marker-wrapped relative links to `CONTEXT.md` and `STATUS.md` (aliases: `kimi`, `doubao`, `doubao-work`, `qwen-go`, `qwengo`, `qwenwork`) |
| `claude` | `CLAUDE.md` | Marker-wrapped relative `@CONTEXT.md` import |
| `copilot` | `.github/copilot-instructions.md` | Marker-wrapped relative links |
| `gemini` | `GEMINI.md` | Marker-wrapped relative `@./CONTEXT.md` import |
| `cursor` | `.cursor/rules/workspace-context.mdc` | Auto-managed YAML frontmatter (`alwaysApply: true`) + relative links |
| `windsurf` | `.windsurf/rules/workspace-context.md` | Marker-wrapped relative links (Cascade rules directory) |
| `trae` | `.trae/rules/workspace_context.md` | Marker-wrapped relative links (ByteDance Trae rules directory) |
| `cline` | `.clinerules` | Marker-wrapped relative links (Cline / Roo Code) |
| `continue` | `.continue/prompts/workspace-context.md` | Marker-wrapped relative links (Continue prompts directory) |
| `codebuddy` | `CODEBUDDY.md` | Marker-wrapped relative links (Tencent CodeBuddy / WorkBuddy shared instructions; alias: `workbuddy`) |
| `qoder` | `.qoder/rules/workspace-context.md` | Auto-managed YAML frontmatter (`trigger: always_on`) + relative links (Alibaba Qoder) |
| `qwen` | `QWEN.md` | Marker-wrapped relative links (Alibaba Qwen Code CLI) |
| `lingma` | `.lingma/rules/workspace-context.md` | Marker-wrapped relative links (Alibaba Tongyi Lingma) |
| `comate` | `.comate/rules/workspace-context.mdr` | Marker-wrapped relative links (Baidu Comate / Zulu `.mdr` rule file) |
| `iflow` | `IFLOW.md` | Marker-wrapped relative links (Alibaba iFlow CLI) |

> **Consent Gate, Auto-Detection & Symmetry**: `--tools` has no default value (omitting it exits with code `2`). `detect` aligns 1:1 with `project-architect` across explicit overrides (`ACTIVE_AGENT` / `CURRENT_AGENT` / `AGENT_TOOL`), runtime environment variables, terminal/askpass IDE markers, anchored ancestor process names, and on-disk signatures. Friendly aliases (`workbuddy`, `doubao`, `doubao-work`, `qwen-go`, `qwengo`, `qwenwork`, `kimi`) normalize to their official target file without inventing non-standard files. Use `--tools auto` or `--tools current` only after reviewing `detect` output with the user: `--tools current` expands strictly to active runtime agents and is 100% symmetric between `link` and `unlink`, while `--tools auto` includes `AGENTS.md` only when `AGENTS.md` already exists on disk.

---

## Installation and Activation

> **Not a pip package**: `pyproject.toml` holds project metadata and `pytest` settings only. `scripts/scaffold_workspace.py` loads templates from the sibling `assets/templates/` directory and is run directly from the skill repository.

### 1. Skills CLI One-Line Install (Recommended)

```bash
# Install into current workspace
npx skills add jnnmia/workspace-architect

# Or install globally
npx skills add jnnmia/workspace-architect -g -y
```

### 2. Ask Your AI Agent to Install It

```text
Install the agent skill from https://github.com/jnnmia/workspace-architect and verify scripts/scaffold_workspace.py runs cleanly with Python 3.9+.
```

### 3. Manual Git Clone

```bash
git clone https://github.com/jnnmia/workspace-architect.git <SKILLS_DIR>/workspace-architect
```

---

## Usage Guide

### Mode 1: Interactive AI Dialogue (Skill Mode, Recommended)

Try one of these three opening prompts once installed:

```text
# Scenario A: Market / technical research
Use workspace-architect to create a research workspace in ./ai-research for evaluating enterprise AI coding tools over two weeks, ending with a VP decision brief.

# Scenario B: Long-form writing / whitepaper
Use workspace-architect to structure ./cloud-whitepaper with an outline and source-verification stage before drafting and editorial review.

# Scenario C: Brownfield cleanup of messy drafts
Do not delete any files yet: use workspace-architect to inventory ./messy-notes, classify live/leftover/ghost assets, and propose a clean staged workspace.
```

**Multi-turn preview**:
1. **Agent (Turn 1)** runs read-only `inventory` + `detect`, confirms directory state, and asks one focused question on final deliverable and audience.
2. **User** specifies an executive decision brief for VP of Engineering.
3. **Agent (Turns 2-3)** presents **Option A** (`research` preset) vs **Option B** (compact custom stages), then asks which detected tools to link (`agents,claude`).
4. **Agent (Turn 4)** runs `init` with `--deliverable`/`--audience`, previews `link --dry-run`, writes confirmed pointers, and verifies with `audit --strict`.

### Mode 2: Standalone Terminal Execution (CLI Mode)

#### Prerequisites
- Python 3.9+ (standard library only; zero external dependencies).
- Git.

> Run every command from the skill root (holding both `scripts/` and `assets/templates/`), pointing `--dir` at an **existing** workspace directory (`init` creates `--dir` automatically; run `mkdir -p` before calling `inventory`/`detect` on a new path).

```bash
# 1. Read-only inventory and tool detection (supports --json, --active-only, --fail-if-empty)
mkdir -p ./my-research
python scripts/scaffold_workspace.py inventory --dir ./my-research --json
python scripts/scaffold_workspace.py detect --dir ./my-research

# 2. Initialize workspace (--deliverable, --audience, --preset, --stages, --lang, --force)
python scripts/scaffold_workspace.py init \
  --dir ./my-research \
  --name "ai-coding-research" \
  --goal "Enterprise AI coding tools research and evaluation" \
  --deliverable "Executive Decision Brief" \
  --audience "VP of Engineering and Platform Team" \
  --preset research \
  --lang en

# 3. Dynamically append a new stage (updates both CONTEXT.md and STATUS.md; supports --lang, --force)
python scripts/scaffold_workspace.py add-stage \
  --dir ./my-research --name "fact-check" --title "Fact Check" --goal "Cross-verify benchmark sources"

# 4. Preview and apply pointer linking (--tools is REQUIRED; invalid keys fail atomically)
python scripts/scaffold_workspace.py link \
  --dir ./my-research --tools "agents,claude" --strict --dry-run
python scripts/scaffold_workspace.py link \
  --dir ./my-research --tools "agents,claude" --strict

# 5. Read-only audit (--tools, --strict, --max-l0-lines, --max-stage-lines, --max-tokens)
python scripts/scaffold_workspace.py audit --dir ./my-research --strict

# 6. Safely strip workspace pointers (supports --dry-run)
python scripts/scaffold_workspace.py unlink --dir ./my-research --tools "claude" --dry-run
```

#### Sample CLI Output

```text
[CREATED] Root CONTEXT.md: .../my-research/CONTEXT.md
[CREATED] STATUS.md: .../my-research/STATUS.md
[SUCCESS] Workspace 'ai-coding-research' scaffolded with 4 stage(s).

[CREATED] Stage outputs keepfile (05-fact-check): .../stages/05-fact-check/outputs/.gitkeep
[CREATED] Stage context (05-fact-check): .../stages/05-fact-check/CONTEXT.md
[UPDATED] Stage route in CONTEXT.md: 05-fact-check
[UPDATED] Stage progress in STATUS.md: 05-fact-check
[SUCCESS] Stage '05-fact-check' is ready.

[DRY-RUN] would create .../my-research/AGENTS.md (0 -> 196 bytes, +196)
[DRY-RUN] would create .../my-research/CLAUDE.md (0 -> 76 bytes, +76)
[SUCCESS] Preview complete: 2 file(s) would be affected.
[DRY-RUN] Nothing was written. Re-run without --dry-run to apply.

[PASS] Audited 9 workspace file(s) and 2 tool pointer file(s): links valid, structure healthy.
```

#### Exit Codes

| Code | Meaning |
|---|---|
| `0` | Success (including `detect` and `inventory` when no traces exist) |
| `1` | Rule/structural failure: `audit` errors (broken links, missing stage `CONTEXT.md` or 4 distinct required headings, `STATUS.md` active-stage mismatch or ghost `[x]` progress, missing `alwaysApply: true` in `.mdc` or `trigger: always_on` in Qoder rules, pointer drift/marker corruption, empty `--tools`, or `--strict` alerts for unresolved placeholders, orphan stages, or size budgets), missing `CONTEXT.md` under `link --strict`, invalid/duplicate-prefix stage slugs, unrecognized `--tools` keys, or `detect --fail-if-empty` finding nothing |
| `2` | I/O or argument failure: missing/non-directory `--dir`, permission errors (`PermissionError`), null-byte/Windows-drive/symlink escape beyond workspace root, directory collision, non-UTF-8 encoding, missing template asset, missing required flags (e.g. `--tools`), or negative integer arguments |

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
│   ├── brownfield-convergence-guide.md  # Brownfield inventory, approval gate, and Walk Test
│   ├── context-layering-guide.md        # L0-L3 progressive disclosure and STATUS integrity rules
│   ├── tool-pointer-mapping.md          # Tool pointer targets, symmetry, and hybrid markers
│   └── workspace-presets.md             # Workspace topology matrix and 5 built-in presets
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
# Run with Python standard library unittest
python -m unittest discover -s tests -p "test_*.py" -v

# Or with pytest
pytest -v
```

---

## Contributing

See [CONTRIBUTING.md](./CONTRIBUTING.md). All changes must keep zero runtime dependencies, Python 3.9+ compatibility, zero emojis, and accompanying unit tests.

---

## Changelog

| Version | Release Date | Description |
|---|---|---|
| **v0.3.1** | 2026-12-09 | Adversarial-audit hardening: fixes multi-line HTML comments swallowing link checks, `unlink` pruning through symlinked parents, Qoder/Cursor frontmatter edge cases (empty block, duplicate keys, inline comments, `alwaysApply: true`), askpass false positives, `qwen_go`/`qwen-work` process names, `@mention` mis-detected as import, `add-stage` notice ordering; adds leaf-file signature detection and regression tests. Test suite: 86 -> 99 cases. |
| **v0.3.0** | 2026-12-09 | Aligns auto-detection and supported tool ecosystem 1:1 with sister skill `project-architect` (15 canonical international and Chinese AI tools + 7 official standard aliases): adds Windsurf, Trae, Cline, Continue, Tencent CodeBuddy / WorkBuddy (`CODEBUDDY.md`), Alibaba Qoder (`.qoder/rules/workspace-context.md` with automatic `trigger: always_on` YAML frontmatter injection and audit validation), Qwen Code CLI (`QWEN.md`), Tongyi Lingma (`.lingma/rules/workspace-context.md`), Baidu Comate / Zulu (`.comate/rules/workspace-context.mdr`), and iFlow CLI (`IFLOW.md`); adds `workbuddy`, `doubao`, `doubao-work`, `qwen-go`, `qwengo`, `qwenwork`, and `kimi` friendly aliases plus `ACTIVE_AGENT` / `CURRENT_AGENT` / `AGENT_TOOL` explicit overrides, terminal/askpass markers, and anchored ancestor-process detection while keeping `--tools current` 100% symmetric. Test suite: 79 -> 86 cases. |
| **v0.2.0** | 2026-12-09 | Major hardening & parity release: strengthened `resolve_within` (blocks null bytes, Windows drive paths, symlink loops) and mapped `PermissionError`/I/O failures cleanly to exit `2`; upgraded CommonMark-aware link/comment lexer, `STATUS.md` active-stage & anti-ghost-progress `[x]` auditing, 4-distinct-heading stage enforcement, and L1 `_workspace/*.md` auditing; added lossless marker recovery, symlink-safe `unlink`, 100% symmetric `--tools current` handling, `.mdc` `alwaysApply: true` enforcement, tailored domain stage playbooks wired with `[PREV_OUTPUTS_LINK]`, expanded topology guides, and 75+ unit tests. |
| **v0.1.0** | 2026-12-09 | Initial release. Introduces L0-L3 progressive-context scaffolding for non-engineering workflows, 5 built-in presets, `inventory` engineering-redirect guardrail, dynamic `add-stage`, consent-gated `link`/`unlink` pointers, read-only `audit` (broken links, stage contracts, unresolved placeholders, size budgets), and cross-platform unit tests. |

---

## License

Released under the [MIT License](./LICENSE).
