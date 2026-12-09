# Stage 02 — 一手资料与证据索引

> 全局路由：[CONTEXT.md](../../CONTEXT.md) | 进度状态：[STATUS.md](../../STATUS.md)

**阶段目标**：按既定评判维度系统整理内部访谈与官方技术文档，构建可追溯证据索引

## 输入 (Inputs)

- 对照 [01-scope/outputs/](../01-scope/outputs/) 中的研究问题与 [interview-notes.md](../../materials/interview-notes.md)。
- 遵循 [style-guide.md](../../_workspace/style-guide.md) 的出处标注与 `[待核实]` 规范。

## 执行步骤 (Process)

1. 围绕 Claude Code、Cursor、Gemini CLI、GitHub Copilot 采集上下文配置机制、私有部署条款与安全审计能力。
2. 按“来源类型 / 发布时间 / 适用前提 / 核验状态”建立结构化证据索引表。
3. 将目前缺少公开基准支撑的“长周期任务退化率”标记为 `[待核实]` 并列入补采清单。

## 输出产物 (Outputs)

- 在 `outputs/` 产出结构化证据台账 `source-matrix.md`（区分已核验事实与 `[待核实]` 缺口）。

## 质量卡点 (Quality Gate)

- [ ] 每条工具能力陈述均附有对应官方文档或 [materials/](../../materials/) 路径。
- [ ] 存在冲突或无一手实测的数据已显式标记 `[待核实]`，未掺入确定结论。

## 交接条件 (Handoff)

- [ ] 证据索引表完整通过人工复核，更新 [STATUS.md](../../STATUS.md) 后再进入阶段 03。
- 下一步：推进至下一阶段 [03-synthesis/CONTEXT.md](../03-synthesis/CONTEXT.md)
