import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from datetime import datetime, timedelta, timezone

ROOT = Path(os.environ.get("AIWORK_ROOT", str(Path.home() / "aiwork"))).expanduser()
VAULT = os.environ.get("AIWORK_VAULT")
TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "README.template.md"
STATE = ".aiwork.json"
PROJECT_GUIDE = """# 项目入口

先读 [README.md](README.md) 的接续摘要，再核对任务文件与最近的改动。沿用本项目目录，将候选交付放在「中间」，只在用户确认结项或批准大版本发布后将验收件放入「输出」。每次实质修改更新 README 与对应 Obsidian 项目。子任务把结果交给维护 README 的主 agent。
"""

DIRECTORY_GUIDES = {
    "输入": "# 输入资料\n\n保留用户给定的原始文件。提取、转换和编辑产生的副本放在「中间」。原件位置变化时更新项目 README 的引用。\n",
    "中间": "# 中间工作\n\n这里保存候选件、验证结果和可复现脚本。按项目约定记录输入、执行方法和验证证据，版本快照使用 Versave 命名。正式发布由项目根说明管理。\n",
}
OUTPUT_GUIDE = """## 输出目录

「输出」只放用户明确批准范围内的正式交付文件。按 Versave 规则为每个系列从 v0.0 起编号。普通修改递增小版本，确认升大版本时小版本归零。发布前核对文件、版本和批准范围，在 README 中记录实际文件与确认出处。
"""


def install_rules(project):
    root = project / "AGENTS.md"
    write_atomic(root, PROJECT_GUIDE.encode("utf-8"), create=True)
    original = root.read_text(encoding="utf-8")
    if not re.search(r"(?m)^## 输出目录\s*$", original):
        write_atomic(root, (original.rstrip() + "\n\n" + OUTPUT_GUIDE).encode("utf-8"))
    for name, content in DIRECTORY_GUIDES.items():
        folder = project / name
        if folder.resolve() != folder:
            raise ValueError(f"Project folder leaves its parent: {folder}")
        folder.mkdir(exist_ok=True)
        write_atomic(folder / "AGENTS.md", content.encode("utf-8"), create=True)


def write_atomic(path, data, *, create=False):
    if path.is_symlink():
        raise ValueError(f"Refusing to write through a link: {path}")
    fd, name = tempfile.mkstemp(prefix=".aiwork-", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        if create:
            try:
                os.link(temp, path)
            except FileExistsError:
                return
        else:
            temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def folder_name(title, key):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", title).strip(" .-")[:55]
    return f"{name or '项目'}--{key}"


def load_state(project):
    state = json.loads((project / STATE).read_text(encoding="utf-8"))
    if not isinstance(state["note"], str) or state["note"] != Path(state["note"]).name or state["note"] in {"", ".", ".."}:
        raise ValueError("Invalid Obsidian project name in metadata.")
    return state


def note_folder(vault, name):
    parent = (vault / "30-项目").resolve()
    folder = (parent / name).resolve()
    if folder.parent != parent:
        raise ValueError(f"Obsidian project path leaves its parent: {folder}")
    return folder


def sync(project, vault, *, accept_mirror=False):
    state = load_state(project)
    source = project / "README.md"
    data = source.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    folder = note_folder(vault, state["note"])
    folder.mkdir(parents=True, exist_ok=True)
    index = folder / "项目.md"
    expected_index = f"# {state['title']}\n\n项目编号为 `{state['id']}`。\n\n[↗ 接续 README](README.md) · [↗ 工作区]({project.as_uri()})\n\n"
    if index.exists() and f"`{state['id']}`" not in index.read_text(encoding="utf-8"):
        raise ValueError(f"Obsidian project already belongs to a different ID: {index}")
    write_atomic(index, expected_index.encode("utf-8"), create=True)
    target = folder / "README.md"
    old_digest = hashlib.sha256(target.read_bytes()).hexdigest() if target.exists() else None
    if old_digest not in (None, digest, state.get("mirror_hash")) and not accept_mirror:
        raise ValueError(f"Obsidian README has independent edits. Reconcile before sync: {target}")
    if old_digest != digest:
        write_atomic(target, data)
    state["mirror_hash"] = digest
    write_atomic(project / STATE, (json.dumps(state, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"项目 README {source}\nObsidian README {target}")


def init(args):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", args.id):
        raise ValueError("Use a stable ID of 1–80 ASCII letters, digits, hyphens or underscores.")
    root = args.root.resolve()
    name = folder_name(args.title, args.id)
    if args.project:
        project = args.project.resolve()
    else:
        matches = [p for p in root.glob(f"*--{args.id}") if p.is_dir()]
        if len(matches) > 1:
            raise ValueError("Multiple projects have this ID. Specify --project.")
        project = (matches[0] if matches else root / name).resolve()
        if project.parent != root:
            raise ValueError("The default project must stay under the AIWork root.")
    project.mkdir(parents=True, exist_ok=True)
    state_file = project / STATE
    state = {"id": args.id, "title": args.title, "note": name}
    write_atomic(state_file, (json.dumps(state, ensure_ascii=False, indent=2) + "\n").encode("utf-8"), create=True)
    state = load_state(project)
    if state["id"] != args.id:
        raise ValueError(f"Project already belongs to {state['id']}: {project}")
    for label in ("输入", "中间", "输出"):
        folder = project / label
        if folder.resolve().parent != project:
            raise ValueError(f"Project folder leaves its parent: {folder}")
        folder.mkdir(exist_ok=True)
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M UTC+8")
    values = {
        "TITLE": state["title"], "KEY": state["id"], "SOURCE": args.source, "DATE": now,
        "PROGRESS": "已建档，等待首项工作", "NEXT": args.next,
        "REQUIREMENTS": args.requirements, "METHOD": args.method, "DELIVERABLE": args.deliverable,
        "PROJECT_URI": project.as_uri(), "INPUT_URI": (project / "输入").as_uri(),
        "WORK_URI": (project / "中间").as_uri(), "OUTPUT_URI": (project / "输出").as_uri(),
        "NOTE_URI": (note_folder(args.vault, state["note"]) / "项目.md").as_uri(),
    }
    template = TEMPLATE.read_text(encoding="utf-8")
    markdown = re.sub(r"\{\{([A-Z_]+)\}\}", lambda match: values[match[1]], template)
    write_atomic(project / "README.md", markdown.encode("utf-8"), create=True)
    install_rules(project)
    sync(project, args.vault)


def main():
    parser = argparse.ArgumentParser(description="Initialize or sync an AIWork Markdown project.")
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("init")
    start.add_argument("--id", required=True)
    start.add_argument("--title", required=True)
    start.add_argument("--root", type=Path, default=ROOT)
    start.add_argument("--project", type=Path)
    for name in ("source", "requirements", "method", "deliverable", "next"):
        start.add_argument(f"--{name}", required=True)
    rules = commands.add_parser("rules")
    rules.add_argument("--project", type=Path, required=True)
    update = commands.add_parser("sync")
    update.add_argument("--project", type=Path, required=True)
    update.add_argument("--accept-mirror", action="store_true")
    for command in (start, update):
        command.add_argument("--vault", type=Path, default=VAULT, required=not VAULT)
    args = parser.parse_args()
    try:
        if args.command == "init":
            init(args)
        elif args.command == "rules":
            project = args.project.resolve()
            load_state(project)
            install_rules(project)
            print(f"已核对目录规则 {project}")
        else:
            sync(args.project.resolve(), args.vault, accept_mirror=args.accept_mirror)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()

