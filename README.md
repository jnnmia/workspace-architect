# Workspace Architect

[English](./README.en.md) | [简体中文](./README.md)

[![skills.sh](https://skills.sh/b/jnnmia/workspace-architect)](https://skills.sh/jnnmia/workspace-architect)

Workspace Architect 是一个面向 AI 辅助非工程任务（调研、长文写作、项目策划、客户交付与专题知识库）的多阶段工作区脚手架工具。它采用 L0-L3 渐进披露上下文模型，把阶段任务、状态交接、受众边界与原始素材严格分层，并通过非侵入指针按需挂载至多个主流 AI 助手。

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

Workspace Architect 用清晰的阶段目录、轻量的 L0 路由入口与可验证的审计命令，让非工程项目同样具备工程级的秩序感与交接确定性。

---

## 与 project-architect 的定位分工

| 维度 | [project-architect](https://github.com/jnnmia/project-architect) | Workspace Architect (本仓库) |
|---|---|---|
| **适用对象** | 软件源代码仓库、CLI/API/Web 工程开发 | 调研分析、长文写作、咨询交付、运营 SOP、专题知识库 |
| **核心 facts-of-truth** | `.specify/memory/constitution.md`（架构分层、TDD、安全红线） | `CONTEXT.md` + `STATUS.md` + `_workspace/brief.md` + `style-guide.md` |
| **执行结构** | `spec -> plan -> tasks -> implementation` | 多阶段目录 `stages/01-...` -> `02-...` + 独立 `outputs/` |
| **误用防护** | 拒绝把工程脚手架套给一次性小脚本 | `inventory` 检测到源码或构建清单时自动提示切回 `project-architect` |

---

## 核心机制与 L0-L3 分层

| 层级 | 文件位置 | 职责 |
|---|---|---|
| **L0 路由与进度** | `CONTEXT.md`、`STATUS.md` | 阶段路由总表、当前活跃阶段、关键决策与冷启动交接动作 |
| **L1 共享基线** | `_workspace/brief.md`、`_workspace/style-guide.md` | 目标受众、Scope 边界、语调与事实引用约束 |
| **L2 阶段工作台** | `stages/<阶段>/CONTEXT.md`、`stages/<阶段>/outputs/` | 单阶段专属 `Inputs / Process / Outputs / Quality Gate / Handoff` |
| **L3 素材与归档** | `materials/`、`archive/` | 原始输入、一手证据材料与归档阶段产物 |

---

## 内建工作区预设

| Preset 键 | 适用场景 | 阶段流转 (`stages/`) |
|---|---|---|
| `general`（默认） | 综合型非工程任务与策划交付 | `01-intake` -> `02-research` -> `03-draft` -> `04-review` |
| `research` | 行业研究、竞品分析、技术/政策调研 | `01-scope` -> `02-sources` -> `03-synthesis` -> `04-report` |
| `writing` | 长文写作、白皮书、系列教程 | `01-outline` -> `02-research` -> `03-draft` -> `04-edit` |
| `delivery` | 客户咨询方案与项目交付 | `01-discovery` -> `02-proposal` -> `03-execution` -> `04-handoff` |
| `knowledge` | 团队知识库与规范沉淀 | `01-inbox` -> `02-curate` -> `03-publish` |

还可以通过 `--stages "01-a,02-b"` 自定义阶段，或运行 `add-stage` 在推进途中安全追加新阶段。

---

## 支持的 AI 工具指针

所有工具入口只通过 `<!-- WORKSPACE CONTEXT START/END -->` 挂载轻量指针，完整规则与状态保留在根目录 `CONTEXT.md` 与 `STATUS.md`：

| 工具键 (`--tools`) | 目标文件 | 挂载形式 |
|---|---|---|
| `agents` | `AGENTS.md` | 标记包裹指向 `CONTEXT.md` 与 `STATUS.md` 的相对链接 |
| `claude` | `CLAUDE.md` | 标记包裹 `@CONTEXT.md` |
| `gemini` | `GEMINI.md` | 标记包裹 `@./CONTEXT.md` |
| `cursor` | `.cursor/rules/workspace-context.mdc` | 自动补全 `alwaysApply: true` Frontmatter + 相对导航链接 |
| `copilot` | `.github/copilot-instructions.md` | 标记包裹相对导航链接 |

> **确认制边界**：`--tools` 没有默认值，必须先用只读 `detect` 探测并向用户确认范围后再执行 `link`。

---

## 安装与激活

### 1. Skills CLI 一键安装（推荐）

```bash
# 安装至当前工作目录
npx skills add jnnmia/workspace-architect

# 或全局安装
npx skills add jnnmia/workspace-architect -g -y
```

### 2. 手动 Git 克隆

```bash
git clone https://github.com/jnnmia/workspace-architect.git <SKILLS_DIR>/workspace-architect
```

---

## 使用指南

### 方式 1：在 AI 对话中搭建（Skill 模式，推荐）

安装后直接在对话中说明你的非工程任务目标，例如：

```text
请使用 workspace-architect 帮我搭一个主题调研工作区：我要在两周内输出一份“企业级 AI 编程工具选型研究报告”，包含访谈记录整理、横向对比与终稿校对。
```

AI 会先做只读 `inventory` 与 `detect`，逐项确认交付形式与使用的 AI 工具后，自动完成初始化、阶段建立与冷启动审计。

### 方式 2：在本地终端直接使用（CLI 模式）

#### 环境准备
- Python 3.9+（仅需标准库，零外部依赖）。
- Git。

> 命令一律在 skill 根目录（包含 `scripts/` 与 `assets/templates/` 的目录）下运行，`--dir` 指向目标工作区目录。

```bash
# 1. 只读盘点现状与工具痕迹
python scripts/scaffold_workspace.py inventory --dir ./my-research
python scripts/scaffold_workspace.py detect --dir ./my-research

# 2. 初始化工作区（支持 --preset general/research/writing/delivery/knowledge、--stages、--lang en）
python scripts/scaffold_workspace.py init \
  --dir ./my-research \
  --name "ai-coding-research" \
  --goal "AI 编程工具生态与企业落地调研" \
  --preset research

# 3. 追加新阶段（可选：自动计算序号并更新 CONTEXT.md 阶段表）
python scripts/scaffold_workspace.py add-stage \
  --dir ./my-research --name "fact-check" --title "事实核查与合规确认"

# 4. 预览工具指针挂载（--tools 必填）
python scripts/scaffold_workspace.py link \
  --dir ./my-research --tools "agents,claude" --strict --dry-run

# 5. 正式挂载并运行只读审计
python scripts/scaffold_workspace.py link \
  --dir ./my-research --tools "agents,claude" --strict
python scripts/scaffold_workspace.py audit --dir ./my-research --strict

# 6. 如需移除挂载指针（支持 --dry-run）
python scripts/scaffold_workspace.py unlink --dir ./my-research --tools "claude"
```

#### 退出码

| 码 | 含义 |
|---|---|
| `0` | 成功（包含 `detect`、`inventory` 探测完成） |
| `1` | 规则/结构失败：`audit` 发现断链、缺失阶段 `CONTEXT.md` 或必备章节、指针漂移/标记损坏/空 `--tools`（或 `--strict` 下未替换占位符、孤儿阶段、体积告警）、`link --strict` 缺少 `CONTEXT.md`、非法阶段 slug 或未知工具键、`detect --fail-if-empty` 无命中 |
| `2` | I/O 或参数失败：`--dir` 不存在或为普通文件、路径/符号链接逃出根目录、目录同名冲突、非 UTF-8 编码、缺失模板资源、缺少必填参数或数值参数为负 |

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
│   ├── brownfield-convergence-guide.md  # 存量工作区盘点与 live/leftover/ghost 收敛
│   ├── context-layering-guide.md        # L0-L3 渐进披露与交接规范
│   ├── tool-pointer-mapping.md          # AI 工具指针映射与边界标记契约
│   └── workspace-presets.md             # 5 类工作区预设与自定义阶段说明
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
    └── market-research/                 # 已初始化并通过审计的专题调研工作区示例
```

---

## 自动化测试

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

---

## 贡献指南

详见 [CONTRIBUTING.md](./CONTRIBUTING.md)。所有提交须保持零第三方运行时依赖、零 Emoji 纪律并附带对应单元测试。

---

## 版本记录

| 版本 | 发布日期 | 变更说明 |
|---|---|---|
| **v0.1.0** | 2026-12-09 | 首个公开版本发布。提供面向非工程任务的 L0-L3 渐进上下文脚手架、5 类内建阶段预设、`inventory` 工程项目识别分流、`add-stage` 动态扩展、基于确认制标记的 `link`/`unlink` 指针挂载、只读 `audit` 检查（断链、阶段契约、占位符、体积预算）以及全套跨平台单元测试。 |

---

## 开源协议

本项目基于 [MIT License](./LICENSE) 开源发布。
