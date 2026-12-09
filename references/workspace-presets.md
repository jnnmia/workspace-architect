# 工作区阶段预设参考 (Workspace Presets)

初始化时可通过 `--preset` 选择贴合任务性质的阶段结构；若预设不能满足需求，可使用 `--stages` 自定义阶段序列，或在后续通过 `add-stage` 动态追加阶段。

---

## 1. 五类内建预设

| Preset 键 | 适用场景 | 默认阶段流转 (`stages/`) | 典型产出物 |
|---|---|---|---|
| `general`（默认） | 综合型非工程任务、活动/专题筹备、通用分析协作 | `01-intake` -> `02-research` -> `03-draft` -> `04-review` | 需求清单、事实摘要、初稿、复核定稿 |
| `research` | 行业调研、竞品拆解、政策/技术趋势分析 | `01-scope` -> `02-sources` -> `03-synthesis` -> `04-report` | 研究问题清单、一手资料索引、对比矩阵、研究报告 |
| `writing` | 长篇深度文章、白皮书、系列教程、演讲稿 | `01-outline` -> `02-research` -> `03-draft` -> `04-edit` | 选题大纲、案例论据表、初稿、终审成稿 |
| `delivery` | 客户咨询项目、实施交付、项目方案与验收 | `01-discovery` -> `02-proposal` -> `03-execution` -> `04-handoff` | 访谈纪要、方案报价书、交付件、验收交接手册 |
| `knowledge` | 团队知识库、运营手册、专题 Wiki 整理 | `01-inbox` -> `02-curate` -> `03-publish` | 原始收集池、核验条目、正式发布索引 |

---

## 2. 自定义阶段与动态追加

### 自定义初始化阶段
使用 `--stages` 覆盖默认预设（逗号分隔合法英文/数字/短横线 slug）：

```bash
python scripts/scaffold_workspace.py init \
  --dir ./annual-review \
  --name "annual-review" \
  --stages "collect,metrics,draft,executive-signoff"
```

未带数字前缀时，脚手架会自动编号为 `01-collect`、`02-metrics`、`03-draft`、`04-executive-signoff`；若传入 `01-foo,02-bar` 则保留指定编号。

### 运行中追加新阶段
```bash
python scripts/scaffold_workspace.py add-stage \
  --dir ./annual-review \
  --name "legal-review" \
  --title "法务与合规审核" \
  --goal "核查对外披露口径与隐私合规条款"
```

`add-stage` 会自动计算下一位两位数序号（例如 `05-legal-review`），创建 `stages/05-legal-review/CONTEXT.md` 与 `outputs/.gitkeep`，并同步追加进根目录 `CONTEXT.md` 的阶段路由表。
