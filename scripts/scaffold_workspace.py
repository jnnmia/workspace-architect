#!/usr/bin/env python3
"""
Workspace Architect — Multi-Stage Knowledge Workspace & Progressive Context Scaffolder.
Uses only Python standard library (zero external dependencies, Python 3.9+).

Exit codes (scripted callers should branch on exit codes, not stdout text):
  0: Success (including read-only detect/inventory with zero traces found).
  1: Rule/structural failure (audit errors or --strict warnings, unknown tool key,
     missing CONTEXT.md on link --strict, detect --fail-if-empty with no active/disk
     tools, invalid or duplicate stage slugs).
  2: Filesystem/CLI/I/O error (missing or non-directory --dir, permission error,
     directory collision, non-UTF-8 file, missing template, null byte or symlink/path
     escape, missing required flags, or negative integer arguments).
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
from typing import NamedTuple

WORKSPACE_START_MARKER = "<!-- WORKSPACE CONTEXT START -->"
WORKSPACE_END_MARKER = "<!-- WORKSPACE CONTEXT END -->"
STAGES_START_MARKER = "<!-- STAGES START -->"
STAGES_END_MARKER = "<!-- STAGES END -->"
STAGE_PROGRESS_START_MARKER = "<!-- STAGE PROGRESS START -->"
STAGE_PROGRESS_END_MARKER = "<!-- STAGE PROGRESS END -->"

FALSY_ENV_VALUES: frozenset[str] = frozenset({"", "0", "false", "no", "off", "none"})


class WorkspaceIOError(RuntimeError):
    """Raised when a workspace file/path operation fails I/O, encoding, permissions, or safety."""


def normalise_newlines(text: str) -> str:
    """Collapse CRLF and lone CR into LF so output is platform-independent."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _safe_resolve(path: Path) -> Path:
    """Resolve a path, converting OSError / symlink-loop RuntimeError to WorkspaceIOError."""
    try:
        return path.resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise WorkspaceIOError(f"Cannot resolve path {path}: {exc}") from exc


def _safe_exists(path: Path) -> bool:
    """Check path existence, converting PermissionError / unexpected OSError to WorkspaceIOError."""
    try:
        return path.exists()
    except OSError as exc:
        raise WorkspaceIOError(f"Cannot access {path}: {exc}") from exc


def _safe_is_file(path: Path) -> bool:
    """Check regular file, converting PermissionError / unexpected OSError to WorkspaceIOError."""
    try:
        return path.is_file()
    except OSError as exc:
        raise WorkspaceIOError(f"Cannot inspect {path}: {exc}") from exc


def _safe_is_dir(path: Path) -> bool:
    """Check directory, converting PermissionError / unexpected OSError to WorkspaceIOError."""
    try:
        return path.is_dir()
    except OSError as exc:
        raise WorkspaceIOError(f"Cannot inspect {path}: {exc}") from exc


def _safe_iterdir(path: Path) -> list[Path]:
    """List sorted directory entries, converting OSError / PermissionError to WorkspaceIOError."""
    try:
        return sorted(path.iterdir(), key=lambda p: p.name)
    except OSError as exc:
        raise WorkspaceIOError(f"Cannot list directory {path}: {exc}") from exc


def _safe_stat_size(path: Path) -> int:
    """Return byte size, converting OSError to WorkspaceIOError."""
    try:
        return path.stat().st_size
    except OSError as exc:
        raise WorkspaceIOError(f"Cannot stat {path}: {exc}") from exc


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
    """Return True if path is a symlink or Windows NTFS junction, raising WorkspaceIOError on access errors."""
    try:
        if path.is_symlink():
            return True
    except OSError as exc:
        raise WorkspaceIOError(f"Cannot inspect {path}: {exc}") from exc
    is_junction = getattr(os.path, "isjunction", None)
    if is_junction is not None:
        try:
            return bool(is_junction(path))
        except OSError as exc:
            raise WorkspaceIOError(f"Cannot inspect {path}: {exc}") from exc
    return False


def read_text(source: Path | str) -> str:
    """Read UTF-8 text strictly (stripping leading BOM) with LF-only newlines."""
    path = Path(source)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        if isinstance(exc, IsADirectoryError) or _safe_is_dir(path):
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
    if _safe_is_dir(path):
        raise WorkspaceIOError(f"Cannot write {path}: it is a directory.")
    payload = normalise_newlines(content).encode("utf-8")
    try:
        path.write_bytes(payload)
    except OSError as exc:
        if isinstance(exc, IsADirectoryError) or _safe_is_dir(path):
            raise WorkspaceIOError(f"Cannot write {path}: it is a directory.") from None
        raise WorkspaceIOError(f"Cannot write {path}: {exc}") from exc


def _is_windows_or_absolute_relpath(raw: str) -> bool:
    """Return True if raw uses POSIX root, Windows drive/root prefixes, or native anchors."""
    if not raw:
        return False
    if "\x00" in raw:
        return True
    if raw.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", raw):
        return True
    candidate = Path(raw)
    return bool(
        candidate.is_absolute()
        or candidate.anchor
        or candidate.drive
        or candidate.root
    )


def _chase_symlinks(path: Path) -> Path:
    """Resolve symlink chains including dangling targets (fixes Windows Python 3.9 Path.resolve)."""
    curr = Path(path.anchor) if path.anchor else Path(".")
    pending = list(path.parts[1:] if path.anchor else path.parts)
    hops = 0
    while pending:
        part = pending.pop(0)
        if part in ("", "."):
            continue
        if part == "..":
            curr = curr.parent
            continue
        nxt = curr / part
        if _is_symlink_or_junction(nxt):
            hops += 1
            if hops > 40:
                raise WorkspaceIOError(f"Cannot resolve path {path}: symlink loop detected.")
            try:
                raw_target = os.readlink(nxt)
            except OSError as exc:
                raise WorkspaceIOError(f"Cannot read symlink {nxt}: {exc}") from exc
            if raw_target.startswith("\\\\?\\UNC\\"):
                raw_target = "\\\\" + raw_target[8:]
            elif raw_target.startswith("\\\\?\\"):
                raw_target = raw_target[4:]
            target_path = Path(raw_target)
            if target_path.anchor:
                if target_path.drive or not curr.drive:
                    curr = Path(target_path.anchor)
                else:
                    curr = Path(curr.drive + target_path.anchor)
                pending = list(target_path.parts[1:]) + pending
            else:
                pending = list(target_path.parts) + pending
        else:
            curr = nxt
    return _safe_resolve(curr)


def resolve_within(root: Path, relative: str, flag: str) -> Path:
    """Resolve a workspace-relative path, rejecting absolutes, drive prefixes, '..', and escaping symlinks.

    `root` must already be resolved by the caller.
    """
    if "\x00" in relative:
        raise WorkspaceIOError(f"{flag} contains an invalid null byte in path '{relative!r}'.")

    if _is_windows_or_absolute_relpath(relative):
        raise WorkspaceIOError(
            f"{flag} must stay inside the workspace root ({root}), "
            f"but '{relative}' is an absolute or rooted path."
        )

    parts = [p for p in relative.replace("\\", "/").split("/") if p not in ("", ".")]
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

    resolved = _chase_symlinks(joined)
    try:
        resolved.relative_to(root)
    except ValueError:
        raise WorkspaceIOError(
            f"{flag} resolves to {resolved}, outside the workspace root {root}."
        ) from None
    return resolved


def _render_template(template: str, replacements: Mapping[str, str]) -> str:
    """Substitute template placeholders in a single pass so replacement values never chain."""
    if not replacements:
        return template
    pattern = re.compile("|".join(re.escape(k) for k in replacements))
    return pattern.sub(lambda match: replacements[match.group(0)], template)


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

STAGE_PLAYBOOKS: dict[str, dict[str, tuple[list[str], list[str], list[str], list[str]]]] = {
    "01-intake": {
        "zh": (
            [
                "- 检查 [brief.md](../../_workspace/brief.md) 中的交付目标、目标受众与范围边界。",
                "- 盘点 [materials/](../../materials/) 现有原始文件与外部链接清单。",
            ],
            [
                "1. 列出与核心问题直接相关的已收集素材及对应位置。",
                "2. 标出缺失背景或需要合作方补充确认的问题清单，禁止自行脑补。",
            ],
            [
                "- 在 `outputs/` 保存需求与素材盘点清单（如 `intake-summary.md`）。",
                "- 将新增或调整的范围约束同步写入 [STATUS.md](../../STATUS.md)。",
            ],
            [
                "- [ ] `_workspace/brief.md` 的交付物与受众信息已填写完整（无残留占位符）。",
                "- [ ] 所有输入素材位置与缺失信息已在 `outputs/` 清单中显式列明。",
            ],
        ),
        "en": (
            [
                "- Review deliverable target, audience, and scope exclusions in [brief.md](../../_workspace/brief.md).",
                "- Inventory existing primary inputs inside [materials/](../../materials/).",
            ],
            [
                "1. Catalog available sources alongside how each supports the core objective.",
                "2. Record information gaps and questions for stakeholders without guessing missing details.",
            ],
            [
                "- Save an intake inventory note in `outputs/` (e.g., `intake-summary.md`).",
                "- Record updated boundaries or open questions in [STATUS.md](../../STATUS.md).",
            ],
            [
                "- [ ] Deliverable format and target audience are concrete in `_workspace/brief.md`.",
                "- [ ] Available materials and explicit information gaps are documented in `outputs/`.",
            ],
        ),
    },
    "02-research": {
        "zh": (
            [
                "- 读取上阶段产出 [PREV_OUTPUTS_LINK] 与 [materials/](../../materials/) 一手资料。",
                "- 核对 [style-guide.md](../../_workspace/style-guide.md) 中的事实引用与出处要求。",
            ],
            [
                "1. 按主题提炼关键事实、指标与引用原话，保留可追溯路径或一手 URL。",
                "2. 对来源之间相互矛盾或暂无数据支撑的要点显式标出 `[待核实]`。",
            ],
            [
                "- 在 `outputs/` 保存结构化事实摘录表（如 `source-notes.md`）。",
            ],
            [
                "- [ ] 每条事实与数据均附带 `materials/` 文件路径或明确出处。",
                "- [ ] 未经交叉印证的推断已统一标记为 `[待核实]`，未混作确定结论。",
            ],
        ),
        "en": (
            [
                "- Review upstream outputs under [PREV_OUTPUTS_LINK] and [materials/](../../materials/).",
                "- Check citation rules in [style-guide.md](../../_workspace/style-guide.md).",
            ],
            [
                "1. Extract verifiable facts, metrics, and primary quotes with exact file paths or URLs.",
                "2. Flag conflicting sources or unsupported claims with `[UNVERIFIED]`.",
            ],
            [
                "- Save structured source notes in `outputs/` (e.g., `source-notes.md`).",
            ],
            [
                "- [ ] Every cited statistic or claim traces back to `materials/` or a primary link.",
                "- [ ] Unverified points are explicitly marked `[UNVERIFIED]` rather than assumed.",
            ],
        ),
    },
    "03-draft": {
        "zh": (
            [
                "- 汇总 [PREV_OUTPUTS_LINK] 的事实摘录与结构大纲。",
                "- 对照 [brief.md](../../_workspace/brief.md) 与 [style-guide.md](../../_workspace/style-guide.md) 的受众语调约束。",
            ],
            [
                "1. 遵循“核心结论与对比先行、细节依据随后”的结构完成完整初稿。",
                "2. 全文保持专有名词与术语统一，每个核心论断附引用锚点。",
            ],
            [
                "- 在 `outputs/` 保存完整初稿（如 `draft-v1.md`）。",
            ],
            [
                "- [ ] 初稿覆盖范围边界内的全部核心主题，未出现偏题膨胀。",
                "- [ ] 语调简洁克制，全部关键数据均有对应证据来源或 `[待核实]` 标记。",
            ],
        ),
        "en": (
            [
                "- Load verified evidence from [PREV_OUTPUTS_LINK].",
                "- Align tone and structure against [brief.md](../../_workspace/brief.md) and [style-guide.md](../../_workspace/style-guide.md).",
            ],
            [
                "1. Write the complete draft leading with core conclusions before supporting detail.",
                "2. Keep terminology uniform and attach traceable citations for all quantitative claims.",
            ],
            [
                "- Save the complete draft in `outputs/` (e.g., `draft-v1.md`).",
            ],
            [
                "- [ ] Draft covers every required deliverable element in `_workspace/brief.md`.",
                "- [ ] Terminology is consistent and no unsupported claims are presented as settled fact.",
            ],
        ),
    },
    "04-review": {
        "zh": (
            [
                "- 审查 [PREV_OUTPUTS_LINK] 中的全部初稿与引用材料。",
            ],
            [
                "1. 逐项清理未解决的 `[待核实]` 条目，或将其显式写入交付风险与限制说明。",
                "2. 核查全部内部链接、数据前后一致性与受众验收标准。",
            ],
            [
                "- 在 `outputs/` 保存终审定稿（如 `final-deliverable.md`），将旧稿移入 `archive/`（经确认后）。",
            ],
            [
                "- [ ] 不再存在未处理的阻断性 `[待核实]` 或自相矛盾数据。",
                "- [ ] 工作区只读审计（`audit --strict`）全部通过，零断链与零幽灵进度。",
            ],
        ),
        "en": (
            [
                "- Inspect draft deliverables under [PREV_OUTPUTS_LINK].",
            ],
            [
                "1. Resolve or explicitly document remaining `[UNVERIFIED]` caveats in a limitations section.",
                "2. Check cross-document consistency, relative links, and brief acceptance criteria.",
            ],
            [
                "- Save the signed-off deliverable in `outputs/` (e.g., `final-deliverable.md`).",
            ],
            [
                "- [ ] All blocking `[UNVERIFIED]` items are resolved or explicitly disclosed.",
                "- [ ] Read-only workspace audit (`audit --strict`) exits 0 with zero broken links.",
            ],
        ),
    },
    "01-scope": {
        "zh": (
            [
                "- 明确 [brief.md](../../_workspace/brief.md) 中的决策场景、读者角色与研究周期。",
                "- 初步审阅 [materials/](../../materials/) 内的已有访谈或背景资料。",
            ],
            [
                "1. 拆解 3~5 个必须回答的核心研究问题，并定义对应评判维度。",
                "2. 明确一手证据准入门槛（例如：官方文档/实测数据优先于二手转述）。",
            ],
            [
                "- 在 `outputs/` 输出研究范围与指标定义（如 `research-scope.md`）。",
            ],
            [
                "- [ ] 核心研究问题与决策场景强绑定，避免泛泛罗列百科式问题。",
                "- [ ] 评判维度可量化或可横向对比，并已写明一手证据标准。",
            ],
        ),
        "en": (
            [
                "- Review decision context and target readers in [brief.md](../../_workspace/brief.md).",
                "- Scan initial interviews or background notes in [materials/](../../materials/).",
            ],
            [
                "1. Define 3-5 core research questions tied directly to stakeholder decisions.",
                "2. Establish evidence standards prioritizing primary sources over secondary commentary.",
            ],
            [
                "- Save scope and evaluation criteria under `outputs/` (e.g., `research-scope.md`).",
            ],
            [
                "- [ ] Research questions map directly to clear decisions in `_workspace/brief.md`.",
                "- [ ] Evaluation criteria are measurable or comparable, with clear provenance rules.",
            ],
        ),
    },
    "02-sources": {
        "zh": (
            [
                "- 对照 [PREV_OUTPUTS_LINK] 的研究问题与 [materials/](../../materials/) 一手资料。",
            ],
            [
                "1. 按对比维度收集、整理官方规范、调研访谈与基准数据，标明发布日期与来源类型。",
                "2. 识别二手传闻或样本不足结论，统一标注 `[待核实]`。",
            ],
            [
                "- 在 `outputs/` 产出带可追溯出处的证据索引表（如 `source-index.md`）。",
            ],
            [
                "- [ ] 核心对比项均有至少一份可访问的一手来源或注明来源局限性。",
                "- [ ] 一手实测与二手转述已明确区分，每条引用均附发布时间或版本号。",
            ],
        ),
        "en": (
            [
                "- Load core research questions from [PREV_OUTPUTS_LINK] and files in [materials/](../../materials/).",
            ],
            [
                "1. Catalog primary docs, interview transcripts, and benchmarks with dates and provenance.",
                "2. Tag secondary claims or small-sample anecdotes explicitly as `[UNVERIFIED]`.",
            ],
            [
                "- Save an indexed evidence matrix in `outputs/` (e.g., `source-index.md`).",
            ],
            [
                "- [ ] Key comparison points cite at least one primary source or state known gaps.",
                "- [ ] Primary vs secondary evidence is separated with publication dates noted.",
            ],
        ),
    },
    "03-synthesis": {
        "zh": (
            [
                "- 基于 [PREV_OUTPUTS_LINK] 汇总的证据索引展开横向分析。",
            ],
            [
                "1. 构建横向对比矩阵，提炼共性模式与核心分歧点。",
                "2. 为每条关键发现主动补充反证、边界条件与适用前提，避免片面下结论。",
            ],
            [
                "- 在 `outputs/` 保存对比矩阵与核心发现备忘录（如 `synthesis-matrix.md`）。",
            ],
            [
                "- [ ] 每条核心发现均有对照数据或案例支撑，且已写出适用边界与反例。",
                "- [ ] 尚未确认的推论仍保留 `[待核实]` 标记，未被包装成既成事实。",
            ],
        ),
        "en": (
            [
                "- Read verified source logs in [PREV_OUTPUTS_LINK].",
            ],
            [
                "1. Build structured comparison matrices highlighting key patterns and trade-offs.",
                "2. Document counter-evidence, failure modes, and boundary conditions for each finding.",
            ],
            [
                "- Save comparison matrices and synthesis memo in `outputs/` (e.g., `synthesis-matrix.md`).",
            ],
            [
                "- [ ] Major findings cite supporting evidence and disclose counter-examples or limits.",
                "- [ ] Open hypotheses remain explicitly tagged `[UNVERIFIED]`.",
            ],
        ),
    },
    "04-report": {
        "zh": (
            [
                "- 整合 [PREV_OUTPUTS_LINK] 的综合发现与 [style-guide.md](../../_workspace/style-guide.md) 规范。",
            ],
            [
                "1. 按“执行摘要 -> 对比矩阵 -> 建议与权衡 -> 限制与参考来源”组织最终研究报告。",
                "2. 核对全部数字与引用链接，明确交代置信度与剩余待核实项。",
            ],
            [
                "- 在 `outputs/` 保存最终决策研究报告（如 `final-report.md`）。",
            ],
            [
                "- [ ] 执行摘要可在 3 分钟内清晰传达决策结论与推荐路径。",
                "- [ ] 所有引用可回溯至 `materials/` 或明确参考链接，工作区审计零错误。",
            ],
        ),
        "en": (
            [
                "- Consolidate findings from [PREV_OUTPUTS_LINK] per [style-guide.md](../../_workspace/style-guide.md).",
            ],
            [
                "1. Structure report as Executive Summary -> Tradeoff Matrix -> Recommendations -> Limitations & Sources.",
                "2. Cross-check all numbers, links, and explicit confidence levels.",
            ],
            [
                "- Save final report under `outputs/` (e.g., `final-report.md`).",
            ],
            [
                "- [ ] Executive summary states clear recommendations and concrete tradeoffs upfront.",
                "- [ ] Every metric matches source index and strict workspace audit passes.",
            ],
        ),
    },
    "01-outline": {
        "zh": (
            [
                "- 阅读 [brief.md](../../_workspace/brief.md) 与 [materials/](../../materials/) 原始思考笔记。",
            ],
            [
                "1. 用 1~2 句话锁定本文单一核心论点（Thesis）与读者带走的明确收益。",
                "2. 设计递进式章节大纲，并标注每节需要支撑的论据类型。",
            ],
            [
                "- 在 `outputs/` 保存选题单与结构大纲（如 `outline.md`）。",
            ],
            [
                "- [ ] 全文核心论点明确聚焦，不存在彼此竞争的多个主线。",
                "- [ ] 章节顺序具有因果或对比递进逻辑，每节均列出了所需素材清单。",
            ],
        ),
        "en": (
            [
                "- Check target reader & intent in [brief.md](../../_workspace/brief.md) and notes in [materials/](../../materials/).",
            ],
            [
                "1. State the single core thesis and reader takeaway in one concise paragraph.",
                "2. Map a logical section outline with planned proof points for each section.",
            ],
            [
                "- Save angle and section outline in `outputs/` (e.g., `outline.md`).",
            ],
            [
                "- [ ] Thesis is focused and non-redundant across sections.",
                "- [ ] Each section specifies concrete examples or data needed from Stage 02.",
            ],
        ),
    },
    "04-edit": {
        "zh": (
            [
                "- 审校 [PREV_OUTPUTS_LINK] 产出的完整初稿与 [style-guide.md](../../_workspace/style-guide.md)。",
            ],
            [
                "1. 剔除空洞修辞与重复段落，检查术语译法全篇统一。",
                "2. 核对全部引文出处与相对链接解析无误，形成可发布终稿。",
            ],
            [
                "- 在 `outputs/` 保存定稿文案（如 `published-ready.md`）。",
            ],
            [
                "- [ ] 删除所有无信息增量的口水套话，核心段落首句清晰传达论点。",
                "- [ ] 所有数据引用、术语一致性和链接审计（`audit --strict`）全部通过。",
            ],
        ),
        "en": (
            [
                "- Review draft in [PREV_OUTPUTS_LINK] against [style-guide.md](../../_workspace/style-guide.md).",
            ],
            [
                "1. Cut redundant phrasing, sharpen lead sentences, and standardize terminology.",
                "2. Verify every citation and link before finalizing publication copy.",
            ],
            [
                "- Save publication-ready copy in `outputs/` (e.g., `published-ready.md`).",
            ],
            [
                "- [ ] Filler prose trimmed; key claims backed by traceable evidence.",
                "- [ ] Terminology is uniform and strict audit clears with exit code 0.",
            ],
        ),
    },
    "01-discovery": {
        "zh": (
            [
                "- 梳理 [brief.md](../../_workspace/brief.md) 中的客户背景与 [materials/](../../materials/) 访谈/标书输入。",
            ],
            [
                "1. 还原干系人核心痛点、成功验收标准与硬性约束（预算、周期、合规红线）。",
                "2. 显式列清明确不做的边界（Out-of-Scope）并标出待客户确认问题。",
            ],
            [
                "- 在 `outputs/` 输出现状盘点与范围边界备忘录（如 `discovery-brief.md`）。",
            ],
            [
                "- [ ] 关键干系人诉求与硬约束已书面化，无口头隐含假设。",
                "- [ ] In-Scope 与 Out-of-Scope 边界已写清且无歧义。",
            ],
        ),
        "en": (
            [
                "- Inspect client inputs in [materials/](../../materials/) and baseline intent in [brief.md](../../_workspace/brief.md).",
            ],
            [
                "1. Document stakeholder pain points, acceptance metrics, and non-negotiable constraints.",
                "2. Explicitly list out-of-scope exclusions and open questions requiring client confirmation.",
            ],
            [
                "- Save discovery summary in `outputs/` (e.g., `discovery-brief.md`).",
            ],
            [
                "- [ ] Acceptance criteria and hard constraints are written without ambiguity.",
                "- [ ] Explicit scope exclusions are documented for Stage 02 proposal framing.",
            ],
        ),
    },
    "02-proposal": {
        "zh": (
            [
                "- 读取 [PREV_OUTPUTS_LINK] 盘点备忘录与交付边界。",
            ],
            [
                "1. 设计备选对比方案并明确首选推荐理由、里程碑排期与双方分工（RACI）。",
                "2. 列出核心交付风险、前置依赖与对应缓解预案。",
            ],
            [
                "- 在 `outputs/` 输出方案建议书与里程碑计划（如 `proposal.md`）。",
            ],
            [
                "- [ ] 方案包含明确里程碑验收标准与客户前置配合条件。",
                "- [ ] 风险登记项均附带触发条件与具体缓解措施。",
            ],
        ),
        "en": (
            [
                "- Review confirmed scope from [PREV_OUTPUTS_LINK].",
            ],
            [
                "1. Propose clear option trade-offs, delivery milestones, and ownership split.",
                "2. Identify delivery dependencies and concrete risk mitigations.",
            ],
            [
                "- Save structured proposal in `outputs/` (e.g., `proposal.md`).",
            ],
            [
                "- [ ] Proposal ties each milestone to tangible client deliverables and review gates.",
                "- [ ] Dependencies, scope exclusions, and risk mitigations are stated explicitly.",
            ],
        ),
    },
    "03-execution": {
        "zh": (
            [
                "- 按 [PREV_OUTPUTS_LINK] 已确认方案与 [style-guide.md](../../_workspace/style-guide.md) 开展交付物制作。",
            ],
            [
                "1. 按里程碑分批产出客户交付件并存入本阶段 `outputs/`。",
                "2. 每次客户评审后的变更要求或口径确认 MUST 同步记入 [STATUS.md](../../STATUS.md)。",
            ],
            [
                "- 在 `outputs/` 产出阶段交付件与评审纪要。",
            ],
            [
                "- [ ] 交付件严格对应提案范围且经过引用与格式校验。",
                "- [ ] 所有范围变更与客户口头确认已在 `STATUS.md` 留痕。",
            ],
        ),
        "en": (
            [
                "- Execute approved plan from [PREV_OUTPUTS_LINK] following [style-guide.md](../../_workspace/style-guide.md).",
            ],
            [
                "1. Store milestone deliverables and review notes inside `outputs/`.",
                "2. Log every scope change or stakeholder decision in [STATUS.md](../../STATUS.md).",
            ],
            [
                "- Save deliverable artifacts and review logs in `outputs/`.",
            ],
            [
                "- [ ] Deliverables satisfy proposal acceptance criteria and formatting standards.",
                "- [ ] Stakeholder feedback and approved scope deltas are recorded in `STATUS.md`.",
            ],
        ),
    },
    "04-handoff": {
        "zh": (
            [
                "- 汇集 [PREV_OUTPUTS_LINK] 全部最终交付物。",
            ],
            [
                "1. 编写交付清单、日常运维/使用指引（Runbook）与未竟跟进项。",
                "2. 经确认后归档历史中间版本至 `archive/` 并完成最终审计。",
            ],
            [
                "- 在 `outputs/` 保存交接指南与验收签收单（如 `handoff-pack.md`）。",
            ],
            [
                "- [ ] 接收方仅凭交付包与操作指引即可独立上手，不依赖历史口头交代。",
                "- [ ] 验收确认项勾选完整，工作区 `audit --strict` 零错误通过。",
            ],
        ),
        "en": (
            [
                "- Gather final deliverables from [PREV_OUTPUTS_LINK].",
            ],
            [
                "1. Prepare handoff guide, operational runbook, and follow-up action items.",
                "2. Archive superseded drafts under `archive/` and run final verification.",
            ],
            [
                "- Save final handoff checklist and runbook in `outputs/` (e.g., `handoff-pack.md`).",
            ],
            [
                "- [ ] Recipients can operate/maintain outputs using the handoff pack alone.",
                "- [ ] Sign-off confirmation recorded and `audit --strict` exits 0.",
            ],
        ),
    },
    "01-inbox": {
        "zh": (
            [
                "- 巡检 [materials/](../../materials/) 中新进入的原始笔记、剪藏与参考资料。",
            ],
            [
                "1. 按主题归类去重，识别重复碎片与明显过时材料。",
                "2. 为待整理条目打上来源时间与原始出处标注。",
            ],
            [
                "- 在 `outputs/` 输出分拣清单（如 `triage-list.md`）。",
            ],
            [
                "- [ ] 重复条目已标记合并，所有待入库资料均保留原始来源标注。",
                "- [ ] 不具价值的临时碎片已标明待确认归档，未强行写入正式条目。",
            ],
        ),
        "en": (
            [
                "- Review raw incoming notes and clippings placed in [materials/](../../materials/).",
            ],
            [
                "1. Group items by topic, deduplicate overlaps, and flag outdated files.",
                "2. Attach acquisition date and primary source attribution to each candidate.",
            ],
            [
                "- Save inbox triage index in `outputs/` (e.g., `triage-list.md`).",
            ],
            [
                "- [ ] Duplicates identified and every candidate retains source attribution.",
                "- [ ] Outdated items flagged for archival rather than mixed into curated entries.",
            ],
        ),
    },
    "02-curate": {
        "zh": (
            [
                "- 读取 [PREV_OUTPUTS_LINK] 分拣清单与 [style-guide.md](../../_workspace/style-guide.md)。",
            ],
            [
                "1. 将零散信息提炼为结构化、高复用的概念条目与操作规范。",
                "2. 校验条目间的交叉引用路径并核查关键事实出处，未核实处标 `[待核实]`。",
            ],
            [
                "- 在 `outputs/` 保存待发布的结构化专题条目。",
            ],
            [
                "- [ ] 每篇条目概念定义清晰、术语统一、结构可独立阅读。",
                "- [ ] 全部交叉引用链接与出处已验证有效。",
            ],
        ),
        "en": (
            [
                "- Process triaged candidates from [PREV_OUTPUTS_LINK] using [style-guide.md](../../_workspace/style-guide.md).",
            ],
            [
                "1. Distill scattered notes into self-contained, evergreen knowledge entries.",
                "2. Validate internal cross-references and source citations (`[UNVERIFIED]` where unconfirmed).",
            ],
            [
                "- Save curated topic drafts in `outputs/`.",
            ],
            [
                "- [ ] Entries use uniform terminology and are understandable standalone.",
                "- [ ] Cross-references and source attributions have been verified.",
            ],
        ),
    },
    "03-publish": {
        "zh": (
            [
                "- 检查 [PREV_OUTPUTS_LINK] 全部待发布条目。",
            ],
            [
                "1. 更新知识库总索引目录，将已替代的旧版本条目（经确认后）归档至 `archive/`。",
                "2. 执行 `audit --strict` 验证无断链、无过时孤儿节点、无未替换槽位。",
            ],
            [
                "- 在 `outputs/` 更新发布索引（如 `knowledge-index.md`）。",
            ],
            [
                "- [ ] 新条目均已从知识库索引可达，无悬空或失效交叉链接。",
                "- [ ] `audit --strict` 返回退出码 0。",
            ],
        ),
        "en": (
            [
                "- Review curated entries in [PREV_OUTPUTS_LINK].",
            ],
            [
                "1. Refresh the central index and move superseded notes to `archive/` upon confirmation.",
                "2. Run `audit --strict` to guarantee zero broken links and clean metadata.",
            ],
            [
                "- Update the published catalog in `outputs/` (e.g., `knowledge-index.md`).",
            ],
            [
                "- [ ] All curated entries are reachable from the published index with valid links.",
                "- [ ] `audit --strict` exits 0.",
            ],
        ),
    },
}

DEFAULT_PLAYBOOK: dict[str, tuple[list[str], list[str], list[str], list[str]]] = {
    "zh": (
        [
            "- 阅读 [STATUS.md](../../STATUS.md) 与 [brief.md](../../_workspace/brief.md) 确认当前阶段输入与边界。",
            "- 检查 [materials/](../../materials/) 与上游产出 [PREV_OUTPUTS_LINK]。",
        ],
        [
            "1. 盘点本阶段所需事实依据与信息缺口，缺口处明确标出 `[待核实]`，不凭臆测补齐。",
            "2. 按 [style-guide.md](../../_workspace/style-guide.md) 产出结构化成果并保留出处。",
        ],
        [
            "- 将本阶段成果保存至 `outputs/` 目录（如 `deliverable.md`）。",
            "- 更新 [STATUS.md](../../STATUS.md) 记录关键决策与产出路径。",
        ],
        [
            "- [ ] 产出内容严格对齐 `_workspace/brief.md` 目标并可追溯至输入来源。",
            "- [ ] 本阶段未留有未标记的猜测性结论或阻断缺口。",
        ],
    ),
    "en": (
        [
            "- Read [STATUS.md](../../STATUS.md) and [brief.md](../../_workspace/brief.md) for current scope and constraints.",
            "- Inspect relevant files under [materials/](../../materials/) and upstream outputs [PREV_OUTPUTS_LINK].",
        ],
        [
            "1. Verify supporting inputs and explicitly mark unconfirmed points as `[UNVERIFIED]`.",
            "2. Draft structured deliverables per [style-guide.md](../../_workspace/style-guide.md).",
        ],
        [
            "- Save stage deliverables inside `outputs/` (e.g., `deliverable.md`).",
            "- Update [STATUS.md](../../STATUS.md) with key decisions and output paths.",
        ],
        [
            "- [ ] Deliverables trace to cited inputs or explicit `[UNVERIFIED]` tags.",
            "- [ ] Output format aligns with `_workspace/brief.md` with no unflagged gaps.",
        ],
    ),
}

TOOL_TARGET_MAP: dict[str, str] = {
    "agents": "AGENTS.md",
    "claude": "CLAUDE.md",
    "copilot": ".github/copilot-instructions.md",
    "gemini": "GEMINI.md",
    "cursor": ".cursor/rules/workspace-context.mdc",
    "windsurf": ".windsurf/rules/workspace-context.md",
    "trae": ".trae/rules/workspace_context.md",
    "cline": ".clinerules",
    "continue": ".continue/prompts/workspace-context.md",
    "codebuddy": "CODEBUDDY.md",
    "qoder": ".qoder/rules/workspace-context.md",
    "qwen": "QWEN.md",
    "lingma": ".lingma/rules/workspace-context.md",
    "comate": ".comate/rules/workspace-context.mdr",
    "iflow": "IFLOW.md",
}

# Friendly aliases for agents that share an official project instruction file
# (e.g. WorkBuddy shares CODEBUDDY.md; Doubao Work, QwenWork/Qwen Go, and Kimi Code CLI use AGENTS.md).
TOOL_ALIASES: dict[str, str] = {
    "workbuddy": "codebuddy",
    "doubao": "agents",
    "doubao-work": "agents",
    "qwen-go": "agents",
    "qwengo": "agents",
    "qwenwork": "agents",
    "kimi": "agents",
}

TOOL_SIGNATURES: dict[str, tuple[str, ...]] = {
    "agents": ("AGENTS.md", ".kimi-code", ".doubao", ".qwenwork"),
    "claude": ("CLAUDE.md", ".claude"),
    "copilot": (".github/copilot-instructions.md",),
    "gemini": ("GEMINI.md", ".gemini"),
    "cursor": (".cursor/rules/workspace-context.mdc", ".cursor/rules", ".cursor", ".cursorrules"),
    "windsurf": (".windsurf/rules/workspace-context.md", ".windsurf/rules", ".windsurf"),
    "trae": (".trae/rules/workspace_context.md", ".trae/rules", ".trae"),
    "cline": (".clinerules", ".cline"),
    "continue": (".continue/prompts/workspace-context.md", ".continue/prompts", ".continue"),
    "codebuddy": ("CODEBUDDY.md", ".codebuddy", ".workbuddy"),
    "qoder": (".qoder/rules/workspace-context.md", ".qoder/rules", ".qoder"),
    "qwen": ("QWEN.md", ".qwen"),
    "lingma": (".lingma/rules/workspace-context.md", ".lingma/rules", ".lingma"),
    "comate": (".comate/rules/workspace-context.mdr", ".comate/rules", ".comate"),
    "iflow": ("IFLOW.md", ".iflow"),
}

FILE_ONLY_SIGNATURES: frozenset[str] = frozenset({
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    "CODEBUDDY.md",
    "QWEN.md",
    "IFLOW.md",
    ".clinerules",
    ".github/copilot-instructions.md",
    ".cursor/rules/workspace-context.mdc",
    ".cursorrules",
    ".windsurf/rules/workspace-context.md",
    ".trae/rules/workspace_context.md",
    ".continue/prompts/workspace-context.md",
    ".qoder/rules/workspace-context.md",
    ".lingma/rules/workspace-context.md",
    ".comate/rules/workspace-context.mdr",
})

ACTIVE_AGENT_INDICATORS: dict[str, tuple[str, ...]] = {
    "agents": (
        "ANTIGRAVITY_AGENT",
        "ANTIGRAVITY_CLI",
        "ANTIGRAVITY_SESSION",
        "ANTIGRAVITY_TRACE_ID",
        "ANTIGRAVITY_APP_DATA_DIR",
        "ANTIGRAVITY_PROJECT_ID",
        "CODEX_SANDBOX",
        "CODEX_THREAD_ID",
        "CODEX_CLI",
        "CODEX_CI",
        "OPENAI_CODEX",
        "KIMI_CODE",
        "KIMI_CODE_HOME",
        "KIMI_CLI",
        "DOUBAO_WORK",
        "DOUBAO_AGENT",
        "DOUBAO_WORK_SESSION_ID",
        "QWEN_GO",
        "QWENGO_AGENT",
        "QWENWORK_AGENT",
        "QWENWORK_SESSION_ID",
        "QWENWORK_HOME",
    ),
    "claude": (
        "CLAUDE_CODE",
        "CLAUDECODE",
        "CLAUDE_PROJECT_DIR",
        "CLAUDE_SHELL",
        "CLAUDE_ENTRYPOINT",
        "CLAUDE_CODE_ENTRYPOINT",
        "CLAUDE_CODE_SESSION_ID",
        "ANTHROPIC_CLAUDE_CODE",
    ),
    "cursor": (
        "CURSOR_AGENT",
        "CURSOR_TRACE_ID",
        "CURSOR_VERSION",
        "CURSOR_CLI",
        "CURSOR_SESSION_ID",
    ),
    "gemini": (
        "GEMINI_CLI",
        "GEMINI_CODE_ASSIST",
        "GEMINI_PROJECT_DIR",
        "GEMINI_SYSTEM_MD",
        "GOOGLE_GEMINI_CLI",
    ),
    "windsurf": (
        "WINDSURF_AGENT",
        "WINDSURF_VERSION",
        "WINDSURF_SESSION_ID",
    ),
    "trae": (
        "TRAE_AGENT",
        "TRAE_VERSION",
        "TRAE_SESSION_ID",
    ),
    "cline": (
        "CLINE_AGENT",
        "ROO_CODE_AGENT",
    ),
    "continue": (
        "CONTINUE_AGENT",
        "CONTINUE_DEVELOPMENT",
    ),
    "copilot": (
        "GITHUB_COPILOT",
        "COPILOT_AGENT",
        "GH_COPILOT",
        "GITHUB_COPILOT_CLI",
        "COPILOT_CLI",
    ),
    "codebuddy": (
        "CODEBUDDY_AGENT",
        "CODEBUDDY_CODE",
        "CODEBUDDY_CLI",
        "CODEBUDDY_SESSION_ID",
        "CODEBUDDY_VERSION",
        "WORKBUDDY_AGENT",
        "WORKBUDDY_SESSION_ID",
        "WORKBUDDY_VERSION",
        "WORKBUDDY_CLI",
    ),
    "qoder": (
        "QODER_AGENT",
        "QODER_CLI",
        "QODER_VERSION",
        "QODER_SESSION_ID",
    ),
    "qwen": (
        "QWEN_CODE",
        "QWEN_CODE_CLI",
        "QWEN_CLI",
        "QWEN_CODE_SESSION_ID",
    ),
    "lingma": (
        "LINGMA_AGENT",
        "LINGMA_IDE",
        "LINGMA_VERSION",
        "LINGMA_SESSION_ID",
    ),
    "comate": (
        "COMATE_AGENT",
        "COMATE_IDE",
        "COMATE_VERSION",
        "COMATE_SESSION_ID",
        "BAIDU_COMATE",
    ),
    "iflow": (
        "IFLOW_CLI",
        "IFLOW_AGENT",
        "IFLOW_SESSION_ID",
        "IFLOW_HOME",
    ),
}

ACTIVE_AGENT_PROCESS_PATTERNS: dict[str, re.Pattern[str]] = {
    "agents": re.compile(r"^(?:antigravity|codex|kimi|doubao|qwen[-_.]?(?:go|work)|qianwen)(?:$|[-_.\s])"),
    "claude": re.compile(r"^claude(?:$|[-_.\s])"),
    "cursor": re.compile(r"^cursor(?:$|[-_.\s])"),
    "gemini": re.compile(r"^gemini(?:$|[-_.\s])"),
    "windsurf": re.compile(r"^windsurf(?:$|[-_.\s])"),
    "trae": re.compile(r"^trae(?:$|[-_.\s])"),
    "cline": re.compile(r"^cline(?:$|[-_.\s])"),
    "copilot": re.compile(r"^copilot(?:$|[-_.\s])"),
    "codebuddy": re.compile(r"^(?:codebuddy|workbuddy)(?:$|[-_.\s])"),
    "qoder": re.compile(r"^qoder(?:$|[-_.\s])"),
    "qwen": re.compile(r"^qwen(?![-_.]?(?:go|work)(?:$|[-_.\s]))(?:$|[-_.\s])"),
    "lingma": re.compile(r"^lingma(?:$|[-_.\s])"),
    "comate": re.compile(r"^comate(?:$|[-_.\s])"),
    "iflow": re.compile(r"^iflow(?:$|[-_.\s])"),
}

IDE_TERMINAL_TARGET_MAP: dict[str, str] = {
    "cursor": "cursor",
    "windsurf": "windsurf",
    "trae": "trae",
    "qoder": "qoder",
    "codebuddy": "codebuddy",
    "workbuddy": "codebuddy",
    "lingma": "lingma",
    "comate": "comate",
}

STAGE_SLUG_PATTERN = re.compile(r"^(?:\d+-)?(?:[a-z][a-z0-9_-]*[a-z0-9]|[a-z])$")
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
    "requirements.txt",
    "setup.py",
    "Pipfile",
    "package.json",
    "tsconfig.json",
    "go.mod",
    "Cargo.toml",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "CMakeLists.txt",
    "Makefile",
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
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
    ".next",
    ".nuxt",
})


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
        try:
            if not stat_path.is_file():
                break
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


def _askpass_matches_ide(lowered: str, ide: str) -> bool:
    """Return True if an askpass env string points to an IDE binary/installation rather than a username."""
    escaped = re.escape(ide)
    pattern = (
        rf"(?:^|[/\\\s])(?:\.{escaped}(?:-server)?\b|{escaped}\.app\b|{escaped}\.exe\b|{escaped}-helper\b)"
        rf"|(?:^|[/\\\s-])--?helper={escaped}\b"
        rf"|[/\\](?:applications|programs|program files(?: \(x86\))?|share|snap|opt|bin)[/\\]{escaped}(?:$|[/\\\s.])"
        rf"|[/\\]{escaped}[/\\]resources[/\\]app[/\\]"
    )
    return bool(re.search(pattern, lowered))


def detect_active_agents(
    env: Mapping[str, str] | None = None,
    *,
    inspect_processes: bool | None = None,
    proc_names: list[str] | None = None,
) -> list[tuple[str, str]]:
    """Return [(tool_key, reason)] for active AI agents in the current environment.

    Checks explicit environment overrides first (short-circuiting), then
    dedicated runtime environment variables, terminal/IDE markers, and
    ancestor processes (aligned 1:1 with project-architect).
    """
    use_live_env = env is None
    env_map: Mapping[str, str] = os.environ if use_live_env else env
    should_inspect_procs = use_live_env if inspect_processes is None else inspect_processes

    # 1. Explicit override environment variables (must short-circuit)
    for var in ("ACTIVE_AGENT", "CURRENT_AGENT", "AGENT_TOOL"):
        val = env_map.get(var, "").strip().lower()
        if val == "none":
            return []
        canonical = TOOL_ALIASES.get(val, val)
        if canonical in TOOL_TARGET_MAP:
            suffix = f" (alias '{val}')" if canonical != val else ""
            return [(canonical, f"explicit override via env '{var}'{suffix}")]

    results: list[tuple[str, str]] = []
    seen: set[str] = set()

    def _add(agent: str, reason: str) -> None:
        if agent in TOOL_TARGET_MAP and agent not in seen:
            seen.add(agent)
            results.append((agent, reason))

    # 2. Dedicated runtime environment variables
    for agent, var_names in ACTIVE_AGENT_INDICATORS.items():
        for var in var_names:
            val = env_map.get(var, "").strip().lower()
            if val not in FALSY_ENV_VALUES:
                _add(agent, f"environment variable '{var}'")
                break

    # 3. Terminal emulator and IDE askpass markers
    for var in ("TERMINAL_EMULATOR", "TERM_PROGRAM"):
        raw_val = env_map.get(var, "").strip()
        lowered = raw_val.lower()
        target_agent = IDE_TERMINAL_TARGET_MAP.get(lowered)
        if target_agent:
            _add(target_agent, f"terminal emulator '{raw_val}'")

    for var in ("VSCODE_GIT_ASKPASS_EXTRA_ARGS", "VSCODE_GIT_ASKPASS_MAIN", "VSCODE_GIT_ASKPASS_NODE"):
        lowered = env_map.get(var, "").lower()
        if not lowered:
            continue
        for ide, target_agent in IDE_TERMINAL_TARGET_MAP.items():
            if _askpass_matches_ide(lowered, ide):
                _add(target_agent, f"IDE marker '{var}' containing '{ide}'")

    # 4. Ancestor process inspection (Linux /proc)
    candidate_procs = (
        proc_names
        if proc_names is not None
        else (_detect_ancestor_process_names() if should_inspect_procs else [])
    )
    for raw_proc_name in candidate_procs:
        proc_name = raw_proc_name.strip().lower()
        if not proc_name:
            continue
        for agent, pattern in ACTIVE_AGENT_PROCESS_PATTERNS.items():
            if pattern.match(proc_name):
                _add(agent, f"ancestor process '{proc_name}'")

    return results


def detect_active_agent(
    env: Mapping[str, str] | None = None,
    *,
    inspect_processes: bool | None = None,
    proc_names: list[str] | None = None,
) -> tuple[str | None, str]:
    """Return the primary active agent (tool_key, reason) or (None, reason)."""
    agents = detect_active_agents(
        env,
        inspect_processes=inspect_processes,
        proc_names=proc_names,
    )
    if agents:
        return agents[0]
    return (None, "no active agent environment detected")


def detect_tool_signatures(target_dir: Path) -> dict[str, list[str]]:
    """Return {tool_key: [existing signature paths]} for target_dir safely (read-only)."""
    detected: dict[str, list[str]] = {}
    for tool, signatures in TOOL_SIGNATURES.items():
        hits: list[str] = []
        for sig in signatures:
            raw = target_dir / sig
            if _safe_exists(raw) or _is_symlink_or_junction(raw):
                resolved = resolve_within(target_dir, sig, "--dir")
                if sig in FILE_ONLY_SIGNATURES:
                    if _safe_is_file(resolved):
                        hits.append(sig)
                elif _safe_is_dir(resolved):
                    hits.append(sig)
        if hits:
            detected[tool] = hits
    return detected


def _resolve_target_tools(
    tools_arg: str,
    target_dir: Path,
    env: Mapping[str, str] | None = None,
    *,
    include_existing_agents: bool = False,
) -> tuple[list[str], list[str]]:
    """Resolve comma-separated tool keys, expanding 'auto', 'current', and friendly aliases."""
    raw_keys = [t.strip().lower() for t in tools_arg.split(",") if t.strip()]
    has_auto = "auto" in raw_keys
    has_current = "current" in raw_keys

    if has_auto or has_current:
        active_pairs = detect_active_agents(env=env)
        active_keys = [agent for agent, _ in active_pairs]
        disk_keys = list(detect_tool_signatures(target_dir).keys()) if has_auto else []
        existing_agents = (
            ["agents"]
            if (include_existing_agents and _safe_is_file(resolve_within(target_dir, "AGENTS.md", "--dir")))
            else []
        )
        auto_targets = list(dict.fromkeys(existing_agents + active_keys + disk_keys))
        current_targets = list(dict.fromkeys(active_keys))

        if has_auto:
            if auto_targets:
                print(f"[AUTO-DETECT] Expanded '--tools auto' to: {', '.join(auto_targets)}")
            else:
                print(
                    "[NOTICE] '--tools auto' found no active runtime agent or on-disk tool traces.",
                    file=sys.stderr,
                )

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
                expanded.append(TOOL_ALIASES.get(key, key))
        raw_keys = expanded
    else:
        raw_keys = [TOOL_ALIASES.get(key, key) for key in raw_keys]

    selected = list(dict.fromkeys(raw_keys))
    unknown = [t for t in selected if t not in TOOL_TARGET_MAP]
    return selected, unknown


def _split_yaml_value_and_comment(raw_rest: str) -> tuple[str, str]:
    """Split a YAML scalar suffix into (normalized_value, trailing_comment_suffix)."""
    m = re.match(r"^(.*?)([ \t]*#.*)$", raw_rest)
    if m:
        val_part, comment_part = m.group(1), m.group(2)
    else:
        val_part, comment_part = raw_rest, ""
    return val_part.strip().strip("\"'").lower(), comment_part


def _ensure_mdc_frontmatter(text: str) -> str:
    """Ensure Cursor .mdc files start with YAML frontmatter containing top-level alwaysApply: true."""
    trimmed = text.lstrip("\r\n")
    lines = trimmed.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                fm_lines = lines[1:i]
                updated_fm: list[str] = []
                last_apply_idx: int | None = None
                for idx, line in enumerate(fm_lines):
                    if re.match(r"^alwaysApply[ \t]*:", line):
                        last_apply_idx = idx
                for idx, line in enumerate(fm_lines):
                    m = re.match(r"^(alwaysApply[ \t]*:)(.*)$", line)
                    if m:
                        if idx != last_apply_idx:
                            continue
                        val, comment = _split_yaml_value_and_comment(m.group(2))
                        if val != "true":
                            updated_fm.append(f"{m.group(1).rstrip()} true{comment}")
                        else:
                            updated_fm.append(line)
                    else:
                        updated_fm.append(line)
                if last_apply_idx is None:
                    updated_fm.append("alwaysApply: true")
                trailing = "\n" if text.endswith("\n") else ""
                return "\n".join(["---", *updated_fm, *lines[i:]]) + trailing
    return f"---\nalwaysApply: true\n---\n\n{text.lstrip()}"


def _has_valid_mdc_frontmatter(text: str) -> bool:
    """Return True if .mdc text begins with valid YAML frontmatter enabling top-level alwaysApply: true."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            last_val: str | None = None
            for fm_line in lines[1:i]:
                m = re.match(r"^alwaysApply[ \t]*:(.*)$", fm_line)
                if m:
                    last_val, _ = _split_yaml_value_and_comment(m.group(1))
            return last_val == "true"
    return False


def _ensure_qoder_frontmatter(text: str) -> str:
    """Ensure Qoder .qoder/rules/*.md files start with YAML frontmatter enabling always-on loading."""
    trimmed = text.lstrip("\r\n")
    lines = trimmed.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                fm_lines = lines[1:i]
                last_trigger_idx: int | None = None
                last_apply_val: str | None = None
                for idx, line in enumerate(fm_lines):
                    if re.match(r"^trigger[ \t]*:", line):
                        last_trigger_idx = idx
                    m_aa = re.match(r"^alwaysApply[ \t]*:(.*)$", line)
                    if m_aa:
                        last_apply_val, _ = _split_yaml_value_and_comment(m_aa.group(1))
                if last_trigger_idx is None and last_apply_val == "true":
                    trailing = "\n" if text.endswith("\n") else ""
                    return "\n".join(lines) + trailing
                updated_fm: list[str] = []
                for idx, line in enumerate(fm_lines):
                    m = re.match(r"^(trigger[ \t]*:)(.*)$", line)
                    if m:
                        if idx != last_trigger_idx:
                            continue
                        val, comment = _split_yaml_value_and_comment(m.group(2))
                        if val != "always_on":
                            updated_fm.append(f"{m.group(1).rstrip()} always_on{comment}")
                        else:
                            updated_fm.append(line)
                    else:
                        updated_fm.append(line)
                if last_trigger_idx is None:
                    updated_fm.append("trigger: always_on")
                trailing = "\n" if text.endswith("\n") else ""
                return "\n".join(["---", *updated_fm, *lines[i:]]) + trailing
    return f"---\ntrigger: always_on\n---\n\n{text.lstrip()}"


def _has_valid_qoder_frontmatter(text: str) -> bool:
    """Return True if Qoder rule text begins with valid YAML frontmatter enabling always-on loading."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            last_trigger: str | None = None
            last_apply: str | None = None
            for fm_line in lines[1:i]:
                m_tr = re.match(r"^trigger[ \t]*:(.*)$", fm_line)
                if m_tr:
                    last_trigger, _ = _split_yaml_value_and_comment(m_tr.group(1))
                m_aa = re.match(r"^alwaysApply[ \t]*:(.*)$", fm_line)
                if m_aa:
                    last_apply, _ = _split_yaml_value_and_comment(m_aa.group(1))
            if last_trigger is not None:
                return last_trigger == "always_on"
            return last_apply == "true"
    return False


class _MarkerEvent(NamedTuple):
    kind: str  # "start" or "end"
    start_offset: int
    end_offset: int


def _find_marker_lines(
    text: str,
    start_marker: str,
    end_marker: str,
) -> list[_MarkerEvent]:
    """Find standalone marker lines outside fenced code blocks."""
    events: list[_MarkerEvent] = []
    offset = 0
    in_fence = False
    fence_char = ""
    fence_len = 0

    for line in text.splitlines(keepends=True):
        line_len = len(line)
        m = re.match(r"^[ \t]*(`{3,}|~{3,})(.*)$", line.rstrip("\r\n"))
        if m:
            marker, info = m.group(1), m.group(2)
            if not in_fence:
                if marker[0] not in info:
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len and not info.strip():
                in_fence = False
                fence_char = ""
                fence_len = 0
        if not in_fence:
            stripped = line.strip()
            if stripped == start_marker:
                events.append(_MarkerEvent("start", offset, offset + line_len))
            elif stripped == end_marker:
                events.append(_MarkerEvent("end", offset, offset + line_len))
        offset += line_len

    return events


def _append_block_with_sep(prefix: str, block: str) -> str:
    """Join content and block with at most one blank line between them."""
    sep = "" if (not prefix or prefix.endswith("\n\n")) else ("\n" if prefix.endswith("\n") else "\n\n")
    return prefix + sep + block


def _plan_marker_section(
    file_path: Path,
    start_marker: str,
    end_marker: str,
    section_content: str,
    is_mdc: bool = False,
    is_qoder: bool = False,
) -> tuple[str, str]:
    """Compute (action, new_content) for upserting a marker block losslessly."""
    block = f"{start_marker}\n{section_content.strip()}\n{end_marker}\n"
    action = "update"

    if _safe_exists(file_path):
        content = read_text(file_path)
        events = _find_marker_lines(content, start_marker, end_marker)

        if not events:
            new_content = _append_block_with_sep(content, block)
        elif len(events) == 2 and events[0].kind == "start" and events[1].kind == "end":
            new_content = content[: events[0].start_offset] + block + content[events[1].end_offset :]
        else:
            # Lossless repair: keep all prose outside complete marker pairs; strip stray markers only.
            open_starts: list[_MarkerEvent] = []
            complete_pairs: list[tuple[int, int]] = []
            stray_lines: list[tuple[int, int]] = []

            for ev in events:
                if ev.kind == "start":
                    open_starts.append(ev)
                else:
                    if open_starts:
                        st = open_starts.pop()
                        complete_pairs.append((st.start_offset, ev.end_offset))
                    else:
                        stray_lines.append((ev.start_offset, ev.end_offset))
            for st in open_starts:
                stray_lines.append((st.start_offset, st.end_offset))

            # Filter out nested ranges contained within an outer complete pair
            complete_pairs.sort()
            outer_pairs: list[tuple[int, int]] = []
            for s, e in complete_pairs:
                if outer_pairs and s >= outer_pairs[-1][0] and e <= outer_pairs[-1][1]:
                    continue
                outer_pairs.append((s, e))

            filtered_strays: list[tuple[int, int]] = [
                (s, e)
                for s, e in stray_lines
                if not any(ps <= s and e <= pe for ps, pe in outer_pairs)
            ]

            edits: list[tuple[int, int, str]] = []
            inserted = False
            for s, e in outer_pairs:
                if not inserted:
                    edits.append((s, e, block))
                    inserted = True
                else:
                    edits.append((s, e, ""))
            for s, e in filtered_strays:
                edits.append((s, e, ""))
            edits.sort(key=lambda item: item[0])

            pieces: list[str] = []
            cursor = 0
            for s, e, rep in edits:
                pieces.append(content[cursor:s])
                pieces.append(rep)
                cursor = e
            pieces.append(content[cursor:])
            rebuilt = "".join(pieces)

            new_content = rebuilt if inserted else _append_block_with_sep(rebuilt, block)
    else:
        new_content = block
        action = "create"

    if is_mdc:
        new_content = _ensure_mdc_frontmatter(new_content)
    elif is_qoder:
        new_content = _ensure_qoder_frontmatter(new_content)

    return action, new_content


def _upsert_marker_section(
    file_path: Path,
    start_marker: str,
    end_marker: str,
    section_content: str,
    is_mdc: bool = False,
    is_qoder: bool = False,
) -> str:
    """Insert or replace content between markers. Returns 'create' or 'update'."""
    action, new_content = _plan_marker_section(
        file_path, start_marker, end_marker, section_content, is_mdc, is_qoder
    )
    write_text(file_path, new_content)
    return action


def _plan_eject_marker_section(
    file_path: Path,
    start_marker: str,
    end_marker: str,
    is_mdc: bool = False,
    is_qoder: bool = False,
) -> tuple[str, str, bool]:
    """Compute (action, new_content, should_delete) for removing a standalone marker block."""
    if not _safe_is_file(file_path):
        return "skip", "", False

    content = read_text(file_path)
    events = _find_marker_lines(content, start_marker, end_marker)

    if not events:
        return "skip", content, False

    if not (len(events) == 2 and events[0].kind == "start" and events[1].kind == "end"):
        return "corrupted", content, False

    before = content[: events[0].start_offset].rstrip()
    after = content[events[1].end_offset :].lstrip()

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
    elif is_qoder:
        fm_match = re.match(
            r"^---[ \t]*\r?\n[ \t]*(?:trigger[ \t]*:[ \t]*['\"]?always_on['\"]?|alwaysApply[ \t]*:[ \t]*['\"]?true['\"]?)[ \t]*(?:#.*)?\r?\n---[ \t]*$",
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
    """Extract content between standalone paired markers, returning ('none'|'corrupted'|'ok', body)."""
    events = _find_marker_lines(text, start_marker, end_marker)
    if not events:
        return "none", ""
    if len(events) == 2 and events[0].kind == "start" and events[1].kind == "end":
        return "ok", text[events[0].end_offset : events[1].start_offset].strip()
    return "corrupted", ""


def _load_asset_template(template_name: str) -> str:
    """Load a template from the sibling assets/templates directory."""
    script_dir = Path(__file__).resolve().parent
    template_path = script_dir.parent / "assets" / "templates" / template_name
    if not _safe_is_file(template_path):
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


def _sanitize_markdown_label(text: str) -> str:
    """Strip newlines and square brackets from titles placed inside markdown links/tables."""
    cleaned = re.sub(r"[\r\n]+", " ", text).strip()
    return cleaned.replace("[", "(").replace("]", ")")


def _render_stage_row(stage_dir: str, title: str, goal: str) -> str:
    """Render one markdown table row for the CONTEXT.md Stage Route table."""
    safe_goal = _sanitize_markdown_label(goal).replace("|", "\\|")
    safe_title = _sanitize_markdown_label(title).replace("|", "\\|")
    return f"| `{stage_dir}` | {safe_goal} | [{safe_title}](stages/{stage_dir}/CONTEXT.md) |"


def _validate_stage_slug(raw_slug: str, flag: str) -> str:
    """Validate that a stage slug uses only safe lowercase directory characters."""
    slug = raw_slug.strip().lower()
    if not slug or not STAGE_SLUG_PATTERN.match(slug):
        raise ValueError(
            f"Invalid stage slug '{raw_slug}' for {flag}: use lowercase letters, digits, '-' or '_' "
            "(optional leading 'NN-' prefix must precede a valid slug)."
        )
    return slug


def _build_stage_specs_for_init(
    preset: str,
    stages_arg: str | None,
    lang: str,
) -> list[tuple[str, str, str]]:
    """Build list of (stage_dir, title, goal) for cmd_init."""
    if stages_arg is None:
        specs: list[tuple[str, str, str]] = []
        for slug, zh_t, zh_g, en_t, en_g in PRESET_STAGES[preset]:
            specs.append((slug, en_t if lang == "en" else zh_t, en_g if lang == "en" else zh_g))
        return specs

    raw_items = [item.strip() for item in stages_arg.split(",") if item.strip()]
    if not raw_items:
        raise ValueError("--stages cannot be empty when specified.")

    specs = []
    seen_dirs: set[str] = set()
    seen_nums: set[int] = set()
    next_num = 1
    for item in raw_items:
        slug = _validate_stage_slug(item, "--stages")
        m = STAGE_PREFIX_PATTERN.match(slug)
        if m:
            num = int(m.group(1))
            if num in seen_nums:
                raise ValueError(f"Duplicate numeric stage prefix '{m.group(1)}-' in --stages.")
            seen_nums.add(num)
            stage_dir = slug
            next_num = max(next_num, num + 1)
        else:
            while next_num in seen_nums:
                next_num += 1
            seen_nums.add(next_num)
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
    next_stage_dir: str | None,
    lang: str,
    *,
    prev_stage_dir: str | None = None,
) -> str:
    """Render stage CONTEXT.md from zh/en template + domain-specific playbook."""
    tmpl_name = "stage-context-template.en.md" if lang == "en" else "stage-context-template.md"
    tmpl = _load_asset_template(tmpl_name)
    m = STAGE_PREFIX_PATTERN.match(stage_dir)
    stage_id = m.group(1) if m else stage_dir

    lang_key = "en" if lang == "en" else "zh"
    inputs, process, outputs, quality_gate = STAGE_PLAYBOOKS.get(stage_dir, DEFAULT_PLAYBOOK)[lang_key]
    prev_link = (
        f"[{prev_stage_dir}/outputs/](../{prev_stage_dir}/outputs/)"
        if prev_stage_dir
        else "[materials/](../../materials/)"
    )
    rendered_inputs = [line.replace("[PREV_OUTPUTS_LINK]", prev_link) for line in inputs]

    if next_stage_dir:
        next_hint = (
            f"Advance to [{next_stage_dir}/CONTEXT.md](../{next_stage_dir}/CONTEXT.md)"
            if lang == "en"
            else f"推进至下一阶段 [{next_stage_dir}/CONTEXT.md](../{next_stage_dir}/CONTEXT.md)"
        )
    else:
        next_hint = (
            "Final stage complete; mark [STATUS.md](../../STATUS.md) completed and run strict audit."
            if lang == "en"
            else "已到最后阶段；更新 [STATUS.md](../../STATUS.md) 为完成并执行 `audit --strict`。"
        )

    return _render_template(
        tmpl,
        {
            "[STAGE_ID]": stage_id,
            "[STAGE_TITLE]": title,
            "[STAGE_GOAL]": goal,
            "[STAGE_INPUTS]": "\n".join(rendered_inputs),
            "[STAGE_PROCESS]": "\n".join(process),
            "[STAGE_OUTPUTS]": "\n".join(outputs),
            "[STAGE_QUALITY_GATE]": "\n".join(quality_gate),
            "[NEXT_STAGE_HINT]": next_hint,
        },
    )


def _write_if_allowed(
    path: Path,
    content: str,
    *,
    force: bool,
    label: str,
) -> None:
    """Write path unless it exists and force is False; reject directory collisions."""
    if _safe_is_dir(path):
        raise WorkspaceIOError(f"Cannot write {path}: it is a directory, not a file.")
    if _safe_exists(path) and not force:
        print(f"[SKIP] {label} already exists: {path}")
        return
    write_text(path, content)
    print(f"[CREATED] {label}: {path}")


def _render_stage_progress_item(stage_dir: str, *, active: bool, lang: str) -> str:
    """Render one checklist line for STATUS.md Stage Progress."""
    if active:
        label = "In progress" if lang == "en" else "进行中（当前活跃阶段）"
    else:
        label = "Pending" if lang == "en" else "待开始"
    return f"- [ ] `{stage_dir}` — {label}"


def cmd_init(args: argparse.Namespace) -> int:
    """Initialize a staged knowledge workspace with L0/L1/L2/L3 scaffolding."""
    lang = getattr(args, "lang", "zh") or "zh"
    stages_arg = getattr(args, "stages", None)
    try:
        stage_specs = _build_stage_specs_for_init(
            getattr(args, "preset", "general"),
            stages_arg,
            lang,
        )
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    target_dir = _safe_resolve(Path(args.dir))
    created_root = not _safe_is_dir(target_dir)
    _safe_mkdir(target_dir)
    if created_root:
        print(f"[NOTICE] Target directory did not exist; created: {target_dir}")

    suffix = ".en.md" if lang == "en" else ".md"
    raw_name = (args.name or "").strip()
    raw_goal = (args.goal or "").strip()
    ws_name = raw_name or target_dir.name
    default_goal = (
        "Structured multi-stage knowledge workspace"
        if lang == "en"
        else "多阶段非工程知识与交付工作区"
    )
    goal = raw_goal or default_goal
    deliverable = (getattr(args, "deliverable", "") or "").strip()
    audience = (getattr(args, "audience", "") or "").strip()
    force = bool(getattr(args, "force", False))

    ws_meta_dir = resolve_within(target_dir, "_workspace", "--dir")
    materials_dir = resolve_within(target_dir, "materials", "--dir")
    archive_dir = resolve_within(target_dir, "archive", "--dir")
    stages_root = resolve_within(target_dir, "stages", "--dir")
    for directory in (ws_meta_dir, materials_dir, archive_dir, stages_root):
        _safe_mkdir(directory)

    l0_file = resolve_within(target_dir, "CONTEXT.md", "--dir")
    status_file = resolve_within(target_dir, "STATUS.md", "--dir")
    brief_file = resolve_within(target_dir, "_workspace/brief.md", "--dir")
    style_file = resolve_within(target_dir, "_workspace/style-guide.md", "--dir")

    for core_file in (l0_file, status_file, brief_file, style_file):
        if _safe_is_dir(core_file):
            raise WorkspaceIOError(f"Cannot write {core_file}: it is a directory, not a file.")

    # Guard against re-running init with a different preset on an already initialized workspace
    existing_stage_dirs = [p.name for p in _safe_iterdir(stages_root) if _safe_is_dir(p)]
    already_initialized = _safe_exists(l0_file) and bool(existing_stage_dirs) and not force

    if not already_initialized and not force and existing_stage_dirs:
        existing_prefixes: dict[int, str] = {}
        for name in existing_stage_dirs:
            pm = STAGE_PREFIX_PATTERN.match(name)
            if pm:
                existing_prefixes[int(pm.group(1))] = name
        for stage_dir, _title, _goal in stage_specs:
            sm = STAGE_PREFIX_PATTERN.match(stage_dir)
            if sm:
                num = int(sm.group(1))
                clash = existing_prefixes.get(num)
                if clash is not None and clash != stage_dir:
                    print(
                        f"[ERROR] Stage numeric prefix '{num:02d}' collides with existing stage '{clash}'. "
                        "Use '--force' to overwrite or 'add-stage' to append stages.",
                        file=sys.stderr,
                    )
                    return 1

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

    rows = "\n".join(_render_stage_row(sd, t, g) for sd, t, g in stage_specs)
    l0_tmpl = _load_asset_template(f"context-l0-template{suffix}")
    l0_rendered = _render_template(
        l0_tmpl,
        {
            "[WORKSPACE_NAME]": ws_name,
            "[WORKSPACE_GOAL]": goal,
            "[STAGE_TABLE_ROWS]": rows,
        },
    )
    _write_if_allowed(l0_file, l0_rendered, force=force, label="Root CONTEXT.md")

    first_stage = stage_specs[0][0]
    progress_items = "\n".join(
        _render_stage_progress_item(sd, active=(idx == 0), lang=lang)
        for idx, (sd, _, _) in enumerate(stage_specs)
    )
    status_tmpl = _load_asset_template(f"status-template{suffix}")
    status_rendered = _render_template(
        status_tmpl,
        {
            "[WORKSPACE_NAME]": ws_name,
            "[FIRST_STAGE]": first_stage,
            "[STAGE_PROGRESS_ITEMS]": progress_items,
        },
    )
    _write_if_allowed(status_file, status_rendered, force=force, label="STATUS.md")

    brief_replacements: dict[str, str] = {
        "[WORKSPACE_NAME]": ws_name,
        "[WORKSPACE_GOAL]": goal,
    }
    if deliverable:
        brief_replacements["[FINAL_DELIVERABLE]"] = deliverable
    if audience:
        brief_replacements["[TARGET_AUDIENCE]"] = audience
    brief_tmpl = _load_asset_template(f"brief-template{suffix}")
    brief_rendered = _render_template(brief_tmpl, brief_replacements)
    _write_if_allowed(brief_file, brief_rendered, force=force, label="Brief")

    style_tmpl = _load_asset_template(f"style-guide-template{suffix}")
    style_rendered = _render_template(style_tmpl, {"[WORKSPACE_NAME]": ws_name})
    _write_if_allowed(style_file, style_rendered, force=force, label="Style guide")

    if already_initialized:
        print(
            "[SKIP] Existing workspace stages detected without '--force'; "
            "skipping preset stage creation (use 'add-stage' to append stages)."
        )
    else:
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
            prev_dir = stage_specs[idx - 1][0] if idx > 0 else None
            next_dir = stage_specs[idx + 1][0] if idx + 1 < len(stage_specs) else None
            stage_ctx_content = _render_stage_context(
                stage_dir, title, s_goal, next_dir, lang, prev_stage_dir=prev_dir
            )
            _write_if_allowed(
                resolve_within(target_dir, f"stages/{stage_dir}/CONTEXT.md", "--stages"),
                stage_ctx_content,
                force=force,
                label=f"Stage context ({stage_dir})",
            )

    print(f"\n[SUCCESS] Workspace '{ws_name}' scaffolded with {len(stage_specs)} stage(s).")
    return 0


def cmd_add_stage(args: argparse.Namespace) -> int:
    """Add a numbered workflow stage directory and update root CONTEXT.md & STATUS.md."""
    target_dir = _safe_resolve(Path(args.dir))
    if not _safe_is_dir(target_dir):
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    try:
        raw_slug = _validate_stage_slug(args.name, "--name")
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    stages_root = resolve_within(target_dir, "stages", "--dir")
    context_file = resolve_within(target_dir, "CONTEXT.md", "--dir")
    status_file = resolve_within(target_dir, "STATUS.md", "--dir")

    if _safe_is_dir(context_file):
        raise WorkspaceIOError(f"Cannot update {context_file}: it is a directory, not a file.")
    if _safe_is_dir(status_file):
        raise WorkspaceIOError(f"Cannot update {status_file}: it is a directory, not a file.")

    _safe_mkdir(stages_root)
    existing_l0_text = read_text(context_file) if _safe_is_file(context_file) else ""

    lang_arg = getattr(args, "lang", None)
    if lang_arg in ("zh", "en"):
        lang = lang_arg
    elif existing_l0_text:
        lang = _detect_l0_language(existing_l0_text)
    else:
        lang = "zh"

    m = STAGE_PREFIX_PATTERN.match(raw_slug)
    prior_numbered_dirs: list[tuple[int, str]] = []
    max_num = 0
    for entry in _safe_iterdir(stages_root):
        pm = STAGE_PREFIX_PATTERN.match(entry.name)
        if pm:
            num = int(pm.group(1))
            max_num = max(max_num, num)
            if _safe_is_dir(entry):
                prior_numbered_dirs.append((num, entry.name))

    if m:
        req_num = int(m.group(1))
        for num, existing_dir in prior_numbered_dirs:
            if num == req_num and existing_dir != raw_slug:
                print(
                    f"[ERROR] Stage numeric prefix '{req_num:02d}' collides with existing stage '{existing_dir}'.",
                    file=sys.stderr,
                )
                return 1
        stage_dir = raw_slug
    else:
        stage_dir = f"{max_num + 1:02d}-{raw_slug}"

    raw_title = (getattr(args, "title", "") or "").strip()
    raw_goal = (getattr(args, "goal", "") or "").strip()
    title = _sanitize_markdown_label(raw_title) if raw_title else _format_stage_title(stage_dir)
    goal = (
        _sanitize_markdown_label(raw_goal)
        if raw_goal
        else (f"Execute {title} deliverables" if lang == "en" else f"完成 {title} 阶段输出与质量验收")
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
    _curr_m = re.match(r"^(\d+)-", stage_dir)
    _curr_num = int(_curr_m.group(1)) if _curr_m else None
    _prior_stage_candidates = [
        (n, d) for n, d in prior_numbered_dirs if _curr_num is not None and n < _curr_num
    ]
    _prev_stage_dir = max(_prior_stage_candidates)[1] if _prior_stage_candidates else None
    _next_stage_candidates = [
        (n, d) for n, d in prior_numbered_dirs if _curr_num is not None and n > _curr_num
    ]
    _next_stage_dir = min(_next_stage_candidates)[1] if _next_stage_candidates else None
    stage_ctx_content = _render_stage_context(
        stage_dir, title, goal, _next_stage_dir, lang, prev_stage_dir=_prev_stage_dir
    )
    stage_ctx_file = resolve_within(target_dir, f"stages/{stage_dir}/CONTEXT.md", "--name")
    stage_existed = _safe_exists(stage_ctx_file)
    _write_if_allowed(
        stage_ctx_file,
        stage_ctx_content,
        force=force,
        label=f"Stage context ({stage_dir})",
    )

    # Advise if prior final stage Handoff still states it is the final stage (only for newly added stages)
    if not stage_existed and _prior_stage_candidates:
        _, prev_dir = max(_prior_stage_candidates)
        prev_ctx = resolve_within(target_dir, f"stages/{prev_dir}/CONTEXT.md", "--dir")
        if _safe_is_file(prev_ctx):
            prev_text = read_text(prev_ctx)
            if "Final stage complete" in prev_text or "已到最后阶段" in prev_text:
                print(
                    f"[NOTICE] Prior stage '{prev_dir}' Handoff still says it is the final stage; "
                    f"link its Handoff forward to [{stage_dir}/CONTEXT.md](../{stage_dir}/CONTEXT.md).",
                    file=sys.stderr,
                )

    if _safe_is_file(context_file):
        marker_state, block = _extract_marker_block(
            existing_l0_text, STAGES_START_MARKER, STAGES_END_MARKER
        )
        stage_link = f"stages/{stage_dir}/CONTEXT.md"
        new_row = _render_stage_row(stage_dir, title, goal)
        if marker_state == "ok":
            table_header = (
                "| Stage | Goal | Stage Context |\n| --- | --- | --- |"
                if lang == "en"
                else "| 阶段 | 目标 | 阶段入口 |\n| --- | --- | --- |"
            )
            if not block.strip():
                updated_block = f"{table_header}\n{new_row}"
                _upsert_marker_section(context_file, STAGES_START_MARKER, STAGES_END_MARKER, updated_block)
                print(f"[UPDATED] Stage route in CONTEXT.md: {stage_dir}")
            elif stage_link in block:
                if force:
                    new_lines = [
                        (new_row if stage_link in line else line)
                        for line in block.splitlines()
                    ]
                    _upsert_marker_section(
                        context_file, STAGES_START_MARKER, STAGES_END_MARKER, "\n".join(new_lines)
                    )
                    print(f"[UPDATED] Stage route row in CONTEXT.md: {stage_dir}")
            else:
                base_block = block if "|" in block else table_header
                updated_block = f"{base_block}\n{new_row}"
                _upsert_marker_section(context_file, STAGES_START_MARKER, STAGES_END_MARKER, updated_block)
                print(f"[UPDATED] Stage route in CONTEXT.md: {stage_dir}")
        elif marker_state == "none":
            print(
                f"[WARN] CONTEXT.md lacks {STAGES_START_MARKER} / {STAGES_END_MARKER} markers; "
                f"add a link to 'stages/{stage_dir}/CONTEXT.md' manually so audit passes.",
                file=sys.stderr,
            )
        else:
            print(
                f"[WARN] Skipped updating CONTEXT.md Stage Route: corrupted {STAGES_START_MARKER} / {STAGES_END_MARKER} markers.",
                file=sys.stderr,
            )

    if _safe_is_file(status_file):
        status_text = read_text(status_file)
        st_state, st_block = _extract_marker_block(
            status_text, STAGE_PROGRESS_START_MARKER, STAGE_PROGRESS_END_MARKER
        )
        if st_state == "ok":
            if f"`{stage_dir}`" not in st_block:
                item = _render_stage_progress_item(stage_dir, active=False, lang=lang)
                updated_progress = f"{st_block}\n{item}" if st_block else item
                _upsert_marker_section(
                    status_file,
                    STAGE_PROGRESS_START_MARKER,
                    STAGE_PROGRESS_END_MARKER,
                    updated_progress,
                )
                print(f"[UPDATED] Stage progress in STATUS.md: {stage_dir}")
        elif st_state == "none":
            print(
                f"[WARN] STATUS.md lacks {STAGE_PROGRESS_START_MARKER} / {STAGE_PROGRESS_END_MARKER} markers; "
                f"add '`{stage_dir}`' to Stage Progress manually.",
                file=sys.stderr,
            )
        else:
            print(
                f"[WARN] Skipped updating STATUS.md Stage Progress: corrupted {STAGE_PROGRESS_START_MARKER} / {STAGE_PROGRESS_END_MARKER} markers.",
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
    rel_ctx_raw = os.path.relpath(context_file, dest_file.parent).replace("\\", "/")
    if tool == "claude":
        return f"@{rel_ctx_raw}"
    if tool == "gemini":
        if "/" not in rel_ctx_raw and not rel_ctx_raw.startswith("."):
            return f"@./{rel_ctx_raw}"
        return f"@{rel_ctx_raw}"

    rel_ctx = _format_md_destination(rel_ctx_raw)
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


def _detect_l0_language(ctx_text: str) -> str:
    """Infer workspace language robustly from L0 template structural cues (resilient to lone foreign nouns)."""
    zh_cues = ("## 目录导览", "## 阶段路由", "## 核心工作区规则", "| 阶段 | 目标 |")
    en_cues = ("## Where Things Live", "## Stage Route", "## Core Workspace Rules", "| Stage | Goal |")
    if any(cue in ctx_text for cue in zh_cues):
        return "zh"
    if any(cue in ctx_text for cue in en_cues):
        return "en"
    cjk_chars = sum(1 for ch in ctx_text if "\u4e00" <= ch <= "\u9fff")
    alpha_chars = sum(1 for ch in ctx_text if ch.isascii() and ch.isalpha())
    return "zh" if cjk_chars > max(8, alpha_chars // 4) else "en"


def _validate_target_ancestors(target_dir: Path, rel_path: str) -> None:
    """Reject regular-file ancestor collisions cleanly before dry-run planning or writing."""
    parts = [p for p in rel_path.replace("\\", "/").split("/") if p]
    curr = target_dir
    for part in parts[:-1]:
        curr = curr / part
        if _safe_is_file(curr):
            raise WorkspaceIOError(
                f"Cannot create parent directory {curr}: path exists as a regular file."
            )


def cmd_detect(args: argparse.Namespace) -> int:
    """Report which AI tools a workspace shows evidence of using (read-only)."""
    target_dir = _safe_resolve(Path(args.dir))
    if not _safe_is_dir(target_dir):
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
            print(f"  [FOUND]     {tool:<10} <- {', '.join(hits)}")
        else:
            print(f"  [no trace]  {tool:<10} (nothing on disk)")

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
        if getattr(args, "fail_if_empty", False) and not active_keys:
            return 1
        suggested = list(dict.fromkeys(active_keys))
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
    if not _safe_is_dir(target_dir):
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    if not any(tok.strip() for tok in args.tools.split(",")):
        print("[ERROR] No tool targets specified in --tools.", file=sys.stderr)
        return 1

    selected_tools, unknown_tools = _resolve_target_tools(
        args.tools, target_dir, include_existing_agents=True
    )
    if unknown_tools:
        for tool in unknown_tools:
            print(
                f"[ERROR] Unknown tool key: '{tool}'. "
                f"Supported: {', '.join(TOOL_TARGET_MAP)} (aliases: {', '.join(TOOL_ALIASES)})",
                file=sys.stderr,
            )
        return 1

    if not selected_tools:
        print("[ERROR] No tool context file was selected.", file=sys.stderr)
        return 1

    context_file = resolve_within(target_dir, "CONTEXT.md", "--dir")
    if _safe_is_dir(context_file):
        raise WorkspaceIOError(f"Cannot inspect {context_file}: it is a directory, not a file.")

    status_file = resolve_within(target_dir, "STATUS.md", "--dir")
    strict = bool(getattr(args, "strict", False))

    lang = "en"
    if not _safe_exists(context_file):
        msg = "CONTEXT.md does not exist in workspace; linked pointers will not resolve until init runs."
        if strict:
            print(f"[FAIL] Linking aborted due to --strict flag: {msg}", file=sys.stderr)
            return 1
        print(f"[WARN] {msg}", file=sys.stderr)
    else:
        ctx_text = read_text(context_file)
        lang = _detect_l0_language(ctx_text)

    # Pre-validate every destination path and parent directory before touching disk
    resolved_targets: list[tuple[str, str, Path]] = []
    for tool in selected_tools:
        rel_path = TOOL_TARGET_MAP[tool]
        _validate_target_ancestors(target_dir, rel_path)
        dest_file = resolve_within(target_dir, rel_path, "--tools")
        if _safe_is_dir(dest_file):
            raise WorkspaceIOError(f"Cannot write {dest_file}: it is a directory, not a file.")
        resolved_targets.append((tool, rel_path, dest_file))

    linked_count = 0
    for tool, rel_path, dest_file in resolved_targets:
        is_mdc = rel_path.endswith(".mdc")
        is_qoder = tool == "qoder"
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
                is_qoder,
            )
            before = _safe_stat_size(dest_file) if _safe_is_file(dest_file) else 0
            after = len(planned.encode("utf-8"))
            print(f"[DRY-RUN] would {action} {dest_file} ({before} -> {after} bytes, {after - before:+d})")
        else:
            action = _upsert_marker_section(
                dest_file,
                WORKSPACE_START_MARKER,
                WORKSPACE_END_MARKER,
                pointer_body,
                is_mdc,
                is_qoder,
            )
            print(f"[{'CREATED' if action == 'create' else 'UPDATED'}] tool pointer: {dest_file}")
        linked_count += 1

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
    if not _safe_is_dir(target_dir):
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    if not any(tok.strip() for tok in args.tools.split(",")):
        print("[ERROR] No tool targets specified in --tools.", file=sys.stderr)
        return 1

    selected_tools, unknown_tools = _resolve_target_tools(
        args.tools, target_dir, include_existing_agents=False
    )
    if unknown_tools:
        for tool in unknown_tools:
            print(
                f"[ERROR] Unknown tool key: '{tool}'. "
                f"Supported: {', '.join(TOOL_TARGET_MAP)} (aliases: {', '.join(TOOL_ALIASES)})",
                file=sys.stderr,
            )
        return 1

    # Pre-validate all targets before mutating any file
    resolved_targets: list[tuple[str, str, Path, Path]] = []
    for tool in selected_tools:
        rel_path = TOOL_TARGET_MAP[tool]
        logical_file = target_dir.joinpath(*rel_path.split("/"))
        raw = logical_file
        if _safe_exists(raw) or _is_symlink_or_junction(raw):
            dest_file = resolve_within(target_dir, rel_path, "--tools")
            if _safe_is_dir(dest_file):
                raise WorkspaceIOError(f"Cannot unlink {dest_file}: it is a directory, not a file.")
        else:
            dest_file = resolve_within(target_dir, rel_path, "--tools")
        resolved_targets.append((tool, rel_path, logical_file, dest_file))

    unlinked_count = 0
    dry_run = bool(getattr(args, "dry_run", False))
    for tool, rel_path, logical_file, dest_file in resolved_targets:
        is_mdc = rel_path.endswith(".mdc")
        is_qoder = tool == "qoder"
        if not _safe_exists(dest_file):
            print(f"[SKIP] target file does not exist: {logical_file}")
            continue

        action, cleaned_content, should_delete = _plan_eject_marker_section(
            dest_file,
            WORKSPACE_START_MARKER,
            WORKSPACE_END_MARKER,
            is_mdc,
            is_qoder,
        )

        if action == "skip":
            print(f"[SKIP] no workspace context markers found in: {logical_file}")
            continue

        if action == "corrupted":
            print(
                f"[WARN] Skipped {logical_file}: unpaired or corrupted boundary markers "
                f"({WORKSPACE_START_MARKER} / {WORKSPACE_END_MARKER}).",
                file=sys.stderr,
            )
            continue

        logical_is_symlink = _is_symlink_or_junction(logical_file)
        if dry_run:
            if should_delete:
                target_display = logical_file if logical_is_symlink else dest_file
                print(f"[DRY-RUN] would delete {target_display} (no custom user content remains)")
            else:
                before_size = _safe_stat_size(dest_file)
                after_size = len(cleaned_content.encode("utf-8"))
                print(
                    f"[DRY-RUN] would update {dest_file} "
                    f"({before_size} -> {after_size} bytes, {after_size - before_size:+d})"
                )
        else:
            if should_delete:
                if logical_is_symlink:
                    # Only remove the workspace symlink itself; never delete the target or user directory
                    _safe_unlink(logical_file)
                    print(f"[DELETED] symlinked tool pointer: {logical_file}")
                else:
                    _safe_unlink(dest_file)
                    print(f"[DELETED] empty tool pointer file: {dest_file}")
                # Find the shallowest symlink ancestor top-down and never rmdir through or at any symlink
                parts = rel_path.split("/")[:-1]
                first_sym_idx = len(parts)
                for idx in range(len(parts)):
                    if _is_symlink_or_junction(target_dir.joinpath(*parts[: idx + 1])):
                        first_sym_idx = idx
                        break
                for depth in range(first_sym_idx, 0, -1):
                    ancestor = target_dir.joinpath(*parts[:depth])
                    if _is_symlink_or_junction(ancestor) or not _safe_is_dir(ancestor):
                        break
                    try:
                        ancestor.rmdir()
                    except OSError:
                        break
            else:
                write_text(dest_file, cleaned_content)
                print(f"[UPDATED] stripped workspace pointer from: {dest_file}")
        unlinked_count += 1

    if dry_run:
        print(f"\n[SUCCESS] Preview complete: {unlinked_count} file(s) would be cleaned.")
    else:
        print(f"\n[SUCCESS] Successfully unlinked workspace pointers from {unlinked_count} file(s).")
    return 0


_MD_LINK_RE = re.compile(
    r'\[(?:[^\[\]\n]|\[[^\[\]\n]*\])*\]\([ \t]*'
    r'(<[^<>\n]+>|(?:[^\s()<>\\]|\\.|(?:\((?:[^\s()<>\\]|\\.)*\)))+)'
    r'(?:[ \t]+(?:"[^"\n]*"|\'[^\'\n]*\'|\([^)\n]*\)))?[ \t]*\)'
)
_REF_DEF_RE = re.compile(
    r'(?m)^[ \t]{0,3}\[(?:[^\[\]\n\\]|\\.)+\]:[ \t]*(<[^<>\n]+>|[^\s\n]+)'
)
_AT_IMPORT_RE = re.compile(
    r"(?m)^[ \t]*@((?:\.\.?/[^\s]+|[^\s]*[/\\][^\s]+|[^\s]+\.(?:md|mdc|mdr|txt|rst|yaml|yml|json|toml)))[ \t]*$",
    re.IGNORECASE,
)
_PLACEHOLDER_RE = re.compile(r"\[([A-Z0-9_]{3,})\]")
_MD_ESCAPE_RE = re.compile(r'\\([!"#$%&\'()*+,\-./:;<=>?@\[\\\]^_`{|}~])')


def _strip_html_comments_on_line(line: str, in_comment: bool) -> tuple[str, bool]:
    """Strip HTML comments on one line outside inline backtick code spans, tracking multi-line state."""
    out: list[str] = []
    pos = 0
    n = len(line)
    while pos < n:
        if in_comment:
            close_idx = line.find("-->", pos)
            if close_idx == -1:
                return "".join(out), True
            pos = close_idx + 3
            in_comment = False
            continue
        if line[pos] == "`":
            tick_end = pos
            while tick_end < n and line[tick_end] == "`":
                tick_end += 1
            tick_len = tick_end - pos
            # Search for matching closing backtick run of exact length on this line
            scan = tick_end
            close_pos = -1
            while scan < n:
                idx = line.find("`", scan)
                if idx == -1:
                    break
                run_end = idx
                while run_end < n and line[run_end] == "`":
                    run_end += 1
                if run_end - idx == tick_len:
                    close_pos = run_end
                    break
                scan = run_end
            if close_pos != -1:
                out.append(line[pos:close_pos])
                pos = close_pos
            else:
                out.append(line[pos:tick_end])
                pos = tick_end
            continue
        if line.startswith("<!--", pos):
            close_idx = line.find("-->", pos + 4)
            if close_idx == -1:
                return "".join(out), True
            pos = close_idx + 3
            continue
        out.append(line[pos])
        pos += 1
    return "".join(out), False


def _strip_fenced_code_blocks(text: str) -> str:
    """Drop CommonMark fenced code block bodies and HTML comments outside inline code spans."""
    out: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    in_html_comment = False

    for line in text.splitlines():
        if not in_fence:
            if in_html_comment:
                cleaned_line, in_html_comment = _strip_html_comments_on_line(line, True)
                out.append(cleaned_line)
                continue

            m = re.match(r"^[ \t]*(`{3,}|~{3,})(.*)$", line)
            if m:
                marker, info = m.group(1), m.group(2)
                if marker[0] not in info:
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
                    continue

            cleaned_line, in_html_comment = _strip_html_comments_on_line(line, False)
            out.append(cleaned_line)
        else:
            m = re.match(r"^[ \t]*(`{3,}|~{3,})(.*)$", line)
            if m:
                marker, info = m.group(1), m.group(2)
                if marker[0] == fence_char and len(marker) >= fence_len and not info.strip():
                    in_fence = False
                    fence_char = ""
                    fence_len = 0
                    continue

    return "\n".join(out)


def _strip_inline_code_spans(text: str) -> str:
    """Remove inline backtick code spans without crossing paragraph or heading boundaries."""
    chunks = re.split(r"(\r?\n[ \t]*\r?\n|\r?\n(?=#{1,6}[ \t]))", text)
    pattern = re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.DOTALL)
    return "".join(
        part if i % 2 == 1 else pattern.sub("", part)
        for i, part in enumerate(chunks)
    )


def _strip_html_comments_outside_code(text: str) -> str:
    """Strip inline code spans first so `<!--` in backticks never swallows following prose, then strip HTML comments."""
    no_fences = _strip_fenced_code_blocks(text)
    no_inline = _strip_inline_code_spans(no_fences)
    return re.sub(r"<!--.*?-->", "", no_inline, flags=re.DOTALL)


def _estimate_tokens(text: str) -> int:
    """Estimate token count deterministically for mixed CJK and ASCII text."""
    cjk_chars = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other_chars = len(text) - cjk_chars
    return int(cjk_chars + other_chars / 4)


def _find_unresolved_placeholders(text: str) -> list[str]:
    """Return template-shaped [UPPER_SNAKE] tokens while ignoring prose like [TODO]."""
    cleaned = _strip_non_audited_prose(text)
    tokens = _PLACEHOLDER_RE.findall(cleaned)
    return list(dict.fromkeys(t for t in tokens if "_" in t and len(t) >= 6))


def _strip_non_audited_prose(text: str) -> str:
    """Drop fenced code blocks, inline code spans, and HTML comments cleanly."""
    return _strip_html_comments_outside_code(text)


def _strip_fences_and_comments(text: str) -> str:
    """Drop fenced code blocks and HTML comments outside code spans while keeping inline code intact."""
    no_fences = _strip_fenced_code_blocks(text)
    return re.sub(
        r"(`+)(?!`)(?:(?!\r?\n[ \t]*\r?\n|\r?\n#{1,6}[ \t]).)+?(?<!`)\1(?!`)|<!--.*?-->",
        lambda m: m.group(0) if m.group(1) is not None else "",
        no_fences,
        flags=re.DOTALL,
    )


def _validate_relative_dest(
    file_path: Path,
    raw_dest: str,
    target_dir: Path,
    rel_display: str,
    *,
    kind: str,
    require_file: bool = False,
) -> tuple[str | None, str | None]:
    """Resolve one markdown link or @import destination within target_dir.

    Returns (error_message_or_none, resolved_posix_rel_path_or_none).
    """
    unescaped = _MD_ESCAPE_RE.sub(r"\1", raw_dest.strip())
    if kind == "link":
        unescaped = unescaped.split("#", 1)[0].split("?", 1)[0]
    decoded = urllib.parse.unquote(unescaped)
    if not decoded:
        return None, None
    if "\x00" in decoded:
        return f"{rel_display}: {kind} '{raw_dest}' contains an invalid null byte.", None
    if "\\" in decoded:
        return f"{rel_display}: {kind} '{raw_dest}' uses backslash '\\'; use POSIX '/'.", None
    if _is_windows_or_absolute_relpath(decoded):
        label = f"@{raw_dest}" if kind == "import" else raw_dest
        return f"{rel_display}: {kind} '{label}' must be workspace-relative, not absolute.", None

    try:
        resolved = (file_path.parent / decoded).resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        label = f"@{raw_dest}" if kind == "import" else raw_dest
        return f"{rel_display}: cannot resolve {kind} '{label}': {exc}", None

    try:
        rel_resolved = resolved.relative_to(target_dir).as_posix()
    except ValueError:
        label = f"@{raw_dest}" if kind == "import" else raw_dest
        return f"{rel_display}: {kind} '{label}' escapes workspace root ({target_dir}).", None

    if require_file:
        if not _safe_is_file(resolved):
            return (
                f"{rel_display}: broken @import target '{raw_dest}' (expected at {resolved}).",
                None,
            )
    else:
        if not _safe_exists(resolved):
            return (
                f"{rel_display}: broken {kind} target '{raw_dest}' (expected at {resolved}).",
                None,
            )

    return None, rel_resolved


def _check_workspace_links(file_path: Path, text: str, target_dir: Path) -> tuple[list[str], list[str]]:
    """Verify inline links, reference links, and @imports resolve within target_dir."""
    errors: list[str] = []
    seen_rel_targets: list[str] = []
    cleaned_links = _strip_non_audited_prose(text)
    rel_display = os.path.relpath(file_path, target_dir).replace("\\", "/")

    # 1. Inline markdown links & Reference link definitions
    raw_targets: list[str] = []
    for match in _MD_LINK_RE.finditer(cleaned_links):
        raw_targets.append(match.group(1).strip())
    for match in _REF_DEF_RE.finditer(cleaned_links):
        raw_targets.append(match.group(1).strip())

    for raw_target in raw_targets:
        if raw_target.startswith("<") and raw_target.endswith(">"):
            raw_target = raw_target[1:-1].strip()
        if not raw_target or raw_target.startswith("#"):
            continue
        if re.fullmatch(r"\{\{[^}]*\}\}|\{[A-Za-z0-9_.-]+\}", raw_target):
            continue
        if re.match(r"^(?:https?|mailto|tel|data):", raw_target, re.IGNORECASE):
            continue

        err, rel_resolved = _validate_relative_dest(
            file_path, raw_target, target_dir, rel_display, kind="link", require_file=False
        )
        if err:
            errors.append(err)
        elif rel_resolved:
            seen_rel_targets.append(rel_resolved)

    # 2. Standalone @import lines
    for raw_imp in _AT_IMPORT_RE.findall(cleaned_links):
        err, rel_resolved = _validate_relative_dest(
            file_path, raw_imp.strip(), target_dir, rel_display, kind="import", require_file=True
        )
        if err:
            errors.append(err)
        elif rel_resolved:
            seen_rel_targets.append(rel_resolved)

    return errors, seen_rel_targets


def _has_deliverable_file(path: Path) -> bool:
    """Return True if path is a file, or a directory containing at least one non-dot file.

    Empty directories and symlinked directories (which are not traversed) do not
    count as deliverables, so the ghost-progress check requires real artifacts.
    """
    if _safe_is_file(path):
        return True
    if not _safe_is_dir(path) or _is_symlink_or_junction(path):
        return False
    return any(
        not child.name.startswith(".") and _has_deliverable_file(child)
        for child in _safe_iterdir(path)
    )


def _audit_status_consistency(
    status_text: str,
    target_dir: Path,
    actual_stages: set[str],
    errors: list[str],
    warnings: list[str],
) -> None:
    """Verify STATUS.md cold-start handoff fields and prevent ghost-progress claims."""
    stripped_status = _strip_fences_and_comments(status_text)

    if not re.search(r"(?im)^##\s+.*(?:current\s+active\s+stage|当前活跃阶段)", stripped_status):
        warnings.append("STATUS.md is missing 'Current Active Stage' section.")
    if not re.search(r"(?im)^##\s+.*(?:next\s+concrete\s+action|下一步(?:具体动作)?)", stripped_status):
        warnings.append("STATUS.md is missing 'Next Concrete Action' section.")

    active_m = re.search(r"(?im)^[ \t]*-[ \t]*Active stage:[ \t]*`([^`\n]+)`", stripped_status)
    stage_ctx_m = re.search(r"(?im)^[ \t]*-[ \t]*Stage context:[ \t]*\[[^\]]*\]\(([^)\n]+)\)", stripped_status)
    working_status_m = re.search(r"(?im)^[ \t]*-[ \t]*Working status:[ \t]*`([^`\n]+)`", stripped_status)

    active_slug: str | None = None
    if active_m:
        active_slug = active_m.group(1).strip()
        if actual_stages and active_slug not in actual_stages:
            errors.append(
                f"STATUS.md: Active stage '{active_slug}' does not match any directory under stages/."
            )
    else:
        warnings.append("STATUS.md does not declare '- Active stage: `<slug>`'.")

    if active_slug and stage_ctx_m:
        ctx_target = stage_ctx_m.group(1).strip()
        expected = f"stages/{active_slug}/CONTEXT.md"
        if ctx_target != expected:
            errors.append(
                f"STATUS.md: Stage context link '{ctx_target}' disagrees with Active stage '{active_slug}'."
            )

    progress_stages: set[str] = set()
    completed_stages: list[str] = []
    for m in re.finditer(r"(?im)^[ \t]*-[ \t]*\[([ xX])\][ \t]*`([^`\n]+)`", stripped_status):
        checked = m.group(1).lower() == "x"
        slug = m.group(2).strip()
        progress_stages.add(slug)
        if checked:
            completed_stages.append(slug)

    for done_slug in completed_stages:
        if done_slug not in actual_stages:
            errors.append(
                f"STATUS.md: completed stage '{done_slug}' does not exist under stages/ (ghost progress)."
            )
            continue
        outputs_dir = resolve_within(target_dir, f"stages/{done_slug}/outputs", "--dir")
        deliverables = []
        if _safe_is_dir(outputs_dir):
            deliverables = [
                p for p in _safe_iterdir(outputs_dir)
                if not p.name.startswith(".") and _has_deliverable_file(p)
            ]
        if not deliverables:
            errors.append(
                f"STATUS.md: stage '{done_slug}' is marked [x] complete, but stages/{done_slug}/outputs/ "
                "contains zero deliverable files (ghost progress)."
            )

    if working_status_m and working_status_m.group(1).strip().lower() == "completed":
        uncompleted = [s for s in sorted(actual_stages) if s not in completed_stages]
        if uncompleted:
            warnings.append(
                f"STATUS.md declares Working status 'completed', but stage(s) lack [x]: {', '.join(uncompleted)}."
            )

    for stage_slug in sorted(actual_stages):
        if progress_stages and stage_slug not in progress_stages:
            warnings.append(f"STATUS.md Stage Progress omits existing stage '{stage_slug}'.")


def cmd_audit(args: argparse.Namespace) -> int:
    """Audit workspace L0/L1/L2 files, STATUS.md, links, stage contracts, pointers, and budgets (read-only)."""
    target_dir = _safe_resolve(Path(args.dir))
    if not _safe_is_dir(target_dir):
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    errors: list[str] = []
    warnings: list[str] = []
    workspace_files = 0
    max_l0_lines = getattr(args, "max_l0_lines", 120)
    max_stage_lines = getattr(args, "max_stage_lines", 120)
    max_tokens = getattr(args, "max_tokens", 3000)

    # 1. Root CONTEXT.md (L0 entry)
    raw_ctx = target_dir / "CONTEXT.md"
    ctx_file = resolve_within(target_dir, "CONTEXT.md", "--dir")
    ctx_links_targets: list[str] = []
    ctx_exists = False
    lang = "en"

    if _safe_is_dir(ctx_file):
        raise WorkspaceIOError(f"Cannot inspect {ctx_file}: it is a directory, not a file.")
    if _safe_exists(ctx_file):
        ctx_text = read_text(ctx_file)
        ctx_exists = True
        workspace_files += 1
        lang = _detect_l0_language(ctx_text)
        link_errs, ctx_links_targets = _check_workspace_links(ctx_file, ctx_text, target_dir)
        errors.extend(link_errs)

        stages_marker_state, _ = _extract_marker_block(
            ctx_text, STAGES_START_MARKER, STAGES_END_MARKER
        )
        if stages_marker_state == "corrupted":
            errors.append(
                f"CONTEXT.md: unpaired or corrupted Stage Route markers ({STAGES_START_MARKER} / {STAGES_END_MARKER})."
            )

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

    # 2. _workspace/*.md baseline docs
    raw_ws_meta = target_dir / "_workspace"
    if _safe_exists(raw_ws_meta) or _is_symlink_or_junction(raw_ws_meta):
        ws_meta_dir = resolve_within(target_dir, "_workspace", "--dir")
        if not _safe_is_dir(ws_meta_dir):
            errors.append("_workspace: expected a directory.")
        else:
            for required_meta in ("brief.md", "style-guide.md"):
                raw_req = ws_meta_dir / required_meta
                if not (_safe_exists(raw_req) or _is_symlink_or_junction(raw_req)):
                    warnings.append(f"_workspace/{required_meta} not found (L1 workspace baseline incomplete).")
            for entry in _safe_iterdir(ws_meta_dir):
                rel_entry = f"_workspace/{entry.name}"
                resolved_entry = resolve_within(target_dir, rel_entry, "--dir")
                if _safe_is_dir(resolved_entry):
                    if entry.name.endswith(".md"):
                        raise WorkspaceIOError(f"Cannot read {resolved_entry}: it is a directory, not a file.")
                    continue
                if entry.suffix.lower() != ".md":
                    continue
                if not _safe_exists(resolved_entry):
                    errors.append(f"{rel_entry}: broken symlink target ({resolved_entry}).")
                    continue
                meta_text = read_text(resolved_entry)
                workspace_files += 1
                link_errs, _ = _check_workspace_links(resolved_entry, meta_text, target_dir)
                errors.extend(link_errs)
                placeholders = _find_unresolved_placeholders(meta_text)
                if placeholders:
                    warnings.append(
                        f"{rel_entry} contains unresolved placeholder(s): {', '.join(f'[{p}]' for p in placeholders)}."
                    )
                m_tokens = _estimate_tokens(meta_text)
                if max_tokens > 0 and m_tokens > max_tokens:
                    warnings.append(f"{rel_entry} estimated at ~{m_tokens} tokens (budget: {max_tokens}).")
    else:
        warnings.append("_workspace/ directory not found (missing L1 brief and style guide).")

    # 3. Stages directories, required sections, outputs/*.md links, and L0 link verification
    actual_stages: set[str] = set()
    raw_stages = target_dir / "stages"
    if _safe_exists(raw_stages) or _is_symlink_or_junction(raw_stages):
        stages_dir = resolve_within(target_dir, "stages", "--dir")
        if _is_symlink_or_junction(raw_stages) and not _safe_exists(stages_dir):
            errors.append(f"stages: broken symlink target ({stages_dir}).")
        elif not _safe_is_dir(stages_dir):
            errors.append("stages: expected a directory, found a regular file.")
        else:
            stage_children = _safe_iterdir(stages_dir)
            dir_entries = []
            for child in stage_children:
                if _is_symlink_or_junction(child):
                    resolved_child = resolve_within(target_dir, f"stages/{child.name}", "--dir")
                    if not _safe_exists(resolved_child):
                        errors.append(f"stages/{child.name}: broken symlink target ({resolved_child}).")
                        continue
                    if _safe_is_dir(resolved_child):
                        dir_entries.append(child)
                elif _safe_is_dir(child):
                    dir_entries.append(child)

            if not dir_entries:
                warnings.append("stages/ directory contains zero stage subdirectories.")

            for stage_entry in dir_entries:
                actual_stages.add(stage_entry.name)
                stage_rel = f"stages/{stage_entry.name}/CONTEXT.md"
                raw_stage_ctx = target_dir / stage_rel
                stage_ctx = resolve_within(target_dir, stage_rel, "--dir")
                if _safe_is_dir(stage_ctx):
                    raise WorkspaceIOError(f"Cannot inspect {stage_ctx}: it is a directory, not a file.")
                if not _safe_exists(stage_ctx):
                    if _is_symlink_or_junction(raw_stage_ctx):
                        errors.append(f"{stage_rel}: broken symlink target ({stage_ctx}).")
                    else:
                        errors.append(f"stages/{stage_entry.name}: missing stage CONTEXT.md.")
                    continue

                stage_text = read_text(stage_ctx)
                workspace_files += 1
                link_errs, _ = _check_workspace_links(stage_ctx, stage_text, target_dir)
                errors.extend(link_errs)

                stripped_stage = _strip_non_audited_prose(stage_text)
                headings = re.findall(r"(?m)^##[ \t]+(.+?)[ \t]*$", stripped_stage)
                inputs_idxs = [i for i, h in enumerate(headings) if re.search(r"(?i)\binputs?\b|输入", h)]
                outputs_idxs = [
                    i for i, h in enumerate(headings) if re.search(r"(?i)\boutputs?\b|输出产物|输出|交付物", h)
                ]
                gate_idxs = [
                    i
                    for i, h in enumerate(headings)
                    if re.search(r"(?i)quality\s*gate|质量卡点|评审卡点|质量门禁|验收卡点", h)
                ]
                handoff_idxs = [i for i, h in enumerate(headings) if re.search(r"(?i)\bhandoff\b|交接条件|交接", h)]

                missing_secs = []
                if not inputs_idxs:
                    missing_secs.append("Inputs")
                if not outputs_idxs:
                    missing_secs.append("Outputs")
                if not gate_idxs:
                    missing_secs.append("Quality Gate")
                if not handoff_idxs:
                    missing_secs.append("Handoff")
                if missing_secs:
                    errors.append(
                        f"{stage_rel}: missing required stage section(s): {', '.join(missing_secs)}."
                    )
                else:
                    has_distinct_4 = any(
                        True
                        for a in inputs_idxs[:4]
                        for b in outputs_idxs[:4]
                        if b != a
                        for c in gate_idxs[:4]
                        if c not in (a, b)
                        for d in handoff_idxs[:4]
                        if d not in (a, b, c)
                    )
                    if not has_distinct_4:
                        errors.append(
                            f"{stage_rel}: required stage sections (Inputs, Outputs, Quality Gate, Handoff) "
                            "must be separate '##' headings."
                        )

                placeholders = _find_unresolved_placeholders(stage_text)
                if placeholders:
                    warnings.append(
                        f"{stage_rel} contains unresolved placeholder(s): {', '.join(f'[{p}]' for p in placeholders)}."
                    )

                if ctx_exists:
                    expected_logical = stage_rel
                    try:
                        expected_resolved = stage_ctx.relative_to(target_dir).as_posix()
                    except ValueError:
                        expected_resolved = expected_logical
                    if expected_logical not in ctx_links_targets and expected_resolved not in ctx_links_targets:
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

                # Audit markdown outputs inside stages/<stage>/outputs/
                outputs_rel = f"stages/{stage_entry.name}/outputs"
                raw_outputs = target_dir / outputs_rel
                if _safe_exists(raw_outputs) or _is_symlink_or_junction(raw_outputs):
                    outputs_dir = resolve_within(target_dir, outputs_rel, "--dir")
                    if _safe_is_dir(outputs_dir):
                        for out_item in _safe_iterdir(outputs_dir):
                            out_rel = f"{outputs_rel}/{out_item.name}"
                            resolved_out = resolve_within(target_dir, out_rel, "--dir")
                            if _safe_is_file(resolved_out) and out_item.suffix.lower() == ".md":
                                out_text = read_text(resolved_out)
                                workspace_files += 1
                                out_errs, _ = _check_workspace_links(resolved_out, out_text, target_dir)
                                errors.extend(out_errs)
                                out_ph = _find_unresolved_placeholders(out_text)
                                if out_ph:
                                    warnings.append(
                                        f"{out_rel} contains unresolved placeholder(s): {', '.join(f'[{p}]' for p in out_ph)}."
                                    )
    else:
        warnings.append("stages/ directory not found (workspace has no staged playbooks).")

    # 4. STATUS.md (after actual_stages populated so ghost-progress check has ground truth)
    raw_status = target_dir / "STATUS.md"
    status_file = resolve_within(target_dir, "STATUS.md", "--dir")
    if _safe_is_dir(status_file):
        raise WorkspaceIOError(f"Cannot inspect {status_file}: it is a directory, not a file.")
    if _safe_exists(status_file):
        status_text = read_text(status_file)
        workspace_files += 1
        link_errs, _ = _check_workspace_links(status_file, status_text, target_dir)
        errors.extend(link_errs)

        sp_state, _ = _extract_marker_block(
            status_text, STAGE_PROGRESS_START_MARKER, STAGE_PROGRESS_END_MARKER
        )
        if sp_state == "corrupted":
            errors.append(
                f"STATUS.md: unpaired or corrupted Stage Progress markers ({STAGE_PROGRESS_START_MARKER} / {STAGE_PROGRESS_END_MARKER})."
            )

        _audit_status_consistency(status_text, target_dir, actual_stages, errors, warnings)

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

    # 5. Tool pointer files
    tools_arg = getattr(args, "tools", None)
    tool_entries: list[tuple[str, str, Path]] = []
    if tools_arg is not None:
        if not any(tok.strip() for tok in tools_arg.split(",")):
            msg = "No tool targets specified in --tools."
            print(f"[ERROR] {msg}", file=sys.stderr)
            errors.append(msg)
        else:
            selected_tools, unknown_tools = _resolve_target_tools(
                tools_arg, target_dir, include_existing_agents=False
            )
            for tool in unknown_tools:
                msg = (
                    f"Unknown tool key: '{tool}'. "
                    f"Supported: {', '.join(TOOL_TARGET_MAP)} (aliases: {', '.join(TOOL_ALIASES)})"
                )
                print(f"[ERROR] {msg}", file=sys.stderr)
                errors.append(msg)
            if not selected_tools and not unknown_tools:
                warnings.append("Requested --tools resolved to zero target tools in current environment.")
            for tool in selected_tools:
                if tool not in TOOL_TARGET_MAP:
                    continue
                rel = TOOL_TARGET_MAP[tool]
                raw = target_dir / rel
                dest = resolve_within(target_dir, rel, "--tools")
                if _safe_is_dir(dest):
                    raise WorkspaceIOError(f"Cannot inspect {dest}: it is a directory, not a file.")
                elif _safe_exists(dest):
                    tool_entries.append((tool, rel, dest))
                elif _is_symlink_or_junction(raw):
                    errors.append(f"{rel}: broken symlink target ({dest}).")
                else:
                    warnings.append(f"{rel}: requested tool context file does not exist.")
    else:
        for tool, rel in TOOL_TARGET_MAP.items():
            raw = target_dir / rel
            # Check intermediate parent symlinks too so `.cursor -> /outside` always fails loudly
            parts = rel.split("/")
            has_parent_sym = any(
                _is_symlink_or_junction(target_dir.joinpath(*parts[:d]))
                for d in range(1, len(parts))
            )
            if _safe_exists(raw) or _is_symlink_or_junction(raw) or has_parent_sym:
                dest = resolve_within(target_dir, rel, "--dir")
                if _safe_is_dir(dest):
                    raise WorkspaceIOError(f"Cannot inspect {dest}: it is a directory, not a file.")
                elif _safe_exists(dest):
                    tool_entries.append((tool, rel, dest))
                elif _is_symlink_or_junction(raw):
                    errors.append(f"{rel}: broken symlink target ({dest}).")

    for tool, rel, tool_path in tool_entries:
        t_text = read_text(tool_path)
        link_errs, _ = _check_workspace_links(tool_path, t_text, target_dir)
        errors.extend(link_errs)

        if rel.endswith(".mdc") and not _has_valid_mdc_frontmatter(t_text):
            errors.append(
                f"{rel}: missing valid YAML frontmatter with 'alwaysApply: true'; re-run link."
            )
        elif tool == "qoder" and not _has_valid_qoder_frontmatter(t_text):
            errors.append(
                f"{rel}: missing valid YAML frontmatter with 'trigger: always_on'; re-run link."
            )

        marker_state, actual_block = _extract_marker_block(
            t_text, WORKSPACE_START_MARKER, WORKSPACE_END_MARKER
        )
        if marker_state == "corrupted":
            errors.append(
                f"{rel}: unpaired or corrupted boundary markers "
                f"({WORKSPACE_START_MARKER} / {WORKSPACE_END_MARKER})."
            )
        elif marker_state == "none":
            if tools_arg is not None:
                warnings.append(
                    f"{rel}: requested tool file has no managed workspace pointer block."
                )
        elif marker_state == "ok" and ctx_exists:
            accepted = {
                build_pointer_content(tool, tool_path, target_dir, ctx_file, status_file, cand_lang).strip()
                for cand_lang in ("zh", "en")
            }
            if actual_block not in accepted:
                errors.append(
                    f"{rel}: linked workspace block is out of sync with workspace root; re-run link."
                )

        placeholders = _find_unresolved_placeholders(t_text)
        if placeholders:
            warnings.append(
                f"{rel} contains unresolved placeholder(s): {', '.join(f'[{p}]' for p in placeholders)}."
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
        f"[PASS] Audited {workspace_files} workspace file(s) and {len(tool_entries)} tool pointer file(s): "
        "links valid, structure healthy."
    )
    return 0


def collect_workspace_inventory(
    target_dir: Path,
    env: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Collect a deterministic, read-only inventory snapshot of target_dir."""
    # Verify root directory is readable up front so chmod 000 raises WorkspaceIOError cleanly
    _safe_iterdir(target_dir)

    knowledge_file_count = 0
    code_file_count = 0
    other_file_count = 0
    walked = 0
    walk_truncated = False

    def _on_walk_error(exc: OSError) -> None:
        raise WorkspaceIOError(f"Cannot traverse {exc.filename or target_dir}: {exc}") from exc

    for dirpath, dirnames, filenames in os.walk(target_dir, onerror=_on_walk_error):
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
            else:
                other_file_count += 1
        if walk_truncated:
            break

    code_manifests: list[str] = []
    for name in sorted(CODE_MANIFEST_FILES):
        raw_m = target_dir / name
        if _safe_exists(raw_m) or _is_symlink_or_junction(raw_m):
            resolved_m = resolve_within(target_dir, name, "--dir")
            if _safe_is_file(resolved_m):
                code_manifests.append(name)

    has_gh_workflows = False
    raw_gh = target_dir / ".github" / "workflows"
    if _safe_exists(raw_gh) or _is_symlink_or_junction(raw_gh):
        resolved_gh = resolve_within(target_dir, ".github/workflows", "--dir")
        if _safe_is_dir(resolved_gh):
            has_gh_workflows = True
            code_manifests.append(".github/workflows")

    def _safe_check_file(rel: str) -> bool:
        raw = target_dir / rel
        if _safe_exists(raw) or _is_symlink_or_junction(raw):
            resolved = resolve_within(target_dir, rel, "--dir")
            return _safe_is_file(resolved)
        return False

    def _safe_check_dir(rel: str) -> bool:
        raw = target_dir / rel
        if _safe_exists(raw) or _is_symlink_or_junction(raw):
            resolved = resolve_within(target_dir, rel, "--dir")
            return _safe_is_dir(resolved)
        return False

    has_context_l0 = _safe_check_file("CONTEXT.md")
    has_status = _safe_check_file("STATUS.md")
    has_workspace_meta = _safe_check_dir("_workspace")
    has_materials_dir = _safe_check_dir("materials")
    has_archive_dir = _safe_check_dir("archive")

    stage_dirs: list[str] = []
    raw_stages = target_dir / "stages"
    if _safe_exists(raw_stages) or _is_symlink_or_junction(raw_stages):
        resolved_stages = resolve_within(target_dir, "stages", "--dir")
        if _safe_is_dir(resolved_stages):
            for child in _safe_iterdir(resolved_stages):
                if _safe_is_dir(child) or _is_symlink_or_junction(child):
                    resolved_child = resolve_within(target_dir, f"stages/{child.name}", "--dir")
                    if _safe_is_dir(resolved_child):
                        stage_dirs.append(child.name)

    active_agents = [agent for agent, _ in detect_active_agents(env=env)]
    on_disk_tools = detect_tool_signatures(target_dir)

    tool_files: list[dict[str, object]] = []
    for tool, rel_path in TOOL_TARGET_MAP.items():
        ctx_path = target_dir / rel_path
        if _safe_exists(ctx_path) or _is_symlink_or_junction(ctx_path):
            resolved_tool = resolve_within(target_dir, rel_path, "--dir")
            if _safe_is_file(resolved_tool):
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
    has_workspace_structure = (
        has_context_l0
        or has_status
        or has_workspace_meta
        or has_stages
        or has_materials_dir
        or has_archive_dir
    )
    has_tool_files = bool(tool_files)
    has_tool_configs = bool(on_disk_tools)
    total_files = knowledge_file_count + code_file_count + other_file_count
    strong_manifests = [m for m in code_manifests if m != ".github/workflows"]
    likely_code_repo = (
        bool(strong_manifests)
        or (has_gh_workflows and code_file_count > 0)
        or (code_file_count >= 3 and code_file_count >= knowledge_file_count)
    )

    if likely_code_repo and not has_context_l0 and not has_stages:
        scale = "engineering-repo"
        recommended_mode = "engineering-redirect"
        guidance = (
            "Software engineering repository detected (build manifests or source codebase): "
            "use sister skill jnnmia/project-architect instead of non-engineering workspace scaffolding."
        )
    elif (
        not walk_truncated
        and total_files == 0
        and not has_workspace_structure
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
        and total_files <= 2
        and not has_workspace_structure
        and not has_tool_files
        and not has_tool_configs
    ):
        scale = "one-shot"
        recommended_mode = "one-shot"
        guidance = (
            "Tiny one-off task footprint (<=2 files, no workspace dirs): handle directly in dialogue "
            "without creating stages/ and _workspace/ scaffolding unless multi-session work is planned."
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
        "other_file_count": other_file_count,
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
    if not _safe_is_dir(target_dir):
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    report = collect_workspace_inventory(target_dir)

    if report.get("walk_truncated"):
        print(
            f"[WARN] Directory scan stopped at 5000 files; counts represent a partial sample "
            f"(recommended mode: {report['recommended_mode']}).",
            file=sys.stderr,
        )

    if getattr(args, "json", False):
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    active = report["active_agents"]
    stages = report["stage_dirs"]
    manifests = report["code_manifests"]
    tools = report["tool_files"]
    on_disk = report["on_disk_tools"]

    ws_present = [
        label
        for label, flag in (
            ("CONTEXT.md", report["has_context_l0"]),
            ("STATUS.md", report["has_status"]),
            ("_workspace/", report["has_workspace_meta"]),
        )
        if flag
    ]

    print(f"Workspace root        : {report['root']}")
    print(f"Recommended mode      : {report['recommended_mode']} (scale: {report['scale']})")
    print(f"Guidance              : {report['guidance']}")
    print(f"Active runtime agent  : {', '.join(active) if active else 'none'}")  # type: ignore[arg-type]
    print(
        f"File footprint        : {report['knowledge_file_count']} knowledge file(s), "
        f"{report['code_file_count']} code file(s), {report['other_file_count']} other file(s)"
        + (" [truncated at 5000 files]" if report.get("walk_truncated") else "")
    )
    print(f"Workspace structure   : {', '.join(ws_present) if ws_present else 'none'}")
    print(f"On-disk tool traces   : {', '.join(on_disk) if on_disk else 'none'}")  # type: ignore[arg-type]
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
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(errors="replace")
            except (ValueError, OSError):
                pass
    parser = argparse.ArgumentParser(
        prog="scaffold_workspace.py",
        description="Workspace Architect: Multi-stage non-engineering workspace & progressive context scaffolder.",
    )
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    # Init
    p_init = subparsers.add_parser("init", help="Initialize L0/L1/L2/L3 knowledge workspace structure")
    p_init.add_argument("--dir", default=".", help="Target workspace root directory")
    p_init.add_argument("--name", default="", help="Workspace name")
    p_init.add_argument("--goal", default="", help="Workspace primary goal or deliverable summary")
    p_init.add_argument(
        "--deliverable",
        default="",
        help="Optional final deliverable format (fills [FINAL_DELIVERABLE] in _workspace/brief.md)",
    )
    p_init.add_argument(
        "--audience",
        default="",
        help="Optional primary audience (fills [TARGET_AUDIENCE] in _workspace/brief.md)",
    )
    p_init.add_argument(
        "--preset",
        choices=tuple(PRESET_STAGES.keys()),
        default="general",
        help="Stage preset: general (default), research, writing, delivery, or knowledge",
    )
    p_init.add_argument(
        "--stages",
        default=None,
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
    p_add = subparsers.add_parser("add-stage", help="Add a stage directory and register it in CONTEXT.md and STATUS.md")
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
    p_add.add_argument("--force", action="store_true", help="Overwrite existing stage CONTEXT.md and row")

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
        help="Exit with code 1 if neither tool traces nor an active agent are detected (or no active agent under --active-only)",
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
        help=(
            f"Comma-separated tool keys ({', '.join(TOOL_TARGET_MAP)}; "
            f"aliases: {', '.join(TOOL_ALIASES)}), or 'auto' / 'current' after user confirmation"
        ),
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
        help=(
            f"Comma-separated tool keys to unlink ({', '.join(TOOL_TARGET_MAP)}; "
            f"aliases: {', '.join(TOOL_ALIASES)}), or 'auto' / 'current'"
        ),
    )
    p_unlink.add_argument("--dry-run", action="store_true", help="Preview removals without modifying files")

    # Audit
    p_audit = subparsers.add_parser(
        "audit",
        help="Audit workspace links, stage contracts, STATUS.md consistency, pointer sync, and budgets (read-only)",
    )
    p_audit.add_argument("--dir", default=".", help="Target workspace root directory")
    p_audit.add_argument(
        "--tools",
        default=None,
        help=(
            "Optional comma-separated tool keys to audit "
            f"(e.g. 'agents,claude', 'auto', or 'current'; aliases: {', '.join(TOOL_ALIASES)}; "
            "default: all existing linked files)"
        ),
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
        help="Treat audit warnings (unresolved placeholders, budget alerts, orphaned stages, missing optional docs) as exit code 1 failures",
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
