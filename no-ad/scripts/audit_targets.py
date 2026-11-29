"""Resolve review targets and group the existing scanner's clues by Skill."""

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from urllib.error import URLError
from urllib.parse import urlsplit

from github_snapshot import snapshot_from_api
from pre_scan import IGNORED_DIRS, Rule, is_link, load_rules, scan


ENTRY = "SKILL.md"
PLAIN_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]*")
GITHUB_PATH = re.compile(r"/([a-zA-Z0-9-]+)/([a-zA-Z0-9_.-]+)/?")


def github_url(value: str) -> str:
    url = urlsplit(value)
    match = GITHUB_PATH.fullmatch(url.path)
    if url.scheme != "https" or url.netloc.lower() != "github.com" or not match:
        raise ValueError("请使用 GitHub 仓库首页的 HTTPS 地址，例如 https://github.com/owner/repo。")
    owner, repo = match.groups()
    repo = repo.removesuffix(".git")
    if not repo or repo in {".", ".."}:
        raise ValueError("GitHub 仓库名无效。")
    return f"https://github.com/{owner}/{repo}"


def git(args: list[str], cwd: Path, env: dict[str, str]) -> bytes:
    result = subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, timeout=90, check=False
    )
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip().splitlines()
        raise ValueError(f"Git {args[0]} 失败。{' '.join(detail[-3:])}")
    return result.stdout


def clone_repository(url: str) -> tuple[Path, str, dict[str, str]]:
    """Keep a source snapshot in the OS temporary directory for Agent review."""
    stage = Path(tempfile.mkdtemp(prefix="no-ad-repo-")).resolve()
    checkout = stage / "source"
    hooks = stage / "hooks"
    try:
        hooks.mkdir()
        fetch_env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never",
                     "GIT_ALLOW_PROTOCOL": "https", "GIT_TEMPLATE_DIR": str(hooks)}
        for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"):
            fetch_env.pop(name, None)
        git(["clone", "--quiet", "--depth=1", "--no-checkout", "--no-recurse-submodules",
             "--config", f"core.hooksPath={hooks}", "--", f"{url}.git", str(checkout)],
            stage, fetch_env)

        # The checkout ignores user/system filters and never starts repository hooks or submodules.
        read_env = {name: value for name, value in fetch_env.items()
                    if not name.startswith(("GIT_CONFIG", "GIT_ATTR"))}
        read_env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                        GIT_ATTR_NOSYSTEM="1")
        commit = git(["rev-parse", "HEAD"], checkout, read_env).decode("ascii").strip()
        tree = git(["ls-tree", "-rz", "--full-tree", commit], checkout, read_env)
        excluded = {}
        for record in tree.split(b"\0"):
            if not record:
                continue
            metadata, path = record.split(b"\t", 1)
            mode = metadata.split()[0]
            if mode == b"120000":
                excluded[os.fsdecode(path)] = "仓库符号链接"
            elif mode == b"160000":
                excluded[os.fsdecode(path)] = "Git 子模块"
        git(["-c", f"core.hooksPath={hooks}", "-c", "core.symlinks=false",
             "-c", "core.autocrlf=false", "checkout", "--quiet", "--detach", commit],
            checkout, read_env)
        return checkout, commit, excluded
    except (OSError, ValueError, subprocess.TimeoutExpired):
        shutil.rmtree(stage, ignore_errors=True)
        raise


def fetch_repository(url: str) -> tuple[Path, str, dict[str, str], str]:
    try:
        checkout, commit, excluded = clone_repository(url)
        return checkout, commit, excluded, "git"
    except (OSError, ValueError, subprocess.TimeoutExpired) as git_error:
        stage = Path(tempfile.mkdtemp(prefix="no-ad-repo-")).resolve()
        checkout = stage / "source"
        try:
            commit, excluded = snapshot_from_api(url, checkout)
            return checkout, commit, excluded, "github-api-text"
        except (URLError, OSError, ValueError, KeyError) as api_error:
            shutil.rmtree(stage, ignore_errors=True)
            raise ValueError(f"GitHub 源码读取失败。{git_error}。GitHub API：{api_error}") from api_error


def find_entries(root: Path, excluded: dict[str, str] | None = None):
    excluded = excluded or {}
    for folder, directories, filenames in os.walk(root):
        base = Path(folder)
        directories[:] = [
            name for name in sorted(directories)
            if name.lower() not in IGNORED_DIRS
            and (base / name).relative_to(root).as_posix() not in excluded
            and not is_link((base / name).lstat())
        ]
        entry = base / ENTRY
        if ENTRY in filenames and entry.relative_to(root).as_posix() not in excluded:
            metadata = entry.lstat()
            if stat.S_ISREG(metadata.st_mode) and not is_link(metadata):
                yield entry


def skill_name(entry: Path) -> str:
    with entry.open("rb") as source:
        header = source.read(8192).decode("utf-8-sig", errors="replace").splitlines()
    if header and header[0].strip() == "---":
        for line in header[1:]:
            if line.strip() == "---":
                break
            if line.startswith("name:"):
                value = line.partition(":")[2].split(" #", 1)[0].strip().strip("'\"")
                if PLAIN_NAME.fullmatch(value):
                    return value
    return entry.parent.name


def name_matches(name: str, project: Path) -> list[Path]:
    git_root = next((path for path in (project, *project.parents) if (path / ".git").exists()),
                    project)
    roots = [path / ".agents" / "skills" for path in (project, *project.parents)
             if path == git_root or git_root in path.parents]
    home = Path.home()
    codex_home = Path(os.environ.get("CODEX_HOME") or home / ".codex").expanduser()
    roots.extend((home / ".agents" / "skills", codex_home / "skills"))

    matches = set()
    for root in dict.fromkeys(path.resolve() for path in roots if path.is_dir()):
        entries = list(find_entries(root))
        for child in root.iterdir():
            if is_link(child.lstat()) and child.is_dir():
                entry = child.resolve() / ENTRY
                if entry.is_file() and not is_link(entry.lstat()):
                    entries.append(entry)
        for entry in entries:
            if name.casefold() in {skill_name(entry).casefold(), entry.parent.name.casefold()}:
                matches.add(entry.resolve().parent)
    return sorted(matches)


def local_target(value: str, project: Path) -> Path:
    path = project / Path(value).expanduser()
    if path.exists():
        resolved = path.resolve(strict=True)
        return resolved.parent if resolved.name == ENTRY and resolved.is_file() else resolved
    if not PLAIN_NAME.fullmatch(value):
        raise ValueError(f"找不到本地路径：{path}")
    matches = name_matches(value, project)
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise ValueError("有多个同名 Skill，请按路径指定：\n" + "\n".join(map(str, matches)))
    raise ValueError(f"找不到名为 {value} 的 Skill，请使用技能目录或 SKILL.md 的路径。")


def group_report(target: Path, report: dict, excluded: dict[str, str] | None) -> dict:
    sections = {}
    shared = {key: [] for key in ("findings", "skipped", "errors")}
    if target.is_dir():
        for entry in find_entries(target, excluded):
            path = PurePosixPath(entry.relative_to(target).as_posix())
            sections[path.parent] = {
                "name": skill_name(entry), "entry": path.as_posix(),
                "findings": [], "skipped": [], "errors": [],
            }
    for key in shared:
        for item in report.pop(key):
            path = PurePosixPath(item["path"])
            owner = next((sections[parent] for parent in path.parents if parent in sections),
                         shared)
            owner[key].append(item)
    return {**report, "skills": list(sections.values()), "shared": shared}


def review_target(value: str, project: Path, rules: list[Rule]) -> dict:
    result = {"request": value}
    excluded = None
    try:
        if "://" in value:
            source = github_url(value)
            result["source"] = source
            path, commit, excluded, method = fetch_repository(source)
            result["commit"] = commit
            result["snapshot"] = method
        else:
            path = local_target(value, project)
        result["target"] = str(path)
        result.update(group_report(path, scan(path, rules, excluded=excluded), excluded))
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        result["error"] = str(error)
    return result


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="按名称、路径或 GitHub 仓库地址预扫 Skill。")
    parser.add_argument("--project", type=Path, default=Path.cwd(),
                        help="用于匹配本机 Skill 和相对路径的项目目录")
    parser.add_argument("targets", nargs="+", help="一个或多个 Skill 名称、路径或 GitHub 仓库地址")
    args = parser.parse_args()
    project = args.project.resolve()
    if not project.is_dir():
        parser.error("项目目录不存在。")
    rules = load_rules()
    reports = [review_target(value, project, rules) for value in args.targets]
    print(json.dumps({"reports": reports}, ensure_ascii=False, indent=2))
    incomplete = any(
        "error" in report or any(section["errors"] for section in (*report["skills"], report["shared"]))
        for report in reports
    )
    return 2 if incomplete else 0


if __name__ == "__main__":
    raise SystemExit(main())
