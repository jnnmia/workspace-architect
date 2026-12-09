---
name: workspace-architect
description: "用于规划、初始化与审计多阶段非工程工作区（调研、长文写作、项目策划、客户交付与知识库沉淀）。采用 L0-L3 渐进披露上下文架构（CONTEXT.md / STATUS.md / _workspace/ / stages/ / materials/），强制素材核验与人工评审卡点，并通过轻量指针按需挂载至 AGENTS.md、Claude Code、Gemini CLI、Cursor、Copilot、Windsurf、Trae、Cline、Continue 及 CodeBuddy/WorkBuddy、Qoder、Qwen Code、通义灵码、百度 Comate、iFlow 等国内外工具。明确不用于软件源代码项目（工程类需求请转用 jnnmia/project-architect）。"
compatibility: "需要本地已安装 Python 3.9+ 环境（仅使用标准库，零第三方依赖）。"
allowed-tools: read edit glob grep bash
metadata:
  version: "0.3.1"
  author: jnnmia
  agent_created: true
  tags:
    - workspace
    - progressive-context
    - knowledge-management
    - icm
    - workflows
---


# Workspace Architect (多阶段知识工作区与渐进上下文搭建师)

面向非工程任务（研究分析、长文写作、客户交付、运营 SOP 与专题知识库）的工作区架构脚手架。以渐进披露上下文（L0-L3）替代把所有资料一次性塞入单个提示词文件，确保长周期、跨会话推进时事实可溯、状态不丢、上下文不爆。

> **定位边界**：本技能仅服务**非软件工程工作区**。若目标目录包含构建清单（`pyproject.toml`、`package.json`、`go.mod` 等）或属于软件源码工程研发，请改用姊妹技能 **`jnnmia/project-architect`**（不要在代码仓库强行套用写作阶段树）。若同一仓库兼有软件研发与知识工作专题，`workspace-architect`（`<!-- WORKSPACE CONTEXT START/END -->`）与 `project-architect`（`<!-- RULES START/END -->`）可互不干扰地并存。

---

## 模式选择与防过度设计守卫 (Escalation Guard & Mode Selection)

动手生成任何目录前，先确认目标目录状态。**`inventory` 与 `detect` 均要求 `--dir` 为已存在目录**（目录不存在会返回退出码 `2`）：若是全新路径，先询问目标后执行 `mkdir -p <工作区路径>` 再盘点，或直接跑 `init`（`init` 会自动创建目标目录）。

| 模式 | 适用场景 | 执行路径 |
|---|---|---|
| **单次对话 (`one-shot`)** | 最多 1~2 个零散文本/文件、无多会话流转需求的一次性问答或改写 | 直接在对话内完成任务，**禁止**为一次性问答强行创建 `_workspace/` 与多级 `stages/` 目录 |
| **新建工作区 (`greenfield`)** | 空目录或刚起步的新课题/新文章/新交付项目 | 走完整 `阶段 1 -> 阶段 5` 立项、拓扑选型、初始化与指针挂载流 |
| **存量收敛 (`brownfield`)** | `>= 3` 个已有文件，或已包含资料文件夹、历史 `CLAUDE.md`/`AGENTS.md` 或既有 `CONTEXT.md`/`stages/` | 先运行只读 `inventory`（支持 `--json`）+ `detect`，按 `live / leftover / ghost` 分类现有文件并经审批门禁后再迁移 |
| **工程项目分流 (`engineering-redirect`)** | 检测到代码构建清单或大量源码文件，且尚无非工程 `CONTEXT.md`/`stages/` | 停止搭建非工程工作区，向用户确认是否切换至 `jnnmia/project-architect` |

---

## 核心工作流 (Core Workflow)

```text
[阶段 1: 盘点与目标澄清] -> [阶段 2: 拓扑与预设对比] -> [阶段 3: L0-L3 上下文与卡点] -> [阶段 4: 脚手架与工具挂载] -> [阶段 5: 冷启动自检与审计]
```

### 阶段 1：场景盘点与需求澄清 (Inventory & Clarification)
已有目录先跑只读 `inventory --dir <路径>`（若目录尚未创建，可先澄清需求再建目录，或先 `mkdir -p`）；全新场景沿决策树逐项提问，**每次只问一个核心问题并给出明确选项**：
1. **核心交付物与受众**：最终产出给谁看、以什么形式交付（用于填充 `--deliverable` 与 `--audience`）？
2. **输入与核验约束**：一手素材来源（本地 `materials/`、访谈纪要、外部链接），哪些事实必须严格标明出处？
3. **跨会话协作预期**：是否需要拆为多天、多阶段推进并支持换模型/新会话零记忆接手？

### 阶段 2：确定工作区拓扑与阶段预设 (Topology & Preset Design)
> 参考文档: `references/workspace-presets.md`

用 **Option A（推荐）vs Option B（备选）** 说明取舍后再选型（建议保持 3~5 个阶段）：
- **Option A — 标准分阶段流水线**：选用 5 类预设之一（`general` / `research` / `writing` / `delivery` / `knowledge`），直接获得对应领域的具体阶段操作剧本（Inputs / Process / Outputs / Quality Gate / Handoff）：
  - `general`：`01-intake -> 02-research -> 03-draft -> 04-review`（综合型非工程任务）
  - `research`：`01-scope -> 02-sources -> 03-synthesis -> 04-report`（行业/技术/竞品调研）
  - `writing`：`01-outline -> 02-research -> 03-draft -> 04-edit`（长篇深度文章、白皮书与教程）
  - `delivery`：`01-discovery -> 02-proposal -> 03-execution -> 04-handoff`（咨询方案与客户交付）
  - `knowledge`：`01-inbox -> 02-curate -> 03-publish`（常青知识库与运营规范库）
- **Option B — 定制阶段或扁平/实体拓扑**：通过 `--stages "collect,synthesis,final"` 自定义阶段序列，或在短平快场景收敛为 2 阶段；途中可用 `add-stage` 动态扩充（允许小写字母、数字、`-` 与 `_`，禁止重复两位数字前缀）。

### 阶段 3：确立 L0-L3 分层纪律与质量卡点 (Context Layering & Quality Gates)
> 参考文档: `references/context-layering-guide.md`

1. **L0 路由层 (`CONTEXT.md` + `STATUS.md`)**：仅放定位、阶段路由表（`<!-- STAGES START/END -->`）、阶段进度（`<!-- STAGE PROGRESS START/END -->`）、当前活跃阶段（`- Active stage:`）与下一步动作；`CONTEXT.md` 默认预算 `<= 120` 行，禁止堆放草稿与素材原文。
2. **L1 共享基线 (`_workspace/brief.md` + `_workspace/style-guide.md`)**：明确交付形式、目标受众、范围边界、语调规范与证据标注纪律（未核实内容显式标记 `[待核实]` / `[UNVERIFIED]`）。
3. **L2 阶段上下文 (`stages/<stage>/CONTEXT.md` + `outputs/`)**：每阶段必须具备**4 个独立 `##` 章节**（`Inputs`、`Outputs`、`Quality Gate`、`Handoff`，加上 `Process`），每次只加载当前活跃阶段。
4. **L3 原始素材 (`materials/` + `archive/`)**：只读原始输入与确认后的历史归档，按任务需要局部查阅。

### 阶段 4：初始化脚手架与确认式工具挂载 (Scaffolding & Tool Linking)
> 参考文档: `references/tool-pointer-mapping.md`、`references/brownfield-convergence-guide.md`

**先探测确认，再挂载指针；严禁未经确认全量写入工具文件。**

`link` 与 `unlink` 支持 15 类国内外工具键：`agents`（`AGENTS.md`）、`claude`（`CLAUDE.md`）、`copilot`（`.github/copilot-instructions.md`）、`gemini`（`GEMINI.md`）、`cursor`（`.cursor/rules/workspace-context.mdc`，自动补全/修正 `alwaysApply: true`）、`windsurf`（`.windsurf/rules/workspace-context.md`）、`trae`（`.trae/rules/workspace_context.md`）、`cline`（`.clinerules`）、`continue`（`.continue/prompts/workspace-context.md`）、`codebuddy`（`CODEBUDDY.md`）、`qoder`（`.qoder/rules/workspace-context.md`，自动补全/修正 `trigger: always_on`）、`qwen`（`QWEN.md`）、`lingma`（`.lingma/rules/workspace-context.md`）、`comate`（`.comate/rules/workspace-context.mdr`）、`iflow`（`IFLOW.md`），并支持 `workbuddy`、`doubao`、`doubao-work`、`qwen-go`、`qwengo`、`qwenwork`、`kimi` 等官方标准别名（同样支持 `ACTIVE_AGENT` / `CURRENT_AGENT` / `AGENT_TOOL` 显式覆盖）：
1. **先探测**：运行 `detect --dir <路径>`（支持 `--active-only`、`--fail-if-empty`，严格只读；探测逻辑与 `project-architect` 完全一致）。
2. **再确认**：展示识别到的活跃 Agent 与目录已有痕迹，让用户明确点名需要挂载的子集（`--tools` 无默认值，省略直接报错退出码 `2`；只有在用户明确同意采用 `detect` 展示的范围后方可使用 `--tools auto` 或 `--tools current`。注：`--tools current` 仅匹配活跃 Agent 且对 `link`/`unlink` 100% 对称，绝不隐式新增 `AGENTS.md`；`--tools auto` 仅在根目录已存在 `AGENTS.md` 时顺带纳管更新）。
3. **先预览再写入**：先跑 `link --dir <路径> --tools "<确认子集>" --strict --dry-run`（混合有效键与无效键会原子性报错，不碰磁盘），再去掉 `--dry-run` 写入，最后运行 `audit --strict`。

> **执行位置**：以下命令一律在本 skill 根目录（同时含 `scripts/` 与 `assets/templates/`）执行，`--dir` 指向目标工作区目录。

```bash
# 0. 若目录已存在，先做只读盘点与工具痕迹探测（支持 --json / --active-only / --fail-if-empty）
python scripts/scaffold_workspace.py inventory --dir <工作区路径> --json
python scripts/scaffold_workspace.py detect --dir <工作区路径>

# 1. 初始化多阶段工作区（支持 --preset、--stages、--deliverable、--audience、--lang、--force）
#    注：若省略 --deliverable / --audience，_workspace/brief.md 会保留对应占位符，需在运行 audit --strict 前补填
python scripts/scaffold_workspace.py init \
  --dir <工作区路径> \
  --name "<工作区名称>" \
  --goal "<核心目标>" \
  --deliverable "<最终交付物>" \
  --audience "<目标受众>" \
  --preset general

# 2. 按需追加新阶段（支持 --lang zh|en、--force；自动同步更新 CONTEXT.md 与 STATUS.md）
python scripts/scaffold_workspace.py add-stage \
  --dir <工作区路径> --name "fact-check" --title "事实交叉复核" --goal "核验关键数字与一手引用"

# 3. 预览工具指针挂载（确认子集后先跑 --dry-run）
python scripts/scaffold_workspace.py link \
  --dir <工作区路径> --tools "agents,claude" --strict --dry-run

# 4. 确认无误后正式挂载
python scripts/scaffold_workspace.py link \
  --dir <工作区路径> --tools "agents,claude" --strict

# 5. 只读审计（支持 --tools、--strict、--max-l0-lines、--max-stage-lines、--max-tokens）
python scripts/scaffold_workspace.py audit --dir <工作区路径> --strict

# 6. 如需移除工具指针（支持 --dry-run；不损伤损坏标记外的用户正文，不跨界删目录或真实文件）
python scripts/scaffold_workspace.py unlink --dir <工作区路径> --tools "claude" --dry-run
```

**退出码契约**（脚本化调用 MUST 判断退出码，不以自然语言文本为准）：

| 码 | 含义 |
|---|---|
| `0` | 成功（包含 `detect`、`inventory` 探测完成，即使结果为空也默认返回 `0`） |
| `1` | 规则/结构失败：`audit` 发现断链、缺失阶段 `CONTEXT.md` 或 4 个独立必备章节、`STATUS.md` 活跃阶段不一致或幽灵进度 `[x]`（`outputs/` 为空）、Cursor `.mdc` 缺少 `alwaysApply: true` 或 Qoder 规则缺少 `trigger: always_on`、指针漂移/标记损坏/空 `--tools`（或 `--strict` 下未替换占位符、孤儿阶段、超预算告警）、`link --strict` 缺少 `CONTEXT.md`、非法或重复前缀阶段 slug、`--tools` 含未知工具键、`detect --fail-if-empty` 未命中 |
| `2` | I/O 或参数失败：目标 `--dir` 不存在或非目录、权限不足（`PermissionError`）、路径/空字节/Windows 盘符或符号链接逃出工作区根目录、目录同名冲突、非 UTF-8 文件编码、缺少模板资产、缺少必填参数（如 `--tools`）或数值参数为负 |

所有生成文件统一为 **UTF-8 无 BOM + LF 换行**，在 Windows 与 Linux 上产出一致。

### 阶段 5：冷启动交接自检 (Cold-Start Walk Test)
向用户交付工作区前逐项核对：
1. **审计通过**：`audit --dir <路径> --strict` 返回退出码 `0`。
2. **两跳定位与反幽灵进度**：打开根目录 `CONTEXT.md` 与 `STATUS.md`，新会话无需历史记忆即可定位目标、活跃阶段与下一步动作；`STATUS.md` 中凡勾选 `[x]` 的阶段，`outputs/` 目录必须已有实际产物。
3. **体积受控**：L0 `CONTEXT.md`、`_workspace/*.md` 与各阶段 `CONTEXT.md` 均未塞入原始材料正文。
4. **标记无侵入**：`CLAUDE.md`、`AGENTS.md` 等工具文件只更新 `<!-- WORKSPACE CONTEXT START/END -->` 内部，原有手写说明与可能共存的 `<!-- RULES START/END -->` 完整保留。

---

## 典型四轮实战演练 (Interactive Walkthrough)

- **Turn 1（目标识别 + 单问题澄清）**
  - **用户**：我想建一个工作区，做「企业级 AI 编程工具生态」专题调研，预计持续两周。
  - **Agent**：先确认目录或执行 `mkdir -p ./ai-coding-research && python scripts/scaffold_workspace.py inventory --dir ./ai-coding-research && python scripts/scaffold_workspace.py detect --dir ./ai-coding-research`，确认当前为空目录、运行环境存在 Claude Code。随后仅提 1 个关键问题：“这份调研的**最终交付物形式**与**主要阅读受众**是什么？（例如：面向技术 VP 的 1 份决策研究报告，或是团队内部 Wiki）”
- **Turn 2（拓扑与预设 A/B 对比）**
  - **用户**：给技术 VP 和研发平台负责人看的企业级选型与落地研究报告。
  - **Agent**：给出方案对比：
    - **Option A（推荐）**：`research` 预设（`01-scope -> 02-sources -> 03-synthesis -> 04-report`），天然隔离访谈收集、横向矩阵与终稿输出，支持跨会话交接。
    - **Option B**：`writing` 预设或自定义 `01-sources,02-report` 两阶段精简结构（适合材料已齐全、只需两天成文）。
    询问用户确认选型与一键补充的事实核验边界。
- **Turn 3（确认挂载工具范围）**
  - **用户**：按 Option A 走 `research` 预设。
  - **Agent**：报告当前 `detect` 检测到活跃 Claude Code，建议仅挂载 `agents,claude`（不碰未使用的 Cursor/Gemini/Copilot），请用户明确确认 `--tools` 目标列表。
- **Turn 4（初始化、预览挂载与严格审计交付）**
  - **用户**：好，就挂载 `agents,claude`。
  - **Agent**：依次执行：
    - `python scripts/scaffold_workspace.py init --dir ./ai-coding-research --name "ai-coding-research" --goal "企业级 AI 编程工具生态与落地选型调研" --deliverable "企业级 AI 编程工具选型与落地研究报告" --audience "技术 VP 与研发平台负责人" --preset research`
    - `python scripts/scaffold_workspace.py link --dir ./ai-coding-research --tools "agents,claude" --strict --dry-run`
    - `python scripts/scaffold_workspace.py link --dir ./ai-coding-research --tools "agents,claude" --strict`
    - `python scripts/scaffold_workspace.py audit --dir ./ai-coding-research --strict`
    返回 `[PASS]` 审计结果、已创建清单与下一步操作（打开 `stages/01-scope/CONTEXT.md`）。

---

## 反例与黑名单 (Anti-Patterns & Blacklist)

1. **禁止混淆工程与非工程**：检测到代码构建清单或大量源码时，禁止强行搭建非工程阶段树；应引导使用 `jnnmia/project-architect`。
2. **禁止为一次性小问题过度脚手架**：最多 1~2 个文件的一次性润色/摘要任务，严禁硬塞 `_workspace/` 与 `stages/`。
3. **禁止膨胀 L0 入口**：禁止将完整访谈纪要、长篇正文或原始表格复制粘贴进根目录 `CONTEXT.md`。
4. **禁止越权全量挂载工具文件**：未得到用户确认前禁止写入工具上下文文件，严禁擅自铺满全部 15 种工具。
5. **禁止编造事实与幽灵进度**：`STATUS.md` 只允许对 `outputs/` 已有真实产出的阶段勾选 `[x]`，未核实的外部结论必须显式标注 `[待核实]` / `[UNVERIFIED]`。
