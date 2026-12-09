# Example: Enterprise AI Coding Market Research Workspace

This example demonstrates a staged non-engineering workspace initialized and linked by `workspace-architect` using the `research` preset.

## Directory Layout
- `CONTEXT.md`: Lean L0 entry point routing to `STATUS.md`, `_workspace/`, `materials/`, and all four `stages/`.
- `STATUS.md`: Current cold-start handoff log (shows stage `01-scope` completed and stage `02-sources` active).
- `_workspace/brief.md` & `_workspace/style-guide.md`: Shared scope, audience, and source-citation constraints.
- `materials/interview-notes.md`: Raw interview inputs.
- `stages/01-scope/` .. `stages/04-report/`: Self-contained stage playbooks and `outputs/`.
- `AGENTS.md` & `CLAUDE.md`: Linked tool pointers preserving custom researcher instructions outside `<!-- WORKSPACE CONTEXT START/END -->`.

## Verification
To verify links, stage contracts, pointer sync, and context budgets:
```bash
python ../../scripts/scaffold_workspace.py audit --dir . --strict
```
