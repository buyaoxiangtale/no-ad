"""Read a GitHub source snapshot when git transport is unavailable."""

import base64
import json
import ntpath
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.error import URLError
from urllib.request import Request, urlopen

from pre_scan import IGNORED_DIRS, MAX_BYTES, TEXT_NAMES, TEXT_SUFFIXES


WINDOWS_RESERVED = getattr(ntpath, "isreserved", lambda name: PureWindowsPath(name).is_reserved())


def credential() -> str:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        return token
    try:
        result = subprocess.run(
            ["git", "credential", "fill"], input=b"protocol=https\nhost=github.com\n\n",
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
            capture_output=True, timeout=8, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if result.returncode == 0:
        for line in result.stdout.splitlines():
            if line.startswith(b"password="):
                return line.partition(b"=")[2].decode("utf-8")
    return ""


def request_json(path: str, token: str):
    request = Request(
        f"https://api.github.com{path}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "no-ad-skill"},
    )
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def snapshot_from_api(url: str, checkout: Path) -> tuple[str, dict[str, str]]:
    token = credential()
    repo = f"/repos/{url.removeprefix('https://github.com/')}"
    commits = request_json(f"{repo}/commits?per_page=1", token)
    if not commits:
        raise ValueError("GitHub 仓库没有可审查的提交。")
    commit = commits[0]["sha"]
    tree_id = commits[0]["commit"]["tree"]["sha"]
    tree = request_json(f"{repo}/git/trees/{tree_id}?recursive=1", token)
    if tree["truncated"]:
        raise ValueError("GitHub API 返回的仓库文件清单不完整。")

    files = []
    excluded = {}
    for entry in tree["tree"]:
        if entry["type"] == "tree":
            continue
        raw_path = entry["path"]
        path = PurePosixPath(raw_path)
        if (path.is_absolute() or not path.parts or any(character in raw_path for character in '\\:<>"|?*')
                or any(part in {".", ".."} or part.rstrip(" .") != part
                       or part.lower() in {".git", ".hg", ".svn"}
                       or WINDOWS_RESERVED(part) for part in path.parts)):
            excluded[raw_path] = "文件路径无法安全暂存"
            continue
        if entry["mode"] in {"120000", "160000"}:
            excluded[raw_path] = "仓库符号链接" if entry["mode"] == "120000" else "Git 子模块"
            continue
        ignored = next((index for index, part in enumerate(path.parts[:-1])
                        if part.lower() in IGNORED_DIRS), None)
        if ignored is not None:
            excluded[PurePosixPath(*path.parts[:ignored + 1]).as_posix()] = "依赖或缓存目录"
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name.lower() not in TEXT_NAMES:
            continue
        if entry["size"] > MAX_BYTES:
            excluded[raw_path] = "文件超过 512 KiB"
            continue
        files.append((path, entry["sha"]))

    def fetch(item: tuple[PurePosixPath, str]) -> tuple[str, str] | None:
        relative, blob_id = item
        try:
            blob = request_json(f"{repo}/git/blobs/{blob_id}", token)
            if blob["encoding"] != "base64":
                raise ValueError("GitHub API 返回的文件编码未知。")
            destination = checkout.joinpath(*relative.parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as target:
                target.write(base64.b64decode(blob["content"]))
        except (URLError, OSError, ValueError) as error:
            return relative.as_posix(), f"GitHub API 文件下载失败：{error}"
        return None

    checkout.mkdir()
    with ThreadPoolExecutor(max_workers=6) as pool:
        excluded.update(error for error in pool.map(fetch, files) if error)
    return commit, excluded
