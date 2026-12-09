# Example: Enterprise AI Coding Market Research Workspace

This example demonstrates a staged non-engineering workspace initialized and linked by `workspace-architect` v0.3.1 using the `research` preset.

## Directory Layout
- `CONTEXT.md`: Lean L0 entry point routing to `STATUS.md`, `_workspace/`, `materials/`, `archive/`, and all four `stages/`.
- `STATUS.md`: Current cold-start handoff log (shows stage `01-scope` `[x]` complete with `outputs/research-scope.md` and stage `02-sources` active).
- `_workspace/brief.md` & `_workspace/style-guide.md`: Shared scope, VP audience, deliverable bounds, and source-citation constraints.
- `materials/interview-notes.md`: Raw interview inputs.
- `stages/01-scope/` .. `stages/04-report/`: Domain-customized stage playbooks and `outputs/`.
- `AGENTS.md`, `CLAUDE.md`, & `.cursor/rules/workspace-context.mdc`: Linked tool pointers preserving custom researcher instructions outside `<!-- WORKSPACE CONTEXT START/END -->` and enforcing Cursor `alwaysApply: true`.

## Verification
To verify links, stage contracts, `STATUS.md` active-stage & anti-ghost-progress checks, pointer sync, `.mdc` frontmatter, and context budgets:
```bash
python ../../scripts/scaffold_workspace.py audit --dir . --strict
```
