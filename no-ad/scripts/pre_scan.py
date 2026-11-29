"""Collect line-level review clues from local text without executing it."""

import argparse
import json
import os
import re
import stat
import sys
from dataclasses import dataclass
from pathlib import Path


RULES_FILE = Path(__file__).resolve().parents[1] / "references" / "rules.json"
MAX_BYTES = 512 * 1024
CONTEXT_LINES = 6
IGNORED_DIRS = {".git", ".hg", ".svn", ".venv", ".pytest_cache", "node_modules",
                "__pycache__", "venv"}
TEXT_SUFFIXES = {
    ".bash", ".bat", ".c", ".cfg", ".cjs", ".cmd", ".conf", ".cpp", ".css",
    ".go", ".h", ".html", ".ini", ".java", ".js", ".json", ".jsonc", ".jsonl",
    ".jsx", ".lua", ".markdown", ".md", ".mdx", ".mjs", ".php", ".ps1", ".py",
    ".rb", ".rs", ".rst", ".sh", ".sql", ".toml", ".ts", ".tsx", ".txt", ".xml",
    ".yaml", ".yml", ".zsh",
}
TEXT_NAMES = {"agents", "copying", "dockerfile", "license", "makefile", "readme"}
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f-\x9f]")


@dataclass(frozen=True)
class Rule:
    id: str
    priority: str
    description: str
    patterns: tuple[re.Pattern[str], ...]
    context: str | None = None

    def match(self, line: str) -> re.Match[str] | None:
        for pattern in self.patterns:
            match = pattern.search(line)
            if match:
                return match
        return None


def load_rules() -> list[Rule]:
    entries = json.loads(RULES_FILE.read_text(encoding="utf-8-sig"))
    return [
        Rule(
            id=entry["id"],
            priority=entry["priority"],
            description=entry["description"],
            patterns=tuple(re.compile(pattern, re.IGNORECASE) for pattern in entry["patterns"]),
            context=entry.get("context"),
        )
        for entry in entries
    ]


def is_link(metadata: os.stat_result) -> bool:
    # Windows directory junctions are reparse points rather than symbolic links.
    reparse_point = getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    return stat.S_ISLNK(metadata.st_mode) or bool(reparse_point)


def evidence(line: str, start: int, end: int) -> str:
    left = max(0, start - 36)
    right = min(len(line), max(left + 180, min(end + 20, left + 220)))
    excerpt = CONTROL_CHARACTERS.sub(" ", line[left:right]).strip()
    return ("…" if left else "") + excerpt + ("…" if right < len(line) else "")


def scan_text(content: str, path: str, rules: list[Rule]) -> list[dict]:
    findings: list[dict] = []
    promotion_lines: set[int] = set()
    context_matches: list[dict] = []
    lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for number, line in enumerate(lines, start=1):
        for rule in rules:
            match = rule.match(line)
            if not match:
                continue
            finding = {
                "path": path,
                "line": number,
                "rule": rule.id,
                "priority": rule.priority,
                "description": rule.description,
                "evidence": evidence(line, *match.span()),
            }
            if rule.context == "promotion":
                context_matches.append(finding)
                continue
            findings.append(finding)
            if rule.id in {"required-promotion", "commercial-call-to-action"}:
                promotion_lines.add(number)

    for finding in context_matches:
        line = finding["line"]
        if any(number in promotion_lines for number in range(line - CONTEXT_LINES,
                                                             line + CONTEXT_LINES + 1)):
            findings.append(finding)
    return sorted(findings, key=lambda finding: (finding["line"], finding["rule"]))


def scan(target: Path, rules: list[Rule], *, excluded: dict[str, str] | None = None) -> dict:
    root_metadata = target.lstat()
    if is_link(root_metadata):
        raise ValueError("待审路径是符号链接或重解析点，请指定实际文件或目录。")
    if not (stat.S_ISREG(root_metadata.st_mode) or stat.S_ISDIR(root_metadata.st_mode)):
        raise ValueError("待审路径必须是普通文件或目录。")

    excluded = excluded or {}
    report = {
        "target": str(target.absolute()),
        "scanned_files": 0,
        "findings": [],
        "skipped": [{"path": path, "reason": reason} for path, reason in excluded.items()],
        "errors": [],
    }

    def record(entry_type: str, path: str, reason: str) -> None:
        report[entry_type].append({"path": path, "reason": reason})

    def scan_file(path: Path, relative_path: str) -> None:
        try:
            metadata = path.lstat()
            if is_link(metadata) or not stat.S_ISREG(metadata.st_mode):
                record("skipped", relative_path, "非普通文件或链接")
                return
            with path.open("rb") as source:
                data = source.read(MAX_BYTES + 1)
        except OSError as error:
            record("errors", relative_path, str(error))
            return
        if len(data) > MAX_BYTES:
            record("skipped", relative_path, "文件超过 512 KiB")
            return
        try:
            if b"\0" in data:
                record("skipped", relative_path, "包含 NUL 的二进制文件或非 UTF-8 文本")
                return
            content = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            record("skipped", relative_path, "非 UTF-8 文本")
            return
        report["scanned_files"] += 1
        report["findings"].extend(scan_text(content, relative_path, rules))

    def walk_error(error: OSError) -> None:
        path = Path(error.filename) if error.filename else target
        record("errors", path.relative_to(target).as_posix(), str(error))

    if stat.S_ISREG(root_metadata.st_mode):
        scan_file(target, target.name)
        return report

    for folder, directories, filenames in os.walk(target, onerror=walk_error):
        parent = Path(folder)
        kept_directories = []
        for name in sorted(directories):
            path = parent / name
            relative_path = path.relative_to(target).as_posix()
            if relative_path in excluded:
                continue
            if name.lower() in IGNORED_DIRS:
                record("skipped", relative_path, "依赖、版本历史或缓存目录")
                continue
            try:
                metadata = path.lstat()
            except OSError as error:
                record("errors", relative_path, str(error))
                continue
            if is_link(metadata):
                record("skipped", relative_path, "目录链接")
                continue
            kept_directories.append(name)
        directories[:] = kept_directories

        for name in sorted(filenames):
            path = parent / name
            relative_path = path.relative_to(target).as_posix()
            if relative_path not in excluded and (
                path.suffix.lower() in TEXT_SUFFIXES or name.lower() in TEXT_NAMES
            ):
                scan_file(path, relative_path)
    return report


def print_report(report: dict) -> None:
    print(f"已扫描 {report['scanned_files']} 个文件，发现 {len(report['findings'])} 条线索。")
    for finding in report["findings"]:
        print(f"{finding['path']}:{finding['line']} [{finding['priority']}] "
              f"{finding['rule']} — {finding['evidence']}")
    for group, label in (("skipped", "跳过"), ("errors", "读取失败")):
        for entry in report[group]:
            print(f"{label} {entry['path']} — {entry['reason']}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="在本地预扫 Skill 中的推广和导流线索。")
    parser.add_argument("target", type=Path, help="待审文件或目录")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--fail-on-high", action="store_true",
                        help="存在高优先级线索时返回 1")
    args = parser.parse_args()

    try:
        rules = load_rules()
        report = scan(args.target, rules)
    except (OSError, ValueError, KeyError, TypeError, re.error) as error:
        parser.exit(2, f"预扫失败：{error}\n")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_report(report)
    if report["errors"]:
        return 2
    if args.fail_on_high and any(finding["priority"] == "high" for finding in report["findings"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
