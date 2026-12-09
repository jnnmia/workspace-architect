#!/usr/bin/env python3
"""
Workspace Architect — Multi-Stage Knowledge Workspace & Progressive Context Scaffolder.
Uses only Python standard library (zero external dependencies, Python 3.9+).

Exit codes (scripted callers should branch on exit codes, not stdout text):
  0: Success (including read-only detect/inventory with zero traces found).
  1: Rule/validation failure (audit errors or --strict warnings, unknown tool key,
     missing CONTEXT.md on link --strict, detect --fail-if-empty, invalid stage slug).
  2: Filesystem/CLI/I/O error (missing or non-directory --dir, directory collision,
     non-UTF-8 file, missing template, symlink/path escape, missing required flags,
     or negative integer arguments).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
from collections.abc import Mapping
from pathlib import Path

WORKSPACE_START_MARKER = "<!-- WORKSPACE CONTEXT START -->"
WORKSPACE_END_MARKER = "<!-- WORKSPACE CONTEXT END -->"
STAGES_START_MARKER = "<!-- STAGES START -->"
STAGES_END_MARKER = "<!-- STAGES END -->"


class WorkspaceIOError(RuntimeError):
    """Raised when a workspace file/path operation fails I/O, encoding, or safety checks."""


def normalise_newlines(text: str) -> str:
    """Collapse CRLF and lone CR into LF so output is platform-independent."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _safe_resolve(path: Path) -> Path:
    """Resolve a path, converting OSError / symlink-loop RuntimeError to WorkspaceIOError."""
    try:
        return path.resolve()
    except (OSError, RuntimeError) as exc:
        raise WorkspaceIOError(f"Cannot resolve path {path}: {exc}") from exc


def _safe_mkdir(path: Path) -> None:
    """Create directory tree, converting OSError to WorkspaceIOError."""
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise WorkspaceIOError(f"Cannot create directory {path}: {exc}") from exc


def _safe_unlink(path: Path) -> None:
    """Unlink a file, converting OSError to WorkspaceIOError."""
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        raise WorkspaceIOError(f"Cannot delete {path}: {exc}") from exc


def _is_symlink_or_junction(path: Path) -> bool:
    """Return True if path is a symlink or Windows NTFS junction."""
    if path.is_symlink():
        return True
    is_junction = getattr(os.path, "isjunction", None)
    if is_junction is not None:
        try:
            return bool(is_junction(path))
        except OSError:
            return False
    return False


def read_text(source: Path | str) -> str:
    """Read UTF-8 text strictly (stripping leading BOM) with LF-only newlines."""
    path = Path(source)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        if isinstance(exc, IsADirectoryError) or path.is_dir():
            raise WorkspaceIOError(f"Cannot read {path}: it is a directory, not a file.") from None
        raise WorkspaceIOError(f"Cannot read {path}: {exc}") from exc

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise WorkspaceIOError(
            f"{path} is not valid UTF-8 (offending byte at offset {exc.start}). "
            "Re-save the file as UTF-8 and retry."
        ) from exc

    return normalise_newlines(text)


def write_text(destination: Path | str, content: str) -> None:
    """Write UTF-8 text (no BOM) with LF-only newlines."""
    path = Path(destination)
    _safe_mkdir(path.parent)
    if path.is_dir():
        raise WorkspaceIOError(f"Cannot write {path}: it is a directory.")
    payload = normalise_newlines(content).encode("utf-8")
    try:
        path.write_bytes(payload)
    except OSError as exc:
        if isinstance(exc, IsADirectoryError) or path.is_dir():
            raise WorkspaceIOError(f"Cannot write {path}: it is a directory.") from None
        raise WorkspaceIOError(f"Cannot write {path}: {exc}") from exc


def resolve_within(root: Path, relative: str, flag: str) -> Path:
    """Resolve a workspace-relative path, rejecting absolutes, '..', and escaping symlinks.

    `root` must already be resolved by the caller.
    """
    candidate = Path(relative)

    if candidate.is_absolute():
        raise WorkspaceIOError(
            f"{flag} must stay inside the workspace root ({root}), "
            f"but '{relative}' is an absolute path."
        )

    parts = [p for p in candidate.parts if p not in ("", ".")]
    if ".." in parts:
        raise WorkspaceIOError(
            f"{flag} must stay inside the workspace root ({root}), "
            f"but '{relative}' climbs out of it."
        )

    joined = root.joinpath(*parts) if parts else root
    curr = root
    has_symlink = False
    for part in parts:
        curr = curr / part
        if _is_symlink_or_junction(curr):
            has_symlink = True
            break

    if not has_symlink:
        return joined

    resolved = _safe_resolve(joined)
    try:
        resolved.relative_to(root)
    except ValueError:
        raise WorkspaceIOError(
            f"{flag} resolves to {resolved}, outside the workspace root {root}."
        ) from None
    return resolved


PRESET_STAGES: dict[str, tuple[tuple[str, str, str, str, str], ...]] = {
    "general": (
        ("01-intake", "需求与素材接收", "汇总背景目标、受众边界与原始资料目录", "Intake & Framing", "Capture goals, audience boundaries, and input inventory"),
        ("02-research", "资料核查与提炼", "梳理一手事实依据、交叉印证结论与标注信息缺口", "Source Synthesis", "Extract verified facts, cross-checks, and open gaps"),
        ("03-draft", "结构设计与初稿撰写", "按大纲与语调规范产出结构化核心内容", "Structuring & Drafting", "Produce structured deliverable aligned with brief and tone"),
        ("04-review", "质量复核与交付归档", "完成事实复核、审计检查与最终交付打包", "Review & Delivery", "Verify claims, run audit checks, and finalize handoff"),
    ),
    "research": (
        ("01-scope", "研究范围与核心问题", "明确研究假设、评判维度与一手证据标准", "Research Scope", "Define core questions, evaluation criteria, and evidence bar"),
        ("02-sources", "一手资料搜集与摘录", "归档访谈纪要、官方数据与对照材料并标注出处", "Primary Sources", "Catalog interviews, benchmarks, and verifiable citations"),
        ("03-synthesis", "横向对比与结论综合", "形成对比矩阵、关键发现与反证分析", "Cross-Synthesis", "Build comparison matrices, findings, and counter-evidence"),
        ("04-report", "研究报告成稿与核验", "输出面向决策者的研究定稿并通过审计门禁", "Final Report", "Deliver executive-ready synthesis cleared by quality gate"),
    ),
    "writing": (
        ("01-outline", "选题立意与结构大纲", "确定核心论点、读者收益与章节结构", "Angle & Outline", "Lock thesis, reader takeaway, and section outline"),
        ("02-research", "论据素材与案例整理", "整理支撑论点的一手案例、引文与真实数据", "Supporting Evidence", "Gather verified examples, quotes, and source links"),
        ("03-draft", "正文撰写与节奏打磨", "基于大纲输出完整初稿并保持术语一致", "Drafting", "Write complete draft with consistent terminology and flow"),
        ("04-edit", "审校定稿与发布检查", "删减冗词、核对出处链接并产出可发布终稿", "Editing & Final", "Tighten prose, verify all links, and finalize publication copy"),
    ),
    "delivery": (
        ("01-discovery", "客户访谈与现状盘点", "对齐干系人诉求、约束条件与交付边界", "Discovery", "Align stakeholder goals, constraints, and acceptance scope"),
        ("02-proposal", "方案设计与里程碑规划", "形成可行方案、分工边界与风险预案", "Proposal & Plan", "Draft structured approach, milestones, and risk mitigations"),
        ("03-execution", "交付物制作与阶段评审", "按阶段输出交付件并记录关键确认决策", "Execution", "Produce client deliverables and capture review decisions"),
        ("04-handoff", "交付验收与复盘交接", "完成验收确认、操作指引与沉淀归档", "Handoff & Close", "Complete sign-off, runbooks, and final archive package"),
    ),
    "knowledge": (
        ("01-inbox", "原始输入归集与去重", "收集零散笔记与外部资料并初步分类", "Inbox Triage", "Collect incoming notes and materials for triage"),
        ("02-curate", "概念提炼与事实交叉验证", "整理结构化专题条目并校验内部引用关系", "Curation", "Distill structured notes and verify cross-references"),
        ("03-publish", "目录发布与定期巡检", "更新知识库索引、清理过时条目并执行断链审计", "Publish & Audit", "Update index, retire stale notes, and pass link audit"),
    ),
}

TOOL_TARGET_MAP: dict[str, str] = {
    "agents": "AGENTS.md",
    "claude": "CLAUDE.md",
    "gemini": "GEMINI.md",
    "cursor": ".cursor/rules/workspace-context.mdc",
    "copilot": ".github/copilot-instructions.md",
}

TOOL_SIGNATURES: dict[str, tuple[str, ...]] = {
    "agents": ("AGENTS.md",),
    "claude": ("CLAUDE.md", ".claude"),
    "gemini": ("GEMINI.md", ".gemini"),
    "cursor": (".cursor/rules/workspace-context.mdc", ".cursor/rules", ".cursor"),
    "copilot": (".github/copilot-instructions.md",),
}

FILE_ONLY_SIGNATURES: frozenset[str] = frozenset({
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    ".github/copilot-instructions.md",
    ".cursor/rules/workspace-context.mdc",
})

ACTIVE_AGENT_INDICATORS: dict[str, tuple[str, ...]] = {
    "claude": (
        "CLAUDE_CODE",
        "CLAUDECODE",
        "CLAUDE_CODE_ENTRYPOINT",
        "CLAUDE_CODE_SESSION_ID",
        "ANTHROPIC_CLAUDE_CODE",
    ),
    "cursor": (
        "CURSOR_AGENT",
        "CURSOR_TRACE_ID",
        "CURSOR_SESSION_ID",
        "CURSOR_CLI",
    ),
    "agents": (
        "ANTIGRAVITY_AGENT",
        "ANTIGRAVITY_CLI",
        "ANTIGRAVITY_SESSION",
        "ANTIGRAVITY_TRACE_ID",
        "CODEX_SANDBOX",
        "CODEX_THREAD_ID",
        "CODEX_CLI",
        "CODEX_CI",
        "OPENAI_CODEX",
    ),
    "gemini": (
        "GEMINI_CLI",
        "GEMINI_CODE_ASSIST",
        "GOOGLE_GEMINI_CLI",
    ),
    "copilot": (
        "GITHUB_COPILOT_CLI",
        "COPILOT_CLI",
    ),
}

ACTIVE_AGENT_PROCESS_PATTERNS: dict[str, tuple[str, ...]] = {
    "claude": ("claude",),
    "cursor": ("cursor",),
    "agents": ("antigravity", "codex"),
    "gemini": ("gemini",),
    "copilot": ("copilot",),
}

STAGE_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
STAGE_PREFIX_PATTERN = re.compile(r"^(\d+)-(.+)$")

KNOWLEDGE_EXTENSIONS: frozenset[str] = frozenset({
    ".md",
    ".mdx",
    ".txt",
    ".rst",
    ".org",
    ".tex",
    ".adoc",
    ".pdf",
    ".doc",
    ".docx",
    ".ppt",
    ".pptx",
    ".xls",
    ".xlsx",
    ".csv",
    ".tsv",
    ".html",
})

CODE_FILE_EXTENSIONS: frozenset[str] = frozenset({
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".c",
    ".cc",
    ".cpp",
    ".h",
    ".hpp",
    ".rb",
    ".php",
    ".cs",
    ".swift",
    ".sh",
})

CODE_MANIFEST_FILES: tuple[str, ...] = (
    "pyproject.toml",
    "package.json",
    "go.mod",
    "Cargo.toml",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "CMakeLists.txt",
    "Dockerfile",
)

INVENTORY_SKIP_DIRS: frozenset[str] = frozenset({
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    "target",
    ".tox",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
})


def contains_cjk(text: str) -> bool:
    """Return True if text contains CJK Unified Ideographs."""
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def _detect_ancestor_process_names() -> list[str]:
    """Walk parent process chain on Linux /proc and return ancestor process names."""
    if not sys.platform.startswith("linux"):
        return []
    names: list[str] = []
    seen: set[int] = set()
    pid = os.getppid()
    while pid > 1 and pid not in seen and len(names) < 16:
        seen.add(pid)
        stat_path = Path(f"/proc/{pid}/stat")
        if not stat_path.is_file():
            break
        try:
            raw = stat_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            break
        rparen = raw.rfind(")")
        lparen = raw.find("(")
        if lparen == -1 or rparen == -1 or rparen <= lparen:
            break
        comm = raw[lparen + 1 : rparen].strip().lower()
        if comm:
            names.append(comm)
        rest = raw[rparen + 2 :].split()
        if len(rest) < 2:
            break
        try:
            pid = int(rest[1])
        except ValueError:
            break
    return names


def detect_active_agents(env: Mapping[str, str] | None = None) -> list[tuple[str, str]]:
    """Return [(tool_key, reason)] for active coding agents in the current environment."""
    env_map = os.environ if env is None else env
    found: dict[str, str] = {}

    def _add(agent: str, reason: str) -> None:
        if agent not in found:
            found[agent] = reason

    for agent, var_names in ACTIVE_AGENT_INDICATORS.items():
        for var in var_names:
            val = env_map.get(var, "")
            if val:
                _add(agent, f"environment variable '{var}'")
                break

    term_prog = env_map.get("TERM_PROGRAM", "").lower()
    if term_prog == "cursor":
        _add("cursor", "TERM_PROGRAM=cursor")

    for var in ("VSCODE_GIT_ASKPASS_EXTRA_ARGS", "VSCODE_GIT_ASKPASS_MAIN"):
        lowered = env_map.get(var, "").lower()
        if re.search(r"(?:^|[/\\\s-])\.?cursor(?:[-.\s/\\]|$)", lowered):
            _add("cursor", f"IDE marker '{var}' containing 'cursor'")

    for proc in _detect_ancestor_process_names():
        for agent, patterns in ACTIVE_AGENT_PROCESS_PATTERNS.items():
            if any(pat in proc for pat in patterns):
                _add(agent, f"ancestor process '{proc}'")

    return list(found.items())


def detect_tool_signatures(target_dir: Path) -> dict[str, list[str]]:
    """Return {tool_key: [existing signature paths]} for target_dir (read-only)."""
    detected: dict[str, list[str]] = {}
    for tool, signatures in TOOL_SIGNATURES.items():
        hits = [
            sig
            for sig in signatures
            if ((target_dir / sig).is_file() if sig in FILE_ONLY_SIGNATURES else (target_dir / sig).exists())
        ]
        if hits:
            detected[tool] = hits
    return detected


def _resolve_target_tools(
    tools_arg: str,
    target_dir: Path,
    env: Mapping[str, str] | None = None,
    *,
    include_default_agents: bool = True,
) -> tuple[list[str], list[str]]:
    """Resolve comma-separated tool keys, expanding 'auto' and 'current'."""
    raw_keys = [t.strip().lower() for t in tools_arg.split(",") if t.strip()]
    has_auto = "auto" in raw_keys
    has_current = "current" in raw_keys

    if has_auto or has_current:
        active_pairs = detect_active_agents(env=env)
        active_keys = [agent for agent, _ in active_pairs]
        disk_keys = list(detect_tool_signatures(target_dir).keys()) if has_auto else []
        prefix = ["agents"] if include_default_agents else []
        auto_targets = list(dict.fromkeys(prefix + active_keys + disk_keys))
        current_targets = list(dict.fromkeys(prefix + active_keys))

        if has_auto:
            if not active_keys and not disk_keys:
                if include_default_agents:
                    print(
                        "[NOTICE] '--tools auto' found no active agent or on-disk trace; "
                        "only AGENTS.md is targeted.",
                        file=sys.stderr,
                    )
            else:
                print(f"[AUTO-DETECT] Expanded '--tools auto' to: {', '.join(auto_targets)}")

        if has_current:
            current_display = ", ".join(current_targets) if current_targets else "(none)"
            print(f"[AUTO-DETECT] Expanded '--tools current' to: {current_display}")

        expanded: list[str] = []
        for key in raw_keys:
            if key == "auto":
                expanded.extend(auto_targets)
            elif key == "current":
                expanded.extend(current_targets)
            else:
                expanded.append(key)
        raw_keys = expanded

    selected = list(dict.fromkeys(raw_keys))
    unknown = [t for t in selected if t not in TOOL_TARGET_MAP]
    return selected, unknown


def _ensure_mdc_frontmatter(text: str) -> str:
    """Ensure Cursor .mdc files start with YAML frontmatter containing alwaysApply: true."""
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                fm_lines = lines[1:i]
                has_apply = any(
                    re.match(r"^\s*alwaysApply\s*:", line) for line in fm_lines
                )
                if not has_apply:
                    fm_lines.append("alwaysApply: true")
                    return "\n".join(["---", *fm_lines, *lines[i:]]) + ("\n" if text.endswith("\n") else "")
                return text
    return f"---\nalwaysApply: true\n---\n\n{text.lstrip()}"


def _plan_marker_section(
    file_path: Path,
    start_marker: str,
    end_marker: str,
    section_content: str,
    is_mdc: bool = False,
) -> tuple[str, str]:
    """Compute (action, new_content) for upserting a marker block without writing."""
    block = f"{start_marker}\n{section_content.strip()}\n{end_marker}\n"
    action = "update"

    def _skip_eol(text: str, idx: int) -> int:
        if idx < len(text) and text[idx] == "\r":
            idx += 1
        if idx < len(text) and text[idx] == "\n":
            idx += 1
        return idx

    if file_path.exists():
        content = read_text(file_path)
        starts = content.count(start_marker)
        ends = content.count(end_marker)
        s = content.find(start_marker)
        e = content.find(end_marker)

        if starts == 1 and ends == 1 and s != -1 and e > s:
            end_pos = _skip_eol(content, e + len(end_marker))
            new_content = content[:s] + block + content[end_pos:]
        elif starts == 1 and ends == 0:
            new_content = content[:s] + block
        elif starts == 0 and ends == 1:
            end_pos = _skip_eol(content, e + len(end_marker))
            new_content = block + content[end_pos:]
        elif starts == 0 and ends == 0:
            sep = "\n\n" if content and not content.endswith("\n\n") else ("\n" if content and not content.endswith("\n") else "")
            new_content = content + sep + block
        else:
            parts: list[str] = []
            inserted = False
            pos = 0
            while pos < len(content):
                ns = content.find(start_marker, pos)
                ne = content.find(end_marker, pos)
                if ns == -1 and ne == -1:
                    parts.append(content[pos:])
                    break
                if ne != -1 and (ns == -1 or ne < ns):
                    parts.append(content[pos:ne])
                    pos = _skip_eol(content, ne + len(end_marker))
                    continue
                parts.append(content[pos:ns])
                if not inserted:
                    parts.append(block)
                    inserted = True
                end_after = content.find(end_marker, ns + len(start_marker))
                if end_after == -1:
                    break
                pos = _skip_eol(content, end_after + len(end_marker))
            new_content = "".join(parts) if inserted else block + "".join(parts)
    else:
        new_content = block
        action = "create"

    if is_mdc:
        new_content = _ensure_mdc_frontmatter(new_content)

    return action, new_content


def _upsert_marker_section(
    file_path: Path,
    start_marker: str,
    end_marker: str,
    section_content: str,
    is_mdc: bool = False,
) -> str:
    """Insert or replace content between markers. Returns 'create' or 'update'."""
    action, new_content = _plan_marker_section(
        file_path, start_marker, end_marker, section_content, is_mdc
    )
    write_text(file_path, new_content)
    return action


def _plan_eject_marker_section(
    file_path: Path,
    start_marker: str,
    end_marker: str,
    is_mdc: bool = False,
) -> tuple[str, str, bool]:
    """Compute (action, new_content, should_delete) for removing a marker block."""
    if not file_path.is_file():
        return "skip", "", False

    content = read_text(file_path)
    starts = content.count(start_marker)
    ends = content.count(end_marker)

    if starts == 0 and ends == 0:
        return "skip", content, False

    s = content.find(start_marker)
    e = content.find(end_marker)
    if starts != 1 or ends != 1 or e <= s:
        return "corrupted", content, False

    end_pos = e + len(end_marker)
    if end_pos < len(content) and content[end_pos] == "\r":
        end_pos += 1
    if end_pos < len(content) and content[end_pos] == "\n":
        end_pos += 1

    before = content[:s].rstrip()
    after = content[end_pos:].lstrip()

    if before and after:
        new_content = before + "\n\n" + after
    elif before:
        new_content = before + "\n"
    elif after:
        new_content = after
    else:
        new_content = ""

    stripped_residual = new_content.strip()
    if is_mdc:
        fm_match = re.match(
            r"^---[ \t]*\r?\n[ \t]*alwaysApply[ \t]*:[ \t]*true[ \t]*(?:#.*)?\r?\n---[ \t]*$",
            stripped_residual,
        )
        if fm_match or not stripped_residual:
            return "delete", "", True

    if not stripped_residual:
        return "delete", "", True

    return "update", new_content, False


def _extract_marker_block(
    text: str,
    start_marker: str = WORKSPACE_START_MARKER,
    end_marker: str = WORKSPACE_END_MARKER,
) -> tuple[str, str]:
    """Extract content between paired markers, returning ('none'|'corrupted'|'ok', body)."""
    starts = text.count(start_marker)
    ends = text.count(end_marker)
    if starts == 0 and ends == 0:
        return "none", ""
    s = text.find(start_marker)
    e = text.find(end_marker)
    if starts != 1 or ends != 1 or e <= s:
        return "corrupted", ""
    return "ok", text[s + len(start_marker) : e].strip()


def _load_asset_template(template_name: str) -> str:
    """Load a template from the sibling assets/templates directory."""
    script_dir = Path(__file__).resolve().parent
    template_path = script_dir.parent / "assets" / "templates" / template_name
    if not template_path.is_file():
        raise WorkspaceIOError(
            f"Template not found: {template_path}. "
            "Run this script from the skill root directory containing both 'scripts/' and 'assets/templates/'."
        )
    return read_text(template_path)


def _format_stage_title(slug: str) -> str:
    """Turn a stage directory slug such as '01-market-scan' into 'Market Scan'."""
    m = STAGE_PREFIX_PATTERN.match(slug)
    body = m.group(2) if m else slug
    return " ".join(part.capitalize() for part in re.split(r"[-_]+", body) if part) or slug


def _render_stage_row(stage_dir: str, title: str, goal: str) -> str:
    """Render one markdown table row for the CONTEXT.md Stage Route table."""
    safe_goal = goal.replace("|", "\\|").strip()
    safe_title = title.replace("|", "\\|").strip()
    return f"| `{stage_dir}` | {safe_goal} | [{safe_title}](stages/{stage_dir}/CONTEXT.md) |"


def _validate_stage_slug(raw_slug: str, flag: str) -> str:
    """Validate that a stage slug uses only safe lowercase directory characters."""
    slug = raw_slug.strip().lower()
    if not slug or not STAGE_SLUG_PATTERN.match(slug):
        raise ValueError(
            f"Invalid stage slug '{raw_slug}' for {flag}: use lowercase letters, digits, '-' or '_' only."
        )
    return slug


def _build_stage_specs_for_init(
    preset: str,
    stages_arg: str,
    lang: str,
) -> list[tuple[str, str, str]]:
    """Build list of (stage_dir, title, goal) for cmd_init."""
    if not stages_arg.strip():
        specs: list[tuple[str, str, str]] = []
        for slug, zh_t, zh_g, en_t, en_g in PRESET_STAGES[preset]:
            specs.append((slug, en_t if lang == "en" else zh_t, en_g if lang == "en" else zh_g))
        return specs

    raw_items = [item.strip() for item in stages_arg.split(",") if item.strip()]
    if not raw_items:
        raise ValueError("--stages cannot be empty when specified.")

    specs = []
    seen_dirs: set[str] = set()
    next_num = 1
    for item in raw_items:
        slug = _validate_stage_slug(item, "--stages")
        m = STAGE_PREFIX_PATTERN.match(slug)
        if m:
            stage_dir = slug
            next_num = max(next_num, int(m.group(1)) + 1)
        else:
            stage_dir = f"{next_num:02d}-{slug}"
            next_num += 1
        if stage_dir in seen_dirs:
            raise ValueError(f"Duplicate stage directory name in --stages: '{stage_dir}'.")
        seen_dirs.add(stage_dir)
        title = _format_stage_title(stage_dir)
        goal = f"Execute {title} deliverables" if lang == "en" else f"完成 {title} 阶段输出与质量验收"
        specs.append((stage_dir, title, goal))
    return specs


def _render_stage_context(
    stage_dir: str,
    title: str,
    goal: str,
    next_hint: str,
    lang: str,
) -> str:
    """Render stage CONTEXT.md from the zh/en template."""
    tmpl_name = "stage-context-template.en.md" if lang == "en" else "stage-context-template.md"
    tmpl = _load_asset_template(tmpl_name)
    m = STAGE_PREFIX_PATTERN.match(stage_dir)
    stage_id = m.group(1) if m else stage_dir
    rendered = tmpl.replace("[STAGE_ID]", stage_id)
    rendered = rendered.replace("[STAGE_TITLE]", title)
    rendered = rendered.replace("[STAGE_GOAL]", goal)
    rendered = rendered.replace("[NEXT_STAGE_HINT]", next_hint)
    return rendered


def _write_if_allowed(
    path: Path,
    content: str,
    *,
    force: bool,
    label: str,
) -> None:
    """Write path unless it exists and force is False; reject directory collisions."""
    if path.is_dir():
        raise WorkspaceIOError(f"Cannot write {path}: it is a directory, not a file.")
    if path.exists() and not force:
        print(f"[SKIP] {label} already exists: {path}")
        return
    write_text(path, content)
    print(f"[CREATED] {label}: {path}")


def cmd_init(args: argparse.Namespace) -> int:
    """Initialize a staged knowledge workspace with L0/L1/L2 scaffolding."""
    try:
        stage_specs = _build_stage_specs_for_init(
            getattr(args, "preset", "general"),
            getattr(args, "stages", ""),
            getattr(args, "lang", "zh"),
        )
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    target_dir = _safe_resolve(Path(args.dir))
    created_root = not target_dir.is_dir()
    _safe_mkdir(target_dir)
    if created_root:
        print(f"[NOTICE] Target directory did not exist; created: {target_dir}")

    lang = getattr(args, "lang", "zh") or "zh"
    suffix = ".en.md" if lang == "en" else ".md"
    ws_name = args.name or target_dir.name
    default_goal = (
        "Structured multi-stage knowledge workspace"
        if lang == "en"
        else "多阶段非工程知识与交付工作区"
    )
    goal = args.goal or default_goal
    force = bool(getattr(args, "force", False))

    # Build directories safely within workspace root
    ws_meta_dir = resolve_within(target_dir, "_workspace", "--dir")
    materials_dir = resolve_within(target_dir, "materials", "--dir")
    archive_dir = resolve_within(target_dir, "archive", "--dir")
    stages_root = resolve_within(target_dir, "stages", "--dir")
    for directory in (ws_meta_dir, materials_dir, archive_dir, stages_root):
        _safe_mkdir(directory)

    _write_if_allowed(
        resolve_within(target_dir, "materials/.gitkeep", "--dir"),
        "",
        force=force,
        label="Materials keepfile",
    )
    _write_if_allowed(
        resolve_within(target_dir, "archive/.gitkeep", "--dir"),
        "",
        force=force,
        label="Archive keepfile",
    )

    # Render L0 CONTEXT.md
    rows = "\n".join(_render_stage_row(sd, t, g) for sd, t, g in stage_specs)
    l0_tmpl = _load_asset_template(f"context-l0-template{suffix}")
    l0_rendered = (
        l0_tmpl.replace("[WORKSPACE_NAME]", ws_name)
        .replace("[WORKSPACE_GOAL]", goal)
        .replace("[STAGE_TABLE_ROWS]", rows)
    )
    _write_if_allowed(
        resolve_within(target_dir, "CONTEXT.md", "--dir"),
        l0_rendered,
        force=force,
        label="Root CONTEXT.md",
    )

    # Render STATUS.md, brief.md, style-guide.md
    first_stage = stage_specs[0][0]
    status_tmpl = _load_asset_template(f"status-template{suffix}")
    status_rendered = status_tmpl.replace("[WORKSPACE_NAME]", ws_name).replace("[FIRST_STAGE]", first_stage)
    _write_if_allowed(
        resolve_within(target_dir, "STATUS.md", "--dir"),
        status_rendered,
        force=force,
        label="STATUS.md",
    )

    brief_tmpl = _load_asset_template(f"brief-template{suffix}")
    brief_rendered = brief_tmpl.replace("[WORKSPACE_NAME]", ws_name).replace("[WORKSPACE_GOAL]", goal)
    _write_if_allowed(
        resolve_within(target_dir, "_workspace/brief.md", "--dir"),
        brief_rendered,
        force=force,
        label="Brief",
    )

    style_tmpl = _load_asset_template(f"style-guide-template{suffix}")
    style_rendered = style_tmpl.replace("[WORKSPACE_NAME]", ws_name)
    _write_if_allowed(
        resolve_within(target_dir, "_workspace/style-guide.md", "--dir"),
        style_rendered,
        force=force,
        label="Style guide",
    )

    # Create stages/<stage_dir>/CONTEXT.md and outputs/.gitkeep
    for idx, (stage_dir, title, s_goal) in enumerate(stage_specs):
        stage_path = resolve_within(target_dir, f"stages/{stage_dir}", "--stages")
        outputs_path = resolve_within(target_dir, f"stages/{stage_dir}/outputs", "--stages")
        _safe_mkdir(stage_path)
        _safe_mkdir(outputs_path)
        _write_if_allowed(
            resolve_within(target_dir, f"stages/{stage_dir}/outputs/.gitkeep", "--stages"),
            "",
            force=force,
            label=f"Stage outputs keepfile ({stage_dir})",
        )

        if idx + 1 < len(stage_specs):
            next_dir = stage_specs[idx + 1][0]
            next_hint = (
                f"Advance to stages/{next_dir}/CONTEXT.md"
                if lang == "en"
                else f"推进至下一阶段 stages/{next_dir}/CONTEXT.md"
            )
        else:
            next_hint = (
                "Final stage complete; mark STATUS.md as completed and run audit."
                if lang == "en"
                else "已到最后阶段；在 STATUS.md 标记完成并执行只读审计。"
            )

        stage_ctx_content = _render_stage_context(stage_dir, title, s_goal, next_hint, lang)
        _write_if_allowed(
            resolve_within(target_dir, f"stages/{stage_dir}/CONTEXT.md", "--stages"),
            stage_ctx_content,
            force=force,
            label=f"Stage context ({stage_dir})",
        )

    print(f"\n[SUCCESS] Workspace '{ws_name}' scaffolded with {len(stage_specs)} stage(s).")
    return 0


def cmd_add_stage(args: argparse.Namespace) -> int:
    """Add a numbered workflow stage directory and update root CONTEXT.md table."""
    target_dir = _safe_resolve(Path(args.dir))
    if not target_dir.is_dir():
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    try:
        raw_slug = _validate_stage_slug(args.name, "--name")
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    stages_root = resolve_within(target_dir, "stages", "--dir")
    _safe_mkdir(stages_root)

    context_file = resolve_within(target_dir, "CONTEXT.md", "--dir")
    existing_l0_text = read_text(context_file) if context_file.is_file() else ""

    lang_arg = getattr(args, "lang", None)
    if lang_arg in ("zh", "en"):
        lang = lang_arg
    elif existing_l0_text:
        lang = "zh" if contains_cjk(existing_l0_text) else "en"
    else:
        lang = "zh"

    m = STAGE_PREFIX_PATTERN.match(raw_slug)
    if m:
        stage_dir = raw_slug
    else:
        max_num = 0
        for entry in stages_root.iterdir():
            if entry.is_dir():
                pm = STAGE_PREFIX_PATTERN.match(entry.name)
                if pm:
                    max_num = max(max_num, int(pm.group(1)))
        stage_dir = f"{max_num + 1:02d}-{raw_slug}"

    title = args.title.strip() if getattr(args, "title", "").strip() else _format_stage_title(stage_dir)
    goal = (
        args.goal.strip()
        if getattr(args, "goal", "").strip()
        else (f"Execute {title} deliverables" if lang == "en" else f"完成 {title} 阶段输出与质量验收")
    )
    next_hint = (
        "Record completed deliverables in STATUS.md and run audit."
        if lang == "en"
        else "在 STATUS.md 更新阶段产物记录，并运行只读审计检查。"
    )

    stage_path = resolve_within(target_dir, f"stages/{stage_dir}", "--name")
    outputs_path = resolve_within(target_dir, f"stages/{stage_dir}/outputs", "--name")
    _safe_mkdir(stage_path)
    _safe_mkdir(outputs_path)

    force = bool(getattr(args, "force", False))
    _write_if_allowed(
        resolve_within(target_dir, f"stages/{stage_dir}/outputs/.gitkeep", "--name"),
        "",
        force=force,
        label=f"Stage outputs keepfile ({stage_dir})",
    )
    stage_ctx_content = _render_stage_context(stage_dir, title, goal, next_hint, lang)
    _write_if_allowed(
        resolve_within(target_dir, f"stages/{stage_dir}/CONTEXT.md", "--name"),
        stage_ctx_content,
        force=force,
        label=f"Stage context ({stage_dir})",
    )

    if context_file.is_dir():
        raise WorkspaceIOError(f"Cannot update {context_file}: it is a directory.")
    if context_file.is_file():
        marker_state, block = _extract_marker_block(
            existing_l0_text, STAGES_START_MARKER, STAGES_END_MARKER
        )
        if marker_state == "ok":
            stage_link = f"stages/{stage_dir}/CONTEXT.md"
            if stage_link not in block:
                new_row = _render_stage_row(stage_dir, title, goal)
                updated_block = f"{block}\n{new_row}" if block else new_row
                _upsert_marker_section(
                    context_file,
                    STAGES_START_MARKER,
                    STAGES_END_MARKER,
                    updated_block,
                )
                print(f"[UPDATED] Stage route in CONTEXT.md: {stage_dir}")
        elif marker_state == "corrupted":
            print(
                f"[WARN] Skipped updating CONTEXT.md Stage Route: corrupted {STAGES_START_MARKER} / {STAGES_END_MARKER} markers.",
                file=sys.stderr,
            )

    print(f"\n[SUCCESS] Stage '{stage_dir}' is ready.")
    return 0


def _format_md_destination(dest: str) -> str:
    """Wrap a markdown link destination in <...> if it contains spaces, parens, or angles."""
    if any(ch.isspace() or ch in "()<>" for ch in dest):
        safe = dest.replace("<", "%3C").replace(">", "%3E")
        return f"<{safe}>"
    return dest


def build_pointer_content(
    tool: str,
    dest_file: Path,
    target_dir: Path,
    context_file: Path,
    status_file: Path,
    lang: str,
) -> str:
    """Render a lightweight pointer block referencing root CONTEXT.md and STATUS.md."""
    if tool == "claude":
        return "@CONTEXT.md"
    if tool == "gemini":
        return "@./CONTEXT.md"

    rel_ctx = _format_md_destination(
        os.path.relpath(context_file, dest_file.parent).replace("\\", "/")
    )
    rel_status = _format_md_destination(
        os.path.relpath(status_file, dest_file.parent).replace("\\", "/")
    )
    if lang == "zh":
        return (
            "## 工作区导航（自动挂载）\n"
            f"开始任何非工程任务前，MUST 先阅读根目录 L0 路由 [CONTEXT.md]({rel_ctx}) "
            f"与进度状态 [STATUS.md]({rel_status})，再按需加载当前活跃阶段的 `CONTEXT.md`。"
        )
    return (
        "## Workspace Navigation (Linked)\n"
        f"Before acting in this workspace, you MUST read the root L0 hub [CONTEXT.md]({rel_ctx}) "
        f"and handoff log [STATUS.md]({rel_status}), then load only the active stage `CONTEXT.md`."
    )


def cmd_detect(args: argparse.Namespace) -> int:
    """Report which AI tools a workspace shows evidence of using (read-only)."""
    target_dir = _safe_resolve(Path(args.dir))
    if not target_dir.is_dir():
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    active_agents = detect_active_agents()
    active_keys = [agent for agent, _ in active_agents]
    primary_agent = active_agents[0][0] if active_agents else None

    if getattr(args, "active_only", False):
        if primary_agent:
            print(primary_agent)
            return 0
        print("none")
        return 1 if getattr(args, "fail_if_empty", False) else 0

    detected = detect_tool_signatures(target_dir)
    if active_agents:
        summary = "; ".join(f"{agent} ({reason})" for agent, reason in active_agents)
        print(f"Active runtime agent : {summary}")
    else:
        print("Active runtime agent : none (no active agent environment detected)")

    print(f"Scanning {target_dir} for AI tool signatures\n")
    for tool in TOOL_TARGET_MAP:
        hits = detected.get(tool)
        if hits:
            print(f"  [FOUND]     {tool:<9} <- {', '.join(hits)}")
        else:
            print(f"  [no trace]  {tool:<9} (nothing on disk)")

    if not detected:
        if active_keys:
            print(
                f"\n[NOTICE] No tool signature found on disk, though active runtime agent(s) "
                f"detected: {', '.join(active_keys)}.\n"
                "         Evidence only, not consent - ask the user before linking.",
                file=sys.stderr,
            )
        else:
            print(
                "\n[NOTICE] No supported AI tool signature found. Ask the user which tools they use "
                "before running 'link'.",
                file=sys.stderr,
            )
        if getattr(args, "fail_if_empty", False):
            return 1
        suggested = list(dict.fromkeys(["agents"] + active_keys)) if active_keys else []
    else:
        print(f"\n[SUCCESS] Found traces of {len(detected)} tool(s): {', '.join(detected)}")
        print("Evidence only, not consent: confirm target subset with the user before linking.")
        suggested = list(dict.fromkeys(list(detected.keys()) + active_keys))

    next_tools = ",".join(suggested) if suggested else "agents"
    print("\nNext step, after user confirmation:")
    print(f"  python scripts/scaffold_workspace.py link --dir \"{target_dir}\" --tools \"{next_tools}\" --strict --dry-run")
    return 0


def cmd_link(args: argparse.Namespace) -> int:
    """Mount lightweight workspace context pointers into confirmed AI tool files."""
    target_dir = _safe_resolve(Path(args.dir))
    if not target_dir.is_dir():
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    raw_ctx = target_dir / "CONTEXT.md"
    context_file = resolve_within(target_dir, "CONTEXT.md", "--dir")
    if context_file.is_dir():
        raise WorkspaceIOError(f"Cannot inspect {context_file}: it is a directory, not a file.")

    status_file = resolve_within(target_dir, "STATUS.md", "--dir")
    strict = bool(getattr(args, "strict", False))

    lang = "en"
    if not context_file.exists():
        msg = "CONTEXT.md does not exist in workspace; linked pointers will not resolve until init runs."
        if strict:
            print(f"[FAIL] Linking aborted due to --strict flag: {msg}", file=sys.stderr)
            return 1
        print(f"[WARN] {msg}", file=sys.stderr)
    else:
        ctx_text = read_text(context_file)
        lang = "zh" if contains_cjk(ctx_text) else "en"

    selected_tools, unknown_tools = _resolve_target_tools(args.tools, target_dir)
    linked_count = 0

    for tool in selected_tools:
        if tool not in TOOL_TARGET_MAP:
            continue
        rel_path = TOOL_TARGET_MAP[tool]
        dest_file = resolve_within(target_dir, rel_path, "--tools")
        if dest_file.is_dir():
            raise WorkspaceIOError(f"Cannot write {dest_file}: it is a directory, not a file.")
        is_mdc = rel_path.endswith(".mdc")
        pointer_body = build_pointer_content(
            tool, dest_file, target_dir, context_file, status_file, lang
        )

        if getattr(args, "dry_run", False):
            action, planned = _plan_marker_section(
                dest_file,
                WORKSPACE_START_MARKER,
                WORKSPACE_END_MARKER,
                pointer_body,
                is_mdc,
            )
            before = dest_file.stat().st_size if dest_file.is_file() else 0
            after = len(planned.encode("utf-8"))
            print(f"[DRY-RUN] would {action} {dest_file} ({before} -> {after} bytes, {after - before:+d})")
        else:
            action = _upsert_marker_section(
                dest_file,
                WORKSPACE_START_MARKER,
                WORKSPACE_END_MARKER,
                pointer_body,
                is_mdc,
            )
            print(f"[{'CREATED' if action == 'create' else 'UPDATED'}] tool pointer: {dest_file}")
        linked_count += 1

    for tool in unknown_tools:
        print(
            f"[ERROR] Unknown tool key: '{tool}'. Supported: {', '.join(TOOL_TARGET_MAP)}",
            file=sys.stderr,
        )

    if linked_count == 0:
        print("[ERROR] No tool context file was linked.", file=sys.stderr)
        return 1

    if unknown_tools:
        print(
            f"\n[FAIL] Linked {linked_count} file(s), but {len(unknown_tools)} tool key(s) were rejected.",
            file=sys.stderr,
        )
        return 1

    if getattr(args, "dry_run", False):
        print(
            f"\n[SUCCESS] Preview complete: {linked_count} file(s) would be affected.\n"
            "[DRY-RUN] Nothing was written. Re-run without --dry-run to apply.\n"
            f"          To roll back an applied change, run `unlink` or delete between\n"
            f"          {WORKSPACE_START_MARKER} and {WORKSPACE_END_MARKER}."
        )
    else:
        print(f"\n[SUCCESS] Successfully linked workspace pointers into {linked_count} tool file(s).")
    return 0


def cmd_unlink(args: argparse.Namespace) -> int:
    """Safely remove managed workspace pointer blocks from specified tool files."""
    target_dir = _safe_resolve(Path(args.dir))
    if not target_dir.is_dir():
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    selected_tools, unknown_tools = _resolve_target_tools(
        args.tools, target_dir, include_default_agents=False
    )

    unlinked_count = 0
    for tool in selected_tools:
        if tool not in TOOL_TARGET_MAP:
            continue
        rel_path = TOOL_TARGET_MAP[tool]
        dest_file = resolve_within(target_dir, rel_path, "--tools")
        is_mdc = rel_path.endswith(".mdc")

        if dest_file.is_dir():
            raise WorkspaceIOError(f"Cannot unlink {dest_file}: it is a directory, not a file.")
        if not dest_file.exists():
            print(f"[SKIP] target file does not exist: {dest_file}")
            continue

        action, cleaned_content, should_delete = _plan_eject_marker_section(
            dest_file,
            WORKSPACE_START_MARKER,
            WORKSPACE_END_MARKER,
            is_mdc,
        )

        if action == "skip":
            print(f"[SKIP] no workspace context markers found in: {dest_file}")
            continue

        if action == "corrupted":
            print(
                f"[WARN] Skipped {dest_file}: unpaired or corrupted boundary markers "
                f"({WORKSPACE_START_MARKER} / {WORKSPACE_END_MARKER}).",
                file=sys.stderr,
            )
            continue

        if getattr(args, "dry_run", False):
            if should_delete:
                print(f"[DRY-RUN] would delete {dest_file} (no custom user content remains)")
            else:
                before_size = dest_file.stat().st_size
                after_size = len(cleaned_content.encode("utf-8"))
                print(
                    f"[DRY-RUN] would update {dest_file} "
                    f"({before_size} -> {after_size} bytes, {after_size - before_size:+d})"
                )
        else:
            if should_delete:
                _safe_unlink(dest_file)
                print(f"[DELETED] empty tool pointer file: {dest_file}")
                parent = dest_file.parent
                while parent != target_dir and target_dir in parent.parents:
                    try:
                        parent.rmdir()
                    except OSError:
                        break
                    parent = parent.parent
            else:
                write_text(dest_file, cleaned_content)
                print(f"[UPDATED] stripped workspace pointer from: {dest_file}")
        unlinked_count += 1

    for tool in unknown_tools:
        print(
            f"[ERROR] Unknown tool key: '{tool}'. Supported: {', '.join(TOOL_TARGET_MAP)}",
            file=sys.stderr,
        )

    if unknown_tools:
        return 1

    if getattr(args, "dry_run", False):
        print(f"\n[SUCCESS] Preview complete: {unlinked_count} file(s) would be cleaned.")
    else:
        print(f"\n[SUCCESS] Successfully unlinked workspace pointers from {unlinked_count} file(s).")
    return 0


_MD_LINK_RE = re.compile(
    r'\[(?:[^\[\]\n]|\[[^\[\]\n]*\])*\]\([ \t]*'
    r'(<[^<>\n]+>|(?:[^\s()<>]|\\.|(?:\((?:[^\s()<>]|\\.)*\)))+)'
    r'(?:[ \t]+(?:"[^"\n]*"|\'[^\'\n]*\'|\([^)\n]*\)))?[ \t]*\)'
)
_AT_IMPORT_RE = re.compile(r"(?m)^[ \t]*@(\S+\.(?:md|mdc))[ \t]*$", re.IGNORECASE)
_PLACEHOLDER_RE = re.compile(r"\[([A-Z0-9_]{3,})\]")


def _strip_fenced_code_blocks(text: str) -> str:
    """Drop CommonMark fenced code block bodies so snippets are not audited as links."""
    out: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        m = re.match(r"^[ \t]*(`{3,}|~{3,})(.*)$", line)
        if m:
            marker, info = m.group(1), m.group(2)
            if not in_fence:
                if not (marker[0] == "`" and "`" in info):
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
                    continue
            elif marker[0] == fence_char and len(marker) >= fence_len and not info.strip():
                in_fence = False
                fence_char = ""
                fence_len = 0
                continue
        if not in_fence:
            out.append(line)
    return "\n".join(out)


def _strip_inline_code_spans(text: str) -> str:
    """Remove inline backtick code spans without letting unclosed backticks cross paragraphs."""
    paragraphs = re.split(r"(\r?\n[ \t]*\r?\n)", text)
    pattern = re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.DOTALL)
    return "".join(
        part if i % 2 == 1 else pattern.sub("", part)
        for i, part in enumerate(paragraphs)
    )


def _estimate_tokens(text: str) -> int:
    """Estimate token count deterministically for mixed CJK and ASCII text."""
    cjk_chars = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other_chars = len(text) - cjk_chars
    return int(cjk_chars + other_chars / 4)


def _find_unresolved_placeholders(text: str) -> list[str]:
    """Return template-shaped [UPPER_SNAKE] tokens while ignoring prose like [TODO]."""
    cleaned = _strip_fenced_code_blocks(text)
    cleaned = _strip_inline_code_spans(cleaned)
    tokens = _PLACEHOLDER_RE.findall(cleaned)
    return list(dict.fromkeys(t for t in tokens if "_" in t and len(t) >= 6))


def _check_workspace_links(file_path: Path, text: str, target_dir: Path) -> tuple[list[str], list[str]]:
    """Verify markdown links and @import targets stay within target_dir.

    Returns (errors, resolved_rel_targets).
    """
    errors: list[str] = []
    seen_rel_targets: list[str] = []
    cleaned = _strip_fenced_code_blocks(text)
    cleaned = re.sub(r"<!--.*?-->", "", cleaned, flags=re.DOTALL)
    cleaned_links = _strip_inline_code_spans(cleaned)
    rel_display = os.path.relpath(file_path, target_dir).replace("\\", "/")

    for match in _MD_LINK_RE.finditer(cleaned_links):
        raw_target = match.group(1).strip()
        if raw_target.startswith("<") and raw_target.endswith(">"):
            raw_target = raw_target[1:-1].strip()
        if not raw_target or raw_target.startswith("#"):
            continue
        if any(ch in raw_target for ch in ("{", "}", "[", "]")):
            continue
        if re.match(r"^(?:https?|mailto|tel|data):", raw_target, re.IGNORECASE):
            continue

        path_part = urllib.parse.unquote(raw_target.split("#", 1)[0].split("?", 1)[0])
        if not path_part:
            continue
        if path_part.startswith("/") or Path(path_part).is_absolute():
            errors.append(
                f"{rel_display}: link '{raw_target}' must be workspace-relative, not absolute."
            )
            continue

        try:
            resolved = (file_path.parent / path_part).resolve()
        except (OSError, RuntimeError) as exc:
            errors.append(f"{rel_display}: cannot resolve link '{raw_target}': {exc}")
            continue
        try:
            rel_resolved = resolved.relative_to(target_dir).as_posix()
        except ValueError:
            errors.append(f"{rel_display}: link '{raw_target}' escapes workspace root ({target_dir}).")
            continue
        if not resolved.exists():
            errors.append(f"{rel_display}: broken link target '{raw_target}' (expected at {resolved}).")
        else:
            seen_rel_targets.append(rel_resolved)

    for raw_imp in _AT_IMPORT_RE.findall(cleaned_links):
        imp_path = urllib.parse.unquote(raw_imp.strip())
        if imp_path.startswith("/") or Path(imp_path).is_absolute():
            errors.append(
                f"{rel_display}: import '@{raw_imp}' must be workspace-relative, not absolute."
            )
            continue

        try:
            resolved = (file_path.parent / imp_path).resolve()
        except (OSError, RuntimeError) as exc:
            errors.append(f"{rel_display}: cannot resolve import '@{raw_imp}': {exc}")
            continue
        try:
            rel_resolved = resolved.relative_to(target_dir).as_posix()
        except ValueError:
            errors.append(f"{rel_display}: import '@{raw_imp}' escapes workspace root ({target_dir}).")
            continue
        if not resolved.is_file():
            errors.append(f"{rel_display}: broken @import target '{raw_imp}' (expected at {resolved}).")
        else:
            seen_rel_targets.append(rel_resolved)

    return errors, seen_rel_targets


def cmd_audit(args: argparse.Namespace) -> int:
    """Audit workspace L0/L1/L2 files, links, stage gates, pointers, and budgets (read-only)."""
    target_dir = _safe_resolve(Path(args.dir))
    if not target_dir.is_dir():
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    errors: list[str] = []
    warnings: list[str] = []
    audited_files = 0
    max_l0_lines = getattr(args, "max_l0_lines", 120)
    max_stage_lines = getattr(args, "max_stage_lines", 120)
    max_tokens = getattr(args, "max_tokens", 3000)

    # 1. Root CONTEXT.md (L0 entry)
    raw_ctx = target_dir / "CONTEXT.md"
    ctx_file = resolve_within(target_dir, "CONTEXT.md", "--dir")
    ctx_links_targets: list[str] = []
    lang = "en"

    if ctx_file.is_dir():
        raise WorkspaceIOError(f"Cannot inspect {ctx_file}: it is a directory, not a file.")
    if ctx_file.exists():
        ctx_text = read_text(ctx_file)
        audited_files += 1
        lang = "zh" if contains_cjk(ctx_text) else "en"
        link_errs, ctx_links_targets = _check_workspace_links(ctx_file, ctx_text, target_dir)
        errors.extend(link_errs)

        placeholders = _find_unresolved_placeholders(ctx_text)
        if placeholders:
            warnings.append(
                f"CONTEXT.md contains unresolved placeholder(s): {', '.join(f'[{p}]' for p in placeholders)}."
            )

        line_count = len(ctx_text.splitlines())
        est_tokens = _estimate_tokens(ctx_text)
        if max_l0_lines > 0 and line_count > max_l0_lines:
            warnings.append(
                f"CONTEXT.md has {line_count} lines (budget: {max_l0_lines}); keep L0 entry lean."
            )
        if max_tokens > 0 and est_tokens > max_tokens:
            warnings.append(f"CONTEXT.md estimated at ~{est_tokens} tokens (budget: {max_tokens}).")
    elif _is_symlink_or_junction(raw_ctx):
        errors.append(f"CONTEXT.md: broken symlink target ({ctx_file}).")
    else:
        errors.append("CONTEXT.md not found (workspace L0 entry is missing).")

    # 2. STATUS.md & _workspace/*.md
    raw_status = target_dir / "STATUS.md"
    status_file = resolve_within(target_dir, "STATUS.md", "--dir")
    if status_file.is_dir():
        raise WorkspaceIOError(f"Cannot inspect {status_file}: it is a directory, not a file.")
    if status_file.exists():
        status_text = read_text(status_file)
        audited_files += 1
        link_errs, _ = _check_workspace_links(status_file, status_text, target_dir)
        errors.extend(link_errs)
        placeholders = _find_unresolved_placeholders(status_text)
        if placeholders:
            warnings.append(
                f"STATUS.md contains unresolved placeholder(s): {', '.join(f'[{p}]' for p in placeholders)}."
            )
        est_tokens = _estimate_tokens(status_text)
        if max_tokens > 0 and est_tokens > max_tokens:
            warnings.append(f"STATUS.md estimated at ~{est_tokens} tokens (budget: {max_tokens}).")
    elif _is_symlink_or_junction(raw_status):
        errors.append(f"STATUS.md: broken symlink target ({status_file}).")
    else:
        warnings.append("STATUS.md not found (cold-start handoff status file missing).")

    for meta_rel in ("_workspace/brief.md", "_workspace/style-guide.md"):
        raw_meta = target_dir / meta_rel
        if raw_meta.exists() or _is_symlink_or_junction(raw_meta):
            meta_file = resolve_within(target_dir, meta_rel, "--dir")
            if meta_file.is_dir():
                errors.append(f"{meta_rel}: expected a file, found a directory.")
            elif meta_file.exists():
                meta_text = read_text(meta_file)
                audited_files += 1
                link_errs, _ = _check_workspace_links(meta_file, meta_text, target_dir)
                errors.extend(link_errs)
                placeholders = _find_unresolved_placeholders(meta_text)
                if placeholders:
                    warnings.append(
                        f"{meta_rel} contains unresolved placeholder(s): {', '.join(f'[{p}]' for p in placeholders)}."
                    )
            else:
                errors.append(f"{meta_rel}: broken symlink target ({meta_file}).")

    # 3. Stages directories and stage CONTEXT.md contracts
    raw_stages = target_dir / "stages"
    if raw_stages.exists() or _is_symlink_or_junction(raw_stages):
        stages_dir = resolve_within(target_dir, "stages", "--dir")
        if stages_dir.is_dir():
            for stage_entry in sorted(stages_dir.iterdir(), key=lambda p: p.name):
                if not stage_entry.is_dir():
                    continue
                stage_rel = f"stages/{stage_entry.name}/CONTEXT.md"
                raw_stage_ctx = target_dir / stage_rel
                stage_ctx = resolve_within(target_dir, stage_rel, "--dir")
                if stage_ctx.is_dir():
                    errors.append(f"{stage_rel}: expected a file, found a directory.")
                    continue
                if not stage_ctx.exists():
                    if _is_symlink_or_junction(raw_stage_ctx):
                        errors.append(f"{stage_rel}: broken symlink target ({stage_ctx}).")
                    else:
                        errors.append(f"stages/{stage_entry.name}: missing stage CONTEXT.md.")
                    continue

                stage_text = read_text(stage_ctx)
                audited_files += 1
                link_errs, _ = _check_workspace_links(stage_ctx, stage_text, target_dir)
                errors.extend(link_errs)

                # Validate required stage sections
                has_inputs = bool(re.search(r"(?im)^##\s+.*(?:inputs?|输入)", stage_text))
                has_outputs = bool(re.search(r"(?im)^##\s+.*(?:outputs?|输出产物)", stage_text))
                has_gate = bool(re.search(r"(?im)^##\s+.*(?:quality\s*gate|评审卡点)", stage_text))
                missing_secs = []
                if not has_inputs:
                    missing_secs.append("Inputs")
                if not has_outputs:
                    missing_secs.append("Outputs")
                if not has_gate:
                    missing_secs.append("Quality Gate")
                if missing_secs:
                    errors.append(
                        f"{stage_rel}: missing required stage section(s): {', '.join(missing_secs)}."
                    )

                placeholders = _find_unresolved_placeholders(stage_text)
                if placeholders:
                    warnings.append(
                        f"{stage_rel} contains unresolved placeholder(s): {', '.join(f'[{p}]' for p in placeholders)}."
                    )

                if ctx_file.is_file():
                    expected_link = f"stages/{stage_entry.name}/CONTEXT.md"
                    if expected_link not in ctx_links_targets:
                        warnings.append(
                            f"stages/{stage_entry.name} is not referenced in root CONTEXT.md."
                        )

                s_lines = len(stage_text.splitlines())
                s_tokens = _estimate_tokens(stage_text)
                if max_stage_lines > 0 and s_lines > max_stage_lines:
                    warnings.append(
                        f"{stage_rel} has {s_lines} lines (budget: {max_stage_lines}); keep stage instructions concise."
                    )
                if max_tokens > 0 and s_tokens > max_tokens:
                    warnings.append(
                        f"{stage_rel} estimated at ~{s_tokens} tokens (budget: {max_tokens})."
                    )

    # 4. Tool pointer files
    tools_arg = getattr(args, "tools", None)
    tool_entries: list[tuple[str, str, Path]] = []
    if tools_arg is not None:
        if not any(tok.strip() for tok in tools_arg.split(",")):
            msg = "No tool targets specified in --tools."
            print(f"[ERROR] {msg}", file=sys.stderr)
            errors.append(msg)
        else:
            selected_tools, unknown_tools = _resolve_target_tools(
                tools_arg, target_dir, include_default_agents=False
            )
            for tool in unknown_tools:
                msg = f"Unknown tool key: '{tool}'. Supported: {', '.join(TOOL_TARGET_MAP)}"
                print(f"[ERROR] {msg}", file=sys.stderr)
                errors.append(msg)
            for tool in selected_tools:
                if tool not in TOOL_TARGET_MAP:
                    continue
                rel = TOOL_TARGET_MAP[tool]
                raw = target_dir / rel
                dest = resolve_within(target_dir, rel, "--tools")
                if dest.is_dir():
                    errors.append(f"{rel}: expected a file, found a directory.")
                elif dest.exists():
                    tool_entries.append((tool, rel, dest))
                elif _is_symlink_or_junction(raw):
                    errors.append(f"{rel}: broken symlink target ({dest}).")
                else:
                    warnings.append(f"{rel}: requested tool context file does not exist.")
    else:
        for tool, rel in TOOL_TARGET_MAP.items():
            raw = target_dir / rel
            if raw.exists() or _is_symlink_or_junction(raw):
                dest = resolve_within(target_dir, rel, "--dir")
                if dest.is_dir():
                    errors.append(f"{rel}: expected a file, found a directory.")
                elif dest.exists():
                    tool_entries.append((tool, rel, dest))
                else:
                    errors.append(f"{rel}: broken symlink target ({dest}).")

    for tool, rel, tool_path in tool_entries:
        t_text = read_text(tool_path)
        audited_files += 1
        link_errs, _ = _check_workspace_links(tool_path, t_text, target_dir)
        errors.extend(link_errs)

        marker_state, actual_block = _extract_marker_block(
            t_text, WORKSPACE_START_MARKER, WORKSPACE_END_MARKER
        )
        if marker_state == "corrupted":
            errors.append(
                f"{rel}: unpaired or corrupted boundary markers "
                f"({WORKSPACE_START_MARKER} / {WORKSPACE_END_MARKER})."
            )
        elif marker_state == "ok":
            expected_pointer = build_pointer_content(
                tool, tool_path, target_dir, ctx_file, status_file, lang
            ).strip()
            if actual_block != expected_pointer:
                errors.append(
                    f"{rel}: linked workspace block is out of sync with workspace root; re-run link."
                )

        t_tokens = _estimate_tokens(t_text)
        if max_tokens > 0 and t_tokens > max_tokens:
            warnings.append(f"{rel} estimated at ~{t_tokens} tokens (budget: {max_tokens}).")

    for warning in warnings:
        print(f"[WARN] {warning}", file=sys.stderr)

    strict = bool(getattr(args, "strict", False))
    if errors or (strict and warnings):
        print("[FAIL] Workspace audit errors:")
        for err in errors:
            print(f"  - {err}")
        if strict and warnings:
            print("  - Audit failed under --strict due to warning(s) above.")
        return 1

    print(
        f"[PASS] Audited {audited_files} workspace file(s) and {len(tool_entries)} tool pointer file(s): "
        "links valid, structure healthy."
    )
    return 0


def collect_workspace_inventory(
    target_dir: Path,
    env: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Collect a deterministic, read-only inventory snapshot of target_dir."""
    knowledge_file_count = 0
    code_file_count = 0
    walked = 0
    walk_truncated = False

    for dirpath, dirnames, filenames in os.walk(target_dir):
        dirnames[:] = sorted(d for d in dirnames if d not in INVENTORY_SKIP_DIRS)
        for fname in sorted(filenames):
            walked += 1
            if walked > 5000:
                walk_truncated = True
                break
            suffix = Path(fname).suffix.lower()
            if suffix in CODE_FILE_EXTENSIONS:
                code_file_count += 1
            elif suffix in KNOWLEDGE_EXTENSIONS:
                knowledge_file_count += 1
        if walk_truncated:
            break

    code_manifests: list[str] = [
        name for name in sorted(CODE_MANIFEST_FILES) if (target_dir / name).is_file()
    ]
    if (target_dir / ".github" / "workflows").is_dir():
        code_manifests.append(".github/workflows")

    has_context_l0 = (target_dir / "CONTEXT.md").is_file()
    has_status = (target_dir / "STATUS.md").is_file()
    has_workspace_meta = (target_dir / "_workspace").is_dir()

    stage_dirs: list[str] = []
    raw_stages = target_dir / "stages"
    if raw_stages.exists() or _is_symlink_or_junction(raw_stages):
        resolved_stages = resolve_within(target_dir, "stages", "--dir")
        if resolved_stages.is_dir():
            stage_dirs = sorted(p.name for p in resolved_stages.iterdir() if p.is_dir())

    active_agents = [agent for agent, _ in detect_active_agents(env=env)]
    on_disk_tools = detect_tool_signatures(target_dir)

    tool_files: list[dict[str, object]] = []
    for tool, rel_path in TOOL_TARGET_MAP.items():
        ctx_path = target_dir / rel_path
        if ctx_path.exists() or _is_symlink_or_junction(ctx_path):
            resolved_tool = resolve_within(target_dir, rel_path, "--dir")
            if resolved_tool.is_file():
                text = read_text(resolved_tool)
                marker_state, _ = _extract_marker_block(
                    text, WORKSPACE_START_MARKER, WORKSPACE_END_MARKER
                )
                if marker_state == "ok":
                    status = "managed"
                elif marker_state == "corrupted":
                    status = "corrupted-markers"
                else:
                    status = "unmanaged"
                tool_files.append({
                    "tool": tool,
                    "path": rel_path,
                    "status": status,
                    "lines": len(text.splitlines()),
                })

    has_stages = bool(stage_dirs)
    has_tool_files = bool(tool_files)
    has_tool_configs = bool(on_disk_tools)

    if (
        (code_manifests or code_file_count >= 3)
        and not has_context_l0
        and not has_stages
    ):
        scale = "engineering-repo"
        recommended_mode = "engineering-redirect"
        guidance = (
            "Software engineering repository detected (build manifests or source code): "
            "prefer sibling skill jnnmia/project-architect instead of non-engineering workspace scaffolding."
        )
    elif (
        not walk_truncated
        and knowledge_file_count == 0
        and code_file_count == 0
        and not has_context_l0
        and not has_status
        and not has_workspace_meta
        and not has_stages
        and not has_tool_files
        and not has_tool_configs
    ):
        scale = "greenfield"
        recommended_mode = "greenfield"
        guidance = (
            "Empty or uninitialized workspace: clarify goal and deliverable first, pick a preset "
            "(general/research/writing/delivery/knowledge) or custom stages, then init and link confirmed tools."
        )
    elif (
        not walk_truncated
        and knowledge_file_count <= 2
        and code_file_count <= 2
        and not has_context_l0
        and not has_status
        and not has_workspace_meta
        and not has_stages
        and not has_tool_files
        and not has_tool_configs
    ):
        scale = "one-shot"
        recommended_mode = "one-shot"
        guidance = (
            "Tiny one-off task footprint (<=2 files, no stages): handle directly in conversation "
            "instead of creating heavy stages/ and _workspace/ scaffolding unless multi-session work is planned."
        )
    else:
        scale = "brownfield"
        recommended_mode = "brownfield"
        guidance = (
            "Existing workspace assets detected: classify documents and tool contexts as "
            "live / leftover / ghost, confirm a convergence plan with the user, then migrate cleanly."
        )

    return {
        "root": str(target_dir),
        "recommended_mode": recommended_mode,
        "scale": scale,
        "guidance": guidance,
        "knowledge_file_count": knowledge_file_count,
        "code_file_count": code_file_count,
        "code_manifests": code_manifests,
        "walk_truncated": walk_truncated,
        "has_context_l0": has_context_l0,
        "has_status": has_status,
        "has_workspace_meta": has_workspace_meta,
        "stage_dirs": stage_dirs,
        "active_agents": active_agents,
        "on_disk_tools": on_disk_tools,
        "tool_files": tool_files,
    }


def cmd_inventory(args: argparse.Namespace) -> int:
    """Inspect a directory for non-engineering workspace mode selection (read-only)."""
    target_dir = _safe_resolve(Path(args.dir))
    if not target_dir.is_dir():
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    report = collect_workspace_inventory(target_dir)

    if report.get("walk_truncated"):
        print(
            "[WARN] Directory scan stopped at 5000 files; counts represent a partial sample "
            "and mode escalated to brownfield.",
            file=sys.stderr,
        )

    if getattr(args, "json", False):
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    active = report["active_agents"]
    stages = report["stage_dirs"]
    manifests = report["code_manifests"]
    tools = report["tool_files"]

    print(f"Workspace root        : {report['root']}")
    print(f"Recommended mode      : {report['recommended_mode']} (scale: {report['scale']})")
    print(f"Guidance              : {report['guidance']}")
    print(f"Active runtime agent  : {', '.join(active) if active else 'none'}")  # type: ignore[arg-type]
    print(
        f"File footprint        : {report['knowledge_file_count']} knowledge/doc file(s), "
        f"{report['code_file_count']} code file(s)"
        + (" [truncated at 5000 files]" if report.get("walk_truncated") else "")
    )
    print(f"Code manifests        : {', '.join(manifests) if manifests else 'none'}")  # type: ignore[arg-type]
    print(f"Stage directories     : {', '.join(stages) if stages else 'none'}")  # type: ignore[arg-type]

    if tools:
        print("Tool pointer files    :")
        for entry in tools:  # type: ignore[attr-defined]
            print(f"  - [{entry['status']}] {entry['path']} ({entry['lines']} lines)")
    else:
        print("Tool pointer files    : none")

    rec = report["recommended_mode"]
    if rec == "engineering-redirect":
        print(
            "\nRead-only inventory only: software code/manifests detected — switch to "
            "jnnmia/project-architect unless you explicitly confirm organizing this as a non-engineering workspace."
        )
    elif rec == "greenfield":
        print(
            "\nRead-only inventory only: empty workspace — clarify deliverable goal and audience, "
            "choose a preset (general/research/writing/delivery/knowledge), then init and link."
        )
    elif rec == "one-shot":
        print(
            "\nRead-only inventory only: small one-shot footprint — avoid heavy stages/ scaffolding "
            "unless multi-session iteration is expected."
        )
    else:
        print(
            "\nRead-only inventory only: classify existing assets as live / leftover / ghost and "
            "confirm a convergence plan with the user before writing any file."
        )
    return 0


def _non_negative_int(value: str) -> int:
    """Argparse type validator requiring an integer >= 0."""
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid int value: {value!r}") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError(f"must be a non-negative integer, got {parsed}")
    return parsed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="scaffold_workspace.py",
        description="Workspace Architect: Multi-stage non-engineering workspace & progressive context scaffolder.",
    )
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    # Init
    p_init = subparsers.add_parser("init", help="Initialize L0/L1/L2 knowledge workspace structure")
    p_init.add_argument("--dir", default=".", help="Target workspace root directory")
    p_init.add_argument("--name", default="", help="Workspace name")
    p_init.add_argument("--goal", default="", help="Workspace primary goal or deliverable summary")
    p_init.add_argument(
        "--preset",
        choices=tuple(PRESET_STAGES.keys()),
        default="general",
        help="Stage preset: general (default), research, writing, delivery, or knowledge",
    )
    p_init.add_argument(
        "--stages",
        default="",
        help="Optional comma-separated custom stage slugs overriding --preset (e.g. '01-scope,02-draft,03-review')",
    )
    p_init.add_argument(
        "--lang",
        choices=("zh", "en"),
        default="zh",
        help="Template language: 'zh' (default) or 'en'",
    )
    p_init.add_argument("--force", action="store_true", help="Overwrite existing template files")

    # Add stage
    p_add = subparsers.add_parser("add-stage", help="Add a stage directory and register it in CONTEXT.md")
    p_add.add_argument("--dir", default=".", help="Target workspace root directory")
    p_add.add_argument("--name", required=True, help="Stage slug (e.g. 'fact-check' or '05-fact-check')")
    p_add.add_argument("--title", default="", help="Human-readable stage title")
    p_add.add_argument("--goal", default="", help="Stage goal summary")
    p_add.add_argument(
        "--lang",
        choices=("zh", "en"),
        default=None,
        help="Stage template language (defaults to matching CONTEXT.md language)",
    )
    p_add.add_argument("--force", action="store_true", help="Overwrite existing stage CONTEXT.md")

    # Inventory
    p_inv = subparsers.add_parser(
        "inventory",
        help="Inspect a directory to classify mode/scale and brownfield assets (read-only)",
    )
    p_inv.add_argument("--dir", default=".", help="Target workspace root directory")
    p_inv.add_argument("--json", action="store_true", help="Print machine-readable JSON inventory")

    # Detect
    p_detect = subparsers.add_parser(
        "detect",
        help="Detect active runtime agent and on-disk AI tool files (read-only)",
    )
    p_detect.add_argument("--dir", default=".", help="Target workspace root directory")
    p_detect.add_argument(
        "--fail-if-empty",
        action="store_true",
        help="Exit with code 1 if no tool traces or active agent are detected",
    )
    p_detect.add_argument(
        "--active-only",
        action="store_true",
        help="Print only the detected active runtime agent key or 'none'",
    )

    # Link
    p_link = subparsers.add_parser(
        "link",
        help="Mount lightweight workspace pointers into confirmed AI tool files",
    )
    p_link.add_argument("--dir", default=".", help="Target workspace root directory")
    p_link.add_argument(
        "--tools",
        required=True,
        help=f"Comma-separated tool keys ({', '.join(TOOL_TARGET_MAP)}), or 'auto' / 'current' after user confirmation",
    )
    p_link.add_argument("--dry-run", action="store_true", help="Preview changes without writing")
    p_link.add_argument(
        "--strict",
        action="store_true",
        help="Abort with exit code 1 if root CONTEXT.md is missing",
    )

    # Unlink
    p_unlink = subparsers.add_parser(
        "unlink",
        help="Strip managed workspace pointers from specified AI tool files",
    )
    p_unlink.add_argument("--dir", default=".", help="Target workspace root directory")
    p_unlink.add_argument(
        "--tools",
        required=True,
        help=f"Comma-separated tool keys to unlink ({', '.join(TOOL_TARGET_MAP)}), or 'auto' / 'current'",
    )
    p_unlink.add_argument("--dry-run", action="store_true", help="Preview removals without modifying files")

    # Audit
    p_audit = subparsers.add_parser(
        "audit",
        help="Audit workspace links, stage contracts, pointer sync, and context budgets (read-only)",
    )
    p_audit.add_argument("--dir", default=".", help="Target workspace root directory")
    p_audit.add_argument(
        "--tools",
        default=None,
        help="Optional comma-separated tool keys to audit (default: all existing linked files)",
    )
    p_audit.add_argument(
        "--max-l0-lines",
        type=_non_negative_int,
        default=120,
        help="Line budget warning threshold for root CONTEXT.md (default: 120, 0 disables)",
    )
    p_audit.add_argument(
        "--max-stage-lines",
        type=_non_negative_int,
        default=120,
        help="Line budget warning threshold per stage CONTEXT.md (default: 120, 0 disables)",
    )
    p_audit.add_argument(
        "--max-tokens",
        type=_non_negative_int,
        default=3000,
        help="Estimated token budget warning threshold per context file (default: 3000, 0 disables)",
    )
    p_audit.add_argument(
        "--strict",
        action="store_true",
        help="Treat audit warnings (unresolved placeholders, budget alerts, orphaned stages) as exit code 1 failures",
    )

    args = parser.parse_args(argv)

    try:
        if args.subcommand == "init":
            return cmd_init(args)
        elif args.subcommand == "add-stage":
            return cmd_add_stage(args)
        elif args.subcommand == "inventory":
            return cmd_inventory(args)
        elif args.subcommand == "detect":
            return cmd_detect(args)
        elif args.subcommand == "link":
            return cmd_link(args)
        elif args.subcommand == "unlink":
            return cmd_unlink(args)
        elif args.subcommand == "audit":
            return cmd_audit(args)
    except WorkspaceIOError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
