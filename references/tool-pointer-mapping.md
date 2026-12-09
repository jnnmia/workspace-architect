# AI 工具指针挂载映射规范 (Tool Pointer Mapping)

本规范定义 `workspace-architect` 如何以“单点事实源 + 轻量指针”模式接入常用 AI 工具，既避免在不同工具间复制多份易漂移的说明书，又严格保护用户已有的自定义提示词。

---

## 1. 支持的目标工具映射表

| Tool 键 | 目标上下文文件 | 挂载内容与格式 |
|---|---|---|
| `agents` | `AGENTS.md` | 标记包裹相对链接，指向根目录 `CONTEXT.md` 与 `STATUS.md`（兼容别名：`kimi`、`doubao`、`doubao-work`、`qwen-go`、`qwengo`、`qwenwork`） |
| `claude` | `CLAUDE.md` | 标记包裹 `@CONTEXT.md`（符号链接定位至子目录时自动计算相对 `@` 路径） |
| `copilot` | `.github/copilot-instructions.md` | 标记包裹相对导航链接 |
| `gemini` | `GEMINI.md` | 标记包裹 `@./CONTEXT.md`（或相对 `@` 路径） |
| `cursor` | `.cursor/rules/workspace-context.mdc` | 自动补全或修正 `alwaysApply: true` YAML Frontmatter + 相对导航链接 |
| `windsurf` | `.windsurf/rules/workspace-context.md` | 标记包裹相对导航链接（Cascade 规则目录） |
| `trae` | `.trae/rules/workspace_context.md` | 标记包裹相对导航链接（字节跳动 Trae 规则目录） |
| `cline` | `.clinerules` | 标记包裹相对导航链接（Cline / Roo Code） |
| `continue` | `.continue/prompts/workspace-context.md` | 标记包裹相对导航链接（Continue 提示词目录） |
| `codebuddy` | `CODEBUDDY.md` | 标记包裹相对导航链接（腾讯 CodeBuddy / WorkBuddy 共享项目级指令，兼容别名：`workbuddy`） |
| `qoder` | `.qoder/rules/workspace-context.md` | 自动补全或修正 `trigger: always_on` YAML Frontmatter + 相对导航链接（阿里 Qoder） |
| `qwen` | `QWEN.md` | 标记包裹相对导航链接（阿里 Qwen Code CLI） |
| `lingma` | `.lingma/rules/workspace-context.md` | 标记包裹相对导航链接（阿里云通义灵码规则目录） |
| `comate` | `.comate/rules/workspace-context.mdr` | 标记包裹相对导航链接（百度文心快码 Comate / Zulu `.mdr` 规则文件） |
| `iflow` | `IFLOW.md` | 标记包裹相对导航链接（阿里 iFlow CLI） |

> 上表是**能力支持清单，不是默认全量写入清单**。`--tools` 没有默认值，省略直接报错（退出码 `2`）。若 `--tools` 含有无效键（如 `agents,bogus`），脚手架会预先校验并原子性中止，**不修改磁盘上的任何文件**。
>
> **别名归一化与零污染**：传入 `--tools workbuddy` 自动归一化为官方共享文件 `CODEBUDDY.md`（`codebuddy`）；传入 `doubao`、`doubao-work`、`qwen-go`、`qwengo`、`qwenwork`、`kimi` 自动归一化为开放标准入口 `AGENTS.md`（`agents`），不捏造非官方文件名。

---

## 2. 自动探测与 `--tools current` / `--tools auto` 解析规则

`detect` 的自动探测逻辑与姊妹项目 `project-architect` 完全对齐，按四层优先级运行：

1. **显式覆盖环境变量（短路优先）**：`ACTIVE_AGENT`、`CURRENT_AGENT`、`AGENT_TOOL`（支持全部 15 个标准键与 7 个别名；设为 `none` 时显式返回空结果）。
2. **专用运行时环境变量**：自动识别国内外 15 类工具的活跃环境变量（如 `CLAUDE_CODE`、`CURSOR_AGENT`、`WINDSURF_AGENT`、`TRAE_AGENT`、`CODEBUDDY_AGENT`、`WORKBUDDY_AGENT`、`QODER_AGENT`、`QWEN_CODE`、`LINGMA_AGENT`、`COMATE_AGENT`、`IFLOW_CLI`、`KIMI_CODE`、`DOUBAO_WORK`、`QWEN_GO`、`QWENWORK_AGENT` 等，已过滤 `0`/`false`/`no`/`off`/`none` 假值）。
3. **终端与 IDE Askpass 标记**：识别 `TERMINAL_EMULATOR` / `TERM_PROGRAM` 与严格限定边界的 `VSCODE_GIT_ASKPASS_*`（覆盖 `cursor`、`windsurf`、`trae`、`qoder`、`codebuddy`、`workbuddy`、`lingma`、`comate`，避免 `/home/cursor/...` 等用户名误判）。
4. **锚定父进程名检测（Linux `/proc`）**：使用锚定正则精确识别父进程名（并区分 `qwen-code` -> `qwen` 与 `qwen-go` / `qwenwork` -> `agents`）。

只有在先运行只读 `detect` 并获得用户对探测范围的明确授权后，才可使用快捷参数：

- **`--tools current`**：仅展开为当前运行环境识别到的活跃 Agent 键。**绝不隐式加入 `AGENTS.md`**，`link` 与 `unlink` 对 `current` 的展开行为保持 100% 对称。
- **`--tools auto`**：展开为「活跃 Agent + 目录内已有 AI 工具磁盘痕迹」。当执行 `link --tools auto` 且工作区根目录已存在 `AGENTS.md` 文件时，会同时纳管更新 `AGENTS.md`；若目录原本没有 `AGENTS.md`，则不会平白新增它。

---

## 3. 隔离标记契约 (`WORKSPACE CONTEXT START/END`)

所有挂载写入均被严格限定在以下独立行边界标记内：

```markdown
<!-- WORKSPACE CONTEXT START -->
## 工作区导航（自动挂载）
开始任何非工程任务前，MUST 先阅读根目录 L0 路由 [CONTEXT.md](CONTEXT.md) 与进度状态 [STATUS.md](STATUS.md)，再按需加载当前活跃阶段的 `CONTEXT.md`。
<!-- WORKSPACE CONTEXT END -->
```

### 混合仓库共存规范 (Hybrid Repo Coexistence)
- **`workspace-architect`** 独占管理 `<!-- WORKSPACE CONTEXT START -->` ... `<!-- WORKSPACE CONTEXT END -->`。
- **`project-architect`** 独占管理 `<!-- RULES START -->` ... `<!-- RULES END -->`。
- 两者互不覆盖：在既有代码工程 + 专题文档/运营双轨共存的仓库中，同一份 `CLAUDE.md` 或 `AGENTS.md` 可安全保留用户自定义笔记、`<!-- RULES ... -->` 以及 `<!-- WORKSPACE CONTEXT ... -->`。

### 保护、自愈与安全卸载细节
- **标记外内容永久保留**：用户在工具文件顶部或尾部保留的工作习惯、词汇表或个人命令原封不动，追加写入自动折叠为最多一个空行。
- **损坏标记无损修复**：若标记缺失闭合、顺序颠倒或重复出现，重新运行 `link` 会在**保留标记外全部用户正文**的前提下归一化为单个完整受管块；`unlink` 对损坏标记只输出 `[WARN]` 并跳过，绝不盲删用户正文；`audit` 则报 `error`（退出码 `1`）。
- **`.cursor/rules/workspace-context.mdc` 与 `.qoder/rules/workspace-context.md` Frontmatter 强制契约**：若 Cursor `.mdc` 文件缺失 `alwaysApply: true`，或 Qoder `.qoder/rules/workspace-context.md` 缺失 `trigger: always_on`（审计同时兼容 `alwaysApply: true`），`link` 会自动补全或升级对应 Frontmatter 并保留用户额外元数据字段（如 `description:`）；`audit` 会严格校验，缺失或失效则报错（退出码 `1`）。
- **符号链接与空目录安全清理**：`unlink --tools "<子集>"` 若检测到移除标记块后只剩空内容（或仅剩 Cursor / Qoder 默认 Frontmatter），且原路径是工作区内符号链接，**仅删除符号链接本身**，绝不删除真实目标目录外的用户文件；删除普通文件后仅安全回收工作区内的空父目录，永不越界触碰工作区根目录。

---

## 4. 安全三步法

1. **先探测**：`python scripts/scaffold_workspace.py detect --dir <路径>`（只读）。
2. **先确认再预览**：向用户确认需要挂载的工具键（如 `agents,claude`），执行 `--dry-run` 查看精确到字节的变化（与实际写入后的 UTF-8 字节数完全一致）。
3. **正式写入与审计**：执行 `link --tools "<子集>" --strict`，随后运行 `audit --strict` 确保指针与 `CONTEXT.md` 一致。
