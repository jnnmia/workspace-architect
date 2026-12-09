# Stage 03 — 跨维度分析与综合矩阵

> 全局路由：[CONTEXT.md](../../CONTEXT.md) | 进度状态：[STATUS.md](../../STATUS.md)

**阶段目标**：完成主流 AI 编程工具横向权衡矩阵，形成分场景选型推荐逻辑

## 输入 (Inputs)

- 读取 [02-sources/outputs/](../02-sources/outputs/) 的结构化证据台账与 [01-scope/outputs/](../01-scope/outputs/) 评判维度。

## 执行步骤 (Process)

1. 绘制“维护成本 x 安全合规 x 跨会话一致性”三维对比矩阵。
2. 针对 50 人以上重安全平台团队与 15 人敏捷团队分别提炼差异化组合建议与失效边界。
3. 记录反面案例与潜在引入风险（规则漂移、提示词膨胀、源码外泄面）。

## 输出产物 (Outputs)

- 在 `outputs/` 产出横向分析与选型权衡备忘录 `tradeoff-synthesis.md`。

## 质量卡点 (Quality Gate)

- [ ] 矩阵中每一项优选建议均有明确的弃用条件与风险代价说明。
- [ ] 所有引用结论均回指阶段 02 证据条目，零无源臆断。

## 交接条件 (Handoff)

- [ ] 关键选型口径确认写入 [STATUS.md](../../STATUS.md)，交由阶段 04 撰写最终报告。
- 下一步：推进至下一阶段 [04-report/CONTEXT.md](../04-report/CONTEXT.md)
