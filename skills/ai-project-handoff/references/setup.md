# 建档、同步与跨客户端接续

## 命令

使用 Python 3.10 或以上，无第三方依赖。打开此技能目录后执行以下命令，把占位值换成实际内容。新项目优先使用客户端提供的稳定对话 ID，手工生成 ID 时也要在后续对话中继续使用。先设置 AIWORK_VAULT 或在每次建档与同步命令里提供 --vault。工作区默认是用户目录下的 aiwork，也可用 AIWORK_ROOT 或 --root 指定。

~~~powershell
python scripts/project.py init --vault "Obsidian 库路径" --id "实际对话ID" --title "项目简名" --source "原对话地址" --requirements "用户要求与验收条件" --method "本次工作方法与原则" --deliverable "预期交付" --next "明确下一步"
python scripts/project.py sync --vault "Obsidian 库路径" --project "项目完整路径"
~~~

`init` 可用 `--project` 接入用户指定的项目路径。两条命令均可用 `--vault` 覆盖 Obsidian 库根目录，`init` 可用 `--root` 覆盖 AIWork 根目录。相同 ID 重试会定位原项目并保留已写内容。变更已用 README 记录后再执行 `sync`。镜像保护触发时，比较双方变更并在主 README 合并。确认镜像现有内容已被保留后，才用 `sync --accept-mirror` 重建镜像。

初始化会生成目录级说明。旧项目补齐、复杂需求追踪、增量归档和 Versave 格式见 [↗ 详细工作流](workflow.md)。

## 跨 AI

- 支持 `SKILL.md` 的客户端可加载整个技能目录。支持 `AGENTS.md` 的客户端从 AIWork 根目录读取建档要求，从项目内的 `AGENTS.md` 找到 README。
- 客户端采用其他说明文件时，把 AIWork 根目录的 `AGENTS.md` 内容提供给其项目说明或自定义指令。使用只支持附件的客户端时，把本技能和项目 README 提供给它，并给出能读写项目的文件连接。仅有 Markdown 读取能力时也可理解并交接。
- 本流程适用于资料查询、文档和代码。代码项目可继续使用原仓库的构建环境，AIWork 保存接续记录及交付材料。

## 参考

- 项目入口采用 [↗ AGENTS.md](https://github.com/agentsmd/agents.md) 的通用 Markdown 约定。
- 把用户要求、方法和验收分节组织，借鉴 [↗ GitHub Spec Kit](https://github.com/github/spec-kit) 的规格、计划与任务分工。
- 用可独立阅读的变更记录保留修改与发布过程，借鉴 [↗ OpenSpec](https://github.com/Fission-AI/OpenSpec/blob/main/docs/editing-changes.md)。

