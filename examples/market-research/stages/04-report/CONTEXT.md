# Stage 04 — 终稿报告与核验定稿

> 全局路由：[CONTEXT.md](../../CONTEXT.md) | 进度状态：[STATUS.md](../../STATUS.md)

**阶段目标**：交付面向技术 VP 的精炼决策研究报告，完成冷启动自检与材料归档

## 输入 (Inputs)

- 整合 [03-synthesis/outputs/](../03-synthesis/outputs/) 的选型对比矩阵，并严格执行 [brief.md](../../_workspace/brief.md) 与 [style-guide.md](../../_workspace/style-guide.md) 口径规范。

## 执行步骤 (Process)

1. 按“执行摘要 -> 对比矩阵 -> 分场景选型与灰度路径 -> 安全限制与出处附录”组织最终研究报告。
2. 逐项清理所有 `[待核实]` 标记：未补齐数据明确划入报告“风险与未知边界”章节。
3. 在最终签署前运行只读审计，确认工作区零断链、零幽灵进度、L0 上下文体积合规。

## 输出产物 (Outputs)

- 在 `outputs/` 输出最终决策研究报告 `executive-report.md`。

## 质量卡点 (Quality Gate)

- [ ] 执行摘要可在 3 分钟内向技术 VP 传达清晰决策结论与预算取舍。
- [ ] 全部数据来源可回溯至 `materials/` 或明确引用出处，无未标注的臆测指标。

## 交接条件 (Handoff)

- [ ] `outputs/executive-report.md` 通过审阅定稿，并在 [STATUS.md](../../STATUS.md) 更新最终完成状态（当前已是流程最终阶段；如需补充复审可使用 `add-stage`）。
