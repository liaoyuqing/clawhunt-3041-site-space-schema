"""仓库卫生扫描：按交付红线逐项计数，命中即非零退出。"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCAN_SUFFIXES = {".py", ".md", ".toml", ".ini", ".txt", ".csv", ".sql", ".log", ".json", ".yml", ".yaml", ".cfg"}
SKIP_DIRS = {".git", "var", "__pycache__", ".pytest_cache", ".mypy_cache", ".venv"}

# 关键字拆开拼接，避免扫描脚本自身命中
FORBIDDEN = [
    ("key-prefix-1", "cp" + "h_"),
    ("key-prefix-2", "gh" + "o_"),
    ("key-prefix-3", "gh" + "p_"),
    ("bearer-header", "Authorization" + ": Bearer"),
    ("loopback-hostname", "local" + "host"),
    ("loopback-ip", "127" + ".0.0.1"),
    ("stub-word", "place" + "holder"),
    ("dummy-word", "xx" + "x"),
    ("todo-marker", "TO" + "DO"),
    ("reserved-field-word", "占" + "位"),
]
PATTERNS = [
    ("long-hex-sha", re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{40}(?![0-9a-fA-F])")),
    ("bare-ip", re.compile(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")),
]


def iter_files() -> list[Path]:
    files: list[Path] = []
    for path in sorted(REPO_ROOT.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in SCAN_SUFFIXES:
            continue
        files.append(path)
    return files


def mask(text: str) -> str:
    if len(text) <= 4:
        return "*" * len(text)
    return text[:2] + "***" + text[-2:]


def main() -> int:
    files = iter_files()
    print("SCAN files=" + str(len(files)))
    total_hits = 0
    for label, needle in FORBIDDEN:
        hits = 0
        for path in files:
            text = path.read_text(encoding="utf-8", errors="replace")
            for number, line in enumerate(text.splitlines(), start=1):
                if needle in line:
                    hits += 1
                    total_hits += 1
                    print("HIT " + label + " " + str(path.relative_to(REPO_ROOT)) + ":" + str(number) + " " + mask(needle))
        print("COUNT " + label + "=" + str(hits))
    for label, pattern in PATTERNS:
        hits = 0
        for path in files:
            text = path.read_text(encoding="utf-8", errors="replace")
            for number, line in enumerate(text.splitlines(), start=1):
                match = pattern.search(line)
                if match:
                    hits += 1
                    total_hits += 1
                    print("HIT " + label + " " + str(path.relative_to(REPO_ROOT)) + ":" + str(number) + " " + mask(match.group(0)))
        print("COUNT " + label + "=" + str(hits))
    if total_hits:
        print("HYGIENE EXIT=1 hits=" + str(total_hits))
        return 1
    print("HYGIENE EXIT=0 hits=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())