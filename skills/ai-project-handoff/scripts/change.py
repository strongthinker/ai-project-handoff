"""Markdown change tracking for AIWork projects."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sys

from project import load_state, write_atomic

REQ = r"R-[A-Z0-9-]+"
TASK = r"T-[A-Z0-9-]+"
OPS = ("ADDED", "MODIFIED", "REMOVED")
PLACEHOLDER = "待填写"
ZONE = timezone(timedelta(hours=8))


def fail(message):
    raise ValueError(message)


def read(path):
    return path.read_text(encoding="utf-8")


def save(path, value, *, create=False):
    write_atomic(path, value.encode("utf-8"), create=create)


def unique(items, key, value, source):
    if key in items:
        fail(f"{source}：重复编号 {key}")
    items[key] = value


@contextmanager
def workflow_lock(path):
    """Release the lock automatically if the CLI exits or is interrupted."""
    with path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            if not handle.read(1):
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def requirements(text, level, source, *, removed=False):
    marker = "#" * level
    blocks = list(re.finditer(rf"^{marker} ({REQ})[ \t]+([^\n]+)$", text, re.M))
    if len(blocks) != len(re.findall(rf"^{marker} (?!#)\S", text, re.M)):
        fail(f"{source}：使用 {marker} R-编号 标题")
    lead = text[:blocks[0].start()] if blocks else text
    if any(line.strip() and not line.startswith("# ") for line in lead.splitlines()):
        fail(f"{source}：发现不属于任何需求的文本")
    result = {}
    for index, match in enumerate(blocks):
        end = blocks[index + 1].start() if index + 1 < len(blocks) else len(text)
        body = text[match.end():end].strip()
        if PLACEHOLDER in match[2] + body or not body:
            fail(f"{source}：{match[1]} 有待填写内容")
        if not removed and not re.search(r"^- 验收：\S", body, re.M):
            fail(f"{source}：{match[1]} 缺少可验证的验收条件")
        unique(result, match[1], (match[2].strip(), body), source)
    return result


def delta(path):
    text = read(path)
    headings = list(re.finditer(r"^## ([^\n]+)$", text, re.M))
    if tuple(section[1] for section in headings) != OPS:
        fail("规格差异须按 ADDED、MODIFIED、REMOVED 分节")
    entries = {}
    for i, section in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        for key, value in requirements(text[section.end():end], 3, path.name, removed=section[1] == "REMOVED").items():
            unique(entries, key, (section[1], value), path.name)
    if not entries:
        fail("规格差异至少需要一项变更")
    return entries


def render(spec):
    pieces = ["# 现行规格"]
    pieces.extend(f"## {key} {title}\n\n{body}" for key, (title, body) in sorted(spec.items()))
    return "\n\n".join(pieces) + "\n"


def merge(current, baseline, changes):
    result = current.copy()
    for key, (op, value) in changes.items():
        if current.get(key) != baseline.get(key):
            fail(f"{key} 在本提案创建后已变化。审查冲突后重新建立该变更的基线")
        if op == "ADDED":
            if key in result:
                fail(f"{key} 已存在，使用 MODIFIED 或另选编号")
            result[key] = value
        elif key not in result:
            fail(f"{key} 不存在，不能 {op}")
        elif op == "MODIFIED":
            if result[key] == value:
                fail(f"{key} 的修改与现行规格相同")
            result[key] = value
        else:
            del result[key]
    return result


def checked_rows(path, pattern):
    result = {}
    for line in read(path).splitlines():
        if not line.startswith("- "):
            continue
        match = re.fullmatch(pattern, line)
        if not match:
            fail(f"{path.name}：格式错误 {line}")
        unique(result, match[2], match.groups(), path.name)
    return result


def check_artifacts(folder, entries, *, completed=False):
    proposal = read(folder / "提案.md")
    if any(not re.search(rf"^## {section}\n(?:\n)*[^\n#]", proposal, re.M) for section in ("目的与范围", "待澄清和决定")) or PLACEHOLDER in proposal:
        fail("提案需要填写目的、范围、澄清和决定，可注明无待澄清事项")
    plan = {}
    for line in read(folder / "方案.md").splitlines():
        if line.startswith("- "):
            match = re.fullmatch(rf"- ({REQ}) \| (.+)", line)
            if not match or not match[2].strip() or PLACEHOLDER in match[2]:
                fail(f"方案条目不完整：{line}")
            unique(plan, match[1], match[2], "方案")
    tasks = checked_rows(folder / "任务.md", rf"- \[([ xX])\] ({TASK}) \| ({REQ}) \| ([^|]+) \| ([^|]+) \| ([^|]+)")
    checks = checked_rows(folder / "验收.md", rf"- \[([ xX])\] ({REQ}) \| (.+)")
    task_requirements = {task[2] for task in tasks.values()}
    for label, keys in (("方案", set(plan)), ("任务", task_requirements), ("验收", set(checks))):
        if keys != entries.keys():
            fail(f"{label}与规格需求不一致。缺少 {sorted(entries.keys() - keys)}，多出 {sorted(keys - entries.keys())}")
    dependencies = {}
    for key, (mark, _, _, deps, action, evidence) in tasks.items():
        dependencies[key] = set() if deps.strip() == "-" else {dep.strip() for dep in deps.split(",")}
        if not dependencies[key] <= tasks.keys() or not action.strip() or PLACEHOLDER in action:
            fail(f"{key} 的任务内容或依赖编号有误")
        if mark.strip() and not all(tasks[dep][0].strip() for dep in dependencies[key]):
            fail(f"{key} 已完成，但仍有未完成的依赖")
        if completed or mark.strip():
            if not mark.strip() or not evidence.strip() or evidence.strip() == "-" or PLACEHOLDER in evidence:
                fail(f"{key} 尚缺完成证据")
    resolved = set()
    while resolved != tasks.keys():
        ready = {key for key, needs in dependencies.items() if needs <= resolved}
        if ready <= resolved:
            fail("任务依赖存在循环")
        resolved.update(ready)
    for key, (mark, _, evidence) in checks.items():
        if completed or mark.strip():
            if not mark.strip() or not evidence.strip() or evidence.strip() == "-" or PLACEHOLDER in evidence:
                fail(f"{key} 尚缺验收证据")
            if any(task[2] == key and not task[0].strip() for task in tasks.values()):
                fail(f"{key} 已验收，但对应任务尚未完成")


def project_dirs(project):
    load_state(project)
    for rel in ("规格", "变更", "变更/进行中", "变更/已归档"):
        path = project / rel
        if path.resolve() != path:
            fail(f"工作流目录不可指向另一位置：{path}")
        path.mkdir(exist_ok=True)
    return project / "规格", project / "变更/进行中", project / "变更/已归档"


def current_spec(specs, archived):
    baseline_path = specs / "基线.md"
    save(baseline_path, "# 初始规格\n", create=True)
    current = requirements(read(baseline_path), 2, baseline_path.name)
    records = [path for path in sorted(archived.iterdir()) if re.fullmatch(r"[0-9]{8}-.+", path.name) and path.is_dir()]
    for record in records:
        baseline = requirements(read(record / "基线.md"), 2, "变更基线")
        current = merge(current, baseline, delta(record / "增量规格.md"))
    return current, records


def create_change(folder, title, current):
    if folder.exists():
        fail(f"变更已存在：{folder}")
    folder.mkdir()
    files = {
        "提案.md": f"# {title}\n\n## 目的与范围\n\n{PLACEHOLDER}\n\n## 待澄清和决定\n\n{PLACEHOLDER}\n",
        "增量规格.md": f"# 增量规格\n\n## ADDED\n\n### R-001 {PLACEHOLDER}\n\n- 行为：{PLACEHOLDER}\n- 验收：{PLACEHOLDER}\n\n## MODIFIED\n\n## REMOVED\n",
        "方案.md": f"# 方案\n\n- R-001 | {PLACEHOLDER}\n",
        "任务.md": f"# 任务\n\n- [ ] T-001 | R-001 | - | {PLACEHOLDER} | -\n",
        "验收.md": "# 验收\n\n- [ ] R-001 | -\n",
        "基线.md": render(current),
    }
    for name, value in files.items():
        save(folder / name, value, create=True)


def version_name(args):
    if args.major < 0 or args.minor < 0:
        fail("版本号必须为非负整数")
    if not args.file.name or re.search(r'[<>:"/\\|?*\x00-\x1f]', args.file.name):
        fail("文件名不符合 Windows 文件命名规则")
    suffix = "".join(args.file.suffixes) if args.file.name.endswith((".tar.gz", ".tar.bz2", ".tar.xz")) else args.file.suffix
    stem = args.file.name[:-len(suffix)] if suffix else args.file.name
    stem = re.sub(r"_v\d+\.\d+_\d{8}_\d{6}$", "", stem)
    when = datetime.strptime(args.at, "%Y%m%d_%H%M%S") if args.at else datetime.now(ZONE)
    print(f"{stem}_v{args.major}.{args.minor}_{when.strftime('%Y%m%d_%H%M%S')}{suffix}")


def run(args):
    if args.command == "version-name":
        version_name(args)
        return
    project = args.project.resolve()
    specs, active, archived = project_dirs(project)
    with workflow_lock(project / "变更/.lock"):
        current, records = current_spec(specs, archived)
        if args.command == "setup":
            save(specs / "现行.md", render(current))
            print(specs / "现行.md")
            return
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.id):
            fail("变更编号使用小写字母、数字和连字符")
        prior = [p for p in records if p.name.split("-", 1)[1] == args.id]
        if prior:
            if args.command != "archive":
                fail(f"此编号已归档：{prior[0]}")
            save(specs / "现行.md", render(current))
            print(prior[0])
            return
        folder = active / args.id
        if folder.resolve() != folder:
            fail(f"变更目录不可指向另一位置：{folder}")
        if args.command == "new":
            create_change(folder, args.title, current)
            print(folder)
            return
        changes = delta(folder / "增量规格.md")
        baseline = requirements(read(folder / "基线.md"), 2, "变更基线")
        merged = merge(current, baseline, changes)
        check_artifacts(folder, changes, completed=args.command == "archive")
        if args.command == "validate":
            print(f"已通过结构、需求覆盖、任务依赖及规格基线检查：{args.id}")
            return
        if not args.approval.strip():
            fail("归档要求记录用户确认的范围和出处")
        receipt = {"approval": args.approval, "archived_at": datetime.now(ZONE).isoformat(timespec="seconds")}
        save(folder / "归档记录.json", json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
        sequence = int(records[-1].name.split("-", 1)[0]) + 1 if records else 1
        target = archived / f"{sequence:08d}-{args.id}"
        if target.exists():
            fail(f"归档目标已存在：{target}")
        folder.rename(target)
        save(specs / "现行.md", render(merged))
        print(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("setup", "new", "validate", "archive"):
        command = sub.add_parser(name)
        command.add_argument("--project", required=True, type=Path)
        if name != "setup":
            command.add_argument("--id", required=True)
        if name == "new":
            command.add_argument("--title", required=True)
        if name == "archive":
            command.add_argument("--approval", required=True)
    version = sub.add_parser("version-name")
    version.add_argument("--file", required=True, type=Path)
    version.add_argument("--major", type=int, default=0)
    version.add_argument("--minor", type=int, default=0)
    version.add_argument("--at")
    try:
        run(parser.parse_args())
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()

