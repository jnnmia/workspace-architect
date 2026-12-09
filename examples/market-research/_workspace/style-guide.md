# Style & Evidence Guide — market-research

## 表达与语调 (Voice & Tone)

- **表达风格**：面向技术管理层，清晰、克制、结论与依据先行，避免空泛营销术语。
- **读者视角**：每项技术评估优先呈现“安全边界 -> 团队协作收益 -> 迁徙成本与限制条件”。

## 证据与出处标准 (Evidence & Citation Standards)

- 所有工具能力、延迟/准确率指标与定价信息 MUST 标注具体来源（如 [interview-notes.md](../materials/interview-notes.md) 或官方一手文档路径）。
- 尚未交叉验证的公开基准数据 MUST 显式标记为 `[待核实]`，严禁将估算数字写成已确认结论。
- 对比表格中的性能或覆盖指标 MUST 保留测试版本、模型档位与网络环境说明。

## 格式约定 (Formatting Conventions)

- 使用标准 Markdown 横向表格对比核心差异，正文专有名词（如 Claude Code、Cursor、AGENTS.md）保留原文不擅自意译。

## 底线约束 (Non-Negotiable Constraints)

- **DO**：严格对齐 [brief.md](brief.md) 的受众与验收边界，所有中间及最终成果均保存至对应阶段 `outputs/`。
- **DO NOT**：禁止把未核实的外部评测写成确定结论；禁止将原始访谈全文直接粘贴进根目录 [CONTEXT.md](../CONTEXT.md)。
