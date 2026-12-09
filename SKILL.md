---
name: workspace-architect
description: "用于规划、初始化与审计多阶段非工程工作区（调研、长文写作、项目策划、客户交付与知识库沉淀）。采用 L0-L3 渐进披露上下文架构（CONTEXT.md / STATUS.md / _workspace/ / stages/ / materials/），强制素材核验与人工评审卡点，并通过轻量指针按需挂载至 AGENTS.md、Claude Code、Gemini CLI、Cursor 与 Copilot。明确不用于软件源代码项目（工程类需求请转用 jnnmia/project-architect）。"
compatibility: "需要本地已安装 Python 3.9+ 环境（仅使用标准库，零第三方依赖）。"
allowed-tools: read edit glob grep bash
metadata:
  version: "0.1.0"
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

> **定位边界**：本技能仅服务**非软件工程工作区**。若目标目录包含构建清单（`pyproject.toml`、`package.json`、`go.mod` 等）或属于软件源码工程研发，请改用姊妹技能 **`jnnmia/project-architect`**（不要在代码仓库强行套用写作阶段树）。

---

## 模式选择与防过度设计守卫 (Escalation Guard & Mode Selection)

动手生成任何目录前，先执行只读盘点判断当前属于哪种档位（`inventory --dir <工作区路径>`）：

| 模式 | 适用场景 | 执行路径 |
|---|---|---|
| **单次对话 (`one-shot`)** | 1~2 个零散文本/表格、无多阶段流转需求的一次性问答或改写 | 直接在对话内完成任务，**禁止**为一次性问答强行创建 `_workspace/` 与多级 `stages/` 目录 |
| **新建工作区 (`greenfield`)** | 空目录或刚起步的新课题/新文章/新交付项目 | 走完整 `阶段 1 -> 阶段 5` 立项、选型预设、初始化与指针挂载流 |
| **存量收敛 (`brownfield`)** | 已有零散 Markdown、资料文件夹、历史 `CLAUDE.md`/`AGENTS.md` 或既有工作区结构 | 先运行只读 `inventory` + `detect`，按 `live / leftover / ghost` 分类现有文件并向用户确认收敛提案后再迁移 |
| **工程项目分流 (`engineering-redirect`)** | 检测到源码或包管理清单，且尚无非工程 `CONTEXT.md`/`stages/` | 停止搭建非工程工作区，向用户确认是否切换至 `jnnmia/project-architect` |

---

## 核心工作流 (Core Workflow)

```text
[阶段 1: 盘点与目标澄清] -> [阶段 2: 选择工作区预设] -> [阶段 3: L0-L3 上下文与卡点] -> [阶段 4: 脚手架与工具挂载] -> [阶段 5: 冷启动自检与审计]
```

### 阶段 1：场景盘点与需求澄清 (Inventory & Clarification)
存量目录先跑只读 `inventory --dir <路径>`；全新场景沿决策树逐项提问，**每次只问一个核心问题**：
1. **核心交付物与受众**：最终产出给谁看、以什么形式交付（研究报告、公开长文、客户提案或专题知识库）？
2. **输入与核验约束**：一手素材来源（本地 `materials/`、访谈纪要、外部链接），哪些事实必须严格标明出处？
3. **跨会话协作预期**：是否需要拆为多天、多阶段推进并支持换模型/新会话零记忆接手？

### 阶段 2：确定工作区预设与阶段拓扑 (Preset & Stage Design)
> 参考文档: `references/workspace-presets.md`

根据工作流选择 1 个阶段预设（或自定义 `--stages`）：
- `general`：`01-intake -> 02-research -> 03-draft -> 04-review`（通用多阶段知识工作）
- `research`：`01-scope -> 02-sources -> 03-synthesis -> 04-report`（行业/技术/竞品调研）
- `writing`：`01-outline -> 02-research -> 03-draft -> 04-edit`（深度文章、白皮书与教程写作）
- `delivery`：`01-discovery -> 02-proposal -> 03-execution -> 04-handoff`（咨询方案与客户交付）
- `knowledge`：`01-inbox -> 02-curate -> 03-publish`（可持续沉淀的知识库与规范库）

### 阶段 3：确立 L0-L3 分层纪律与质量卡点 (Context Layering & Quality Gates)
> 参考文档: `references/context-layering-guide.md`

1. **L0 路由层 (`CONTEXT.md` + `STATUS.md`)**：仅放定位、阶段路由表、当前进度与下一步动作；`CONTEXT.md` 建议保持 `<= 120` 行，禁止堆放草稿与素材原文。
2. **L1 共享基线 (`_workspace/brief.md` + `_workspace/style-guide.md`)**：明确受众、范围边界、语调规范与证据标注纪律（`[待核实]`/`[UNVERIFIED]` 标记未证实推断）。
3. **L2 阶段上下文 (`stages/<stage>/CONTEXT.md` + `outputs/`)**：每阶段自包含 `Inputs`、`Process`、`Outputs`、`Quality Gate`、`Handoff` 五部分；每次只加载当前活跃阶段目录。
4. **L3 原始素材 (`materials/` + `archive/`)**：只读原始输入与归档物，按任务需要局部查阅。

### 阶段 4：初始化脚手架与确认式工具挂载 (Scaffolding & Tool Linking)
> 参考文档: `references/tool-pointer-mapping.md`、`references/brownfield-convergence-guide.md`

**先探测确认，再挂载指针；严禁未经确认全量写入工具文件。**

`link` 会创建或更新用户目录中的 `AGENTS.md`、`CLAUDE.md`、`GEMINI.md`、`.cursor/rules/workspace-context.mdc`、`.github/copilot-instructions.md`：
1. **先探测**：运行 `detect --dir <路径>`（只读）。
2. **再确认**：展示识别到的活跃 Agent 与目录已有痕迹，让用户明确点名需要挂载的子集（`--tools` 无默认值，省略直接报错退出码 `2`；只有在用户明确同意采用 `detect` 展示的范围后方可使用 `--tools auto` 或 `--tools current`）。
3. **先预览再写入**：先跑 `link --dir <路径> --tools "<确认子集>" --strict --dry-run`，再去掉 `--dry-run` 执行，最后跑 `audit --strict`。

> **执行位置**：以下命令一律在本 skill 根目录（同时含 `scripts/` 与 `assets/templates/`）执行，`--dir` 指向目标工作区目录。

```bash
# 0. 只读盘点工作区规模与工具痕迹（不写任何文件）
python scripts/scaffold_workspace.py inventory --dir <工作区路径>
python scripts/scaffold_workspace.py detect --dir <工作区路径>

# 1. 初始化多阶段工作区（可选 --preset research/writing/delivery/knowledge、--stages、--lang en）
python scripts/scaffold_workspace.py init \
  --dir <工作区路径> --name "<名称>" --goal "<目标>" --preset general

# 2. 按需追加新阶段（可选：自动计算两位数序号并更新 CONTEXT.md 阶段路由表）
python scripts/scaffold_workspace.py add-stage \
  --dir <工作区路径> --name "fact-check" --title "事实交叉复核"

# 3. 预览工具指针挂载（确认子集后先跑 --dry-run）
python scripts/scaffold_workspace.py link \
  --dir <工作区路径> --tools "agents,claude" --strict --dry-run

# 4. 确认无误后正式挂载
python scripts/scaffold_workspace.py link \
  --dir <工作区路径> --tools "agents,claude" --strict

# 5. 只读审计：检查断链、阶段目录契约（Inputs/Outputs/Quality Gate）、指针漂移与体积预算
python scripts/scaffold_workspace.py audit --dir <工作区路径> --strict

# 6. 如需移除工具指针（支持 --dry-run，只剥离 WORKSPACE CONTEXT 标记块）
python scripts/scaffold_workspace.py unlink --dir <工作区路径> --tools "claude"
```

**退出码契约**（脚本化调用 MUST 判断退出码，不以自然语言文本为准）：

| 码 | 含义 |
|---|---|
| `0` | 成功（包含 `detect`、`inventory` 探测完成，即使结果为空也默认返回 0） |
| `1` | 规则/结构失败：`audit` 发现断链、缺失阶段 `CONTEXT.md` 或必备章节、指针漂移/标记损坏/空 `--tools`（或 `--strict` 下未替换占位符、孤儿阶段、体积超标告警）、`link --strict` 时缺少 `CONTEXT.md`、非法 `--stages` / `--name` slug、`--tools` 出现未知工具键、`detect --fail-if-empty` 未检测到工具 |
| `2` | I/O 或参数失败：目标 `--dir` 不存在或为普通文件、路径或符号链接逃出工作区根目录、目录同名冲突、文件非 UTF-8 编码、缺少模板资产、缺少必填参数（如 `--tools`）或数值参数为负 |

所有生成文件统一为 **UTF-8 无 BOM + LF 换行**，在 Windows 与 Linux 上产出一致。

### 阶段 5：冷启动交接自检 (Cold-Start Walk Test)
向用户交付工作区前逐项核对：
1. **审计通过**：`audit --dir <路径> --strict` 返回退出码 `0`。
2. **两跳定位**：打开根目录 `CONTEXT.md` 与 `STATUS.md`，新会话无需任何聊天记忆即可直接定位目标、当前阶段与待执行产物路径。
3. **体积受控**：L0 `CONTEXT.md` 与各阶段 `CONTEXT.md` 保持精简，未塞入原始材料正文。
4. **标记无侵入**：`CLAUDE.md`、`AGENTS.md` 等工具文件只更新 `<!-- WORKSPACE CONTEXT START/END -->` 内部，原有手写说明完整保留。

---

## 典型实战交互演练 (Interactive Walkthrough)

- **用户**：我想建一个工作区，做「企业级 AI 编程工具生态」专题调研，预计持续两周，最后输出一份给技术 VP 看的决策研究报告。
- **Agent**：
  1. 先执行 `inventory --dir ./ai-coding-research` 与 `detect --dir ./ai-coding-research` 确认当前为空目录、活跃环境包含 Claude Code。
  2. 向用户单步确认核心交付格式、素材来源与期望接入的工具（用户确认仅挂载 `agents,claude`）。
  3. 初始化调研工作区并挂载指针：
     - `python scripts/scaffold_workspace.py init --dir ./ai-coding-research --name "ai-coding-research" --goal "企业级 AI 编程工具生态调研与选型分析" --preset research`
     - `python scripts/scaffold_workspace.py link --dir ./ai-coding-research --tools "agents,claude" --strict --dry-run`
     - `python scripts/scaffold_workspace.py link --dir ./ai-coding-research --tools "agents,claude" --strict`
     - `python scripts/scaffold_workspace.py audit --dir ./ai-coding-research --strict`
  4. 汇报产物结构与下一步进入 `stages/01-scope/CONTEXT.md` 的具体操作。

---

## 反例与黑名单 (Anti-Patterns & Blacklist)

1. **禁止混淆工程与非工程**：检测到代码构建清单或源码工程时，禁止强行搭建非工程阶段树；应引导使用 `jnnmia/project-architect`。
2. **禁止为一次性小问题过度脚手架**：仅 1~2 个文件的一次性润色/摘要任务，严禁硬塞 `_workspace/` 与 `stages/`。
3. **禁止膨胀 L0 入口**：禁止将完整访谈纪要、长篇正文或原始表格复制粘贴进根目录 `CONTEXT.md`。
4. **禁止越权全量挂载工具文件**：未得到用户确认前禁止写入工具上下文文件，严禁擅自铺满所有支持的 5 种工具。
5. **禁止编造事实与伪造进度**：`STATUS.md` 只记录真实存在于磁盘的产出物，未核实的外部结论必须显式标注 `[待核实]`。
