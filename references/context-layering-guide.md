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

## 2. 受管区域标记与结构审计规则

脚手架通过成对独立行注释边界保护可增量更新的区块（代码围栏内与行内代码反引号内的文本不计为受管标记）：

- **`CONTEXT.md` 阶段路由表**：包裹在 `<!-- STAGES START -->` 与 `<!-- STAGES END -->` 之间。`add-stage` 仅增量插入新阶段表格行；`audit` 若发现成对标记损坏会报 `error`（退出码 `1`）。
- **`STATUS.md` 阶段进度清单**：包裹在 `<!-- STAGE PROGRESS START -->` 与 `<!-- STAGE PROGRESS END -->` 之间。`add-stage` 同步追加 `- [ ] \`<stage>\` — <title>` 行；`audit` 检查闭合标记完整性。

### `audit` 分层检查范围

| 检查对象 | 审计规则 | 违规级别 |
|---|---|---|
| **L0 `CONTEXT.md`** | 相对链接 / `@import` 合法性（拦截 `%00`、反斜杠、Windows 盘符、越界逃逸、断链）、内部声明阶段与 `stages/` 一致性、未替换 `[UPPER_SNAKE]` 占位符、行数预算 (`--max-l0-lines`) 与 Token 预算 (`--max-tokens`) | 断链/缺文件/坏标记为 `error`；占位符与超预算在 `--strict` 下失败 |
| **L0 `STATUS.md`** | `- Active stage: \`<slug>\`` 存在于 `stages/`、`- Stage context:` 与活跃阶段一致、**反幽灵进度核验**（所有 `- [x] \`<slug>\`` 必须真实存在于 `stages/` 且对应 `outputs/` 含至少一个非隐藏交付文件）、`Working status: completed` 与全部阶段 `[x]` 对齐 | 状态矛盾 / 幽灵进度 `[x]` / 坏标记为 `error`；缺失声明为 `warning` |
| **L1 `_workspace/*.md`** | 检查 `brief.md`、`style-guide.md` 等 Markdown 文件中的链接有效性、未替换占位符与 `--max-tokens` 预算（缺失核心基线文件给出 `warning`） | 断链为 `error`；占位符/超预算在 `--strict` 下失败 |
| **L2 `stages/<阶段>/`** | 阶段 `CONTEXT.md` 必须包含**4 个相互独立的 `##` 标题**（`Inputs` / `Outputs` / `Quality Gate` / `Handoff`，禁止合并在同一个 `##` 标题下），检查其 `outputs/*.md` 的链接与占位符，并检查是否在 L0 `CONTEXT.md` 有路由引用 | 缺独立章节 / `outputs/*.md` 断链为 `error`；孤儿阶段 / 超 `--max-stage-lines` 在 `--strict` 下失败 |

---

## 3. 体积与结构硬预算

`scaffold_workspace.py audit` 默认执行以下预算检查（加 `--strict` 将所有 `warning` 提升为失败，返回退出码 `1`）：

- **`CONTEXT.md` 行数**：默认上限 `120` 行（可通过 `--max-l0-lines` 调整，保证一屏可读）。
- **单阶段 `CONTEXT.md` 行数**：默认上限 `120` 行（可通过 `--max-stage-lines` 调整；超出说明阶段应拆分）。
- **单上下文文件估算 Token**：默认上限 `3000` 估算 tokens（覆盖 `CONTEXT.md`、`STATUS.md`、`_workspace/*.md`、`stages/*/CONTEXT.md` 及已挂载工具指针文件，可通过 `--max-tokens` 调整）。

---

## 4. 会话交接契约 (Session Handoff Protocol)

每次推进结束、切换阶段或结束工作前：
1. 将当前阶段的成果保存至 `stages/<stage>/outputs/`，切勿只留在聊天回复里。
2. 更新根目录 `STATUS.md`：
   - 刷新 `- Active stage:`、`- Stage context:` 与阶段 `[x]` 勾选状态（仅当该阶段 `outputs/` 已有真实产出文件时方可勾选 `[x]`）；
   - 在 `Key Decisions Log` 记录重要边界或口径调整；
   - 在 `Open Questions / Blockers` 写出未核实点（标注 `[待核实]`/`[UNVERIFIED]`）或信息缺口；
   - 在 `Next Concrete Action` 写明下一位（零历史记忆的）执行者打开哪两个文件即可继续。
3. 运行 `python scripts/scaffold_workspace.py audit --dir <路径> --strict` 确认零断链、零幽灵进度、零残留占位符。
