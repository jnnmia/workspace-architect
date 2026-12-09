# 存量工作区收敛与接入指南 (Brownfield Convergence Guide)

当目标目录里已经堆积了零散草稿、参考 PDF、旧版 `AGENTS.md` / `CLAUDE.md` 或混乱的子目录时，禁止直接推倒重来或静默删除用户既有文档。请按 **盘点 -> 三维分类 -> 确认提案 -> 无侵入落地 -> 审计验收** 流程收敛。

---

## 1. 先只读盘点与工程边界检查

```bash
python scripts/scaffold_workspace.py inventory --dir <工作区路径>
python scripts/scaffold_workspace.py detect --dir <工作区路径>
```

根据 `inventory` 推荐档位决定动作：
- `engineering-redirect`：目录含 `pyproject.toml`/`package.json`/`go.mod` 或 3 个以上源码文件且无工作区结构 -> 停下来向用户确认是否改用 `jnnmia/project-architect`。
- `one-shot`：最多 1~2 个文件且无需跨阶段协作 -> 直接处理即可，不要过度建架。
- `brownfield`：进入下方三维分类与收敛流。

---

## 2. 存量资产三维分类 (`live` / `leftover` / `ghost`)

| 分类 | 含义 | 常见案例 | 处理准则 |
|---|---|---|---|
| **`live`**（现行有效） | 当前仍在推进或明确有效的参考依据、交付要求 | 客户最新 Brief、最近更新的资料、正在迭代的文稿 | 保留并归位：原始素材留/挪入 `materials/`（先征求用户同意），有效草稿对应到某个 `stages/<stage>/outputs/` |
| **`leftover`**（历史遗留） | 过去阶段产生的旧版本、已过时摘要或旧格式手写规则 | `draft-v1-old.md`、未包标记的旧 `CLAUDE.md` 说明 | **未确认不删除**：建议移入 `archive/` 或保留现状，不直接删文件 |
| **`ghost`**（幽灵占位） | 旧目录或 TODO 里声称“已完成/已引用”但磁盘并不存在的产物 | 大纲里写引用了 `data-2025.csv` 但实际找不到该文件 | **禁止写为既成事实**：清理断链或在 `STATUS.md` 中显式列为阻塞缺口 |

---

## 3. 安全收敛五步法

1. **展示收敛清单**：列出哪些既有 `CONTEXT.md` / `STATUS.md` / `AGENTS.md` 会保留原内容、哪些需要人工整理入 `materials/` 或 `archive/`。
2. **确认后再初始化**：用户同意后，运行不带 `--force` 的 `init`（脚本遇到已存在的 `CONTEXT.md`、`STATUS.md` 等会 `[SKIP]`，绝不悄悄覆盖原文件）。
3. **只挂载确认的工具指针**：用 `link --tools "<确认子集>" --strict --dry-run` 预览字节变化，确认不会破坏原有手写备注后执行 `link`。
4. **冷启动只读审计**：运行 `audit --dir <路径> --strict`，确认所有断链、阶段结构、占位符与体积预算全部清零。
5. **交接落盘**：将收敛后各文件分工与下一步动作记入 `STATUS.md`。
