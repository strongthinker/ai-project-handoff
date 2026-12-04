# AIWork · 跨 AI 项目接续

用一个项目目录和持续维护的 README，让不同 AI 读取同一份要求、决策、文件位置和验证结果，继续上一位 AI 的工作。

## 包含的能力

- 每个新主对话建档。明确指定现有项目根目录时，创建或复用项目内的 ai/。后续对话和子任务沿用该目录。
- 分开管理「输入」「中间」「输出」，使用目录级 AGENTS.md。
- 将项目 README 单向同步到 Obsidian 的「70-工作流 / AI对话项目总结」，保护镜像上的独立编辑。「30-项目」用于用户实际项目。
- 按稳定 ID 查找历史对话归档，继续已有项目记录。
- 复杂变更可维护需求、计划、任务依赖和验收证据，校验后按确认范围归档增量规格。
- 使用 Versave 命名，文件系列从 v0.0 起，版本和时间可排序。正式文件按用户确认范围发布。

## 安装与接入

1. 克隆仓库。支持技能目录的客户端可把 `skills/ai-project-handoff` 整个目录放到客户端的技能位置。
2. 其他有本地文件访问能力的 AI 可直接读取 [SKILL.md](skills/ai-project-handoff/SKILL.md)，并在项目指令中要求它开工前使用该工作流。
3. 本地脚本使用 Python 3.10 或更高版本，无第三方依赖。用 `--vault` 指定 Obsidian 库，用 `--root` 指定工作区。也可分别设置 `AIWORK_VAULT` 和 `AIWORK_ROOT`。

[建档与同步](skills/ai-project-handoff/references/setup.md) · [目录规则、增量归档与版本命名](skills/ai-project-handoff/references/workflow.md) · [README 模板](skills/ai-project-handoff/assets/README.template.md)

需要调整 Obsidian 库内的归档位置时，设置 AIWORK_NOTE_DIR。已有镜像仍可指定旧位置。
