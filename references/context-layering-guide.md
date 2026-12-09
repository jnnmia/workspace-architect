# 上下文分层规范 (L0-L3 Progressive Context Layering)

为避免多阶段非工程任务在长周期协作中出现“文件越多越乱、上下文越聊越糊、换了会话找不到进度”的问题，工作区固定采用四层渐进披露模型：

---

## 1. 四层模型总览

| 层级 | 对应文件 / 目录 | 加载时机 | 核心职责 | 严禁放入的内容 |
|---|---|---|---|---|
| **L0 路由与状态** | `CONTEXT.md`、`STATUS.md` | 每次新会话**必读** | 全局目标、阶段路由表、核心红线、当前活跃阶段与下一步动作 | 草稿正文、原始摘录、长篇背景资料 |
| **L1 共享基线** | `_workspace/brief.md`、`_workspace/style-guide.md` | 立项确认与关键审校时读取 | 受众、范围边界（In/Out）、验收标准、语调规范与证据出处要求 | 一次性过程对话记录 |
| **L2 阶段工作台** | `stages/<阶段>/CONTEXT.md`、`stages/<阶段>/outputs/` | **仅加载当前活跃阶段** | 该阶段专属的 `Inputs / Process / Outputs / Quality Gate / Handoff` | 其他未激活阶段的细节步骤 |
| **L3 原始素材与归档** | `materials/`、`archive/` | 核对事实时按需局部检索 | 原始访谈、参考文件、外部资料摘录与历史阶段归档 | 作为直接系统提示词全量加载 |

---

## 2. 体积与结构硬预算

`scaffold_workspace.py audit` 默认执行以下预算检查（加 `--strict` 将告警提升为失败）：

- **`CONTEXT.md` 行数**：默认建议 `<= 120` 行（保证一屏可读）。
- **单阶段 `CONTEXT.md` 行数**：默认建议 `<= 120` 行（超出说明步骤过重，应拆分阶段或沉淀参考清单）。
- **单上下文文件估算 Token**：默认建议 `<= 3000` 估算 tokens。
- **阶段必填章节**：每个阶段 `CONTEXT.md` MUST 包含 `Inputs`（输入）、`Outputs`（输出产物）与 `Quality Gate`（评审卡点）。

---

## 3. 会话交接契约 (Session Handoff Protocol)

每次推进结束、切换阶段或结束工作前：
1. 将当前阶段的成果保存至 `stages/<stage>/outputs/`，切勿只留在聊天回复里。
2. 更新根目录 `STATUS.md`：
   - 刷新 `Active stage` 与阶段勾选状态；
   - 在 `Key Decisions Log` 记录重要边界或口径调整；
   - 在 `Open Questions / Blockers` 写出未核实点或信息缺口；
   - 在 `Next Concrete Action` 写明下一位（零历史记忆的）执行者打开哪两个文件即可继续。
3. 运行 `python scripts/scaffold_workspace.py audit --dir <路径> --strict` 确认零断链、零残留占位符。
