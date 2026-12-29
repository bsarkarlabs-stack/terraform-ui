"""Context detection for a validation request (phase 02f, F.6). Pure functions, no I/O.

Given repository-relative file paths and the text of the Terraform files, this module decides which root stack a
request belongs to and which local modules that stack calls. It returns exactly one stack, or an explicit refusal with
a reason code. It never reads the file system, never runs a subprocess and never returns file contents: a refusal
carries a reason code, a fixed short message and, where useful, the repository-relative path of the file concerned.

Root stack rule (mirrors the Stage D discovery rule in app/discovery/terraform_source.py): a directory with a main.tf
and either a provider block or a terraform block that has a backend or required_providers entry. A root directory that
another root stack calls, directly or through other local modules, is owned by that stack and is not a candidate.

Local module references are module sources that start with "./" or "../". Registry and git sources are not local and
are ignored here (the trusted-source rules of F.7 handle them). A local source must resolve inside the repository.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import hcl2

_WINDOWS_DRIVE = re.compile(r"[A-Za-z]:")


class RefusalCode(StrEnum):
    """Why the detection did not return exactly one stack."""

    NO_STACK = "no_stack"
    AMBIGUOUS_STACKS = "ambiguous_stacks"
    STACK_MISMATCH = "stack_mismatch"
    PATH_ESCAPES_REPOSITORY = "path_escapes_repository"
    INVALID_PATH = "invalid_path"
    MODULE_UNRESOLVED = "module_unresolved"
    UNREADABLE_SOURCE = "unreadable_source"


_MESSAGES: dict[RefusalCode, str] = {
    RefusalCode.NO_STACK: "no root stack found in the repository",
    RefusalCode.AMBIGUOUS_STACKS: "more than one root stack and no stack was requested",
    RefusalCode.STACK_MISMATCH: "the requested directory is not a root stack in the repository",
    RefusalCode.PATH_ESCAPES_REPOSITORY: "a path or module source resolves outside the repository",
    RefusalCode.INVALID_PATH: "a path is not a plain repository-relative path",
    RefusalCode.MODULE_UNRESOLVED: "a local module call does not resolve to a directory with Terraform files",
    RefusalCode.UNREADABLE_SOURCE: "a Terraform file is missing from the source or could not be parsed",
}


@dataclass(frozen=True)
class Refusal:
    code: RefusalCode
    message: str
    file: str | None = None


@dataclass(frozen=True)
class StackDetection:
    """The detection result. Exactly one of ``stack`` and ``refusal`` is set.

    ``candidates`` lists the root stacks found in the repository (owned roots excluded). ``modules`` lists the
    local module directories reached from the chosen stack, transitively, sorted.
    """

    stack: str | None
    candidates: tuple[str, ...]
    modules: tuple[str, ...]
    refusal: Refusal | None

    @property
    def ok(self) -> bool:
        return self.refusal is None and self.stack is not None


@dataclass(frozen=True)
class _Call:
    """One local module call. ``target`` is None when the source cannot be resolved statically."""

    file: str
    target: str | None


class _Refused(Exception):
    def __init__(self, code: RefusalCode, file: str | None = None) -> None:
        super().__init__(code.value)
        self.refusal = Refusal(code, _MESSAGES[code], file)


def detect_stack(
    paths: Iterable[str],
    texts: Mapping[str, str],
    requested_stack: str | None = None,
) -> StackDetection:
    """Find the root stack for a request.

    ``paths`` are the repository-relative file paths (POSIX separators). ``texts`` maps each ``.tf`` path to its text.
    ``requested_stack`` is the stack directory from the request row. When it is given it must be one of the root
    stacks; when it is None, the repository must contain exactly one root stack.
    """
    try:
        return _detect(paths, texts, requested_stack)
    except _Refused as exc:
        return StackDetection(stack=None, candidates=(), modules=(), refusal=exc.refusal)


def _detect(paths: Iterable[str], texts: Mapping[str, str], requested: str | None) -> StackDetection:
    files = sorted({_repo_path(path) for path in paths})
    requested_dir = None if requested is None else _repo_path(requested)
    file_set = set(files)

    tf_by_dir: dict[str, list[str]] = {}
    for path in files:
        if path.endswith(".tf"):
            tf_by_dir.setdefault(_dir_of(path), []).append(path)

    parsed: dict[str, list[dict[str, Any]]] = {}
    calls: dict[str, list[_Call]] = {}
    for dir_rel, tf_files in tf_by_dir.items():
        parsed[dir_rel] = [_parse(path, texts) for path in tf_files]
        calls[dir_rel] = []
        for path, body in zip(tf_files, parsed[dir_rel], strict=True):
            for source in _module_sources(body):
                call = _classify_source(dir_rel, source, path)
                if call is not None:
                    calls[dir_rel].append(call)

    roots = sorted(d for d in tf_by_dir if _is_root(d, file_set, parsed[d]))
    owned: set[str] = set()
    for root in roots:
        owned |= _reached(root, calls, tf_by_dir)[0]
    candidates = sorted(set(roots) - owned)

    if not candidates:
        raise _Refused(RefusalCode.NO_STACK)
    if requested_dir is None:
        if len(candidates) > 1:
            raise _Refused(RefusalCode.AMBIGUOUS_STACKS)
        stack = candidates[0]
    else:
        if requested_dir not in candidates:
            raise _Refused(RefusalCode.STACK_MISMATCH)
        stack = requested_dir

    reached, unresolved = _reached(stack, calls, tf_by_dir)
    if unresolved is not None:
        raise _Refused(RefusalCode.MODULE_UNRESOLVED, unresolved.file)
    return StackDetection(
        stack=stack,
        candidates=tuple(candidates),
        modules=tuple(sorted(reached)),
        refusal=None,
    )


def _repo_path(value: str) -> str:
    """Accept only a plain repository-relative path. Traversal and absolute paths are refusals of their own kind."""
    if not isinstance(value, str) or value == "":
        raise _Refused(RefusalCode.INVALID_PATH)
    if value.startswith("/") or _WINDOWS_DRIVE.match(value):
        raise _Refused(RefusalCode.PATH_ESCAPES_REPOSITORY)
    if "\\" in value or "\x00" in value:
        raise _Refused(RefusalCode.INVALID_PATH)
    segments = value.split("/")
    if ".." in segments:
        raise _Refused(RefusalCode.PATH_ESCAPES_REPOSITORY)
    if any(segment in ("", ".") for segment in segments):
        raise _Refused(RefusalCode.INVALID_PATH)
    return value


def _dir_of(path: str) -> str:
    return posixpath.dirname(path) or "."


def _join(dir_rel: str, name: str) -> str:
    return name if dir_rel == "." else f"{dir_rel}/{name}"


def _parse(path: str, texts: Mapping[str, str]) -> dict[str, Any]:
    """Parse one Terraform file. The parser message can echo source text, so it is never reported."""
    text = texts.get(path)
    if not isinstance(text, str):
        raise _Refused(RefusalCode.UNREADABLE_SOURCE, path)
    try:
        body = hcl2.loads(text)
    except Exception:  # any parser failure refuses the request; the parser message is not kept
        raise _Refused(RefusalCode.UNREADABLE_SOURCE, path) from None
    return body


def _blocks(body: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    items = body.get(kind)
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def _is_root(dir_rel: str, file_set: set[str], bodies: list[dict[str, Any]]) -> bool:
    if _join(dir_rel, "main.tf") not in file_set:
        return False
    for body in bodies:
        if _blocks(body, "provider"):
            return True
        for terraform_block in _blocks(body, "terraform"):
            if "backend" in terraform_block or "required_providers" in terraform_block:
                return True
    return False


def _module_sources(body: dict[str, Any]) -> Iterator[object]:
    """The raw ``source`` value of every module block in one file (hcl2 keeps quotes around literal strings)."""
    for item in _blocks(body, "module"):
        for key, inner in item.items():
            if isinstance(key, str) and not key.startswith("__") and isinstance(inner, dict):
                yield inner.get("source")


def _classify_source(caller_dir: str, source: object, file: str) -> _Call | None:
    """Classify one module source.

    Returns None for a remote source (registry or git; not read here), a call with a target for a local source, and a
    call with target None for a source that cannot be read as a literal (an expression, or a non-string). The last is
    refused only if the stack reaches it. Raises for an absolute or escaping local source.
    """
    if not isinstance(source, str):
        return _Call(file, None)
    text = _unquote(source)
    if "${" in text:
        return _Call(file, None)
    if text.startswith("/") or _WINDOWS_DRIVE.match(text):
        raise _Refused(RefusalCode.PATH_ESCAPES_REPOSITORY, file)
    if not (text.startswith("./") or text.startswith("../")):
        return None
    if "\\" in text:
        raise _Refused(RefusalCode.INVALID_PATH, file)
    joined = posixpath.normpath(posixpath.join(caller_dir, text))
    if joined == ".." or joined.startswith("../"):
        raise _Refused(RefusalCode.PATH_ESCAPES_REPOSITORY, file)
    return _Call(file, joined)


def _unquote(text: str) -> str:
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return text[1:-1]
    return text


def _reached(
    start: str,
    calls: Mapping[str, list[_Call]],
    tf_by_dir: Mapping[str, list[str]],
) -> tuple[set[str], _Call | None]:
    """Every local module directory reached from ``start`` (transitively), and the first call that does not resolve.

    An unresolved call is one whose source is an expression, or whose target has no Terraform files in the list.
    """
    reached: set[str] = set()
    unresolved: _Call | None = None
    pending = [start]
    seen = {start}
    while pending:
        current = pending.pop()
        for call in calls.get(current, []):
            if call.target is None or call.target not in tf_by_dir:
                if unresolved is None or call.file < unresolved.file:
                    unresolved = call
                continue
            reached.add(call.target)
            if call.target not in seen:
                seen.add(call.target)
                pending.append(call.target)
    return reached, unresolved
