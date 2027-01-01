"""Disposable clone per request (T-2.3, T-2.4, T-2.7). The backend creates and deletes it.

Rules:
- git runs with list arguments and no shell, so request data can never become a command.
- A workspace folder is always `<root>/<request-id>`. The id must match a strict pattern, so
  no path can escape the root.
- The diff is produced by the backend from the clone (staged, never committed). The agent
  does not supply the diff or the file list.
- E03: create() records the binding (source, base branch and commit, stack directory, agent session, diff reference).
- The clone under the root is written by the agent, so it is DATA ONLY. No git command reads its `.git` folder:
  its config, hooks and attributes could run commands as the API user. A submit builds its own git directory from
  the trusted source in a temporary folder and points it at the clone's files (--git-dir / --work-tree).
- Bindings live in the state folder, outside the root, where the agent cannot write.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from app.discovery.config import ConnectionDetailError, local_source_path
from app.domain.secret_check import secret_rules_in
from app.domain.submission_rules import files_outside_stack, stack_parts
from app.domain.workspace_mode import ISOLATED, WORKTREE

if TYPE_CHECKING:
    from app.services.workspace_binding import BindingResolver, SourceBinding

logger = logging.getLogger("sbe.workspace")

REQUEST_ID_PATTERN = re.compile(r"^req-[a-z0-9][a-z0-9-]{0,58}$")
BRANCH_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,119}")  # a plain branch name; no option-like or ref-special text
DIFFS_FOLDER = "_diffs"  # starts with "_", so it can never be a request folder
BINDINGS_FOLDER = "bindings"
STAGING_FOLDER = "staging"
# Settings that could start a program are pinned off on every call (command line beats repository config).
_GIT_SAFE_OPTIONS: tuple[str, ...] = (
    "-c",
    f"core.hooksPath={os.devnull}",
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.autocrlf=false",
)
_DIFF_SAFE_OPTIONS: tuple[str, ...] = ("--no-ext-diff", "--no-textconv", "--ignore-submodules=all")
_GIT_EXTRA: ContextVar[tuple[str, ...]] = ContextVar("sbe_git_extra", default=())
# The temporary git config of the claim in progress, if any. Set only by _claim_git_config.
_GIT_CONFIG_FILE: ContextVar[str | None] = ContextVar("sbe_git_config_file", default=None)
_UNSAFE_CONFIG_CHARS = frozenset('"\\\n\r\t')
# The only variables git inherits. Tokens, database URLs and every other secret stay out of its environment.
_GIT_ENV_KEEP: tuple[str, ...] = ("PATH", "SYSTEMROOT", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR", "LANG")
GIT_TIMEOUT_SECONDS = 120
MAX_CHANGED_FILES = 200
# H4: file names that are never staged. Matched case-insensitively at any depth by git's own pathspec magic.
# A change to one of these files refuses the submission and names its path; it is never dropped silently.
SECRET_FILE_PATTERNS: tuple[str, ...] = (
    ".env",
    ".env.*",
    "*.tfvars",
    "*.tfvars.json",
    "*.pem",
    "*.key",
    "id_rsa*",
    "*.p12",
    "credentials*",
    "*.tfstate",  # terraform.tfstate and terraform.tfstate.backup
    "*.tfstate.*",
    "*.tfplan",
    ".terraform/**",
)


class WorkspaceError(RuntimeError):
    """Safe to show to the agent. Never contains the source URL or the local path."""


def _check_id(request_id: str) -> str:
    if not REQUEST_ID_PATTERN.fullmatch(request_id):
        raise WorkspaceError("Request id has an invalid format.")
    return request_id


@dataclass(frozen=True)
class _Tree:
    """A platform-owned git directory looking at the files of an agent-writable folder."""

    git_dir: Path
    work_tree: Path


def _git_env() -> dict[str, str]:
    env = {name: os.environ[name] for name in _GIT_ENV_KEEP if name in os.environ}
    # HOME and the global config point nowhere. Trust comes only from the claim's own temporary config (below).
    config = _GIT_CONFIG_FILE.get() or os.devnull
    env.update(HOME=os.devnull, XDG_CONFIG_HOME=os.devnull, GIT_CONFIG_GLOBAL=config)
    env.update(GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="file")
    return env


def canonical_trusted_paths(source: Path) -> tuple[str, ...]:
    """The source's resolved work tree and its .git folder: the only two paths one claim may trust.

    Returns () when either is a symlink, missing, or holds a character that cannot be written safely into git
    config. Nothing is trusted in that case, so git refuses the repository and the claim fails closed.
    """
    try:
        if source.is_symlink() or (source / ".git").is_symlink():
            return ()
        root = source.resolve(strict=True)
        git_dir = (source / ".git").resolve(strict=True)
    except OSError:
        return ()
    if git_dir != root / ".git" or not git_dir.exists():
        return ()
    paths = (root.as_posix(), git_dir.as_posix())
    if any(char in _UNSAFE_CONFIG_CHARS for path in paths for char in path):
        return ()
    return paths


@contextmanager
def claim_git_config(state: Path, trusted: tuple[str, ...]) -> Iterator[None]:
    """Run the git calls inside the block with a temporary config that trusts only `trusted`.

    The file has a random name and owner-only permissions, lives in the platform state folder, and is deleted when
    the block ends, including after an error. The user's and the system's git configuration are never changed.
    """
    if not trusted:
        yield
        return
    folder = state / "gitcfg"
    folder.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="claim-", suffix=".gitconfig", dir=folder)
    token = _GIT_CONFIG_FILE.set(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            for path in trusted:
                handle.write(f"[safe]\n\tdirectory = {path}\n")
        yield
    finally:
        _GIT_CONFIG_FILE.reset(token)
        with contextlib.suppress(OSError):
            os.unlink(name)


def _run_git(args: list[str], cwd: Path | _Tree | None = None) -> str:
    """args[0] is the git subcommand. A _Tree runs it with --git-dir and --work-tree."""
    options = [*_GIT_SAFE_OPTIONS, *_GIT_EXTRA.get()]
    if isinstance(cwd, _Tree):
        options += [f"--git-dir={cwd.git_dir}", f"--work-tree={cwd.work_tree}"]
        cwd = cwd.work_tree
    try:
        completed = subprocess.run(  # noqa: S603 - list arguments, no shell
            ["git", *options, *args],  # noqa: S607 - git is found on PATH by design
            cwd=cwd,
            env=_git_env(),
            capture_output=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise WorkspaceError("Git could not run for this request.") from exc
    # Bytes, then decode: text=True translates CRLF to LF and a CRLF blob's patch no longer applies.
    stdout = completed.stdout.decode("utf-8")
    stderr = completed.stderr.decode("utf-8", "replace")
    if completed.returncode != 0:
        # The real git error goes to the platform log only. The agent gets the generic text.
        logger.error("git %s failed (exit %s): %s", args[0], completed.returncode, stderr.strip())
        raise WorkspaceError("Git failed for this request. Check the platform log.")
    return stdout


class Workspaces:
    def __init__(
        self,
        root: Path,
        source_repo: str | None,
        resolver: BindingResolver | None = None,
        state_root: Path | None = None,
    ) -> None:
        """With a resolver, source and stack come from the request. Without one, source_repo and "." are used.

        state_root must not be inside root or any other folder the agent can write.
        """
        self._root = root
        self._state = state_root if state_root is not None else root.parent / f"{root.name}-platform"
        self._source = source_repo
        self._resolver = resolver

    @property
    def root(self) -> Path:
        return self._root

    @property
    def state_root(self) -> Path:
        """Platform-owned folder outside the root: bindings, staging clones and the promotion repository."""
        return self._state

    def path_for(self, request_id: str) -> Path:
        return self._root / _check_id(request_id)

    def create(self, request_id: str, feature_branch: str | None = None) -> str:
        """Clone or worktree the source for one claim. Only this claim's canonical source is trusted, and only here."""
        with claim_git_config(self._state, self._trusted_paths(request_id)):
            return self._create(request_id, feature_branch)

    def _trusted_paths(self, request_id: str) -> tuple[str, ...]:
        """The canonical paths of this claim's own source. Empty when the source is not configured or not local."""
        try:
            bound = self._resolver(request_id) if self._resolver is not None else None
            configured = str(bound.source) if bound is not None else self._source
            source = local_source_path(configured) if configured and not configured.startswith("-") else None
        except (ConnectionDetailError, WorkspaceError):
            return ()
        if source is None:
            return ()
        return canonical_trusted_paths(Path(source))

    def _create(self, request_id: str, feature_branch: str | None = None) -> str:
        """Clone the source into a fresh folder and, when given, check out the request's feature branch there.

        The base branch and commit are read before the checkout and recorded in the binding; the feature branch is
        local to this clone until the validated change is pushed.
        """
        path = self.path_for(request_id)
        bound = self._resolver(request_id) if self._resolver is not None else None
        configured = str(bound.source) if bound is not None else self._source
        if not configured or configured.startswith("-"):
            raise WorkspaceError("Source repository is not configured on the platform.")
        # D.1: the source is a local absolute path only. A URL or SSH address is refused before any git call.
        try:
            source = local_source_path(configured)
        except ConnectionDetailError as exc:
            raise WorkspaceError("Source repository must be a local absolute path on the platform.") from exc
        if source is None:
            raise WorkspaceError("Source repository is not configured on the platform.")
        selected = bound.base_branch if bound is not None else None
        if bound is not None and bound.mode == WORKTREE:
            return self._create_worktree(request_id, source, bound, feature_branch)
        self._root.mkdir(parents=True, exist_ok=True)
        self.remove(request_id)  # a stale folder from an earlier crash is replaced, never reused
        # Cloned and checked where the agent cannot write, then handed over.
        staging = self._state / STAGING_FOLDER / request_id
        _remove_tree(staging)
        staging.parent.mkdir(parents=True, exist_ok=True)
        base: tuple[str, str] | None = None
        if selected is not None:
            base = (selected, self._selected_base_sha(request_id, source, selected))
        try:
            if base is None:
                # --no-local: the clone is made by git's transport, not by copying or linking the source's object files.
                # A local clone's object copy missed the HEAD commit in the acceptance stack
                # (intermittent claim failure).
                _run_git(["clone", "--depth", "1", "--quiet", "--no-local", "--", str(source), str(staging)])
            else:
                # The dashboard-selected branch, whatever the source has checked out. Full history of that branch, so
                # a retry can reuse the recorded base commit even if the branch has moved on.
                clone = ["clone", "--quiet", "--no-local", "--single-branch", "--branch", base[0]]
                _run_git([*clone, "--", str(source), str(staging)])
            self._write_binding(request_id, source, staging, bound, feature_branch, base=base)
            if feature_branch is not None:
                start = [base[1]] if base is not None else []
                _run_git(["checkout", "-b", feature_branch, *start], cwd=staging)
            shutil.move(staging, path)
        except (WorkspaceError, OSError):
            _remove_tree(staging)
            self.remove(request_id)  # failure: never leave a half-made clone behind (T2-06)
            raise
        return path.name

    def _selected_base_sha(self, request_id: str, source: Path, branch: str) -> str:
        """The commit of the dashboard-selected branch in the source, read from refs only (the checkout is untouched).

        A retry of the same request reuses the base commit recorded at its first claim, as long as that commit
        still exists in the source and was recorded for the same branch.
        """
        if BRANCH_RE.fullmatch(branch) is None or ".." in branch or branch.startswith("-"):
            raise WorkspaceError("The selected base branch name is not valid.")
        previous = self.binding(request_id)
        if previous is not None and previous.get("base_branch") == branch and previous.get("base_sha"):
            recorded = str(previous["base_sha"])
            try:
                _run_git(["cat-file", "-e", f"{recorded}^{{commit}}"], cwd=source)
                return recorded
            except WorkspaceError:
                pass  # the recorded commit is gone from the source: the branch tip is recorded instead
        try:
            ref = f"refs/heads/{branch}^{{commit}}"
            return _run_git(["rev-parse", "--verify", ref], cwd=source).strip()
        except WorkspaceError as exc:
            raise WorkspaceError("The selected base branch does not exist in the source.") from exc

    def _create_worktree(
        self,
        request_id: str,
        source: Path,
        bound: SourceBinding,
        feature_branch: str | None,
    ) -> str:
        """Worktree mode: a `git worktree` of the source at its committed HEAD, on the request's feature branch.

        Only read calls run in the source checkout. The worktree is created from the committed HEAD, so uncommitted
        files in the source are never part of it, and the source's files, index and current branch do not change.
        A feature branch that already holds other commits is refused, never reset or reused.
        """
        if feature_branch is None:
            raise WorkspaceError("Worktree mode needs a feature branch for this request.")
        if _run_git(["rev-parse", "--is-inside-work-tree"], cwd=source).strip() != "true":
            raise WorkspaceError("The configured source is not a Git repository.")
        if bound.base_branch is not None:
            base_branch = bound.base_branch
            base_sha = self._selected_base_sha(request_id, source, base_branch)
        else:
            base_branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=source).strip()
            if base_branch == "HEAD":
                raise WorkspaceError("The configured source is not on a branch. Its base cannot be verified.")
            base_sha = _run_git(["rev-parse", "--verify", "HEAD^{commit}"], cwd=source).strip()
        path = self.path_for(request_id)
        self._root.mkdir(parents=True, exist_ok=True)
        self.remove(request_id)  # a worktree or folder from an earlier claim is detached and replaced
        existing = _run_git(
            ["for-each-ref", "--format=%(objectname)", f"refs/heads/{feature_branch}"], cwd=source
        ).strip()
        if existing and existing != base_sha:
            raise WorkspaceError(
                "The feature branch already holds other commits in the source. Resolve it before claiming again."
            )
        try:
            if existing:
                # A retry after a release: the branch still sits at the base, so it is reused as it is.
                _run_git(["worktree", "add", "--", str(path), feature_branch], cwd=source)
            else:
                _run_git(["worktree", "add", "-b", feature_branch, "--", str(path), base_sha], cwd=source)
            self._write_binding(
                request_id,
                source,
                path,
                bound,
                feature_branch,
                base=(base_branch, base_sha),
                mode=WORKTREE,
            )
        except (WorkspaceError, OSError):
            self.remove(request_id)  # never leave a half-made worktree registered in the source
            raise
        return path.name

    def binding(self, request_id: str) -> dict[str, str | None] | None:
        """What this request's last claim was bound to. Kept after the clone is removed, for validation."""
        file = self._binding_file(request_id)
        if not file.is_file():
            return None
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise WorkspaceError("Workspace binding cannot be read. Claim the request again.") from exc
        if not isinstance(data, dict):
            raise WorkspaceError("Workspace binding cannot be read. Claim the request again.")
        return data

    def _binding_file(self, request_id: str) -> Path:
        return self._state / BINDINGS_FOLDER / f"{_check_id(request_id)}.json"

    def _write_binding(
        self,
        request_id: str,
        source: Path,
        path: Path,
        bound: SourceBinding | None,
        feature_branch: str | None = None,
        *,
        base: tuple[str, str] | None = None,
        mode: str = ISOLATED,
    ) -> None:
        if base is None:
            commit = _run_git(["rev-parse", "--verify", "HEAD^{commit}"], cwd=path).strip()
            # A detached HEAD reports "HEAD" here, which the validator records as the base branch.
            branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=path).strip()
        else:
            # Worktree mode: the base is read from the source before the worktree gets its feature branch.
            branch, commit = base
        stack = bound.stack_dir if bound is not None else "."
        if bound is not None:
            if branch == "HEAD":
                raise WorkspaceError("The configured source is not on a branch. Its base cannot be verified.")
            folder = path.joinpath(*stack_parts(stack))
            if not folder.is_dir() or not folder.resolve().is_relative_to(path.resolve()):
                raise WorkspaceError("The request's stack directory is not a folder in the source.")
        self._save_binding(
            request_id,
            {
                "source": str(source),
                "base_branch": branch,
                "base_sha": commit,
                "stack_dir": stack,
                "session_id": bound.session_id if bound is not None else None,
                "diff_ref": None,
                "diff_sha256": None,
                "feature_branch": feature_branch,
                "workspace_mode": mode,
            },
        )

    def _save_binding(self, request_id: str, data: dict[str, str | None]) -> None:
        file = self._binding_file(request_id)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(data), encoding="utf-8")

    def _verified_binding(self, request_id: str) -> dict[str, str | None]:
        """The claim's binding, after checking that the same agent session is submitting."""
        data = self.binding(request_id)
        if data is None:
            raise WorkspaceError("Workspace has no binding. Claim the request again.")
        if self._resolver is not None and self._resolver(request_id).session_id != data["session_id"]:
            raise WorkspaceError("Submission refused: the workspace belongs to another agent session.")
        return data

    def feature_branch(self, request_id: str) -> str | None:
        """The feature branch decided at the first claim. Retries reuse it, so the name never changes."""
        data = self.binding(request_id)
        return None if data is None else data.get("feature_branch")

    def base_snapshot(self, request_id: str) -> tuple[str, str]:
        """(base branch, base commit) recorded by create(). Reads the binding, never the agent's clone.

        Returns the raw git values. The caller validates them (workspace_paths.repository_reference) before recording.
        """
        data = self.binding(request_id)
        if not self.path_for(request_id).is_dir() or data is None:
            raise WorkspaceError("Workspace for this request does not exist.")
        return str(data["base_branch"]), str(data["base_sha"])

    def list_request_folders(self) -> list[str]:
        """Request-shaped folder names under the root. Used by the recovery pass to find orphans (B.6)."""
        if not self._root.is_dir():
            return []
        return sorted(
            entry.name for entry in self._root.iterdir() if entry.is_dir() and REQUEST_ID_PATTERN.fullmatch(entry.name)
        )

    def remove(self, request_id: str) -> None:
        """Delete the request's folder. A worktree is unregistered from its source first, so no metadata is left."""
        path = self.path_for(request_id)
        source = self._worktree_source(request_id) if path.exists() else None
        trusted = canonical_trusted_paths(source) if source is not None else ()
        if source is not None:
            with claim_git_config(self._state, trusted):
                try:
                    _run_git(["worktree", "remove", "--force", "--", str(path)], cwd=source)
                except WorkspaceError:
                    pass  # the folder is removed below; the prune after it clears the registration
        _remove_tree(path)
        if source is not None:
            with claim_git_config(self._state, trusted):
                try:
                    _run_git(["worktree", "prune"], cwd=source)
                except WorkspaceError:
                    logger.warning("worktree prune did not run for a released request")

    def _worktree_source(self, request_id: str) -> Path | None:
        """The source checkout of a worktree-mode binding, or None. Never raises: removal must still run."""
        try:
            data = self.binding(request_id)
        except WorkspaceError:
            return None
        if data is None or data.get("workspace_mode") != WORKTREE or not data.get("source"):
            return None
        return Path(str(data["source"]))

    def collect_diff(self, request_id: str) -> tuple[tuple[str, ...], str]:
        """Read the file list and patch of the clone's files against the bound base. Nothing is committed.

        The patch is scanned for secrets before it is returned, so a refused patch never leaves this function.
        The caller stores exactly this returned string (save_diff), so the scanned text is the stored text.
        """
        path = self.path_for(request_id)
        if not path.is_dir():
            raise WorkspaceError("Workspace for this request does not exist.")
        # A link in place of the clone would make git read some other folder of the platform.
        if path.is_symlink() or path.resolve().parent != self._root.resolve():
            raise WorkspaceError("Workspace folder is a link and is refused. Claim the request again.")
        bound = self._verified_binding(request_id)
        _refuse_nested_repository(path)
        stack_dir = str(bound["stack_dir"])
        base_sha = str(bound["base_sha"])
        with tempfile.TemporaryDirectory(prefix="sbe-diff-") as folder:  # outside every agent-writable mount
            git_dir = Path(folder) / "repo.git"
            # Trusted for this one clone: the source recorded by this claim's binding, canonicalised and checked.
            trusted = canonical_trusted_paths(Path(str(bound["source"])))
            with claim_git_config(self._state, trusted):
                _run_git(["clone", "--bare", "--quiet", "--no-local", "--", str(bound["source"]), str(git_dir)])
            tree = _Tree(git_dir, path)
            # A Windows bind mount reports host-written files as 0777 and refuses chmod. Git would then
            # stage a normal .tf edit as 100755. Ignore those bits only when modes cannot be stored.
            filemode = () if _worktree_honors_filemode(path) else ("-c", "core.filemode=false")
            token = _GIT_EXTRA.set(filemode)
            try:
                _run_git(["update-ref", "--no-deref", "HEAD", base_sha], cwd=tree)
                _run_git(["read-tree", base_sha], cwd=tree)
                secret_changes = _secret_file_changes(tree)
                if secret_changes:
                    raise WorkspaceError(
                        "Submission refused: a changed file has a secret-like name and cannot be submitted: "
                        f"{', '.join(secret_changes)}. Nothing was stored. Remove the change and submit again."
                    )
                # The exclusion is git's own pathspec magic: git does not stage a secret-named file at all.
                _run_git(["add", "-A", "--", ".", *_secret_pathspecs(exclude=True)], cwd=tree)
                names = _run_git(
                    ["diff", "--cached", *_DIFF_SAFE_OPTIONS, "--no-renames", "--name-only", "-z"], cwd=tree
                )
                files = tuple(name for name in names.split("\0") if name)
                if len(files) > MAX_CHANGED_FILES:
                    raise WorkspaceError(f"Too many changed files (limit {MAX_CHANGED_FILES}).")
                for name in files:
                    _check_relative(name)
                outside = files_outside_stack(files, stack_parts(stack_dir))
                if outside:
                    raise WorkspaceError(
                        f"Submission refused: {len(outside)} changed file(s) are outside the stack directory "
                        f"'{stack_dir}'. Nothing was stored."
                    )
                patch = _run_git(["diff", "--cached", *_DIFF_SAFE_OPTIONS, "--no-color", "--binary"], cwd=tree)
            finally:
                _GIT_EXTRA.reset(token)
        _refuse_secret_patch(patch)
        return files, patch

    def save_diff(self, request_id: str, patch: str) -> str:
        """Write the patch under _diffs/ and return its file name (the diff reference).

        Second check at the storage point: a patch with a secret is refused here too, and nothing is written.
        """
        _refuse_secret_patch(patch)
        folder = self._root / DIFFS_FOLDER
        if folder.is_symlink():
            raise WorkspaceError("The diff folder is a link. Nothing was stored.")
        folder.mkdir(parents=True, exist_ok=True)
        content = patch.encode("utf-8")
        digest = hashlib.sha256(content).hexdigest()
        name = _store_once(folder, (f"{_check_id(request_id)}.patch", f"{request_id}-{digest[:16]}.patch"), content)
        bound = self.binding(request_id)
        if bound is not None:
            self._save_binding(request_id, {**bound, "diff_ref": f"{DIFFS_FOLDER}/{name}", "diff_sha256": digest})
        return f"{DIFFS_FOLDER}/{name}"

    def verified_diff(self, request_id: str, expected_sha256: str) -> str:
        """The stored patch of this claim, read only when it is the one bound at submit (E03).

        Refused: no binding or no bound diff, a diff reference that is not `_diffs/<request>[-digest].patch`, a link,
        a missing file, or a digest that differs from the binding or from expected_sha256. Reads and never writes.
        The bytes are returned exactly as stored, so a caller validates the text that was hashed.
        """
        data = self.binding(request_id)
        if data is None:
            raise WorkspaceError("Workspace has no binding. Claim the request again.")
        reference, digest = data.get("diff_ref"), data.get("diff_sha256")
        if not reference or not digest:
            raise WorkspaceError("No diff is bound to this request.")
        if digest != expected_sha256:
            raise WorkspaceError("The bound diff does not match the submitted revision. Nothing was read.")
        prefix = f"{DIFFS_FOLDER}/"
        name = reference[len(prefix) :] if reference.startswith(prefix) else ""
        own_name = rf"{re.escape(_check_id(request_id))}(?:-[0-9a-f]{{16}})?\.patch"
        if not re.fullmatch(own_name, name):
            raise WorkspaceError("The bound diff reference is not a stored diff of this request. Nothing was read.")
        folder = self._root / DIFFS_FOLDER
        file = folder / name
        if folder.is_symlink() or file.is_symlink() or not file.is_file():
            raise WorkspaceError("The bound diff is missing or is a link. Nothing was read.")
        if file.resolve().parent != folder.resolve():
            raise WorkspaceError("The bound diff is outside the diff folder. Nothing was read.")
        content = file.read_bytes()
        if hashlib.sha256(content).hexdigest() != digest:
            raise WorkspaceError("The stored diff changed after it was bound. Nothing was read.")
        return content.decode("utf-8")


def _store_once(folder: Path, names: tuple[str, ...], content: bytes) -> str:
    """Write a patch without ever replacing one: a later, different submission gets its own file.

    Binary mode keeps the bytes equal to the scanned and hashed text. Exclusive creation also refuses a link that
    was planted under the expected name.
    """
    for name in names:
        file = folder / name
        try:
            with file.open("xb") as handle:
                handle.write(content)
            return name
        except FileExistsError:
            if not file.is_symlink() and file.is_file() and file.read_bytes() == content:
                return name
    raise WorkspaceError("The diff could not be stored without replacing another one. Nothing was stored.")


def _remove_tree(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()  # the link or stray file itself, never what it points at
    elif path.exists():
        # git marks object files read-only; Windows refuses to delete them unless they are made writable first.
        shutil.rmtree(path, onexc=_make_writable_and_retry)


def _refuse_nested_repository(path: Path) -> None:
    """A repository inside the clone has its own config. Only the clone's own top-level .git may exist."""
    for folder, directories, files in os.walk(path):
        nested = [name for name in (*directories, *files) if name.lower() == ".git"]
        if Path(folder) == path:
            directories[:] = [name for name in directories if name.lower() != ".git"]
        elif nested:
            raise WorkspaceError("Submission refused: the workspace holds a nested Git repository.")


def _make_writable_and_retry(func: Callable[[str], object], path: str, exc: BaseException) -> None:
    # Only unlink and rmdir are retried after the owner write bit is added. shutil's fd-based walk also reports
    # os.open, os.scandir and others here, and those need their own arguments, so the original error is raised.
    if func not in (os.unlink, os.rmdir):
        raise exc
    # Add the owner write bit and keep every other bit. A plain S_IWRITE would drop read and
    # execute on Linux, so the retry could not list the folder ("Permission denied" on .git).
    os.chmod(path, os.stat(path).st_mode | stat.S_IWRITE)
    func(path)


def _secret_pathspecs(*, exclude: bool) -> list[str]:
    """git pathspecs for SECRET_FILE_PATTERNS. exclude=True makes them exclusions for `git add`."""
    magic = "exclude,glob,icase" if exclude else "glob,icase"
    return [f":({magic})**/{pattern}" for pattern in SECRET_FILE_PATTERNS]


def _worktree_honors_filemode(work_tree: Path) -> bool:
    """True when Unix modes can be stored. False on a Windows bind mount.

    Host-written files on that mount stay 0777 and chmod is refused, while a file the API creates itself can still
    be 0644. Either signal means git's executable bit is not a real mode change. A probe that cannot be created is
    treated as honouring modes, so a real executable is still staged as 100755 and F01 can refuse it.
    """
    for dirpath, dirnames, filenames in os.walk(work_tree):
        dirnames[:] = [name for name in dirnames if name != ".git"]
        for name in filenames:
            path = Path(dirpath) / name
            try:
                info = os.lstat(path)
            except OSError:
                continue
            if not stat.S_ISREG(info.st_mode):
                continue
            if info.st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH) == 0:
                continue
            try:
                os.chmod(path, stat.S_IMODE(info.st_mode))
            except OSError:
                return False
    probe = work_tree / f".sbe-filemode-{os.getpid()}-{os.urandom(4).hex()}"
    try:
        fd = os.open(probe, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        os.close(fd)
        os.chmod(probe, 0o644)
        info = os.lstat(probe)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            return True
        return info.st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH) == 0
    except OSError:
        return True
    finally:
        try:
            probe.unlink()
        except OSError:
            if probe.exists():
                raise WorkspaceError(
                    "Submission refused: the workspace file-mode probe could not be removed."
                ) from None


def _secret_file_changes(tree: _Tree) -> tuple[str, ...]:
    """Paths of secret-named files that the agent created, changed or deleted (untracked files included).

    Unchanged tracked secret-named files are not listed: they are not a change, and git does not stage them.
    """
    output = _run_git(
        [
            "status",
            "--porcelain=v1",
            "-z",
            "--no-renames",
            "--untracked-files=all",
            "--ignore-submodules=all",
            "--",
            *_secret_pathspecs(exclude=False),
        ],
        cwd=tree,
    )
    # Porcelain v1 -z: each entry is "XY <path>" followed by NUL. Staging has not run yet, so no rename entries.
    return tuple(entry[3:] for entry in output.split("\0") if len(entry) > 3)


def _check_relative(name: str) -> None:
    """A changed file must be a plain relative path inside the clone (T2-07)."""
    parts = Path(name).parts
    if Path(name).is_absolute() or name.startswith(("/", "\\")) or ".." in parts or ":" in name:
        raise WorkspaceError("A changed file path points outside the workspace. Submission refused.")
    if parts and parts[0] == ".git":
        raise WorkspaceError("Changes inside .git are not allowed. Submission refused.")


def _refuse_secret_patch(patch: str) -> None:
    """H4: a patch that matches a secret rule is refused before it is stored or returned (B.8).

    The message names the rule only. It never quotes the patch or the matched text, and nothing is stored.
    """
    rules = secret_rules_in(patch)
    if rules:
        raise WorkspaceError(
            f"Submission refused: the change contains a secret (rule: {', '.join(rules)}). "
            "Nothing was stored. Remove the value and submit again."
        )
