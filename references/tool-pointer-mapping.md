# AI 工具指针挂载映射规范 (Tool Pointer Mapping)

本规范定义 `workspace-architect` 如何以“单点事实源 + 轻量指针”模式接入常用 AI 工具，既避免在不同工具间复制多份易漂移的说明书，又严格保护用户已有的自定义提示词。

---

## 1. 支持的目标工具映射表

| Tool 键 | 目标上下文文件 | 挂载内容与格式 |
|---|---|---|
| `agents` | `AGENTS.md` | 标记包裹相对链接，指向根目录 `CONTEXT.md` 与 `STATUS.md` |
| `claude` | `CLAUDE.md` | 标记包裹 `@CONTEXT.md` 原生导入指令 |
| `gemini` | `GEMINI.md` | 标记包裹 `@./CONTEXT.md` 原生导入指令 |
| `cursor` | `.cursor/rules/workspace-context.mdc` | 自动补全 `alwaysApply: true` Frontmatter + 相对链接导航 |
| `copilot` | `.github/copilot-instructions.md` | 标记包裹相对链接导航 |

> 上表是**能力支持清单，不是默认全量写入清单**。`--tools` 没有默认值，省略直接报错（退出码 `2`）。

---

## 2. 隔离标记契约 (`WORKSPACE CONTEXT START/END`)

所有挂载写入均被严格限定在以下边界标记内：

```markdown
<!-- WORKSPACE CONTEXT START -->
## 工作区导航（自动挂载）
开始任何非工程任务前，MUST 先阅读根目录 L0 路由 [CONTEXT.md](CONTEXT.md) 与进度状态 [STATUS.md](STATUS.md)，再按需加载当前活跃阶段的 `CONTEXT.md`。
<!-- WORKSPACE CONTEXT END -->
```

- **标记外内容永久保留**：用户在 `CLAUDE.md`、`AGENTS.md` 顶部或尾部写入的工作习惯、词汇表或个人指令不会被修改或删除。
- **损坏标记自愈与保护**：若用户手动把标记改坏（缺失闭合、反转顺序、重复片段），`link` 会自动将其归一化为单一完整块；`unlink` 则会输出 `[WARN]` 并跳过，绝不误删用户正文；`audit` 会明确报错（退出码 `1`）。
- **纯生成文件安全清理**：执行 `unlink --tools "<子集>"` 后，如果某个上下文文件移除标记块后只剩空内容（或仅剩 `.mdc` 默认 Frontmatter），脚手架会直接删除该文件并顺带回收工作区内的空父目录（绝不越界删除工作区根目录本身）。

---

## 3. 安全三步法

1. **先探测**：`python scripts/scaffold_workspace.py detect --dir <路径>`（只读）。
2. **先确认再预览**：向用户确认需要挂载的工具键（如 `agents,claude`），执行 `--dry-run` 查看将创建/更新的文件与字节增量。
3. **正式写入与审计**：执行 `link --tools "<子集>" --strict`，随后运行 `audit --strict` 确保指针与 `CONTEXT.md` 一致。
