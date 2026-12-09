# 存量工作区收敛与接入指南 (Brownfield Convergence Guide)

当目标目录里已经堆积了零散草稿、参考 PDF、旧版 `AGENTS.md` / `CLAUDE.md` 或既有上下文目录时，禁止直接推倒重来或静默删除用户既有文档。请按 **只读盘点 -> 三维分类 -> 冲突裁决与外联核查 -> 确认提案 -> 无侵入落地 -> 冷启动验收** 收敛。

---

## 1. 先建目录/先做只读盘点与模式分流

注意：`inventory` 与 `detect` 要求 `--dir` 指向**已存在的目录**（若目录尚不存在将返回退出码 `2`）。若目标是全新路径，可先 `mkdir -p <工作区路径>`，或确认后直接运行 `init`。

```bash
python scripts/scaffold_workspace.py inventory --dir <工作区路径>
python scripts/scaffold_workspace.py inventory --dir <工作区路径> --json
python scripts/scaffold_workspace.py detect --dir <工作区路径>
```

根据 `inventory` 返回的 4 种 `recommended_mode` 决定执行路径：

| `recommended_mode` | 触发特征 | 处理动作 |
|---|---|---|
| `engineering-redirect` | 发现核心构建清单（`pyproject.toml`/`package.json`/`go.mod` 等）或源码文件较多，且尚无 `CONTEXT.md`/`stages/` | 停下来向用户确认是否改用姊妹技能 **`jnnmia/project-architect`**（注：仅有 `.github/workflows` 而无源码的文档仓不会误判为工程仓） |
| `greenfield` | 空目录、零文件且无工作区目录或 AI 工具配置痕迹 | 走完整立项流程：澄清交付物与受众 -> 选择预设或自定义阶段 -> `init` -> 确认挂载 |
| `one-shot` | 最多 1~2 个文件（含非 Markdown/文本的普通文件），且无工作区结构与 AI 工具痕迹 | 直接在当前对话内完成任务，**不要过度建架** |
| `brownfield` | `>= 3` 个已有文件，或已存在 `CONTEXT.md`、`STATUS.md`、`_workspace/`、`stages/`、工具配置文件 | 进入下文三维分类与安全收敛流 |

---

## 2. 存量资产三维分类 (`live` / `leftover` / `ghost`)

| 分类 | 含义 | 常见案例 | 处理准则 |
|---|---|---|---|
| **`live`**（现行有效） | 当前仍在推进或明确有效的参考依据、交付要求 | 客户最新 Brief、最近更新的原始素材、正在迭代的文稿 | 保留并归位：确认后原始素材归入 `materials/`，有效产出对应到 `stages/<stage>/outputs/` |
| **`leftover`**（历史遗留） | 过去阶段产生的旧版本、已过时摘要或旧格式手写规则 | `draft-v1-old.md`、未包边界标记的旧 `CLAUDE.md` 说明 | **未经确认绝不删除**：保留原位或建议移入 `archive/` |
| **`ghost`**（幽灵占位） | 旧目录、`STATUS.md` 或 TODO 里声称“已完成/已引用”但磁盘并不存在的产物 | 进度表勾选 `[x] 01-scope` 但 `stages/01-scope/outputs/` 为空；或文本引用了不存在的文件 | **禁止写为既成事实**：撤销虚构勾选，清理断链或写入 `STATUS.md` 阻塞缺口 |

---

## 3. 冲突裁决、外联检查与审批门禁

1. **Conflict Resolution Rule（冲突裁决规则）**：
   - 当旧摘要、口头笔记与**一手磁盘文件（`materials/` 原始数据、实际存在的 `stages/*/outputs/`）**矛盾时，以一手磁盘证据为准。
   - 无法立即核验的分歧结论 MUST 显式标记 `[待核实]` / `[UNVERIFIED]` 并写入 `STATUS.md` 的 `Open Questions / Blockers`，禁止脑补抹平。
2. **External Consumer Check（外联影响核查）**：
   - 提议将既有文件移动至 `materials/` 或 `archive/` 前，先检查目录内其他文档、脚本、共享链接或外部系统是否直接引用原路径；若存在外部引用，优先保留原路径或同步更新全部引用（否则 `audit` 会捕获断链）。
3. **Approval Gate（变更前人工审批门禁）**：
   - **重命名、移动、归档历史文件**与**写入 AI 工具上下文文件（`--tools`）**前，必须向用户展示收敛方案并获得明确确认后方可执行。

---

## 4. 安全收敛五步法与冷启动 Walk Test

1. **展示收敛清单**：列出哪些既有 `CONTEXT.md` / `STATUS.md` / `AGENTS.md` 会保留原内容、哪些需要人工整理入 `materials/` 或 `archive/`，以及外部引用检查结果。
2. **确认后再初始化**：用户同意后，运行不带 `--force` 的 `init`（遇到已存在的 `CONTEXT.md`、`STATUS.md` 等会 `[SKIP]`，绝不悄悄覆盖原文件）。
3. **预览再挂载工具指针**：用 `link --tools "<确认子集>" --strict --dry-run` 预览字节增量，确认不破坏用户手写笔记后去掉 `--dry-run` 正式写入。
4. **更新真实交接状态**：在 `STATUS.md` 记录真实活跃阶段、未决问题与下一步动作（只对 `outputs/` 非空的阶段标记 `[x]`）。
5. **Cold-Start Walk Test Checklist（冷启动交接核验清单）**：
   - [ ] `python scripts/scaffold_workspace.py audit --dir <路径> --strict` 返回退出码 `0`（零断链、零 ghost 进度、零漂移指针、零超预算告警）。
   - [ ] 两跳定位：零上下文的新会话只打开 `CONTEXT.md` 和 `STATUS.md`，即可明确当前阶段目标、活跃 `stages/<stage>/CONTEXT.md` 路径与下一具体动作。
   - [ ] 原生备注完整：已有 `CLAUDE.md`、`AGENTS.md` 等文件中位于 `<!-- WORKSPACE CONTEXT START/END -->` 之外的用户习惯与说明逐字保留。
