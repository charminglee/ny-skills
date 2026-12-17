# -*- coding: utf-8 -*-
# =================================================
#
#   Author: Nuoyan <https://github.com/charminglee>
#   Email : 1279735247@qq.com
#   Date  : 2026-12-17
#
# =================================================


"""检查 Rust 测试文件位置和模块注册，支持命令行及 Codex 编辑后事件。"""


import argparse
import glob
import json
import re
import sys
import tomllib
from pathlib import Path


TEST_NAME = re.compile(r"tests?|test_.*|.*_tests?")
PATCH_PATH = re.compile(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$", re.M)
TOKEN = re.compile(
    r'//[^\n]*|/\*|'
    r'(?P<path>#\s*\[\s*path\s*=\s*"(?:(?:\\.|[^"\\])*)"\s*\])|'
    r'(?:b|c)?r(?P<hashes>#{0,255})".*?"(?P=hashes)|'
    r'"(?:\\.|[^"\\])*"|'
    r"'(?:\\.|[^'\\\n])'",
    re.S,
)
BLOCK = re.compile(r"/\*|\*/")
TEST_ATTR = re.compile(r"#\s*\[\s*(?:\w+\s*::\s*)*test\s*(?:\(|\])")
MODULE = re.compile(
    r"(?P<attrs>(?:#\s*\[[^\]]*\]\s*)*)"
    r"(?:pub(?:\s*\([^)]*\))?\s+)?\bmod\s+(?P<name>\w+)\s*(?P<end>[;{])"
)
TEST_CFG = re.compile(r"#\s*\[\s*cfg\s*\(\s*test\s*\)\s*\]")
PATH_ATTR = re.compile(r'#\s*\[\s*path\s*=\s*"([^"]+)"\s*\]')


def rust_code(source):
    """
    跳过注释、字符串和字符字面量，保留模块路径及原始行号。
    """
    chunks = []
    pos = 0
    while match := TOKEN.search(source, pos):
        chunks.append(source[pos:match.start()])
        pos = match.end()
        if match['path']:
            chunks.append(match[0])
            continue

        # Rust 块注释允许嵌套。
        if match[0] == "/*":
            depth = 1
            for marker in BLOCK.finditer(source, pos):
                depth += 1 if marker[0] == "/*" else -1
                if not depth:
                    pos = marker.end()
                    break
            else:
                pos = len(source)
        chunks.append(" " + "\n" * source.count("\n", match.start(), pos))
    chunks.append(source[pos:])
    return "".join(chunks)


def check_file(file, tests, registered):
    """
    检查业务文件中的测试声明，记录指向指定测试目录的模块。
    """
    in_tests = file.is_relative_to(tests)
    code = rust_code(file.read_text(encoding="utf-8-sig"))
    if not in_tests:
        local = file.relative_to(tests.parent) if file.is_relative_to(tests.parent) else Path(file.name)
        if TEST_NAME.fullmatch(file.stem) or {"test", "tests"}.intersection(local.parts[:-1]):
            yield f"{file}：零散测试文件应移到 src/tests/"
        for attr in TEST_ATTR.finditer(code):
            line = code.count("\n", 0, attr.start()) + 1
            yield f"{file}:{line}：测试函数应移到 src/tests/"

    for module in MODULE.finditer(code):
        name = module['name']
        attrs = module['attrs']
        test_only = TEST_CFG.search(attrs)
        path = PATH_ATTR.search(attrs)
        if not in_tests and not test_only:
            if TEST_NAME.fullmatch(name) or (path and "tests" in Path(path[1]).parts):
                yield f"{file}：测试模块 {name} 缺少 #[cfg(test)]"
            continue
        if module['end'] == "{":
            if not in_tests:
                yield f"{file}：禁止内联测试模块 {name}"
            continue

        # 显式路径相对声明文件，常规模块按 Rust 文件布局查找。
        if path:
            target = file.parent / path[1]
        else:
            base = file.parent
            if file.name not in ("main.rs", "lib.rs", "mod.rs"):
                base = file.with_suffix("")
            target = base / f"{name}.rs"
            if not target.is_file():
                target = base / name / "mod.rs"
        target = target.resolve()
        if target.is_relative_to(tests) and target.is_file():
            registered.add(target)
        else:
            yield f"{file}：测试模块 {name} 应指向 src/tests/ 内的文件"


def check_package(root):
    """
    汇总同一包内的测试声明，检查未注册的测试文件和自定义入口。
    """
    src = root / "src"
    tests = src / "tests"
    files = set(src.rglob("*.rs"))
    manifest = root / "Cargo.toml"
    if not manifest.is_file() and not src.is_dir():
        files.update(root.glob("*.rs"))
    if manifest.is_file():
        data = tomllib.loads(manifest.read_text(encoding="utf-8-sig"))
        for target in [data.get('lib', {}), *data.get('bin', [])]:
            if 'path' in target:
                files.add((root / target['path']).resolve())
        build = data.get('package', {}).get('build', "build.rs")
        if isinstance(build, str):
            files.add(root / build)

    registered = set()
    for file in sorted(files):
        if not file.is_file():
            continue
        yield from check_file(file, tests, registered)
    for file in sorted(files - registered):
        if file.is_relative_to(tests):
            yield f"{file}：测试文件未注册到模块树"


def workspace_packages(root):
    """
    读取显式工作区成员及排除列表，普通源码目录无需 Cargo 清单。
    """
    manifest = root / "Cargo.toml"
    if not manifest.is_file():
        return {root}
    data = tomllib.loads(manifest.read_text(encoding="utf-8-sig"))
    workspace = data.get('workspace', {})
    packages = {root} if 'package' in data else set()
    for pattern in workspace.get('members', []):
        for name in glob.iglob(pattern, root_dir=root, recursive=True):
            member = root / name
            if (member / "Cargo.toml").is_file():
                packages.add(member.resolve())
    for pattern in workspace.get('exclude', []):
        for name in glob.iglob(pattern, root_dir=root, recursive=True):
            packages.discard((root / name).resolve())
    return packages


def check_paths(paths):
    """
    按源码根目录去重，单独的 Rust 文件只做文件级检查。
    """
    packages = set()
    for path in paths:
        if path.is_dir():
            packages.update(workspace_packages(path.parent if path.name == "src" else path))
        elif path.name == "Cargo.toml":
            packages.update(workspace_packages(path.parent))
        elif path.suffix == ".rs":
            # 优先定位所属源码目录，编辑文件时无需重新扫描整个工作区。
            for parent in path.parents:
                if parent.name == "src":
                    packages.add(parent.parent)
                    break
                if (parent / "Cargo.toml").is_file():
                    if path.relative_to(parent).parts[0] in ("tests", "benches", "examples"):
                        break
                    if path.is_file() and path.name != "build.rs":
                        yield from check_file(path, parent / "src/tests", set())
                    else:
                        packages.add(parent)
                    break
            else:
                if path.is_file() and "tests" not in path.parts:
                    yield from check_file(path, path.parent / "tests", set())
    for package in sorted(packages):
        yield from check_package(package)


def edited_files(event):
    """
    提取本次编辑涉及的源码和清单，跳过临时文件与构建产物。
    """
    if event.get('hook_event_name') != "PostToolUse":
        return
    if event.get('tool_name') not in ("apply_patch", "Edit", "Write"):
        return
    cwd = Path(event.get('cwd') or Path.cwd()).resolve()
    tool = event.get('tool_input') or {}
    paths = PATCH_PATH.findall(tool.get('command', ""))
    if tool.get('file_path'):
        paths.append(tool['file_path'])
    for name in paths:
        file = (cwd / name.strip()).resolve()
        if file.suffix != ".rs" and file.name != "Cargo.toml":
            continue
        if file.is_relative_to(cwd) and {".tmp", "target"}.intersection(file.relative_to(cwd).parts[:-1]):
            continue
        if file.is_relative_to(cwd / "build"):
            continue
        yield file


def main():
    """
    命令行用退出码报告违规，Hook 模式只向 Codex 返回必要的诊断。
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hook", action="store_true", help="读取 Codex 的 PostToolUse 事件")
    parser.add_argument("path", nargs="?", type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        if args.hook:
            paths = set(edited_files(json.load(sys.stdin.buffer)))
        else:
            paths = {args.path.resolve(strict=True)}
        errors = sorted(set(check_paths(paths)))
    except (OSError, ValueError) as exc:
        errors = [f"测试目录检查未完成，{exc}"]

    if args.hook:
        if errors:
            message = "Rust 测试目录检查反馈\n" + "\n".join(errors)
            if len(message) > 3500:
                message = message[:3500] + "\n其余信息已省略，请单独运行检查器。"
            output = {'hookEventName': "PostToolUse", 'additionalContext': message}
            print(json.dumps({'hookSpecificOutput': output}))
        return 0
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("测试目录检查通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
