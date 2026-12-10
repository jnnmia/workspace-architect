# Workspace Architect

[English](./README.en.md) | [简体中文](./README.md)

[![skills.sh](https://skills.sh/b/jnnmia/workspace-architect)](https://skills.sh/jnnmia/workspace-architect)

Workspace Architect 是一个面向 AI 辅助非工程任务（调研、长文写作、项目策划、客户交付与专题知识库）的多阶段工作区脚手架工具。它采用 L0-L3 渐进披露上下文模型，把阶段任务、状态交接、受众边界与原始素材严格分层，并通过非侵入边界标记按需挂载至主流 AI 助手。

---

## 目录

- [为什么需要 Workspace Architect](#为什么需要-workspace-architect)
- [与 project-architect 的定位分工](#与-project-architect-的定位分工)
- [核心机制与 L0-L3 分层](#核心机制与-l0-l3-分层)
- [内建工作区预设](#内建工作区预设)
- [支持的 AI 工具指针](#支持的-ai-工具指针)
- [安装与激活](#安装与激活)
- [使用指南](#使用指南)
  - [方式 1：在 AI 对话中搭建（Skill 模式，推荐）](#方式-1在-ai-对话中搭建skill-模式推荐)
  - [方式 2：在本地终端直接使用（CLI 模式）](#方式-2在本地终端直接使用cli-模式)
- [仓库拓扑](#仓库拓扑)
- [自动化测试](#自动化测试)
- [贡献指南](#贡献指南)
- [版本记录](#版本记录)
- [开源协议](#开源协议)

---

## 为什么需要 Workspace Architect

长周期的知识工作（写深度报告、做客户提案、整理行业研究）往往败在上下文失控：

1. **大杂烩提示词膨胀**：所有访谈纪要、大纲和要求全塞在单一 `CLAUDE.md` 里，几轮后模型注意力被噪音淹没。
2. **跨会话状态断档**：今天整理到第二阶段的结论，明天新开对话或换模型后必须从头重新交代。
3. **事实依据与臆测混杂**：缺少 `materials/` 与阶段 `Quality Gate` 约束，AI 容易用看似流畅的文本填补未经核实的信息缺口。

Workspace Architect 用清晰的阶段目录、轻量的 L0 路由入口与可验证的只读审计命令，让非工程项目同样具备工程级的秩序感与交接确定性。

---

## 与 project-architect 的定位分工

| 维度 | [project-architect](https://github.com/jnnmia/project-architect) | Workspace Architect (本仓库) |
|---|---|---|
| **适用对象** | 软件源代码仓库、CLI/API/Web 工程开发 | 调研分析、长文写作、咨询交付、运营 SOP、专题知识库 |
| **核心事实源** | `.specify/memory/constitution.md`（架构分层、TDD、安全红线） | `CONTEXT.md` + `STATUS.md` + `_workspace/brief.md` + `style-guide.md` |
| **执行结构** | `spec -> plan -> tasks -> implementation` | 多阶段目录 `stages/01-...` -> `02-...` + 独立 `outputs/` |
| **边界标记** | `<!-- RULES START -->` ... `<!-- RULES END -->` | `<!-- WORKSPACE CONTEXT START -->` ... `<!-- WORKSPACE CONTEXT END -->` |
| **误用防护** | 拒绝把工程脚手架套给一次性小脚本 | `inventory` 检测到源码或构建清单时自动提示切回 `project-architect` |

---

## 核心机制与 L0-L3 分层

| 层级 | 文件位置 | 职责 |
|---|---|---|
| **L0 路由与进度** | `CONTEXT.md`、`STATUS.md` | 阶段路由总表、当前活跃阶段、关键决策与冷启动交接动作 |
| **L1 共享基线** | `_workspace/brief.md`、`_workspace/style-guide.md` | 目标受众、交付物形式、范围边界、语调与事实引用约束 |
| **L2 阶段工作台** | `stages/<阶段>/CONTEXT.md`、`stages/<阶段>/outputs/` | 单阶段专属 `Inputs / Process / Outputs / Quality Gate / Handoff` |
| **L3 素材与归档** | `materials/`、`archive/` | 原始输入、一手证据材料与确认后的历史阶段归档 |

### 多模式适应与冷启动自检 (Dual-Mode & Walk Test)
- **四种模式自动分流**：`inventory` 根据目录规模自动建议 `one-shot`（最多 1~2 个文件，直接对话完成不建架）、`greenfield`（空目录完整立项）、`brownfield`（存量资料先按 `live / leftover / ghost` 分类确认后再收敛）或 `engineering-redirect`（检测到源码/构建清单引导改用 `project-architect`）。
- **冷启动 Walk Test**：所有任务交接前通过 `audit --strict` 校验断链、`STATUS.md` 活跃阶段与反幽灵进度（`[x]` 阶段必须对应非空 `outputs/`）、4 个独立阶段必备章节与上下文预算。

### 混合仓库标记隔离与无侵入差分 (Hybrid Marker Coexistence & Diff)
`workspace-architect` 独占管理 `<!-- WORKSPACE CONTEXT START/END -->`，与工程向的 `<!-- RULES START/END -->` 完全正交，并无损保留开发者原本写在顶部或底部的个人备注：

```diff
 # Researcher Notes
 - 所有市场数据引用必须附原始文件路径或标注 [待核实]。

+<!-- WORKSPACE CONTEXT START -->
+## 工作区导航（自动挂载）
+开始任何非工程任务前，MUST 先阅读根目录 L0 路由 [CONTEXT.md](CONTEXT.md) 与进度状态 [STATUS.md](STATUS.md)，再按需加载当前活跃阶段的 `CONTEXT.md`。
+<!-- WORKSPACE CONTEXT END -->
```

---

## 内建工作区预设

| Preset 键 | 适用场景 | 阶段流转 (`stages/`) |
|---|---|---|
| `general`（默认） | 综合型非工程任务与策划交付 | `01-intake` -> `02-research` -> `03-draft` -> `04-review` |
| `research` | 行业研究、竞品分析、技术/政策调研 | `01-scope` -> `02-sources` -> `03-synthesis` -> `04-report` |
| `writing` | 长文写作、白皮书、系列教程 | `01-outline` -> `02-research` -> `03-draft` -> `04-edit` |
| `delivery` | 客户咨询方案与项目交付 | `01-discovery` -> `02-proposal` -> `03-execution` -> `04-handoff` |
| `knowledge` | 团队知识库与规范沉淀 | `01-inbox` -> `02-curate` -> `03-publish` |

还可以通过 `--stages "01-collect,02-draft"` 自定义阶段（支持字母、数字、`-` 与 `_`，禁止重复序号），或运行 `add-stage` 在推进途中同步扩展 `CONTEXT.md` 与 `STATUS.md`。

---

## 支持的 AI 工具指针

全面对齐姊妹项目 `project-architect` 的自动探测与工具生态，支持 15 类国内外主流 AI 助手与 7 个官方规范别名。所有工具入口只通过 `<!-- WORKSPACE CONTEXT START/END -->` 挂载轻量指针，完整规则与状态保留在根目录 `CONTEXT.md` 与 `STATUS.md`：

| 工具键 (`--tools`) | 目标文件 | 挂载形式 |
|---|---|---|
| `agents` | `AGENTS.md` | 标记包裹指向 `CONTEXT.md` 与 `STATUS.md` 的相对链接（支持别名 `kimi`、`doubao`、`doubao-work`、`qwen-go`、`qwengo`、`qwenwork`） |
| `claude` | `CLAUDE.md` | 标记包裹相对 `@CONTEXT.md` 导入指令 |
| `copilot` | `.github/copilot-instructions.md` | 标记包裹相对导航链接 |
| `gemini` | `GEMINI.md` | 标记包裹相对 `@./CONTEXT.md` 导入指令 |
| `cursor` | `.cursor/rules/workspace-context.mdc` | 自动补全或修正 `alwaysApply: true` Frontmatter + 相对导航链接 |
| `windsurf` | `.windsurf/rules/workspace-context.md` | 标记包裹相对导航链接（Cascade 规则目录） |
| `trae` | `.trae/rules/workspace_context.md` | 标记包裹相对导航链接（字节跳动 Trae 规则目录） |
| `cline` | `.clinerules` | 标记包裹相对导航链接（Cline / Roo Code） |
| `continue` | `.continue/prompts/workspace-context.md` | 标记包裹相对导航链接（Continue 提示词目录） |
| `codebuddy` | `CODEBUDDY.md` | 标记包裹相对导航链接（腾讯 CodeBuddy / WorkBuddy 共享项目级指令，支持别名 `workbuddy`） |
| `qoder` | `.qoder/rules/workspace-context.md` | 自动补全或修正 `trigger: always_on` Frontmatter + 相对导航链接（阿里 Qoder） |
| `qwen` | `QWEN.md` | 标记包裹相对导航链接（阿里 Qwen Code CLI） |
| `lingma` | `.lingma/rules/workspace-context.md` | 标记包裹相对导航链接（阿里云通义灵码） |
| `comate` | `.comate/rules/workspace-context.mdr` | 标记包裹相对导航链接（百度文心快码 Comate / Zulu `.mdr` 规则文件） |
| `iflow` | `IFLOW.md` | 标记包裹相对导航链接（阿里 iFlow CLI） |

> **确认制、自动探测与对称性规则**：`--tools` 没有默认值，省略直接报错（退出码 `2`）。`detect` 支持 `ACTIVE_AGENT`/`CURRENT_AGENT`/`AGENT_TOOL` 显式覆盖、国内外工具环境变量、终端/askpass 标记、锚定父进程名与落盘痕迹四层自动探测；对遵循 `CODEBUDDY.md` 或 `AGENTS.md` 开放标准的客户端（WorkBuddy、豆包工作、千问 Go / QwenWork、Kimi），传入别名即自动归一化至官方目标文件，不污染目录。只有在用户确认 `detect` 探测范围后方可使用 `--tools auto` 或 `--tools current`：`current` 仅匹配活跃运行 Agent 且在 `link`/`unlink` 之间 100% 对称；`auto` 仅当 `AGENTS.md` 已存在于根目录时才顺带更新。

---

## 安装与激活

> **注意：本仓库不是 pip 安装包**。`pyproject.toml` 仅用于保留项目元数据与 `pytest` 配置；脚本通过相对路径读取同级 `assets/templates/`，请按 Agent Skill 方式安装或在仓库根目录就地执行。

### 1. Skills CLI 一键安装（推荐）

```bash
# 安装至当前工作目录
npx skills add jnnmia/workspace-architect

# 或全局安装
npx skills add jnnmia/workspace-architect -g -y
```

### 2. 直接让 AI Agent 安装

如果你的 AI 助手已联网或具备命令行权限，可直接发送提示词：

```text
请从 GitHub 安装技能 https://github.com/jnnmia/workspace-architect 并检查 scripts/scaffold_workspace.py 是否可执行。
```

### 3. 手动 Git 克隆

```bash
git clone https://github.com/jnnmia/workspace-architect.git <SKILLS_DIR>/workspace-architect
```

---

## 使用指南

### 方式 1：在 AI 对话中搭建（Skill 模式，推荐）

安装后直接在对话中说明你的非工程任务，常见 3 类开场提示词：

```text
# 场景 A：主题调研
使用 workspace-architect 帮我在 ./ai-research 建一个调研工作区，两周内完成面向技术 VP 的企业级 AI 编程工具选型报告。

# 场景 B：白皮书 / 系列长文写作
用 workspace-architect 规划 ./cloud-whitepaper 写作工作区，先梳理大纲与论据池，再分阶段撰写和审校定稿。

# 场景 C：存量混乱资料收敛
先不要删文件，帮我用 workspace-architect 盘点 ./messy-notes 里的访谈纪要和旧草稿，给出整理提案后再建阶段工作区。
```

**多轮对话节选示例**：
1. **AI（第 1 轮）** 运行 `inventory` + `detect`，确认空目录并仅追问交付格式与主要受众。
2. **用户** 回答“给技术 VP 看的决策研究报告”。
3. **AI（第 2~3 轮）** 给出 `Option A (research 预设)` vs `Option B (自定义精简阶段)` 对比，用户确认后，再确认仅挂载 `agents,claude`。
4. **AI（第 4 轮）** 执行 `init` -> `link --dry-run` -> `link` -> `audit --strict`，交付可直接冷启动的工作区。

### 方式 2：在本地终端直接使用（CLI 模式）

#### 环境准备
- Python 3.9+（仅需标准库，零外部依赖）。
- Git。

> 命令一律在 skill 根目录（包含 `scripts/` 与 `assets/templates/` 的目录）下运行，`--dir` 指向**已存在**的目标工作区目录（`init` 会自动创建目录；直接跑 `inventory`/`detect` 前请先 `mkdir -p`）。

```bash
# 1. 只读盘点现状与工具痕迹（支持 --json、--active-only、--fail-if-empty）
mkdir -p ./my-research
python scripts/scaffold_workspace.py inventory --dir ./my-research --json
python scripts/scaffold_workspace.py detect --dir ./my-research

# 2. 初始化工作区（支持 --deliverable、--audience、--preset、--stages、--lang en、--force）
python scripts/scaffold_workspace.py init \
  --dir ./my-research \
  --name "ai-coding-research" \
  --goal "AI 编程工具生态与企业落地调研" \
  --deliverable "企业级 AI 编程工具选型与落地研究报告" \
  --audience "技术 VP 与研发平台负责人" \
  --preset research

# 3. 追加新阶段（支持 --lang zh|en、--force；同步更新 CONTEXT.md 与 STATUS.md）
python scripts/scaffold_workspace.py add-stage \
  --dir ./my-research --name "fact-check" --title "事实核查与合规确认" --goal "复核公开指标与引用来源"

# 4. 预览与正式挂载工具指针（--tools 必填，混合非法键将原子性拒绝）
python scripts/scaffold_workspace.py link \
  --dir ./my-research --tools "agents,claude" --strict --dry-run
python scripts/scaffold_workspace.py link \
  --dir ./my-research --tools "agents,claude" --strict

# 5. 只读审计（支持 --tools、--strict、--max-l0-lines、--max-stage-lines、--max-tokens）
python scripts/scaffold_workspace.py audit --dir ./my-research --strict

# 6. 如需移除挂载指针（支持 --dry-run）
python scripts/scaffold_workspace.py unlink --dir ./my-research --tools "claude" --dry-run
```

#### CLI 典型输出示例

```text
[CREATED] Root CONTEXT.md: .../my-research/CONTEXT.md
[CREATED] STATUS.md: .../my-research/STATUS.md
[SUCCESS] Workspace 'ai-coding-research' scaffolded with 4 stage(s).

[CREATED] Stage outputs keepfile (05-fact-check): .../stages/05-fact-check/outputs/.gitkeep
[CREATED] Stage context (05-fact-check): .../stages/05-fact-check/CONTEXT.md
[UPDATED] Stage route in CONTEXT.md: 05-fact-check
[UPDATED] Stage progress in STATUS.md: 05-fact-check
[SUCCESS] Stage '05-fact-check' is ready.

[DRY-RUN] would create .../my-research/AGENTS.md (0 -> 271 bytes, +271)
[DRY-RUN] would create .../my-research/CLAUDE.md (0 -> 76 bytes, +76)
[SUCCESS] Preview complete: 2 file(s) would be affected.
[DRY-RUN] Nothing was written. Re-run without --dry-run to apply.

[PASS] Audited 9 workspace file(s) and 2 tool pointer file(s): links valid, structure healthy.
```

#### 退出码

| 码 | 含义 |
|---|---|
| `0` | 成功（包含 `detect`、`inventory` 探测完成，即使结果为空也返回 `0`） |
| `1` | 规则/结构失败：`audit` 发现断链、缺失阶段 `CONTEXT.md` 或 4 个独立必备章节、`STATUS.md` 活跃阶段矛盾或幽灵进度 `[x]`、`.mdc` 缺少 `alwaysApply: true` 或 Qoder 缺少 `trigger: always_on`、指针漂移/标记损坏/空 `--tools`（或 `--strict` 下未替换占位符、孤儿阶段、体积超标告警）、`link --strict` 缺少 `CONTEXT.md`、非法或重复前缀阶段 slug、`--tools` 出现未知工具键、`detect --fail-if-empty` 无命中 |
| `2` | I/O 或参数失败：`--dir` 不存在或为普通文件、权限不足（`PermissionError`）、空字节/Windows 盘符或路径/符号链接逃出根目录、目录同名冲突、非 UTF-8 编码、缺失模板资源、缺少必填参数（如 `--tools`）或数值参数为负 |

所有生成文件统一为 **UTF-8 无 BOM + LF 换行**。

---

## 仓库拓扑

```text
workspace-architect/
├── SKILL.md                             # Skill 规范与五阶段核心流程
├── README.md                            # 简体中文说明
├── README.en.md                         # 英文说明
├── LICENSE                              # MIT 开源许可证
├── CONTRIBUTING.md                      # 协作规范与提交约定
├── pyproject.toml                       # 元数据与测试配置（非 pip 安装包）
├── .gitignore                           # 忽略规则
├── .github/workflows/ci.yml             # GitHub Actions 跨平台测试流水线
├── scripts/
│   └── scaffold_workspace.py            # 零依赖多阶段工作区脚手架与审计 CLI
├── references/
│   ├── brownfield-convergence-guide.md  # 存量工作区盘点、审批门禁与 Walk Test 收敛
│   ├── context-layering-guide.md        # L0-L3 渐进披露、STATUS 反幽灵核验与交接规范
│   ├── tool-pointer-mapping.md          # AI 工具指针映射、对称解析与混合标记隔离
│   └── workspace-presets.md             # 工作区拓扑决策矩阵与 5 类预设参考
├── assets/templates/
│   ├── brief-template.en.md             # 英文工作区目标与边界模板
│   ├── brief-template.md                # 中文工作区目标与边界模板
│   ├── context-l0-template.en.md        # 英文 L0 根目录 CONTEXT.md 模板
│   ├── context-l0-template.md           # 中文 L0 根目录 CONTEXT.md 模板
│   ├── stage-context-template.en.md     # 英文阶段工作台 CONTEXT.md 模板
│   ├── stage-context-template.md        # 中文阶段工作台 CONTEXT.md 模板
│   ├── status-template.en.md            # 英文 STATUS.md 交接状态模板
│   ├── status-template.md               # 中文 STATUS.md 交接状态模板
│   ├── style-guide-template.en.md       # 英文语调与事实出处规范模板
│   └── style-guide-template.md          # 中文语调与事实出处规范模板
├── tests/
│   └── test_scaffold_workspace.py       # 自动化单元测试套件
└── examples/
    └── market-research/                 # 已初始化并通过严格审计的专题调研示例
```

---

## 自动化测试

```bash
# 使用 Python 标准库 unittest
python -m unittest discover -s tests -p "test_*.py" -v

# 若已安装 pytest
pytest -v
```

---

## 贡献指南

详见 [CONTRIBUTING.md](./CONTRIBUTING.md)。所有提交须保持零第三方运行时依赖、Python 3.9+ 兼容、零 Emoji 纪律并附带对应单元测试。

---

## 版本记录

| 版本 | 发布日期 | 变更说明 |
|---|---|---|
| **v0.3.1** | 2026-12-09 | 对抗审查加固：修复多行 HTML 注释吞掉后续链接检查、`unlink` 经符号链接父目录误删、Qoder/Cursor Frontmatter 边界（空块、重复键、行内注释、`alwaysApply: true`）、askpass 误判、`qwen_go`/`qwen-work` 进程名、`@mention` 误判为导入、`add-stage` 提示顺序；补齐叶子文件签名探测并新增回归测试。 测试用例 86 -> 99。 |
| **v0.3.0** | 2026-12-09 | 自动探测与工具生态全面对齐姊妹项目 `project-architect`（覆盖 15 类国内外 AI 工具 + 7 个官方规范别名）：补齐 Windsurf、Trae、Cline、Continue 支持，新增腾讯 CodeBuddy / WorkBuddy（`CODEBUDDY.md`）、阿里 Qoder（`.qoder/rules/workspace-context.md`，自动补全与审计 `trigger: always_on` Frontmatter）、Qwen Code CLI（`QWEN.md`）、通义灵码（`.lingma/rules/workspace-context.md`）、百度文心快码 Comate / Zulu（`.comate/rules/workspace-context.mdr`）与 iFlow CLI（`IFLOW.md`）；新增 `workbuddy`、`doubao`、`doubao-work`、`qwen-go`、`qwengo`、`qwenwork`、`kimi` 别名归一化与 `ACTIVE_AGENT` / `CURRENT_AGENT` / `AGENT_TOOL` 显式覆盖、终端/askpass 与锚定父进程自动探测（同时保持 `--tools current` 100% 对称）。测试用例 79 -> 86。 |
| **v0.2.0** | 2026-12-09 | 全面强化安全与审计契约：加固 `resolve_within`（拦截空字节、Windows 盘符与符号链接循环）并统一 `PermissionError`/I/O 为退出码 `2`；升级 CommonMark 词法扫描、`STATUS.md` 活跃阶段与反幽灵进度 `[x]` 审计、阶段 4 独立 `##` 标题检查及 L1 `_workspace/*.md` 审计；无损修复损坏标记与符号链接安全 `unlink`，确保 `--tools current` 100% 对称、`.mdc` 强制 `alwaysApply: true`；为全部预设阶段补齐专属操作剧本与 `[PREV_OUTPUTS_LINK]` 串联，新增拓扑决策矩阵与扩充至 75+ 项单元测试。 |
| **v0.1.0** | 2026-12-09 | 首个公开版本发布。提供面向非工程任务的 L0-L3 渐进上下文脚手架、5 类内建阶段预设、`inventory` 工程项目识别分流、`add-stage` 动态扩展、基于确认制标记的 `link`/`unlink` 指针挂载、只读 `audit` 检查（断链、阶段契约、占位符、体积预算）以及全套跨平台单元测试。 |

---

## 开源协议

本项目基于 [MIT License](./LICENSE) 开源发布。
