"""Read-only Terraform source discovery (phase 02d, D.3).

Finds root stacks, local modules, resource blocks (with Terraform addresses), variable names and types,
and output names. Reads files under one source root only; never runs terraform, git or any subprocess.

Output carries names, types, addresses and relative paths only. Expressions, default values, attribute
values and tags are never returned, and any identifier that looks like a secret is refused.
"""

from __future__ import annotations

import os
import posixpath
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import hcl2

MAX_MODULE_DEPTH = 16

_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]{0,127}")
_RESOURCE_TYPE_RE = re.compile(r"[a-z][a-z0-9_]{0,127}")
_TYPE_RE = re.compile(r"\s*([a-z]+)\s*(?:\((.*)\))?\s*")
_SIMPLE_TYPE_ARG_RE = re.compile(r"\s*([a-z]+)\s*")
_TYPE_HEADS = frozenset({"string", "number", "bool", "any", "list", "set", "map", "tuple", "object"})
_DRIVE_RE = re.compile(r"[A-Za-z]:")
# GAP-5: a version constraint is digits, dots, operators and spaces only (">= 1.5.0", "~> 5.0").
_VERSION_RE = re.compile(r"[0-9A-Za-z.<>=~!,| *+-]{1,64}")
_LOCK_FILE_NAME = ".terraform.lock.hcl"
_MAX_PROVIDERS = 64

# Token shapes that must never leave this module (same families as the git secret scan).
_SECRET_PATTERNS = (
    re.compile(r"(?:AKIA|ASIA)[0-9A-Z]{16}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"gho_[A-Za-z0-9]{20,}"),
    re.compile(r"BEGIN (RSA|OPENSSH|EC) PRIVATE KEY"),
)


class _RefusedPathError(ValueError):
    """A path resolves outside the source root or is a symbolic link."""


@dataclass(frozen=True)
class ResourceRecord:
    resource_type: str
    name: str
    address: str
    file: str
    stack: str


@dataclass(frozen=True)
class ProviderRequirement:
    """A provider local name and its version constraint, when the source states one as a literal."""

    name: str
    version: str | None


@dataclass(frozen=True)
class RootMetadata:
    """GAP-5: metadata of one root stack. Presence only for the lock file: its content is never read."""

    stack: str
    required_version: str | None
    providers: tuple[ProviderRequirement, ...]
    lock_file_present: bool


@dataclass(frozen=True)
class DiscoveryError:
    path: str
    message: str


@dataclass
class DiscoveryResult:
    stacks: list[str] = field(default_factory=list)
    modules: list[str] = field(default_factory=list)
    resources: list[ResourceRecord] = field(default_factory=list)
    variables: dict[str, dict[str, str]] = field(default_factory=dict)
    outputs: dict[str, list[str]] = field(default_factory=dict)
    errors: list[DiscoveryError] = field(default_factory=list)
    roots: list[RootMetadata] = field(default_factory=list)
    # D04: stack -> security group address -> addresses of the resources and module calls that name it directly.
    security_group_users: dict[str, dict[str, tuple[str, ...]]] = field(default_factory=dict)


@dataclass(frozen=True)
class _ParsedFile:
    path: str
    body: dict[str, Any]


@dataclass
class _SourceIndex:
    parsed: dict[str, list[_ParsedFile]] = field(default_factory=dict)
    tf_files: set[str] = field(default_factory=set)
    tf_dirs: set[str] = field(default_factory=set)


def discover_terraform_source(root: Path) -> DiscoveryResult:
    """Discover stacks, modules, resources, variables and outputs under ``root``.

    Raises ValueError if ``root`` is a symbolic link and NotADirectoryError if it is not a directory.
    Problems inside the source (bad HCL, refused paths) are reported in ``errors``, not raised.
    """
    if root.is_symlink():
        raise ValueError("source root must not be a symbolic link")
    if not root.is_dir():
        raise NotADirectoryError("source root is not a directory")
    source_root = root.resolve()

    errors: list[DiscoveryError] = []
    index = _scan(source_root, errors)
    stacks = sorted(d for d in index.tf_dirs if _is_root_stack(index, d))

    walker = _Walker(source_root, index)
    variables: dict[str, dict[str, str]] = {}
    outputs: dict[str, list[str]] = {}
    for stack in stacks:
        walker.collect(stack)
        variables[stack], outputs[stack] = _stack_interface(index, stack, errors)

    resources = sorted(walker.resources, key=lambda r: (r.stack, r.address, r.file))
    roots = [_root_metadata(index, source_root, stack) for stack in stacks]
    return DiscoveryResult(
        stacks=stacks,
        modules=sorted(walker.modules),
        resources=resources,
        variables=variables,
        outputs=outputs,
        errors=list(dict.fromkeys(errors + walker.errors)),
        roots=roots,
        security_group_users={
            stack: {group: tuple(sorted(users)) for group, users in sorted(groups.items())}
            for stack, groups in walker.security_group_users.items()
        },
    )


def _root_metadata(index: _SourceIndex, root: Path, stack: str) -> RootMetadata:
    """The Terraform version and provider requirements of one stack, from its .tf files, and the presence of its lock
    file. The lock file is only tested for existence (no open, no read). A symbolic link or a file outside the root
    does not count as present."""
    required: str | None = None
    versions: dict[str, str | None] = {}
    for parsed in index.parsed.get(stack, []):
        for terraform in _blocks(parsed.body, "terraform"):
            if required is None:
                required = _version_literal(terraform.get("required_version"))
            for entry in _blocks(terraform, "required_providers"):
                for key, spec in entry.items():
                    name = _plain_name(key)
                    if name is not None and isinstance(spec, dict):
                        versions[name] = _version_literal(spec.get("version"))
        for labels, _ in _labelled_items(parsed.body, "provider", 1):
            name = _plain_name(labels[0])
            if name is not None:
                versions.setdefault(name, None)
    providers = tuple(ProviderRequirement(name, versions[name]) for name in sorted(versions)[:_MAX_PROVIDERS])
    return RootMetadata(stack, required, providers, _lock_file_present(root, stack))


def _version_literal(raw: object) -> str | None:
    """A literal version constraint, or None for an expression, a non-string or a value outside the shape."""
    if not isinstance(raw, str):
        return None
    text = _unquote(raw)
    if "${" in text or _VERSION_RE.fullmatch(text) is None or _is_secret_like(text):
        return None
    return text.strip()


def _plain_name(value: str) -> str | None:
    """A provider local name: a plain identifier that does not look like a secret."""
    if _IDENTIFIER_RE.fullmatch(value) is None or _is_secret_like(value):
        return None
    return value


def _lock_file_present(root: Path, stack: str) -> bool:
    path = root / _join(stack, _LOCK_FILE_NAME)
    if path.is_symlink():
        return False
    return path.is_file() and path.resolve().is_relative_to(root)


def to_inventory_rows(result: DiscoveryResult) -> list[dict[str, str | None]]:
    """One row per discovered resource, with only the keys the inventory table needs."""
    return [
        {
            "resource_type": r.resource_type,
            "name": r.name,
            "terraform_address": r.address,
            "status": "terraform_defined",
            "source": "terraform",
            "identifier": None,
        }
        for r in result.resources
    ]


_COMMIT_RE = re.compile(r"[0-9a-f]{40}")


def read_source_revision(root: Path) -> str | None:
    """The commit (40-hex) that the source root's HEAD resolves to, read from the .git files.

    No git process runs. None when the root is not a plain repository (a symbolic link or a .git file counts), or when
    the ref cannot be read. Only the commit id is returned; no path or message is.
    """
    git_dir = root / ".git"
    if git_dir.is_symlink() or not git_dir.is_dir():
        return None
    try:
        head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
        if _COMMIT_RE.fullmatch(head):
            return head  # a detached HEAD holds the commit itself
        if not head.startswith("ref: "):
            return None
        ref = head[len("ref: ") :].strip()
        if not ref.startswith("refs/heads/") or ".." in ref:
            return None
        loose = git_dir / ref
        if loose.is_file() and not loose.is_symlink():
            value = loose.read_text(encoding="utf-8").strip()
            return value if _COMMIT_RE.fullmatch(value) else None
        packed = git_dir / "packed-refs"
        if packed.is_file():
            for line in packed.read_text(encoding="utf-8").splitlines():
                parts = line.split(" ")
                if len(parts) == 2 and parts[1] == ref and _COMMIT_RE.fullmatch(parts[0]):
                    return parts[0]
    except (OSError, UnicodeDecodeError):
        return None
    return None


def _scan(root: Path, errors: list[DiscoveryError]) -> _SourceIndex:
    """Walk the root without following symbolic links and parse every .tf file once."""
    index = _SourceIndex()
    for current, dirnames, filenames in os.walk(root):
        here = Path(current)
        dir_rel = _rel(root, here)
        kept: list[str] = []
        for name in sorted(dirnames):
            child_rel = _rel(root, here / name)
            if name.startswith("."):
                continue
            if _is_secret_like(name):
                errors.append(DiscoveryError(child_rel, "path refused: looks like a secret"))
            elif (here / name).is_symlink():
                errors.append(DiscoveryError(child_rel, "symbolic link refused"))
            else:
                kept.append(name)
        dirnames[:] = kept

        for name in sorted(filenames):
            if name.endswith(".tfstate") or ".tfstate." in name:
                continue  # T-D01: Terraform state is never opened
            if not name.endswith(".tf"):
                continue
            file_path = here / name
            file_rel = _rel(root, file_path)
            if _is_secret_like(name):
                errors.append(DiscoveryError(file_rel, "path refused: looks like a secret"))
                continue
            if file_path.is_symlink():
                errors.append(DiscoveryError(file_rel, "symbolic link refused"))
                continue
            index.tf_files.add(file_rel)
            index.tf_dirs.add(dir_rel)
            try:
                body = hcl2.loads(_read_source_text(root, file_path))
            except _RefusedPathError as exc:
                errors.append(DiscoveryError(file_rel, str(exc)))
            except (OSError, UnicodeDecodeError):
                errors.append(DiscoveryError(file_rel, "file could not be read"))
            except Exception as exc:  # any parser failure is reported for this file only
                errors.append(DiscoveryError(file_rel, _syntax_message(exc)))
            else:
                index.parsed.setdefault(dir_rel, []).append(_ParsedFile(file_rel, body))
    return index


def _read_source_text(root: Path, path: Path) -> str:
    """The only function that reads a source file. Refuses symbolic links and paths outside the root."""
    if path.is_symlink() or not path.resolve().is_relative_to(root):
        raise _RefusedPathError("path refused: outside source root or symbolic link")
    if path.name.endswith(".tfstate") or ".tfstate." in path.name:
        raise _RefusedPathError("path refused: Terraform state is never read")
    return path.read_text(encoding="utf-8")


def _syntax_message(exc: Exception) -> str:
    # The parser message can echo source text, so only the line number is reported.
    line = getattr(exc, "line", None)
    if isinstance(line, int):
        return f"HCL syntax error at line {line}"
    return "HCL syntax error"


def _rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _join(dir_rel: str, name: str) -> str:
    return name if dir_rel == "." else f"{dir_rel}/{name}"


def _is_root_stack(index: _SourceIndex, dir_rel: str) -> bool:
    """A stack has a main.tf and a terraform block with a backend or required_providers, or a provider block."""
    if _join(dir_rel, "main.tf") not in index.tf_files:
        return False
    for parsed in index.parsed.get(dir_rel, []):
        if _blocks(parsed.body, "provider"):
            return True
        for item in _blocks(parsed.body, "terraform"):
            if "backend" in item or "required_providers" in item:
                return True
    return False


def _stack_interface(index: _SourceIndex, stack: str, errors: list[DiscoveryError]) -> tuple[dict[str, str], list[str]]:
    """Variable names with types, and output names, declared directly in the stack directory."""
    variables: dict[str, str] = {}
    outputs: list[str] = []
    for parsed in index.parsed.get(stack, []):
        for labels, block in _labelled_items(parsed.body, "variable", 1):
            name = _checked(labels[0], _IDENTIFIER_RE, parsed.path, errors)
            if name is not None:
                variables[name] = _normalise_type(block.get("type"))
        for labels, _ in _labelled_items(parsed.body, "output", 1):
            name = _checked(labels[0], _IDENTIFIER_RE, parsed.path, errors)
            if name is not None:
                outputs.append(name)
    return variables, sorted(set(outputs))


class _Walker:
    """Collects resources and modules reachable from one stack, following local module calls."""

    def __init__(self, root: Path, index: _SourceIndex) -> None:
        self.root = root
        self.index = index
        self.errors: list[DiscoveryError] = []
        self.modules: set[str] = set()
        self.resources: list[ResourceRecord] = []
        self.security_group_users: dict[str, dict[str, set[str]]] = {}

    def collect(self, stack: str) -> None:
        self._walk(stack, "", stack, (stack,))

    def _note_group_users(self, stack: str, prefix: str, user: str, block: object) -> None:
        for name in _security_group_names(block):
            group = f"{prefix}aws_security_group.{name}"
            if group != user:
                self.security_group_users.setdefault(stack, {}).setdefault(group, set()).add(user)

    def _walk(self, dir_rel: str, prefix: str, stack: str, chain: tuple[str, ...]) -> None:
        for parsed in self.index.parsed.get(dir_rel, []):
            for labels, block in _labelled_items(parsed.body, "resource", 2):
                rtype = _checked(labels[0], _RESOURCE_TYPE_RE, parsed.path, self.errors)
                rname = _checked(labels[1], _IDENTIFIER_RE, parsed.path, self.errors)
                if rtype is not None and rname is not None:
                    address = f"{prefix}{rtype}.{rname}"
                    self.resources.append(ResourceRecord(rtype, rname, address, parsed.path, stack))
                    self._note_group_users(stack, prefix, address, block)

        for parsed in self.index.parsed.get(dir_rel, []):
            for labels, block in _labelled_items(parsed.body, "module", 1):
                label = _checked(labels[0], _IDENTIFIER_RE, parsed.path, self.errors)
                if label is None:
                    continue
                self._note_group_users(stack, prefix, f"{prefix}module.{label}", block)
                target, problem = _resolve_module_source(self.root, self.index, dir_rel, block.get("source"))
                if problem is not None:
                    self.errors.append(DiscoveryError(parsed.path, problem))
                    continue
                if target is None:
                    continue
                if target in chain:
                    self.errors.append(DiscoveryError(parsed.path, "module call cycle refused"))
                    continue
                if len(chain) > MAX_MODULE_DEPTH:
                    self.errors.append(DiscoveryError(parsed.path, "module nesting too deep"))
                    continue
                self.modules.add(target)
                self._walk(target, f"{prefix}module.{label}.", stack, (*chain, target))


# A reference such as aws_security_group.web.id. A data source (data.aws_security_group.x) is not a declaration.
_SECURITY_GROUP_REF_RE = re.compile(r"(?<![\w.-])aws_security_group\.([A-Za-z_][A-Za-z0-9_-]{0,127})")


def _security_group_names(value: object) -> set[str]:
    """Names of the security groups an expression in this block refers to. Only the names leave this function; a
    literal string that merely contains the text is not an expression, so it is not counted."""
    if isinstance(value, str):
        if "${" not in value:
            return set()
        return {name for name in _SECURITY_GROUP_REF_RE.findall(value) if not _is_secret_like(name)}
    if isinstance(value, dict):
        return set().union(*(_security_group_names(inner) for inner in value.values()))
    if isinstance(value, list):
        return set().union(*(_security_group_names(inner) for inner in value))
    return set()


def _resolve_module_source(
    root: Path, index: _SourceIndex, caller_dir: str, source: object
) -> tuple[str | None, str | None]:
    """Return (module directory, None) for a local module, (None, None) for a remote one, or (None, problem)."""
    if not isinstance(source, str):
        return None, "module source is missing or not a literal string"
    text = _unquote(source)
    if "${" in text:
        return None, "module source is an expression; not resolved"
    if "\\" in text or text.startswith("/") or _DRIVE_RE.match(text):
        return None, "absolute module source refused"
    if not (text.startswith("./") or text.startswith("../")):
        return None, None  # registry or git source: not read in this stage

    joined = posixpath.normpath(posixpath.join(caller_dir, text))
    if joined == ".." or joined.startswith("../"):
        return None, "module source escapes source root"
    if not _has_no_symlink_parts(root, joined):
        return None, "symbolic link in module source refused"
    if not (root / joined).resolve().is_relative_to(root):
        return None, "module source escapes source root"
    if joined not in index.tf_dirs:
        return None, "module source not found or has no .tf files"
    return joined, None


def _has_no_symlink_parts(root: Path, rel: str) -> bool:
    current = root
    for part in rel.split("/"):
        if part in ("", "."):
            continue
        current = current / part
        if current.is_symlink():
            return False
    return True


def _blocks(body: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    items = body.get(kind)
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def _labelled_items(body: dict[str, Any], kind: str, depth: int) -> Iterator[tuple[tuple[str, ...], dict[str, Any]]]:
    for item in _blocks(body, kind):
        yield from _labelled(item, depth)


def _labelled(value: dict[str, Any], depth: int) -> Iterator[tuple[tuple[str, ...], dict[str, Any]]]:
    """Walk ``depth`` levels of quoted block labels, yielding (labels, block body)."""
    for key, inner in value.items():
        if not isinstance(key, str) or key.startswith("__") or not isinstance(inner, dict):
            continue
        label = _unquote(key)
        if depth == 1:
            yield (label,), inner
        else:
            for labels, block in _labelled(inner, depth - 1):
                yield (label, *labels), block


def _checked(value: str, pattern: re.Pattern[str], file: str, errors: list[DiscoveryError]) -> str | None:
    """Accept a label only if it is a plain identifier and does not look like a secret. Messages never echo it."""
    if _is_secret_like(value):
        errors.append(DiscoveryError(file, "name refused: looks like a secret"))
        return None
    if pattern.fullmatch(value) is None:
        errors.append(DiscoveryError(file, "name refused: not a plain Terraform identifier"))
        return None
    return value


def _normalise_type(raw: object) -> str:
    """Reduce a variable type to its name, for example ``list(string)``. Complex type expressions become their head."""
    if not isinstance(raw, str):
        return "unspecified"
    text = raw[2:-1] if raw.startswith("${") and raw.endswith("}") else raw
    match = _TYPE_RE.fullmatch(text)
    if match is None or match.group(1) not in _TYPE_HEADS:
        return "other"
    head, inner = match.group(1), match.group(2)
    if inner is None:
        return head
    simple = _SIMPLE_TYPE_ARG_RE.fullmatch(inner)
    if simple is not None and simple.group(1) in _TYPE_HEADS:
        return f"{head}({simple.group(1)})"
    return head


def _unquote(text: str) -> str:
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return text[1:-1]
    return text


def _is_secret_like(text: str) -> bool:
    return any(pattern.search(text) for pattern in _SECRET_PATTERNS)
