# 工作区拓扑与阶段预设参考 (Workspace Topologies & Presets)

初始化前先判断任务是否真的需要多阶段脚手架，再选定工作区拓扑与阶段预设；若默认预设不匹配，可通过 `--stages` 自定义阶段序列，或在推进途中用 `add-stage` 动态追加。

---

## 1. 工作区拓扑决策矩阵 (Workspace Topology Decision Matrix)

| 拓扑模式 | 适用条件 | 目录形态 / 处置方式 | 说明 |
|---|---|---|---|
| **单次对话 (`one-shot`)** | 最多 1~2 个零散文件、无多会话接续需求 | 不建 `CONTEXT.md` / `stages/`，直接在对话中完成 | 防过度脚手架红线：避免为小改写创建空壳目录 |
| **扁平工作区 (Flat)** | 多份草稿/素材协作，但只有单轮综合交付、无需严格阶段卡点 | 保留根目录 `CONTEXT.md` + `STATUS.md` + `_workspace/` + `materials/`，可先用单一阶段或精简 2 阶段（如 `01-draft,02-review`） | 适合结构简单、周期不超过 1~2 天的中短周期任务 |
| **分阶段流水线 (Staged，默认)** | 周期 > 2 天、含明确上下游产出的调研、写作、交付或知识沉淀 | `stages/01-...` -> `02-...` -> ...，每阶段自包含 `CONTEXT.md` 与 `outputs/` | 跨会话与换模型交接确定性最高，推荐 **3~5 个阶段** |
| **实体并行型 (Entity-Based)** | 同时追踪多个客户、竞品或专题实体（并行结构相同、互不串行阻塞） | 共享 L0 `CONTEXT.md` + `STATUS.md` + `_workspace/`，在 `entities/<entity>/` 或自定义目录按实体组织 | 避免硬套串行阶段序号，在 L0 中明确实体路由表与汇总口径 |
| **混合仓库 (Hybrid Repo)** | 代码库中同时包含产品研发与高规格文档/运营/研究专题 | 工程规则用 `project-architect`（`<!-- RULES START/END -->`），知识工作区用 `workspace-architect`（`<!-- WORKSPACE CONTEXT START/END -->`） | 两套边界标记互相隔离，可安全共存于同一 `CLAUDE.md` / `AGENTS.md` |
| **纯工程分流 (`project-architect`)** | 检测到 `pyproject.toml`/`package.json` 等构建清单或大量源码且无非工程结构 | 停止非工程脚手架，改用姊妹技能 **`jnnmia/project-architect`** | 不对纯代码研发仓套用非工程写作/调研阶段树 |

> **阶段粒度建议**：多数工作区保持 **3~5 个阶段**效果最佳；阶段过多会导致路由噪音，阶段过少会重新滑回单一大文件臃肿。

---

## 2. 五类内建预设 (Built-in Presets)

| Preset 键 | 适用场景 | 默认阶段流转 (`stages/`) | 典型产出物 |
|---|---|---|---|
| `general`（默认） | 综合型非工程任务、活动/专题筹备、通用分析协作 | `01-intake` -> `02-research` -> `03-draft` -> `04-review` | 需求清单、事实摘要、初稿、复核定稿 |
| `research` | 行业调研、竞品拆解、政策/技术趋势分析 | `01-scope` -> `02-sources` -> `03-synthesis` -> `04-report` | 研究问题清单、一手资料索引、对比矩阵、研究报告 |
| `writing` | 长篇深度文章、白皮书、系列教程、演讲稿 | `01-outline` -> `02-research` -> `03-draft` -> `04-edit` | 选题大纲、案例论据表、初稿、终审成稿 |
| `delivery` | 客户咨询项目、实施交付、项目方案与验收 | `01-discovery` -> `02-proposal` -> `03-execution` -> `04-handoff` | 访谈纪要、方案报价书、交付件、验收交接手册 |
| `knowledge` | 团队知识库、运营手册、专题 Wiki 整理 | `01-inbox` -> `02-curate` -> `03-publish` | 原始收集池、核验条目、正式发布索引 |

### 预设区分指引 (Preset Disambiguation)

- **`research` vs `writing`**：核心目标是“产出横向对比结论、证据索引与选型建议”选 **`research`**；核心目标是“围绕既定观点写好叙事、论证与文风打磨”选 **`writing`**。
- **`writing` vs `general`**：具备明确叙事大纲和终审编辑节奏的长文、白皮书或系列专栏优先 **`writing`**；无法归类的跨职能统筹或混合事务选 **`general`**。
- **`delivery` vs `knowledge`**：有外部/内部甲方、明确报价/方案确认与一次性验收交接周期选 **`delivery`**；长期持续滚动收拢条目、去重并维护常青索引的百科/SOP 库选 **`knowledge`**。

---

## 3. 自定义阶段与动态追加

### 自定义初始化阶段 (`--stages`)

使用 `--stages` 覆盖默认预设（逗号分隔合法 slug，允许 ASCII 小写字母、数字、短横线 `-` 与下划线 `_`）：

```bash
python scripts/scaffold_workspace.py init \
  --dir ./annual-review \
  --name "annual-review" \
  --goal "年度复盘与经营汇报整理" \
  --deliverable "年度复盘报告与管理层汇报材料" \
  --audience "业务负责人与核心团队" \
  --stages "collect,metrics_check,draft,executive-signoff"
```

Slug 与编号校验规则：
- 未带两位数字前缀时，脚手架会自动按顺序编号为 `01-collect`、`02-metrics_check`、`03-draft`、`04-executive-signoff`。
- 若显式传入前缀（如 `01-foo,02-bar`），保留原编号；**禁止重复数字前缀**（如 `01-a,01-b` 会直接报错，退出码 `1`）。
- `--stages` 中的前后空格会自动裁剪，禁止空列表、`..`、路径分隔符与非法字符。

### 运行中追加新阶段 (`add-stage`)

```bash
python scripts/scaffold_workspace.py add-stage \
  --dir ./annual-review \
  --name "legal-review" \
  --title "法务与合规审核" \
  --goal "核查对外披露口径与隐私合规条款"
```

`add-stage` 的同步行为：
1. 若 `--name` 未带数字前缀，自动取当前最大阶段序号 `+1`（例如 `05-legal-review`）；若数字前缀与已有不同阶段冲突则直接拒绝（退出码 `1`，即使传入 `--force`）；若传入完全相同的既有阶段名且未传 `--force`，则安全跳过保留已有内容（退出码 `0`）；目标文件与同名目录冲突则报错退出码 `2`。
2. 自动匹配当前 `CONTEXT.md` 语言（也可通过 `--lang zh|en` 显式指定），创建 `stages/05-legal-review/CONTEXT.md`（自动关联上一阶段 `outputs/` 作为输入）与 `outputs/.gitkeep`。
3. 同步更新根目录 `CONTEXT.md` 中 `<!-- STAGES START -->...<!-- STAGES END -->` 阶段路由表，**并同步更新** `STATUS.md` 中 `<!-- STAGE PROGRESS START -->...<!-- STAGE PROGRESS END -->` 阶段进度清单。
4. 若检测到上一阶段（如 `04-edit`）的 `Handoff` 仍标注“最终阶段”，控制台会输出 `[NOTICE]` 提醒补充向新阶段的交接链接。
