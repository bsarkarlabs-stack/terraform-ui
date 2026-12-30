"""Component guardrail (GRD-1, T-SI-20). Find a queue, cache, search service or second AI provider."""

from __future__ import annotations

import ast
import io
import os
import re
import tokenize
from pathlib import Path

_SKIP_DIRS = {
    "node_modules",
    ".venv",
    ".git",
    ".claude",
    "__pycache__",
    ".next",
    "work",
    "work-e2e",
    "docs",
    "provider_schema",
}
_SKIP_FILES = {"guardrails.py", "test_stage_i_guardrail.py"}
_SCAN_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".json", ".yml", ".yaml", ".toml", ".txt"}
_JS_SUFFIXES = {".ts", ".tsx", ".js"}
_HASH_COMMENT_SUFFIXES = {".yml", ".yaml", ".toml"}

_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("message-queue", re.compile(r"\b(rabbitmq|kafka|amazon.?sqs|celery)\b", re.I)),
    ("cache", re.compile(r"\b(redis|memcached|elasticache)\b", re.I)),
    ("search", re.compile(r"\b(elasticsearch|opensearch|algolia|meilisearch)\b", re.I)),
    ("second-ai-provider", re.compile(r"\b(openai|anthropic|gemini|cohere)\b", re.I)),
)


def _blank_span(lines: list[str], start: tuple[int, int], end: tuple[int, int]) -> None:
    start_line, start_col = start
    end_line, end_col = end
    if start_line < 1 or end_line < 1 or start_line > len(lines) or end_line > len(lines):
        return
    if start_line == end_line:
        line = lines[start_line - 1]
        lines[start_line - 1] = line[:start_col] + (" " * max(0, end_col - start_col)) + line[end_col:]
        return
    first = lines[start_line - 1]
    lines[start_line - 1] = first[:start_col] + (" " * max(0, len(first) - start_col))
    for line_no in range(start_line + 1, end_line):
        lines[line_no - 1] = " " * len(lines[line_no - 1])
    last = lines[end_line - 1]
    lines[end_line - 1] = (" " * min(end_col, len(last))) + last[end_col:]


def _python_docstring_starts(text: str) -> set[tuple[int, int]]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return set()
    starts: set[tuple[int, int]] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not node.body:
            continue
        first = node.body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            starts.add((first.value.lineno, first.value.col_offset))
    return starts


def _strip_python_comments_and_docstrings(text: str) -> str:
    lines = text.splitlines()
    docstring_starts = _python_docstring_starts(text)
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except tokenize.TokenError:
        kept: list[str] = []
        for line in lines:
            stripped = line.lstrip()
            if stripped.startswith("#"):
                kept.append("")
            else:
                kept.append(line)
        return "\n".join(kept)
    for tok in tokens:
        if tok.type == tokenize.COMMENT or (
            tok.type == tokenize.STRING and tok.start in docstring_starts
        ):
            _blank_span(lines, tok.start, tok.end)
    return "\n".join(lines)


def _strip_js_comments(text: str) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch in {'"', "'", "`"}:
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                current = text[i]
                out.append(current)
                if current == "\\" and i + 1 < n:
                    out.append(text[i + 1])
                    i += 2
                    continue
                i += 1
                if current == quote:
                    break
            continue
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                if text[i] == "\n":
                    out.append("\n")
                i += 1
            i = min(n, i + 2)
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_hash_comment_line(line: str) -> str:
    in_single = False
    in_double = False
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and (in_single or in_double) and i + 1 < len(line):
            i += 2
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double and (i == 0 or line[i - 1].isspace()):
            return line[:i]
        i += 1
    return line


def _strip_hash_comments(text: str) -> str:
    return "\n".join(_strip_hash_comment_line(line) for line in text.splitlines())


def _code_text(path: Path, text: str) -> str:
    suffix = path.suffix.lower()
    if suffix == ".py":
        return _strip_python_comments_and_docstrings(text)
    if suffix in _JS_SUFFIXES:
        return _strip_js_comments(text)
    if suffix in _HASH_COMMENT_SUFFIXES:
        return _strip_hash_comments(text)
    return text


def forbidden_components(*, repo_root: Path | str) -> list[str]:
    """Return sorted unique findings. An empty list means the repository has none of the forbidden parts."""
    root = Path(repo_root)
    found: set[str] = set()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in _SKIP_DIRS]
        for filename in filenames:
            if filename in _SKIP_FILES:
                continue
            path = Path(dirpath, filename)
            if path.suffix.lower() not in _SCAN_SUFFIXES:
                continue
            try:
                text = _code_text(path, path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                continue
            for rule, pattern in _RULES:
                if pattern.search(text):
                    found.add(f"{rule}:{path.relative_to(root).as_posix()}")
    return sorted(found)
