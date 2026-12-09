# Contributing to workspace-architect

Thank you for your interest in contributing to workspace-architect.

## Core Architectural Invariants

All contributions must adhere to the following design baselines:
1. **Zero External Runtime Dependencies**: Core helper scripts must use only the Python standard library unless external dependencies are explicitly justified.
2. **Zero Emoji Policy**: Code, comments, commit messages, templates, and documentation must not contain any emojis.
3. **Runtime Neutrality**: Skill guidance must work cleanly across Claude Code, Cursor, Gemini CLI, GitHub Copilot, and AGENTS.md compatible tools.
4. **Progressive Disclosure**: Keep L0 entry points lean; load stage context on demand and verify factual claims against source materials.

## Development and Testing

### Setup Environment
Requires Python 3.9 or higher. No third-party packages are required to run core tools.

To run tests:
```bash
# Run unit tests using Python standard unittest
python -m unittest discover -s tests -p "test_*.py" -v
```

### Code Style and Formatting
- Follow PEP 8 guidelines.
- Keep functions modular and single-purpose.
- Write unit tests for any new features, flags, or boundary edge cases.

## Commit Message Guidelines

We follow a strict, concise commit convention:
- Subject line: <= 50 characters, imperative mood, capitalized, no ending period.
- Blank line separating subject and body.
- Body: <= 72 characters per line, explaining the "why" and non-obvious context.
- No meta-commentary, no emojis, no diff duplication.

## Pull Request Process

1. Fork the repository and create your feature branch.
2. Ensure all automated unit tests pass locally.
3. Keep changes focused and atomic; avoid unrelated style edits.
4. Open a Pull Request with a clear description of the problem solved.
