"""Line-level declarations from git history (the [history] table of SIGNOFF.toml).

Each line has one owner, and the owner declares it:

1. The owner is the commit that landed the line on the default branch
   ('git blame --first-parent'): a commit made there directly, a squash commit, or the merge
   commit of a pull request. Its message declares the levels with "Key: value" lines
   (AI-Generation, Human-Review, ...) or the ticked checkboxes of a pull request template; a
   [[commits]] entry corrects it. Commits and pull requests inside it declare nothing.
2. A review is the higher of the owner's level (or the file level's, where that declares the
   line) and an [[attestations]] entry of the file whose content (a git blob) already contained
   the line.
3. An owner that declares nothing leaves its lines to the file-level declaration (the annotations of
   SIGNOFF.toml), or fails lint with undeclared = "error". One that declares some
   axes but not all, or leaves the template unfilled, is an error.

Lines that aren't on the default branch yet (a feature branch, a pull request's merge preview,
uncommitted changes) are the diff against it. They take the declaration given for the change
(the pull request description); without one they are shown with the generation their commits
say, and nothing about them fails. 'landed' (lint --landed, a merge queue's run) says that HEAD
is a commit of the default branch as it is.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
from dataclasses import dataclass, replace
from typing import NamedTuple
from pathlib import Path

from .gate import judge
from .globbing import matches
from .model import (AXES, FINDINGS, FINDINGS_REVIEWS, LEVEL_KEYS, LIST_KEYS, TODO, Declaration,
                    canonical_key, error_axes, findings_problems, findings_value,
                    valid_findings, validate, worst_findings)

UNCOMMITTED = "0" * 40
_REV_LIKE = re.compile(r"[0-9A-Za-z][0-9A-Za-z._/^~@{}-]{0,79}")  # a hash, tag or branch, as an entry names one
REVERT = re.compile(r"^This reverts commit ([0-9a-f]{7,64})", re.M)
# GitHub's Revert button: the pull request's description, and the subject of its commits
REVERT_PR = re.compile(r"^Reverts ([\w.-]+/[\w.-]+#\d+)", re.M)
REVERT_SUBJECT = re.compile(r'^Revert "')
# the subject GitHub gives a pull request's merge commit, and (by default) its squash commit
PULL_REQUEST = re.compile(r"^Merge pull request #\d+ |\(#\d+\)$")
QUEUE_REF = "refs/heads/gh-readonly-queue/"  # GITHUB_REF of a merge queue's run: HEAD is what will land
BINARY_PROBE = 16384


class HistoryError(Exception):
    pass


# git with the settings that change what aisignoff reads pinned to git's defaults, so that a
# personal or system config (another diff algorithm, other output formats; for an ignore-revs
# file of one's own, see _blame) can't make one machine work out other levels than another
GIT = ["git", "-c", "blame.markIgnoredLines=false", "-c", "log.showRoot=true", "-c", "advice.graftFileDeprecated=false",
       "-c", "blame.markUnblamableLines=false", "-c", "diff.algorithm=myers", "-c", "diff.renames=true",
       "-c", "diff.noprefix=false", "-c", "diff.mnemonicPrefix=false", "-c", "diff.relative=false",
       "-c", "diff.external=", "-c", "core.quotePath=true", "-c", "log.showSignature=false", "-c", "color.ui=false",
       "-c", "diff.indentHeuristic=true", "-c", "diff.interHunkContext=0", "-c", "diff.renameLimit=1000",
       "-c", "i18n.logOutputEncoding=UTF-8"]

# the oldest git that aisignoff runs with: older ones lack options it needs (--diff-merges, --path-format)
# and would read some of the history wrong without saying so. 2.34 is Ubuntu 22.04's git.
MIN_GIT = (2, 34)
_git_version_cache: list = []


def git_version() -> tuple[int, ...] | None:
    """The version of git, as (major, minor, patch); None if git isn't installed or can't say."""
    if not _git_version_cache:
        try:
            out = subprocess.run(["git", "--version"], capture_output=True, text=True, env=git_env()).stdout
        except FileNotFoundError:
            out = ""
        m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", out)
        _git_version_cache.append(tuple(int(g or 0) for g in m.groups()) if m else None)
    return _git_version_cache[0]


def check_git() -> None:
    """Stop (a configuration error) when git is missing or older than MIN_GIT."""
    version = git_version()
    if version is None:
        raise HistoryError("git is not installed (or 'git --version' says no version)")
    if version[:2] < MIN_GIT:
        raise HistoryError(f"git {'.'.join(map(str, version))} is too old: aisignoff needs git "
                           f"{'.'.join(map(str, MIN_GIT))} or later to read the history")


def comparable(declaration: dict) -> str:
    """A declaration's levels and names as text to compare: not its source, which only says
    where they came from, in words that may change between versions."""
    return json.dumps({k: v for k, v in declaration.items() if k != "source"}, sort_keys=True, ensure_ascii=False)


_safe_directories: list[str] | None = None


def _user_safe_directories() -> list[str]:
    """The safe.directory values of the user's and the system's git configuration (a CI container's checkout
    is owned by another user), which git_env passes on: git reads them only from that configuration."""
    global _safe_directories
    if _safe_directories is None:
        try:
            r = subprocess.run(["git", "config", "--get-all", "safe.directory"], capture_output=True, text=True,
                               encoding="utf-8", errors="surrogateescape")
            _safe_directories = r.stdout.splitlines() if r.returncode == 0 else []
        except OSError:
            _safe_directories = []
    return _safe_directories


def git_env() -> dict[str, str]:
    """The environment for git: English messages, since a few of them are read (ambiguous hashes), and
    none of the configuration of the user or the machine, so that only the repository's own counts."""
    # GIT_CONFIG_GLOBAL, GIT_CONFIG_NOSYSTEM and no configuration from the environment: another diff
    # algorithm, rename limit, log encoding, ignore-revs file, ... of one machine can't change the levels.
    # safe.directory is passed on: it is the user's decision which repositories git may read
    # GIT_NO_REPLACE_OBJECTS: refs/replace/ are local to a clone, so they'd make one machine see another history
    # GIT_DIFF_OPTS would replace --unified=0, whose hunks are read as the changed lines
    # GIT_GRAFT_FILE: grafts (.git/info/grafts) are local to a clone like replace refs; an empty file turns them off
    env = {k: v for k, v in os.environ.items() if k != "GIT_DIFF_OPTS" and k != "GIT_CONFIG_PARAMETERS"
           and not k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")) and k != "GIT_CONFIG_COUNT"}
    # core.excludesFile: without a global configuration, git still reads the personal ignore file of the XDG folder
    # (~/.config/git/ignore), which would make the files to check depend on the machine
    settings = [("safe.directory", value) for value in _user_safe_directories()] + [("core.excludesFile", os.devnull)]
    env.update({f"GIT_CONFIG_KEY_{n}": key for n, (key, _) in enumerate(settings)})
    env.update({f"GIT_CONFIG_VALUE_{n}": value for n, (_, value) in enumerate(settings)})
    # GIT_LITERAL_PATHSPECS: a file name is a file name, never a pattern ("sample[1]" isn't "sample1")
    return {**env, "GIT_LITERAL_PATHSPECS": "1",
            "GIT_CONFIG_COUNT": str(len(settings)), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "LC_ALL": "C", "LANGUAGE": "", "GIT_NO_REPLACE_OBJECTS": "1", "GIT_GRAFT_FILE": os.devnull}


def _commit(root: Path, ref: str) -> str | None:
    """The commit a ref names, None if there is none."""
    return (_git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False) or "").strip() or None


def default_branch_names(root: Path, setting: str | None) -> list[str]:
    """The names the default branch may have: [history] default-branch, else the one origin or GitHub's event
    names, else the first of main and master that exists (both when neither does)."""
    if setting:
        return [setting]
    remote = (_git(root, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD", check=False) or "").strip()
    # actions/checkout sets no origin/HEAD: GitHub's event names the default branch
    known = ([remote.split("/", 1)[1]] if "/" in remote else []) + _event_default_branch()
    if known:
        return known[:1]  # the one the remote names: a local branch named main or master is no other
    # a guess: the first of main and master that exists, so that a checked-out branch with the other name isn't taken
    # for the default branch
    return [n for n in ("main", "master") if _commit(root, f"refs/remotes/origin/{n}")
            or _commit(root, f"refs/heads/{n}")][:1] or ["main", "master"]


def branch_tip(root: Path, names: list[str]) -> str | None:
    """The tip of the first of NAMES that exists: origin's, or the local branch when it is ahead of origin's (commits
    that aren't pushed yet) or the only one."""
    for n in names:
        remote, local = _commit(root, f"refs/remotes/origin/{n}"), _commit(root, f"refs/heads/{n}")
        if remote and local and subprocess.run([*GIT, "-C", str(root), "merge-base", "--is-ancestor", remote, local],
                                               env=git_env(), capture_output=True).returncode == 0:
            return local
        if remote or local:
            return remote or local
    return None


def default_tip(root: Path, setting: str | None) -> str | None:
    """The tip of the default branch as lint reads it (HEAD when it is checked out), for the commands that only
    need where it is (badge --commits)."""
    names = default_branch_names(root, setting)
    current = (_git(root, "symbolic-ref", "--short", "-q", "HEAD", check=False) or "").strip()
    if current and current in names:
        return _commit(root, "HEAD")
    return branch_tip(root, names)


def _event_default_branch() -> list[str]:
    """The repository's default branch as GitHub Actions' event names it, if it does."""
    name = os.environ.get("GITHUB_EVENT_PATH")
    if not name:
        return []
    try:
        with open(name, encoding="utf-8") as f:
            branch = (json.load(f).get("repository") or {}).get("default_branch")
    except (OSError, ValueError, AttributeError):
        return []
    return [branch] if isinstance(branch, str) and branch else []


def _subcommand(args) -> str:
    """The git command of ARGS, for messages: the first word that isn't an option or the value of -c."""
    return next((a for i, a in enumerate(args) if not a.startswith("-") and (i == 0 or args[i - 1] != "-c")), "")


def _git(root: Path, *args: str, check: bool = True, stdin: bytes | None = None) -> str | None:
    try:
        r = subprocess.run([*GIT, "-C", str(root), *args], env=git_env(), capture_output=True, input=stdin)
    except FileNotFoundError:
        raise HistoryError("git is not installed")
    if r.returncode != 0:
        if check:
            raise HistoryError(f"git {_subcommand(args)} failed: {r.stderr.decode('utf-8', 'replace').strip()}")
        return None
    return r.stdout.decode("utf-8", "surrogateescape")


def _git_bytes(root: Path, *args: str, stdin: bytes | None = None) -> bytes | None:
    """git's output as bytes (a blob's content); None if it fails."""
    try:
        r = subprocess.run([*GIT, "-C", str(root), *args], env=git_env(), capture_output=True, input=stdin)
    except FileNotFoundError:
        raise HistoryError("git is not installed")
    return r.stdout if r.returncode == 0 else None


def _git_error(root: Path, *args: str) -> str:
    try:
        r = subprocess.run([*GIT, "-C", str(root), *args], env=git_env(), capture_output=True)
    except FileNotFoundError:
        return ""
    return r.stderr.decode("utf-8", "replace") if r.returncode else ""


def present(root: Path, path: str) -> bool:
    """Whether the work tree has this file as git tracks it: a file, or a symlink, which git keeps
    as its target text whether or not the target exists (never follow it)."""
    full = root / path
    return full.is_symlink() or full.is_file()


def hash_file(root: Path, path: str) -> str | None:
    """The blob git would store for the work tree's file: for a symlink, the blob of its target
    text, as git stores it (hash-object would read what it points to, or fail when that's missing)."""
    full = root / path
    if full.is_symlink():
        try:
            target = os.fsencode(os.readlink(full))
        except OSError:
            return None
        out = _git(root, "hash-object", "-t", "blob", "--stdin", check=False, stdin=target)
    else:
        out = _git(root, "hash-object", "--", path, check=False)
    return out.strip() or None if out else None


def unavailable_reason(root: Path) -> str | None:
    """Why history can't be used here (None if it can)."""
    inside = _git(root, "rev-parse", "--is-inside-work-tree", check=False)
    if inside is None or inside.strip() != "true":
        return "directory outside a git work tree"
    if (_git(root, "rev-parse", "--is-shallow-repository", check=False) or "").strip() == "true":
        return "shallow clone (check out with fetch-depth: 0)"
    return None


@dataclass(frozen=True)
class Piece:
    """One axis of a declaration (its level and names) and where it comes from."""

    level: str | None
    names: tuple[str, ...]
    source: str
    kind: str  # commit | branch | attestation | file | declared | required
    problems: tuple[str, ...] = ()
    # the AI review axis only: its AI-Review-Findings value ("none", "minor", ...), None: none given
    findings: str | None = None


@dataclass
class Part:
    """The lines of a file that share one combined declaration."""

    declaration: Declaration
    errors: list[str]
    lines: int
    runs: list[list[int]]  # [first, last] line numbers, 1-based and inclusive
    kinds: tuple[str | None, ...]  # per axis: where its level comes from (None: nowhere)
    # lines that aren't on the default branch yet and have no declaration for the change: shown,
    # but their errors fail nothing
    advisory: bool = False


def short(sha: str) -> str:
    return sha[:7]


def pieces_from_values(values: dict, source: str, kind: str) -> dict[int, Piece]:
    """Axis index -> Piece for the axes whose level is given (names travel with their level)."""
    out = {}
    for i, (level, names) in enumerate(AXES):
        if values.get(level) is not None:
            v = values.get(names) or ()
            out[i] = Piece(values[level], tuple([v] if isinstance(v, str) else v), source, kind)
    findings = values.get(FINDINGS)
    if 2 in out and isinstance(findings, str) and valid_findings(findings):
        out[2] = replace(out[2], findings=findings_value(findings))
    return out


_FENCE = re.compile(r"^\s*(```+|~~~+)")
_KEY_LINE = re.compile(r"^([A-Za-z][A-Za-z-]*):[ \t]*(.*?)\s*$")


_CODE_SPAN = re.compile(r"(`+)(?!`).*?(?<!`)\1(?!`)")


def _prose_lines(text: str) -> list[str]:
    """The lines of a message outside fenced code blocks and HTML comments: a template or an
    example quoted in a message declares nothing. A backtick line whose info string has a
    backtick (inline code at the start of a line) opens no block, as in CommonMark, and a
    `<!--` inside inline code opens no comment. A block or comment that is never closed isn't
    one: its opening line counts as text, the blocks before it stay blocks (so a stray fence
    or comment can neither hide the declaration after it nor make a quoted example count)."""
    plain: set[int] = set()  # openers that are never closed
    while True:
        out, opener = _prose_pass(text.splitlines(), plain)
        if opener is None:
            return out
        plain.add(opener)


def _prose_pass(lines: list[str], plain: set[int]) -> tuple[list[str], int | None]:
    out, fence, comment, opened = [], None, False, None
    for n, line in enumerate(lines):
        if comment:
            if "-->" not in line:
                continue
            comment, line = False, line.split("-->", 1)[1]
        m = _FENCE.match(line) if n not in plain else None
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line.strip()[len(m.group(1)):]:
                fence = None
            continue
        if m and not (m.group(1)[0] == "`" and "`" in line.strip()[len(m.group(1)):]):
            fence, opened = m.group(1), n
            continue
        if n not in plain:
            rest = _CODE_SPAN.sub(lambda c: "\0" * len(c.group(0)), line)  # code spans hold no comment
            while "<!--" in rest:  # a comment, also one opened mid-line
                i = rest.index("<!--")
                j = rest.find("-->", i + 4)
                if j >= 0:
                    line, rest = line[:i] + line[j + 3:], rest[:i] + rest[j + 3:]
                else:
                    line, rest, comment, opened = line[:i], rest[:i], True, n
        out.append(line)
    return out, opened if (fence or comment) else None


def parse_trailers(text: str, source: str) -> dict[int, Piece]:
    """Axis pieces from 'Key: value' lines (AI-Generation: G2, Reviewed-by: ...) anywhere in a
    message body, outside code blocks. Not only git's trailer paragraph: a Co-authored-by
    paragraph after it, or GitHub's squash co-author block, would hide that silently. Names
    without their level are ignored (Reviewed-by is a common trailer on its own); conflicting
    levels are a problem."""
    levels: dict[str, str] = {}
    names: dict[str, list[str]] = {k: [] for k in LIST_KEYS}
    problems = []
    blank = []
    for line in _prose_lines(text):
        m = _KEY_LINE.match(line)
        if not m:
            continue
        key, v = canonical_key(m.group(1)), m.group(2)
        if key in LEVEL_KEYS and not v:
            blank.append(key)  # "Human-Review:" left empty: a template that wasn't filled in
        if key is None or not v:
            continue
        if key in LEVEL_KEYS:
            if key in levels and levels[key] != v:
                problems.append(f"{source} has conflicting {key} trailers ({levels[key]}, {v})")
            levels[key] = v
        elif v not in names[key]:
            names[key].append(v)
    for key in blank:
        levels.setdefault(key, TODO)
    # a problem goes with the axis it is about (conflicting Human-Review trailers: the human review), so that a
    # [[commits]] entry that corrects that axis settles it; one that names no axis goes with every axis
    return {i: Piece(levels[level], tuple(names[n]), source, "commit",
                     tuple(x for x in problems if level in error_axes(x)))
            for i, (level, n) in enumerate(AXES) if level in levels}


_BOX = re.compile(r"^\s*[-*]\s+\[([ xX])\]\s+(.*)$")
_BOX_LEVEL = re.compile(r"^\*\*([GHA][0-3])\*\*")
# a model box: **Name** (Vendor), and the tuning of the gate's ranking after it: [effort=high] (0.28.0)
_BOX_MODEL = re.compile(r"^\*\*([^*:]+)\*\*\s*(\([^()]*\))?\s*(\[[^\[\]]*\])?$")
_BOX_OTHER = re.compile(r"^\*\*Other:\*\*\s*(.*)$")
# the AI review boxes of the templates of SIGNOFF.toml version 3 and before, read by what they say: their A1 ("the AI
# that wrote the change checked its own work") is today's A0, their A2 ("a new AI session, without the generating
# conversation") today's A1, which has the same words (0.31.1)
_OLD_SELF_CHECK = re.compile(r"\bchecked its own work\b", re.I)
_NEW_SESSION = re.compile(r"\bA new AI session,?\s+without the generating conversation\b", re.I)


# a line that starts something of its own, so it doesn't continue the box above it: a key line, or the findings line
_NOT_WRAPPED = re.compile(r"^(?:[A-Za-z][\w-]*:|\s*(?:[-*+]\s+)?[*_]*" + FINDINGS + r"[*_]*\s*:)", re.I)


_LIST_ITEM = re.compile(r"^\s*\d+[.)](\s|$)")  # a numbered list item starts something of its own


def _boxes(text: str) -> list[tuple[bool, str, str]]:
    """The checkbox items of a Markdown text: (ticked, text with wrapped lines joined, the box's own line).
    A key line or the findings line right below a box isn't a wrapped line of it."""
    items: list[list] = []
    joinable = False
    for line in _prose_lines(text):
        m = _BOX.match(line)
        if m:
            items.append([m.group(1) != " ", m.group(2).strip(), m.group(2).strip()])
            joinable = True
        elif joinable and line.strip() and not line.lstrip().startswith(("#", "-", "*", "+", ">")) \
                and not _LIST_ITEM.match(line) and not _NOT_WRAPPED.match(line):
            items[-1][1] += " " + line.strip()
        else:
            joinable = False
    return [(t, x, own) for t, x, own in items]


_FINDINGS_LINE = re.compile(rf"^\s*(?:[-*+]\s+)?[*_]*{FINDINGS}[*_]*\s*:[*_]*[ \t]*(.*?)\s*$", re.I)


# a line meant as the findings line, misspelt: "AI-Review-Finding:", "AI Review Findings:", "AIReviewFindings:"
_FINDINGS_TYPO = re.compile(r"^\W*ai[\W_]*review[\W_]*finding\w*\W*:", re.I)


def findings_line(text: str) -> str | None:
    """The value of the "AI-Review-Findings:" line of a message ("" if it is left empty), outside
    code blocks and comments; with several lines, the most severe value (an invalid one first, so
    that it is reported), and a line left empty only when no other is filled in. The key may be in
    bold, as a template is often filled in. None: the message has no such line."""
    values = []
    for line in _prose_lines(text):
        m = _FINDINGS_LINE.match(line)
        if m:
            values.append(m.group(1).strip().strip("*_`").strip())
    if not values:
        return None
    worst = worst_findings(values)
    return findings_value(worst) if valid_findings(worst) else worst  # "**Minor.**" is "minor"


def parse_checkboxes(text: str, author: str, source: str) -> dict[int, Piece]:
    """Axis pieces from the ticked checkboxes of a pull request template in a commit message
    (a squash commit with the default message "Pull request title and description"):

        - [x] **G3** AI-autonomous: ...           the generation level (one)
        - [x] **Claude Opus** (Anthropic)         a model that wrote parts of it
        - [ ] **Other:** Some model               another one, if filled in
        - [x] **H1** I ran the tests ...          the highest ticked human review level
        - [x] **A2** A new AI session ... Model: X  the highest ticked AI review level

    The human review is the commit author's; the AI review names the model after "Model:", and
    for A1 otherwise the models that wrote the change (a new session of them). As in the template,
    no ticked AI review box means A0.
    Models count only between the generation and the human review boxes, and boxes in code
    blocks not at all. Generation or human review boxes that are there with none ticked are a
    template that wasn't filled in: TODO. Nothing is returned without any level box."""
    levels: dict[str, list[str]] = {"G": [], "H": [], "A": []}
    seen: set[str] = set()
    models: list[str] = []
    reviewer: dict[str, str] = {}
    for ticked, item, own in _boxes(text):
        level = _BOX_LEVEL.match(item)
        if level:
            code = level.group(1)
            if code[0] == "A":
                code = ("A0" if _OLD_SELF_CHECK.search(item) else "A1" if _NEW_SESSION.search(item) else code)
            seen.add(code[0])
            if code[0] == "G":
                models = []  # the models are the boxes after the last generation level
            if ticked:
                levels[code[0]].append(code)
            # the word Model on its own ("Model:", "Model, if not one of the above:"), never one that starts with it
            found = re.search(r"\bModel\b[^:]*:(.*)", item) if ticked and code[0] == "A" else None
            if found and found.group(1).strip():  # only the text after "Model...:", never the box's own words
                reviewer[code] = found.group(1).strip()
            continue
        if not ticked or "G" not in seen or "H" in seen:  # models are listed after the generation levels
            continue
        other = _BOX_OTHER.match(item)
        if other:
            if other.group(1).strip():
                models.append(other.group(1).strip())
            continue
        model = _BOX_MODEL.match(item) or _BOX_MODEL.match(own)  # a wrapped line below doesn't change the model
        if model:
            models.append(" ".join(x for x in (model.group(1).strip(), model.group(2), model.group(3)) if x))
    if not seen:
        return {}
    problems = []
    if len(levels["G"]) > 1:
        problems.append(f"{source} ticks more than one generation level ({', '.join(levels['G'])})")
    out = {}
    names = {"G": tuple(models), "H": (author,) if author else ()}
    if "A" in seen and not levels["A"]:
        levels["A"] = ["A0"]  # "leave all unticked for A0"
    for letter in "GH":
        if letter in seen and not levels[letter]:
            levels[letter] = [TODO]
    for i, (letter, _) in enumerate(zip("GHA", AXES)):
        if not levels[letter]:
            continue
        top = max(levels[letter])
        if top == TODO:
            out[i] = Piece(TODO, (), f"{source}, pull request checkboxes", "commit", tuple(problems))
            continue
        if letter == "A":
            if top in reviewer:
                found = (reviewer[top],)
            elif top == "A1":
                found = tuple(f"{m}, new session without the generating conversation" for m in models)
            else:  # A0, or a review by a different model without its name
                found = ()
        else:
            found = names[letter]
        out[i] = Piece(top, found, f"{source}, pull request checkboxes", "commit", tuple(problems))
    return out


def parse_landed(body: str, author: str, source: str) -> tuple[dict[int, Piece], str | None]:
    """parse_message for the message of a commit, whose author is "Name <email>": the human review of
    ticked boxes in a commit authored by a bot (a squashed pull request that a bot opened) is by the
    "Responsible person" the message names, as before the merge. Without one, the author stays the
    name: that a bot can't take responsibility is checked at the gate, before the merge (a bot is
    recognised by its name, which lint doesn't judge in history)."""
    from .pullrequest import is_bot, reviewer
    name = author.split(" <", 1)[0].strip()
    if not is_bot(name):
        return parse_message(body, author, source)
    who, problems, _ = reviewer(body, name)
    # without a usable Responsible person line, the author as written
    return parse_message(body, author if problems else who, source)


def with_findings(pieces: dict[int, Piece], body: str) -> tuple[dict[int, Piece], str | None]:
    """The pieces of a message with the findings of its AI review of A1-A3 from its "AI-Review-Findings:" line, where
    that is valid, and the line's value as written (None without one): the one reading of the findings, before the
    merge and in history. An invalid value is the caller's to report."""
    value = findings_line(body)
    ai = pieces.get(2)
    if ai is not None and ai.level in FINDINGS_REVIEWS and valid_findings(value):
        pieces = {**pieces, 2: replace(ai, findings=findings_value(value))}
    return pieces, value


def parse_message(body: str, author: str, source: str) -> tuple[dict[int, Piece], str | None]:
    """The declaration in a commit message body or a pull request description: its "Key: value"
    lines, or the ticked checkboxes of a pull request template. One or the other: with both, both
    count (the lines where they overlap) and the second value is the problem to report. The
    "AI-Review-Findings:" line is the caller's to check
    (findings_line)."""
    from_trailers = parse_trailers(body, source)
    from_boxes = parse_checkboxes(body, author.strip(), source)
    if from_trailers and not any(ticked and _BOX_LEVEL.match(item) for ticked, item, _ in _boxes(body)):
        from_boxes = {}  # a template left unticked next to "Key: value" lines: the lines declare
    both = None
    if from_trailers and from_boxes:
        both = (f"{source} declares levels both as trailers and as ticked checkboxes; "
                "use one of them, or settle it with a [[commits]] entry")
    return {**from_boxes, **from_trailers}, both


_SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")


def _records(out: str) -> list[tuple[str, str, str, str, str]]:
    """(hash, parents, subject, author, message) of each commit in 'git log --format=FORMAT' output."""
    fields = out.split("\0")
    records = []
    for i in range(0, len(fields) - 4, 5):
        sha = fields[i].strip()
        if not _SHA.match(sha):
            raise HistoryError(f"unexpected git log output near {sha[:20]!r}")
        records.append((sha, fields[i + 1], fields[i + 2], fields[i + 3].strip(), fields[i + 4]))
    return records


def log_changes(out: str) -> list[tuple[str, list[tuple[str, str | None, str | None, list[str]]]]]:
    """The commits of 'git log --format=%x1e%H -z' output with --raw or --name-status: (commit, its changes), each
    change (status, old blob, new blob, its names: two for a rename or copy, else one); the blobs are None without
    --raw. The one reader of git's change lists: -z, so a name is a name, whatever bytes it has."""
    records = []
    for record in out.split("\x1e")[1:]:
        sha, _, rest = record.partition("\0")
        fields = rest.lstrip("\n").split("\0")
        changes, k = [], 0
        while k < len(fields):
            field = fields[k]
            if not field:
                k += 1
                continue
            if field.startswith(":"):  # --raw: ":mode mode blob blob status"
                meta = field[1:].split()
                status, old, new = (meta[4] if len(meta) > 4 else ""), meta[2], meta[3]
            else:  # --name-status
                status, old, new = field, None, None
            count = 2 if status[:1] in ("R", "C") else 1
            changes.append((status, old, new, fields[k + 1:k + 1 + count]))
            k += 1 + count
        records.append((sha.strip(), changes))
    return records


class Checked(NamedTuple):
    """What one attestation checked, as _load_attestations reads it (see there)."""
    until: int | None  # the ordinal of the last commit of the default branch with the checked content
    commit: str | None  # the commit that wrote that content elsewhere (a merged branch, the change)
    pieces: dict  # axis -> Piece
    blob: str | None
    scope: str | None  # for an attestation of a commit: that commit
    seq: int  # the order of recording
    at: int | None = None  # its ordinal in the order of recording


def entry_identity(e) -> tuple:
    """What an attestation or [[commits]] entry is: what it covers and what it says."""
    return (getattr(e, "path", None), getattr(e, "blob", None), e.commit, e.values)


def match_in_order(base: list, head: list) -> tuple[list[bool], list]:
    """Which entries of HEAD (SIGNOFF.toml of a change) are entries of BASE (of the default branch), matched in their
    order, each base entry once: what is left of the base's entries keeps its order in the change. An entry the change
    copies or moves is new (the order decides which correction or review counts), and the base's entries it doesn't
    keep in order are left over: the ones it removes or moves."""
    flags, left, j = [], [], 0
    keys = [entry_identity(b) for b in base]
    for e in head:
        key = entry_identity(e)
        k = next((n for n in range(j, len(base)) if keys[n] == key), None)
        if k is None:
            flags.append(False)
            continue
        flags.append(True)
        left += base[j:k]  # skipped: removed (gc), or moved past
        j = k + 1
    return flags, left + list(base[j:])


def combine(pieces) -> Declaration:
    """A Declaration from one piece (or None) per axis."""
    values, sources, problems = {}, [], []
    for (level, names), p in zip(AXES, pieces):
        if p is None:
            continue
        for x in p.problems:
            if x not in problems:
                problems.append(x)
        if p.level is None:
            continue
        values[level], values[names] = p.level, list(p.names)
        if p.source not in sources:
            sources.append(p.source)
    if len(pieces) > 2 and pieces[2] is not None and pieces[2].level is not None and pieces[2].findings:
        values[FINDINGS] = pieces[2].findings
    if not values and not problems:
        return Declaration()
    d = Declaration.from_mapping(values, " + ".join(sources) or "history")
    d.problems = problems
    return d


def format_runs(runs: list[list[int]], limit: int = 3) -> str:
    text = ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in runs[:limit])
    more = "" if len(runs) <= limit else f" and {len(runs) - limit} more range(s)"
    return ("line " if len(runs) == 1 and runs[0][0] == runs[0][1] else "lines ") + text + more


class History:
    """Resolves the declaration of each line of a project's files from git history."""

    def __init__(self, root: Path, config, declared: dict[int, Piece] | None = None, base: str | None = None,
                 landed: bool = False, cache=None):
        """declared: the declaration of the change that isn't on the default branch yet (the pull
        request description), None when there is none. base: the commit that change starts from,
        when the caller knows it (aisignoff diff BASE, lint --base). landed: HEAD is a commit of
        the default branch, or will be one as it is (a merge queue's commit, a release).
        cache: the BlameCache to read the origins of earlier runs from and record this run's in."""
        check_git()
        self.root = Path(root)
        self.config = config
        self.problems: list[str] = []
        self.notes: list[str] = []  # for the reader, never a failure
        self._warnings: list[str] = []
        self._word_notes: list[tuple[int, str]] = []  # what the words of history suggest: history_notes
        self.order: dict[str, int] = {}  # the default branch's first-parent commits: sha -> ordinal (1 = oldest)
        self.subjects: dict[str, str] = {}
        self.parents: dict[str, list[str]] = {}
        self._trailers: dict[str, dict[int, Piece]] = {}
        self._both: dict[str, str] = {}  # commits with trailers and checkboxes: the problem
        self._reverts: dict[str, str] = {}  # commit -> the commit its message says it reverts
        self._ancestor: dict[tuple[str, str], bool] = {}
        self._noted: set[str] = set()
        self._silent: list[str] = []  # commits that look like pull requests, own lines and declare nothing
        self._renames: list[tuple[str | None, str, str]] | None = None  # see _rename_rows
        self._resolved: dict[str, str | None] = {}  # see _resolve
        self.head = self._resolve("HEAD")
        if self.head is None:
            # no commit yet (an unborn branch), or a HEAD whose commit git can't read: the latter must not
            # pass for a repository without history
            ref = (_git(self.root, "rev-parse", "--verify", "--quiet", "HEAD", check=False) or "").strip()
            if ref:
                raise HistoryError(f"HEAD is {ref}, but git can't read that commit: "
                                   f"{_git_error(self.root, 'cat-file', '-t', ref).strip() or 'missing or corrupt'}")
        # only git's line end: a folder may begin or end with a space (" pkg/"), and the cache key needs it
        self.prefix = (_git(self.root, "rev-parse", "--show-prefix", check=False) or "").rstrip("\n")
        self.declared = declared
        self.landed = landed
        self._declared_given, self._base_given = declared is not None, base is not None
        self.default_tip: str | None = None  # see _find_base
        self._gate = False  # see gate_rules: not read yet
        self._gate_lock = threading.Lock()
        if not landed and os.environ.get("GITHUB_REF", "").startswith(QUEUE_REF):
            self.landed = True
            self.notes.append("this is a merge queue's run: HEAD is checked as the commit that lands on the "
                              "default branch")
        # the newest commit of the default branch that HEAD contains: what is landed
        self.base = self._find_base(base)
        self._load_chain()
        self.newest = len(self.order) + 1  # content that no commit of the default branch has yet
        self._base_config = False  # see base_config: not read yet
        # the commits of HEAD that aren't on the default branch yet
        self.pending: set[str] = set()
        if self.head and self.head != self.base:
            self.pending = set((_git(self.root, "rev-list", self.head, f"^{self.base}", check=False) or "").split())
        self.head_files = self._tree("HEAD") if self.head else {}
        self.base_blobs = self._tree(self.base) if self.base else {}
        self.changes = self._load_changes()
        if self._declared_given:
            self.base_config()  # the check before the merge stops on a default branch it can't read (exit code 2)
        self.corrections = self._load_corrections()
        self._check_branch_generations()
        self._check_entries()
        self.since = self._ordinal_of_setting(config.history.require_trailers_since)
        self.blame_options = (["-w"] if config.history.ignore_whitespace else []) + ["--root"] + self._ignore_revs()
        self.cache = cache.open(self) if cache is not None and self.base else None
        self.converted = self._converted()  # before the files are resolved, which runs in threads
        self.gone: list = []  # attestations of files deleted since: they cover no line
        self.attestation_keys: list[tuple] = []  # (attestation, the file it is listed under, its Checked)
        self.origins: dict[str, set[tuple]] = {}  # the different origins of the lines of each file resolved

        self._blob_logs: dict[str, str] = {}  # see _blob_until
        self._blob_history: tuple[set[str], str] | None = None  # see _attested_history
        self._excluded_touch: dict[str, bool] = {}  # see _may_cover_excluded
        self._changed: set[str] | None | bool = False  # see _change_files: not read yet
        self._dirs_before: dict[str, str | None] = {}  # see _was_record
        self._lines_memo: dict[tuple[str, str], set] = {}  # see _lines_of
        self._hashes: dict[str, str | None] = {}  # see _hash
        self._units: dict[str, str] | None = None  # see _unit_owners
        self._units_lock = threading.Lock()
        self._top = Path((_git(self.root, "rev-parse", "--show-toplevel", check=False) or "").rstrip("\n") or self.root)
        self.attestations = self._load_attestations()

    # ------------------------------------------------------------ the default branch
    def _default_tip(self) -> str | None:
        """The tip of the default branch: HEAD when it is checked out, else origin's (or the local
        one, when that is ahead of it or the only one)."""
        name = self.config.history.default_branch
        names = default_branch_names(self.root, name)
        current = (_git(self.root, "symbolic-ref", "--short", "-q", "HEAD", check=False) or "").strip()
        if current and current in names:
            return self.head
        # a pull request's run must know what has landed; so must --landed
        needed = bool(name) or self.landed or self._declared_given or self._base_given
        if self.landed:
            # HEAD lands as it is (a merge queue's commit, a release): its first-parent history is the default branch's
            return self.head
        return self._branch_tip(names, report=needed)

    def _branch_tip(self, names: list[str], report: bool = False) -> str | None:
        tip = branch_tip(self.root, names)
        if tip is None and report:
            name = names[0]
            if self.config.history.default_branch:
                # a setting that names nothing: the configuration is wrong, whatever the command
                raise HistoryError(f"[history] default-branch: there is no branch {name} here (neither "
                                   f"origin/{name} nor {name}); fetch it (in CI: fetch-depth: 0), or correct the setting")
            self.problems.append("there is no default branch here (none of " + ", ".join(names) + " as origin/<name> "
                                 "or a local branch), so every commit of HEAD counts as landed and nothing is "
                                 "checked as the change. Set default-branch in [history] of SIGNOFF.toml, and "
                                 "fetch it in CI (fetch-depth: 0)")
        return tip

    def _find_base(self, base: str | None) -> str | None:
        if self.head is None:
            return None
        tip = self._default_tip()
        self.default_tip = tip  # the default branch as it is now: the gate's rules are the ones it has (gate_rules)
        landed = self.head
        if tip and tip != self.head:
            # the commits of the default branch that HEAD doesn't have, newest first: the one below them is it
            ahead = (_git(self.root, "rev-list", "--first-parent", tip, f"^{self.head}", check=False) or "").split()
            landed = (self._resolve(ahead[-1] + "^") if ahead else tip) or self.head
        if base is None or self.declared is None:
            return landed
        start = self._resolve(base)
        if start is None or not self.is_ancestor(start, self.head):
            self.problems.append(f"--declare: {short(base)} is not in the history of HEAD, so it's unclear which "
                                 "lines are new; the declaration was not applied")
            self.declared = None
            return landed
        if start != landed and self.is_ancestor(landed, start) and tip and self.is_ancestor(start, tip):
            # the base is in the default branch, but only through a merge that HEAD doesn't have (a stacked
            # branch whose parent was merged): which lines are new can't be told from here, and dropping the
            # declaration would let the change pass undeclared
            self.problems.append(f"--declare: {short(base)} is in the default branch only through a merge that HEAD "
                                 "doesn't have, so it's unclear which lines are new; check the merge preview (the "
                                 "merge of the change into the default branch, with --base HEAD^1), or merge the "
                                 "default branch into the change first")
            self.declared = None
            return landed
        if start != landed and self.is_ancestor(landed, start):
            # the change goes into a branch that isn't the default branch: a pull request into a pull request
            self.notes.append("this change doesn't go into the default branch: only the pull request that lands "
                              "its lines there declares them, so the declaration given for it was not applied")
            self.declared = None
            return landed
        if start != landed and self.is_ancestor(start, landed):
            # a stale base: the commits between it and what HEAD has of the default branch are that branch's own
            return landed
        return start

    def _tree(self, rev: str) -> dict[str, str]:
        """path (relative to root) -> blob of the files of a commit."""
        out = _git(self.root, "ls-tree", "-r", "-z", rev, check=False) or ""
        tree = {}
        for row in out.split("\0"):
            meta, _, name = row.partition("\t")
            if name:
                tree[name] = meta.split()[2]
        return tree

    def _load_changes(self) -> dict[str, tuple[str | None, list[int], list[int]]]:
        """path -> (its path on the default branch, the lines removed there, the lines added here)
        for the files that differ from the default branch: the change that hasn't landed."""
        if self.base is None:
            return {}
        from .diff import DiffError, changed_lines
        try:
            found = changed_lines(self.root, self.base, self.config.history.ignore_whitespace)
        except DiffError as e:
            raise HistoryError(str(e))
        return {new: (old, removed, added) for (old, new), (removed, added) in found.items() if new}

    # ------------------------------------------------------------ commits
    def _load_chain(self) -> None:
        if self.base is None:  # no commit yet
            return
        records = _records(_git(self.root, "log", "--first-parent", f"--format={self.FORMAT}", self.base))
        for i, record in enumerate(records):
            self.order[record[0]] = len(records) - i
            self._remember(*record)

    # hash, parents, subject, author and message, each ended by NUL, which a commit message can't
    # contain (unlike any other separator, so a message can't pass for another commit's record)
    FORMAT = "%H%x00%P%x00%s%x00%an <%ae>%x00%B%x00"

    def _remember(self, sha: str, parents: str, subject: str, author: str, message: str) -> None:
        """A commit's own declaration (its message, the subject line aside) and what else is needed of it."""
        self.subjects[sha] = subject.strip()
        self.parents[sha] = parents.split()
        body = message.split("\n", 1)[1] if "\n" in message else ""
        pieces, both = parse_landed(body, author, self.describe(sha))
        # the findings of the review travel with the AI review: they become the findings level of the lines this commit
        # lands (a commit without them leaves its lines at F-)
        self._trailers[sha], value = with_findings(pieces, body)
        ai = self._trailers[sha].get(2)
        if ai is not None and ai.level in FINDINGS_REVIEWS and ai.findings is None:
            if value:
                self._trailers[sha][2] = replace(ai, problems=ai.problems + tuple(
                    f"{self.describe(sha)}: {w}" for w in findings_problems(ai.level, value)))
            elif value is None and sha in self.order:
                typo = next((line.strip() for line in _prose_lines(body) if _FINDINGS_TYPO.match(line)), None)
                if typo:
                    self._word_notes.append((-self.order.get(sha, 0), f"{self.describe(sha)} has a line {typo[:60]!r} that looks like "
                                          f"'{FINDINGS}:' but isn't, so it isn't read and its lines stay at F-; "
                                          "a review recorded in the review folder ('aisignoff attest --commit') gives "
                                          "them"))
        if both:
            self._both[sha] = both
        revert, pr = REVERT.search(body), REVERT_PR.search(body)
        if revert:
            self._reverts[sha] = short(revert.group(1))
        elif pr:
            self._reverts[sha] = pr.group(1)
        elif REVERT_SUBJECT.match(subject.strip()):
            self._reverts[sha] = "an earlier change"

    def describe(self, sha: str) -> str:
        subject = self.subjects.get(sha, "")
        if len(subject) > 48:
            subject = subject[:47] + "…"
        return f"commit {short(sha)}" + (f" ({subject})" if subject else "")

    def _resolve(self, rev: str) -> str | None:
        """The commit REV names, None if none; asked once per run (refs don't move while it runs)."""
        if rev not in self._resolved:
            out = _git(self.root, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}", check=False)
            self._resolved[rev] = out.strip() if out else None
        return self._resolved[rev]

    def _hash(self, path: str) -> str | None:
        """hash_file, once per file and run."""
        if path not in self._hashes:
            self._hashes[path] = hash_file(self.root, path)
        return self._hashes[path]

    def _check_branch_generations(self) -> None:
        """Before the merge, the description declares every line of the change: a commit of its branch that says
        a higher AI-Generation is an error of the change, whatever lines it left (a commit that only deletes
        lines too)."""
        if self.declared is None or 0 not in self.declared:
            return
        top = self.declared[0].level
        for sha in sorted(self.pending):
            own = self.commit_pieces(sha).get(0)  # reads the commit, and its parents
            # a merge inside the branch counts like any of its commits: one that landed a pull request into this one
            # with a higher AI-Generation is part of the change
            if own is not None and _level_value(own.level) > _level_value(top):
                self.problems.append(f"AI-Generation: {self.describe(sha)} says {own.level}, above the {top} of the pull "
                                     "request: declare the highest generation of the change in its description")

    def _load_corrections(self) -> dict[str, dict[int, Piece]]:
        out: dict[str, dict[int, Piece]] = {}
        for entry in self.config.commits:
            sha = self._resolve(entry.commit)
            where = f"{entry.filename} [[commits]] entry {entry.index}"
            if sha is None:
                err = _git_error(self.root, "rev-parse", "--verify", f"{entry.commit}^{{commit}}")
                what = "is ambiguous; give more digits" if "ambiguous" in err else "is not a commit of this repository"
                self.problems.append(f"{where}: {entry.commit} {what}")
                continue
            if sha not in self.order and not self.is_ancestor(sha, "HEAD"):
                self.problems.append(f"{where}: {entry.commit} is not in the history of HEAD (rebased or "
                                     "squashed away?), so it declares nothing")
                continue
            source = f"{entry.filename} [[commits]] {short(sha)}"
            pieces = pieces_from_values(entry.values, source, "commit")
            if sha not in self.order:
                # only the commit that landed a line declares it (0.27.0): an entry for another one would only seem to
                self.problems.append(f"{where}: {entry.commit} isn't a commit of the default branch's first-parent "
                                     "history (a commit inside a pull request), which declares nothing: correct the "
                                     "merge or squash commit that landed it, and delete this entry")
            out.setdefault(sha, {}).update(pieces)
        return out

    def _check_entries(self) -> None:
        """Each [[commits]] entry of SIGNOFF.toml must be a valid declaration of its commit (the
        commit's message, corrected by the entry), under the built-in rules (and the gate's, for a new one), also when
        the commit owns no line that is checked: a correction that breaks the rules isn't recorded
        quietly. An entry that leaves an axis undeclared is checked on the axes it has."""
        late = self.newest
        landed = self._landed_entries(late) if self.config.commits else []
        for entry, at in zip(self.config.commits, landed):
            sha = self._resolve(entry.commit)
            if sha is None or sha not in self.corrections:
                continue  # reported by _load_corrections
            d = combine([self.commit_pieces(sha).get(i) for i in range(3)])
            # an entry that the change under check adds is a new declaration: checked as at the gate
            new = at >= late
            # a correction the change adds is a new declaration of the commit's lines: the gate's rules for "**", only
            # on the axes it gives (the rest is the commit's message, history the gate doesn't judge)
            axes = set(pieces_from_values(entry.values, "the correction", "commit"))
            errors = [e for e in (judge(d, self.gate_rules(), axes=axes) if new else validate(d))
                      if not e.startswith("missing ")]
            for error in errors:
                self.problems.append(f"{entry.filename} [[commits]] entry {entry.index} ({entry.commit}): {error}")

    def _ignore_revs(self) -> list[str]:
        """--ignore-rev options from .git-blame-ignore-revs (or [history] ignore-revs-file).

        Each entry is resolved first: git blame stops at an entry it can't resolve (an
        abbreviated hash, a commit of other history), which must not pass for "not committed"."""
        self._ignored: list[tuple[str, str]] = []  # (sha, the file that lists it)
        name = self.config.history.ignore_revs_file
        if name is None:
            if not (self.root / ".git-blame-ignore-revs").is_file():
                return []
            name = ".git-blame-ignore-revs"
        path = self.root / name
        if path.is_symlink():
            # a link could point at any file outside the project (or in .git), whose lines
            # would be named in the problems below
            raise HistoryError(f"{name} is a symbolic link: the blame ignore file must be a regular file of the project")
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            if self.config.history.ignore_revs_file is not None:  # a setting that names nothing
                raise HistoryError(f"[history] ignore-revs-file: {name} does not exist")
            return []
        options = []
        for number, line in enumerate(text.splitlines(), 1):
            rev = line.split("#", 1)[0].strip()
            if not rev:
                continue
            sha = self._resolve(rev)
            if sha is None:
                # only something that looks like a revision is repeated: never a line of another kind of file
                shown = rev if _REV_LIKE.fullmatch(rev) else "the entry"
                self.problems.append(f"{name} line {number}: {shown} is not a commit of this repository; remove it, "
                                     "or give the full hash")
            else:
                options += ["--ignore-rev", sha]
                self._ignored.append((sha, name))
        return options

    def _ordinal_of_setting(self, rev: str | None) -> int | None:
        if rev is None:
            return None
        sha = self._resolve(rev)
        if sha is None or sha not in self.order:  # a setting that names nothing
            raise HistoryError(f"[history] require-trailers-since: {rev} is not a commit of the default branch")
        return self.order[sha]

    def commit_pieces(self, sha: str) -> dict[int, Piece]:
        """The declaration of a commit: its message, corrected axis by axis by [[commits]]."""
        if sha not in self._trailers:  # a commit that isn't on the default branch's first-parent chain
            out = _git(self.root, "log", "-1", f"--format={self.FORMAT}", sha, check=False) or ""
            self._remember(*(_records(out) or [(sha, "", "", "", "")])[0])
        pieces = dict(self._trailers[sha])
        if sha in self._both and sha not in self.corrections:
            pieces = {i: replace(p, problems=p.problems + (self._both[sha],)) for i, p in pieces.items()}
        pieces.update(self.corrections.get(sha, {}))
        if sha in self.corrections and 2 not in pieces:
            # a [[commits]] entry declares a commit whose message gave no AI review: SIGNOFF.toml never declares
            # one, so its AI review is A0 (0.31.0)
            pieces[2] = Piece("A0", (), f"{self.config.path.name if self.config.path else 'SIGNOFF.toml'} [[commits]] "
                              f"{short(sha)} (A0)", "commit")
        return pieces

    def is_ancestor(self, a: str, b: str) -> bool:
        if (a, b) not in self._ancestor:
            try:
                r = subprocess.run([*GIT, "-C", str(self.root), "merge-base", "--is-ancestor", a, b], env=git_env(),
                                   capture_output=True)
                self._ancestor[(a, b)] = r.returncode == 0
            except FileNotFoundError:
                raise HistoryError("git is not installed")
        return self._ancestor[(a, b)]

    def _note_owner(self, sha: str, declares: bool, required: bool) -> None:
        """Warnings about a commit that owns lines without declaring them, where that is easy to miss."""
        if sha in self._noted:
            return
        self._noted.add(sha)
        if declares or required:
            return
        reverts = self._reverts.get(sha)  # by its own message: what is inside a merge declares nothing
        if reverts:
            self._word_notes.append((-self.order.get(sha, 0), f"{self.describe(sha)} reverts {reverts} and declares nothing: the "
                                  "lines it restored take the file-level declaration. Declare it with the levels of "
                                  f'what it restored: [[commits]] commit = "{sha[:12]}"'))
        elif PULL_REQUEST.search(self.subjects.get(sha, "")):
            self._silent.append(sha)

    def warnings(self) -> list[str]:
        """What lint shows without failing (lint --strict fails on them): facts about the configuration, never a
        reading of the words of history, which history_notes gives."""
        out = list(dict.fromkeys(self._warnings))
        for sha, name in self._ignored:
            # the file is for reformatting: a commit that declares levels gives its lines back to
            # the commits before it, which is a quiet way to lower them
            declares = bool(self.commit_pieces(sha))
            parents = (_git(self.root, "rev-list", "--parents", "-n", "1", sha, check=False) or "").split()[1:]
            why = "declares levels" if declares else "is a merge" if len(parents) > 1 else None
            if why:
                out.append(f"{name} lists {self.describe(sha)}, which {why}: blame gives the lines it changed to the "
                           "commits before it, with their levels. List only commits that reformat")
        return out

    def history_notes(self) -> list[str]:
        """What the words of history suggest (a subject like a pull request's, a revert, a misspelt findings
        line, an undeclared merge of declared commits): shown for the reader, never a failure, also not of
        lint --strict, since lint doesn't judge the words of what has landed (0.28.0)."""
        # those about owners come from the threads that resolve the files: newest commit first, whatever the
        # order the threads ran in
        out = list(dict.fromkeys(text for _, text in sorted(set(self._word_notes))))
        for sha, name in self._ignored:
            if not self.commit_pieces(sha) and PULL_REQUEST.search(self.subjects.get(sha, "")):
                out.append(f"{name} lists {self.describe(sha)}, which looks like a pull request: blame gives the lines "
                           "it changed to the commits before it, with their levels. List only commits that reformat")
        # commits up to require-trailers-since are accepted as they are
        silent = [sha for sha in set(self._silent) if self.since is None or self.order.get(sha, 0) > self.since]
        if silent:
            silent = sorted(silent, key=lambda sha: -self.order.get(sha, 0))
            more = f" and {len(silent) - 2} more" if len(silent) > 2 else ""
            out.append(f"{len(silent)} commit(s) that look like pull requests declare nothing: "
                       f"{', '.join(self.describe(s) for s in silent[:2])}{more}. Their lines take the file-level "
                       "declaration. Declare them with [[commits]] entries, or accept them as they are with [history] "
                       "require-trailers-since = \"<a later commit>\", which requires a declaration from the commits "
                       "after it")
        return out

    # ------------------------------------------------------------ attestations
    def _load_attestations(self) -> dict[str | None, list[Checked]]:
        """Per file: the Checked (until, commit, pieces, blob, scope, seq, at) of each attestation.
        'until' is the ordinal of the last commit of the default branch at which the
        file still was the checked content (newest: it is the file as it is now). The commit is set
        instead when no commit of the default branch had that content, only a merged branch or the
        change that hasn't landed (a pull request whose file the default branch changed meanwhile):
        then the attestation covers the lines whose commit the checked content contained.
        scope: for an attestation of a commit, the commit (its full hash): it covers the lines that
        commit landed on the default branch and that are still there, as they are now. Those without
        a path are listed under None: they cover the lines of every file.
        at: the ordinal the order of recording has for it (0 for an entry of SIGNOFF.toml that has landed, whose
        recording commit can't be told, one past the newest commit for one that hasn't landed).
        The order (seq) is the order they were recorded in: by the commit of the default branch that
        added the entry to SIGNOFF.toml or the record file to the review folder, whichever file it is
        in, those that haven't landed last. Of two reviews of the same content, the later one counts."""
        out: dict[str | None, list] = {}
        entries = self._recorded_order(list(self.config.attestations), self.config.review_attestations)
        for seq, (a, _recorded, pending, at) in enumerate(entries):
            where = f"{a.filename} [[attestations]] entry {a.index}"
            if a in self.config.review_attestations and pending:
                # the evidence of a review (its findings, its report) is the gate's to check, when the record is
                # added: what has landed is read as it is, also when a report was moved or deleted since (0.28.0)
                self._review_record(a, where, pending)
            got = self._attestation(a, where, seq, self.problems, self._warnings)
            if got == "gone":
                self.gone.append(a)
            elif got is not None:
                path, t = got
                t = t._replace(at=at)
                self.attestation_keys.append((a, path, t))
                if t.pieces:
                    out.setdefault(path, []).append(t)
        return out

    def _attestation(self, a, where: str, seq: int, problems: list, warnings: list):
        """(the file it is listed under, the tuple of _load_attestations) of one attestation, "gone"
        when the file it names was deleted (it covers no line any more, which is no error), or None
        when it is wrong, which is added to problems."""
        if a.commit:
            return self._scoped(a, where, seq, problems, warnings)
        names = self._names_since(a.path)  # the attested file's names, the current one last
        path = names[-1]
        moves = [(old, new) for old, new in self.renames() if a.path in (old, new)]
        away = [new for old, new in moves if old == a.path]
        if present(self.root, a.path) and away and self._hash(a.path) != a.blob \
                and not self._content_since_renamed_away(a.path, a.blob):
            # the name was given up once, and another file (or this one, renamed back) has it since: which of them
            # was checked can't be told from the path, and the content alone would credit the other one. It counts
            # for no line, as for a deleted file: no error, which no pull request could fix (records are add-only),
            # and 'aisignoff gc' may remove it
            warnings.append(f"{where}: {a.path} was renamed to {away[-1]}, and another file has the name {a.path} "
                            "since, so the attestation counts for no line; attest the file that was checked again")
            return "gone"
        if not present(self.root, path):
            if self._existed(path):
                return "gone"
            problems.append(f"{where}: {a.path} does not exist" + (f" (renamed to {path})" if path != a.path else ""))
            return None
        until, commit = self._blob_until(set(names), path, a.blob)
        if until is None:
            # not in the history of this branch any more (the commits of a squashed pull request) or never: it covers
            # no line, with a warning, and 'aisignoff gc' may delete it; an error here could never be cleared
            warnings.append(f"{where}: the checked content of {a.path} ({a.blob[:7]}) is neither in the history of "
                            "this file on this branch nor its current content, so the attestation counts for no line "
                            "(attest the file as it landed; 'aisignoff gc' deletes this one)")
            return "gone"
        annotation = self.config.match(path)
        if annotation is not None and annotation.precedence == "override":
            warnings.append(f'{where}: {path} is declared by an annotation with precedence = "override", '
                            "so the attestation doesn't count; change the annotation instead")
        pieces = pieces_from_values(a.values, f"{a.filename} attestation [{a.index}]", "attestation")
        return path, Checked(until, commit, pieces, a.blob, None, seq)

    def _scoped(self, a, where: str, seq: int, problems: list, warnings: list):
        """An attestation of a commit: of the lines it landed on the default branch, in one file or all."""
        sha = self._resolve(a.commit)
        if sha is None or sha not in self.order:
            problems.append(f"{where}: {a.commit} isn't a commit of the default branch's history (the "
                            "merge or squash commit of a pull request, or a commit made there directly); an "
                            "attestation of a commit covers the lines that commit landed there")
            return None
        path = None
        if a.path is not None:
            path = self._names_since(a.path)[-1]
            if not present(self.root, path):
                if self._existed(path):
                    return "gone"
                problems.append(f"{where}: {a.path} does not exist" + (f" (renamed to {path})" if path != a.path else ""))
                return None
        pieces = pieces_from_values(a.values, f"{a.filename} attestation [{a.index}]", "attestation")
        return path, Checked(None, None, pieces, None, sha, seq)

    def _existed(self, path: str) -> bool:
        """Whether a file of this path was ever in the history of HEAD: an attestation of it then
        covers no line any more, since the file was deleted, rather than naming a file by mistake."""
        return bool(_git(self.root, "log", "-1", "--format=%H", self.head or "HEAD", "--", path, check=False))

    # ------------------------------------------------------------ records that cover no line any more
    def _touched(self) -> set[str]:
        """The commits that own a line of the files resolved so far: only the owner's declaration counts for a line
        (a commit inside a merged pull request declares nothing), so a correction of another commit covers none."""
        return {o[1] for origins in self.origins.values() for o in origins if o[1]}

    def _covers_any(self, key: str | None, t: tuple) -> bool:
        files = self.origins.values() if key is None else [self.origins.get(key, ())]
        return any(self._covers(t, o) for origins in files for o in origins)

    def dead_records(self) -> list:
        """The [[attestations]] and [[commits]] entries (of SIGNOFF.toml and the review folder) that
        cover no line of the files resolved so far: the file was deleted, every line it checked has
        changed since, or the commit owns and wrote no line any more. They change nothing, and can
        be deleted without changing a level; git history keeps them. Call it after every file was
        resolved. An entry that is wrong (it names no commit or file of the history) is a problem
        of lint instead, and not listed."""
        touched = self._touched()
        out = list(self.gone)
        out += [a for a, key, t in self.attestation_keys if not self._record_covers(key, t)]
        for entry in self.config.commits:
            sha = self._resolve(entry.commit)
            if sha is not None and sha in self.corrections and not self._commit_covers(sha, touched):
                out.append(entry)
        return out

    # the one rule of "covers no line", for gc (dead_records), a record file a change deletes (is_dead) and an entry
    # of SIGNOFF.toml a change removes (covers_lines): an entry that covers a line may not go
    def _record_covers(self, key: str | None, t: tuple) -> bool:
        """Whether a loaded attestation (the file it is listed under, its tuple) covers a line, or may cover one of
        an excluded file."""
        return self._covers_any(key, t) or self._may_cover_excluded(key, t.scope)

    def _commit_covers(self, sha: str, touched: set[str]) -> bool:
        """Whether the commit of a [[commits]] entry owns or wrote a line (TOUCHED: _touched()), or may own one of
        an excluded file."""
        return sha in touched or self._may_cover_excluded(None, sha)

    def covers_lines(self, entry, name: str) -> bool:
        """Whether an [[attestations]] or [[commits]] entry that isn't loaded (one a change deletes or removes)
        covers a line: then removing it changes a level. An attestation that is wrong counts as covering (it can't
        be told dead); a correction of a commit that isn't in the history declares nothing."""
        if hasattr(entry, "blob"):
            got = self._attestation(entry, f"{name} [[attestations]] entry {entry.index}", -1, [], [])
            if got is None or got == "gone":
                return got is None
            path, t = got
            if t.commit and path is not None:
                # content of a merged branch: which lines it has takes the writer of each line, which the files were
                # resolved without when no loaded attestation needed it
                return (any(self._covers(t, o) for o in set(self.line_origins(path, writers=True)))
                        or self._may_cover_excluded(path, t.scope))
            return self._record_covers(path, t)
        sha = self._resolve(entry.commit)
        return sha is not None and self._commit_covers(sha, self._touched())

    def _held(self, path: str) -> bool:
        """Whether a file's lines aren't resolved from history now, but would be again: an excluded file, or one under
        an annotation with precedence = "override". A record of it can't be told dead, and keeps its levels for when
        that changes."""
        if any(matches(p, path) for p in self.config.exclude):
            return True
        annotation = self.config.match(path)
        return annotation is not None and annotation.precedence == "override"

    def _may_cover_excluded(self, key: str | None, sha: str | None) -> bool:
        """Whether a record may cover lines of a file that isn't resolved from history now (_held), so that it can't
        be told dead: an attestation of such a file, or a record of a commit that changed one that is still there,
        under the name it had then or the one it was renamed to since."""
        if key is not None:
            return self._held(key)
        if sha is None or not (self.config.exclude or any(a.precedence == "override" for a in self.config.annotations)):
            return False
        if sha not in self._excluded_touch:
            # --root: the files of the first commit, which has no parent to compare with
            names = _git(self.root, "-c", "core.quotePath=false", "diff-tree", "--root", "--no-commit-id", "--name-only",
                         "-r", "-z", "--relative", "-m", "--first-parent", sha, check=False) or ""
            now = {self._names_since(n)[-1] for n in names.split("\0") if n}
            self._excluded_touch[sha] = any(self._held(n) and present(self.root, n) for n in now)
        return self._excluded_touch[sha]

    def is_dead(self, attestations: list, name: str) -> bool:
        """Whether every entry of a record file that isn't loaded (one a change deletes) covers no
        line: then deleting it changes no level."""
        return not any(self.covers_lines(a, name) for a in attestations)

    def _review_record(self, a, where: str, pending: bool) -> None:
        """An attestation file of the review folder records an independent AI review like a pull
        request description does: with its findings, and for A2 and A3 its report. A record file
        that hasn't landed (PENDING: the change under check adds it) names a report the change adds
        or modifies, or a link, as a description does: an earlier review's report isn't this one's."""
        from .pullrequest import review_problems
        piece = pieces_from_values(a.values, where, "attestation").get(2)
        for p in review_problems(self.root, piece, a.values.get(FINDINGS), self._change_files() if pending else None):
            self.problems.append(f"{where}: {p}")

    def _change_files(self) -> set[str] | None:
        """The files the change under check adds or modifies (from the top of the repository)."""
        if self._changed is False:
            from .pullrequest import change_files
            self._changed = change_files(self.root, self.base)
        return self._changed

    def _recorded_order(self, own: list, records: list) -> list[tuple]:
        """(attestation, the commit of the default branch that recorded it or None, whether it hasn't
        landed yet, the ordinal it is ordered by) of the entries of
        SIGNOFF.toml (OWN) and of the record files of the review folder (RECORDS), in the order they
        were recorded: by that commit, those that haven't landed last. On a tie (the same commit),
        SIGNOFF.toml first, then the record files by path, each in the order of its entries. The entries of
        SIGNOFF.toml record a person's review only (0.30.0), whose level counts whenever it was recorded: they are
        listed first."""
        late = self.newest
        by_ordinal = {n: sha for sha, n in self.order.items()}
        rows = [(0, 0, "", a.index, a) for a in own]
        added = self._review_order(records)
        rows += [(added.get(a.filename, late), 1, a.filename, a.index, a) for a in records]
        rows.sort(key=lambda r: r[:4])
        return [(r[4], by_ordinal.get(r[0]), r[0] == late, r[0]) for r in rows]

    # an array of tables header, with the key bare, "quoted" or 'quoted', and spaces as TOML allows them
    _HEADER = r"^[ \t]*\[\[[ \t]*(?:{name}|\"{name}\"|'{name}')[ \t]*\]\][ \t]*(?:#.*)?$"

    def _landed_entries(self, late: int) -> list[int]:
        """For the [[commits]] entries of SIGNOFF.toml: 0 for each entry that the default branch's SIGNOFF.toml has
        too (it has landed), else one past the newest commit (the change under check adds it)."""
        entries = self.config.commits
        base = self.base_config()
        landed = base.commits if base is not None else []
        flags, _ = match_in_order(landed, entries)
        return [0 if f else late for f in flags]

    def base_config(self):
        """SIGNOFF.toml as the default branch has it (at self.base), read once; None without one (or an invalid
        one, which that branch's own lint reports)."""
        if self._base_config is False:
            self._base_config = None
            text = (_git(self.root, "show", f"{self.base}:./{self.config.path.name}", check=False)
                    if self.base and self.config.path else None)
            if text is not None:
                from .config import ConfigError, load_text
                try:
                    self._base_config = load_text(text, self.config.path)
                except ConfigError as e:
                    if self._declared_given:
                        # the check before the merge can't tell what has landed: stop, as with --base (exit code 2)
                        raise HistoryError(f"{self.config.path.name} of the default branch can't be read with this "
                                           f"version of aisignoff ({e}): correct it there first") from e
        return self._base_config

    def gate_rules(self):
        """The gate's rules for the change under check (gate.load), read once, when a line needs them."""
        with self._gate_lock:
            if self._gate is False:
                from .gate import GateError, load
                try:
                    # the rules of the branch the change goes into as it is now, not as the change forked from it:
                    # a rule tightened since applies to the change too
                    self._gate = load(self.root, self.default_tip or self.base)
                except GateError as e:
                    raise HistoryError(str(e)) from e
            return self._gate

    def _review_order(self, entries: list) -> dict[str, int]:
        """The ordinal of the commit of the default branch that added each record file of the review
        folder (the files it doesn't have yet, this change's, are missing)."""
        if not entries:
            return {}
        added: dict[str, int] = {}
        if self.base:
            # -z: the names as they are (git quotes a name with a quote or a control character otherwise).
            # --no-renames: a commit that deletes a record file and adds a similar one (gc and attest in one review)
            # adds the new one, which git would otherwise report as a rename of the old. --raw: the content (blob) of
            # each, so that a record file moved with the folder ([review] dir) keeps the place of the commit that
            # recorded it: only through a move in one commit, from the review folder of that time
            out = _git(self.root, "log", "--first-parent", "--diff-merges=first-parent", "--diff-filter=AD",
                       "--no-renames", "--raw", "--no-abbrev", "-z", "--relative", "--format=%x1e%H", self.base,
                       check=False) or ""
            folder = self.config.review_dir.rstrip("/") + "/"
            at: dict[str, int] = {}  # a record file of a review folder -> the ordinal of the commit that recorded it
            for sha, changes in reversed(log_changes(out)):  # oldest first
                if sha not in self.order:
                    continue
                adds, gone = [], []
                for status, old, new, paths in changes:
                    name = paths[0] if paths else ""
                    if not name.endswith(".toml"):
                        continue
                    if status == "A":
                        adds.append((name, new))
                    elif status == "D" and name in at:
                        n = at.pop(name)
                        if self._was_record(name, sha):
                            gone.append((name.rsplit("/", 1)[-1], old, n))  # file name, blob, when recorded
                for name, blob in adds:
                    # moved: a record file deleted in the same commit with the same content keeps its place, one for
                    # one, the one of the same file name first (two equal records each keep their own)
                    base = name.rsplit("/", 1)[-1]
                    match = next((g for g in gone if g[1] == blob and g[0] == base), None) \
                        or next((g for g in gone if g[1] == blob), None)
                    if match is not None:
                        gone.remove(match)
                    at[name] = match[2] if match is not None else self.order[sha]
            for name, n in at.items():
                # only what the default branch has: a record file of the change, even under a name a deleted record
                # file once had, is new, and checked as such
                if name.startswith(folder) and "/" not in name[len(folder):] and name in self.base_blobs:
                    added[name] = n
        return added

    def _was_record(self, name: str, sha: str) -> bool:
        """Whether NAME was a record file (a .toml file directly in the review folder) before commit SHA, by the
        SIGNOFF.toml SHA's parent had: a file elsewhere (a draft) moved into the folder is recorded when it arrives."""
        if sha not in self._dirs_before:
            import tomllib
            from .config import REVIEW_DIR
            text = _git(self.root, "show", f"{sha}^:./{self.config.path.name if self.config.path else 'SIGNOFF.toml'}",
                        check=False)
            # only [review] dir, read as written: a file of that time may hold what a later release refuses
            # ([policy], merge-method = "rebase"), which doesn't change where its review folder was
            try:
                review = tomllib.loads(text).get("review", {}) if text is not None else {}
                folder = review.get("dir", REVIEW_DIR) if isinstance(review, dict) else REVIEW_DIR
            except tomllib.TOMLDecodeError:
                folder = None
            self._dirs_before[sha] = ("/".join(p for p in folder.split("/") if p not in ("", ".")) or None
                                      if isinstance(folder, str) else None)
        folder = self._dirs_before[sha]
        return bool(folder) and name.startswith(folder + "/") and "/" not in name[len(folder) + 1:]

    def _content_since_renamed_away(self, path: str, blob: str) -> bool:
        """Whether PATH had the content BLOB in a commit of HEAD's first-parent history at or after the last one that
        renamed a file away from PATH: then the content is the one of the file that has the name now (a review of the
        replacement), not of the file that left."""
        last_away = next((sha for sha, old, _new in reversed(self._rename_rows()) if sha and old == path), None)
        if last_away is None:
            return False
        found = _git(self.root, "log", "--first-parent", "--diff-merges=first-parent", "--format=%H",
                     f"--find-object={blob}", "HEAD", "--", path, check=False) or ""
        for sha in found.split():  # newest first: the first commit after which PATH has the content
            here = (_git(self.root, "rev-parse", "--verify", "--quiet", f"{sha}:./{path}", check=False) or "").strip()
            if here == blob:
                return sha == last_away or self.is_ancestor(last_away, sha)
        return False

    def _rename_rows(self) -> list[tuple[str | None, str, str]]:
        """(the commit, old path, new path) of the renames on this branch, relative to root, oldest first, then those
        not committed yet (commit None)."""
        if self._renames is None:
            rows: list[tuple[str | None, str, str]] = []
            if self.head:
                log = _git(self.root, "log", "--first-parent", "--diff-merges=first-parent", "-M", "--diff-filter=R",
                           "--name-status", "--relative", "-z", "--format=%x1e%H", "--reverse", "HEAD", check=False)
                rows += [(sha, paths[0], paths[1]) for sha, changes in log_changes(log or "")
                         for status, _o, _n, paths in changes if status.startswith("R") and len(paths) == 2]
                work = _git(self.root, "diff", "-M", "--diff-filter=R", "--name-status", "--relative", "-z", "HEAD",
                            check=False)
                rows += [(None, paths[0], paths[1]) for _sha, changes in log_changes("\x1e\0" + (work or ""))
                         for status, _o, _n, paths in changes if status.startswith("R") and len(paths) == 2]
            self._renames = rows
        return self._renames

    def renames(self) -> list[tuple[str, str]]:
        """(old, new) paths relative to root of the renames on this branch, oldest first,
        then those not committed yet."""
        return [(old, new) for _sha, old, new in self._rename_rows()]

    def _names_since(self, path: str) -> list[str]:
        """The names of a file, oldest first: the names it had before path, path, and the names it
        was renamed to since (the last is its current name)."""
        names = [path]
        renames = self.renames()
        for old, new in reversed(renames):
            if new == names[0] and old not in names:
                names.insert(0, old)
        if not present(self.root, path):
            for old, new in renames:
                if old == names[-1] and new not in names:
                    names.append(new)
        return names

    def _attested_history(self) -> tuple[set[str], str]:
        """The first-parent history of every name the files attested by content had ('git log --raw' limited to those
        names), read once: where each checked content was, for all attestations, instead of one 'git log
        --find-object' per content. The names it covers, and the log."""
        if self._blob_history is None:
            names: set[str] = set()
            for a in self.config.attestations + self.config.review_attestations:
                if getattr(a, "blob", None) and a.path:
                    names.update(self._names_since(a.path))
            out = []
            ordered = sorted(names)  # none: no log (git would read every path)
            for start in range(0, len(ordered), 500):  # the names go on the command line
                out.append(_git(self.root, "log", "--first-parent", "--diff-merges=first-parent", "--no-abbrev", "--raw",
                                "--no-renames", "--relative", "-z", "--format=%x1e%H", self.base, "--",
                                *ordered[start:start + 500], check=False) or "")
            self._blob_history = (names, "".join(out))
        return self._blob_history

    def _blob_until(self, names: set[str], path: str, blob: str) -> tuple[int | None, str | None]:
        """Where the checked content was the attested file's content, under any of its names. The
        same content in another file doesn't count, so a copy can't extend an attestation to lines
        added since. The current file counts as newest (an attestation written before its commit):
        then every line is the checked content. On the default branch: the ordinal of the last
        commit that still had it. Only elsewhere (a merged branch, or the change that hasn't
        landed): the commit that wrote it there."""
        current = self._hash(path)
        is_current = current == blob
        if is_current:
            return self.newest, None
        if not self.order:
            return (self.newest if is_current else None), None
        log = ["log", "--no-abbrev", "--raw", "--no-renames", "--relative", "-z", "--format=%x1e%H", f"--find-object={blob}"]
        indexed, history = self._attested_history()
        out = history if names <= indexed else self._blob_logs.get(blob)
        if out is None:
            out = _git(self.root, log[0], "--first-parent", "--diff-merges=first-parent", *log[1:], self.base,
                       check=False) or ""
            self._blob_logs[blob] = out
        wrote, removed = self._find_blob(out, names, blob)
        for sha in wrote:
            if sha in self.order:
                later = [self.order[r] for r in removed if self.order.get(r, 0) > self.order[sha]]
                return (min(later) - 1 if later else len(self.order)), None
        for sha in self._find_blob(_git(self.root, *log, "HEAD", check=False) or "", names, blob)[0]:
            return 0, sha
        return None, None

    @staticmethod
    def _find_blob(out: str, names: set[str], blob: str) -> tuple[list[str], list[str]]:
        """The commits of 'git log --raw -z' output that wrote the blob at one of the names, and
        those that replaced it there, each newest first."""
        wrote, removed = [], []
        for sha, changes in log_changes(out):
            for _status, old, new, paths in changes:
                if paths and paths[-1] in names and blob in (old, new):
                    (wrote if new == blob else removed).append(sha)
                    break
        return wrote, removed

    def _covers(self, attestation, origin) -> bool:
        """Whether the content an attestation checked had a line."""
        if attestation.scope is not None:  # an attestation of a commit: the lines it landed, as they are
            return origin[0] == "landed" and origin[1] == attestation.scope
        until, commit = attestation.until, attestation.commit
        if until == self.newest:
            return True
        kind = origin[0]
        if kind == "landed":
            owner, writer = origin[1], origin[2] or origin[1]
            if owner is None:  # older than anything we can see
                return True
            if not commit:
                return until >= self.order[owner]
            # content of a merged branch: the line must be in it, not only written before it (the branch may have
            # dropped a line that the default branch kept)
            line = origin[3] if len(origin) > 3 else None
            return (self.is_ancestor(writer, commit) and line is not None
                    and (writer, line) in self._lines_of(commit, attestation.blob))
        writer = origin[1]
        return bool(commit and writer and self.is_ancestor(writer, commit))

    def _lines_of(self, commit: str, blob: str) -> set[tuple[str, int]]:
        """(the commit that wrote it, its line number there) of each line of the file with content BLOB in COMMIT."""
        key = (commit, blob)
        if key not in self._lines_memo:
            name = next((n for n, b in self._tree(commit).items() if b == blob), None)
            rows = self._blame(commit, name, False, None) if name else []
            self._lines_memo[key] = {(sha, line) for sha, line, _stopped, _path in rows}
        return self._lines_memo[key]

    # ------------------------------------------------------------ blame
    def _blame(self, rev: str | None, path: str, first_parent: bool, stop: str | None) -> list[tuple[str, int, bool, str]]:
        """(commit, its line number there, whether blame stopped there, the file's path there) of
        each line of a file, at a commit or (rev None) in the working tree. 'stop' is the commit
        that blame doesn't look behind: lines from it or before it come back as stopped there,
        with their line number and path in it. Paths are relative to the top of the repository."""
        # an empty --ignore-revs-file first clears the list of a personal blame.ignoreRevsFile
        # --no-textconv: a diff driver's text conversion (git-crypt, a document converter) would move the lines,
        # or fail where it isn't set up
        args = ["blame", "--porcelain", "--no-textconv", "--no-ignore-revs-file", *self.blame_options] + (["--first-parent"] if first_parent else [])
        out = _git(self.root, *args, *([f"^{stop}"] if stop else []), *([rev] if rev else []), "--", path)
        from .diff import _unquote
        rows: list[tuple[str, int, bool, str]] = []
        current, line, boundary, names = "", 0, set(), {}
        for row in out.split("\n"):
            if row.startswith("\t"):
                rows.append((current, line, current in boundary, names.get(current, self.prefix + path)))
                continue
            fields = row.split(" ")
            if len(fields[0]) in (40, 64) and len(fields) >= 3 and fields[1].isdigit():
                current, line = fields[0], int(fields[1])
            elif row == "boundary":
                boundary.add(current)
            elif row.startswith("filename "):
                names[current] = _unquote(row[len("filename "):])
        return rows

    def _base_origins(self, path: str, need_writer: bool) -> list[tuple]:
        """Where each line of a file of the default branch (at self.base) comes from:
        ("landed", the commit that landed it, the commit that wrote it if that is another one)."""
        landed = self._base_blame(path, True)
        written = None
        if need_writer:  # attestations of content that a merged branch had: which commit wrote each line
            written = self._base_blame(path, False, landed)
            if len(written) != len(landed):
                written = None
        out = []
        for n, (sha, line, stopped, name) in enumerate(landed):
            if stopped or sha not in self.order:
                out.append(("landed", None, None))  # a shallow boundary: older than anything we can see
            elif written is None:
                out.append(("landed", sha, None))
            else:
                # with the writer's own line number: whether the content an attestation checked on a merged branch
                # had this line, not only a commit after the writer (_covers)
                writer = written[n][0] if not written[n][2] else None
                out.append(("landed", sha, writer if writer != sha else None, written[n][1] if writer else None))
        return out

    def _base_blame(self, path: str, first_parent: bool, landed: list | None = None) -> list[tuple[str, int, bool, str]]:
        """The whole history's blame of a file of the default branch at self.base (first_parent: the
        commits that landed its lines, else those that wrote them), as _blame gives it. With a cache
        of an earlier run at a first-parent commit of the default branch (the newest one there), git
        only blames the commits since, and the lines from before come from the cache: blame passes a
        line that a commit didn't change on to that commit's parent, so the rest is what blame
        found at the cached commit. landed: the first-parent rows, for a line the cache can't place
        otherwise (blame of the writers stopped at another commit than the cached one)."""
        cache = self.cache
        full = self.prefix + path
        if cache is None:
            return self._blame(self.base, path, first_parent, None)
        rows = cache.rows(self.base, full, first_parent)
        if rows is not None:
            return rows
        start = cache.start
        if start is not None and start != self.base:
            rows = self._through_cache(self._blame(self.base, path, first_parent, start), start, first_parent, landed)
        if rows is None:
            rows = self._blame(self.base, path, first_parent, None)
        cache.record(full, first_parent, rows)
        return rows

    def _through_cache(self, recent: list, start: str, first_parent: bool, landed: list | None) -> list | None:
        """The rows of a blame that stopped at the cached commit, with the lines from before it taken
        from the cache; None where the cache doesn't have them (then git blames the whole history)."""
        cache = self.cache
        out = []
        for n, row in enumerate(recent):
            sha, line, stopped, name = row
            if not stopped:
                out.append(row)
                continue
            if sha != start:
                # a writer older than the cached commit, on a branch merged since: the line's place at the
                # cached commit is where the first-parent blame stopped
                if first_parent or landed is None or n >= len(landed) or not landed[n][2] or landed[n][0] != start:
                    return None
                line, name = landed[n][1], landed[n][3]
            before = cache.rows(start, name, first_parent)
            if before is None or not 0 < line <= len(before):
                return None
            out.append(before[line - 1])
        return out

    def _writers(self, path: str, lines: int) -> list[str | None]:
        """For a file with lines that aren't on the default branch yet: the commit of the change
        that wrote each line (None: not committed, or not a line of the change)."""
        if not self.pending or path not in self.head_files:
            return [None] * lines
        rows = self._blame(None, path, False, self.base)
        if len(rows) != lines:
            return [None] * lines
        return [sha if not stopped and sha in self.pending else None for sha, _, stopped, _ in rows]

    def _unit_origin(self, path: str) -> tuple:
        """Binary and empty files and symlinks are one unit: the commit that last changed the file."""
        old, removed, added = self.changes.get(path, (path if path in self.base_blobs else None, [], []))
        if old is None or removed or added:
            writer = None
            if self.pending and not _git(self.root, "status", "--porcelain", "--", path, check=False):
                writer = (_git(self.root, "log", "-1", "--format=%H", "HEAD", f"^{self.base}", "--", path,
                               check=False) or "").strip() or None
            return ("pending", writer)
        # the last commit that changed its content, following renames: a commit that only moved it
        # (R100) leaves it to the one before, as blame does for the lines of a text file. One
        # 'git log -1' per name, which stops at the first commit, instead of --follow over the whole history.
        sha = self._unit_owners().get(self.prefix + old)
        if sha is None:  # a unit here that isn't one on the default branch (a text file there): on its own
            sha = self._last_content_change(old)
        if sha not in self.order:
            return ("landed", None, None)
        return ("landed", sha, None)


    def _base_units(self, top: Path) -> set[str]:
        """The binary and empty files and the symlinks of the default branch (names from the top of the repository):
        a symlink by its mode, an empty file by its blob, a binary one as git's numstat marks it ("-")."""
        from .diff import EMPTY_BLOBS, SYMLINK_MODE
        units = set()
        for row in (_git(top, "ls-tree", "-r", "-z", self.base, check=False) or "").split("\0"):
            meta, _, name = row.partition("\t")
            parts = meta.split()
            if name and len(parts) == 3 and (parts[0] == SYMLINK_MODE or parts[2] in EMPTY_BLOBS):
                units.add(name)
        # the empty tree in the repository's hash (SHA-1 or SHA-256), not written
        empty = (_git(top, "hash-object", "-t", "tree", "--stdin", check=False, stdin=b"") or "").strip()
        stat = _git(top, "diff", "--numstat", "-z", "--no-renames", empty, self.base, check=False) or "" if empty else ""
        for row in stat.split("\0"):
            added, _, rest = row.partition("\t")
            deleted, _, name = rest.partition("\t")
            if added == "-" and deleted == "-" and name:
                units.add(name)
        return units

    def _unit_owners(self) -> dict[str, str]:
        """The commit that last changed the content of each unit of the default branch (names from the top of the
        repository; "" for none there), as _last_content_change finds it for one, but for all of them in one pass over
        the first-parent history, newest first, which stops when every unit has its commit: a rename (R100) or a
        change of the mode only passes the unit on to the commit before. Read once."""
        with self._units_lock:
            if self._units is not None:
                return self._units
            owners: dict[str, str] = {}
            wanted = {name: name for name in self._base_units(self._top)} if self.base else {}
            if wanted:  # its name in the commits read so far -> its name now
                proc = subprocess.Popen([*GIT, "-C", str(self._top), "log", "--first-parent",
                                         "--diff-merges=first-parent", "-M", "--raw", "-z", "--no-abbrev",
                                         "--format=%x1e%H", self.base],
                                        env=git_env(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                pending = b""
                try:
                    for chunk in iter(lambda: proc.stdout.read(1 << 16), b""):
                        # split as bytes, decode whole commits: a name's character may straddle two chunks
                        done, _, pending = (pending + chunk).rpartition(b"\x1e")
                        if done:
                            self._pass_units(done.decode("utf-8", "surrogateescape"), wanted, owners)
                        if not wanted:
                            break
                    else:
                        self._pass_units(pending.decode("utf-8", "surrogateescape"), wanted, owners)
                finally:
                    proc.kill()
                    proc.wait()
            owners.update({name: "" for name in wanted.values()})  # no commit of the default branch wrote it
            self._units = owners
            return owners

    @staticmethod
    def _pass_units(text: str, wanted: dict[str, str], owners: dict[str, str]) -> None:
        for sha, changes in log_changes("\x1e" + text):
            for status, old, new, paths in changes:
                if not paths or paths[-1] not in wanted:
                    continue
                name = wanted.pop(paths[-1])
                if status == "R100" and len(paths) == 2:
                    wanted[paths[0]] = name  # only moved: the content is the one before
                elif status == "M" and old == new:
                    wanted[paths[-1]] = name  # only its mode changed (the executable bit)
                else:
                    owners[name] = sha

    def _last_content_change(self, old: str) -> str:
        """The first-parent commit that last changed a file's content, under this name or one it had before. Names
        from the top of the repository: a project below it (a subfolder with its own SIGNOFF.toml) may have received
        the file by a rename from outside it, which a name relative to the project would read as an addition."""
        top = self._top
        sha, name, rev, seen = "", self.prefix + old, self.base, set()
        while name and rev and (name, rev) not in seen:
            seen.add((name, rev))
            sha = (_git(top, "log", "-1", "--first-parent", "--format=%H", rev, "--", name, check=False) or "").strip()
            if not sha:
                break
            raw = _git(top, "diff-tree", "-r", "-M", "--raw", "-z", "--no-abbrev", "--no-commit-id",
                       f"{sha}^", sha, check=False)
            moved = None
            fields = (raw or "").split("\0")  # -z: ":meta", then one name, or two for a rename or copy
            k = 0
            while k < len(fields) and fields[k].startswith(":"):
                status = fields[k].split()[-1]
                count = 2 if status[:1] in ("R", "C") else 1
                parts = fields[k + 1:k + 1 + count]
                if status == "R100" and len(parts) == 2 and parts[1] == name:
                    moved = parts[0]
                elif status == "M" and len(parts) == 1 and parts[0] == name:
                    meta = fields[k].split()
                    if len(meta) >= 4 and meta[2] == meta[3]:
                        moved = name  # only its mode changed (the executable bit): the content is the one before
                k += 1 + count
            if moved is None:
                break
            name, rev = moved, f"{sha}^"
        return sha

    def _of_file(self, path: str) -> list[Checked]:
        """The attestations of a file, in the order they were recorded: its own, and the attestations
        of commits that name no file."""
        own, every = self.attestations.get(path, []), self.attestations.get(None, [])
        if not every:
            return own
        return sorted(own + every, key=lambda a: a.seq)

    def _stored(self, path: str) -> bytes:
        """A file's content as git stores it, which blame and diff read: the work tree's bytes, except for
        a file that git converts (working-tree-encoding, or a filter such as Git LFS) and that is as on the
        default branch, whose blob is read (UTF-16 text has NUL bytes in the work tree; an LFS file is its
        pointer in git). A converted file that a change edits, adds or renames is read from HEAD's blob when
        the work tree is as committed (a pull request's CI run), else from the work tree."""
        if path in self.converted:
            blob = None
            if path not in self.changes and path in self.base_blobs:
                blob = self.base_blobs[path]
            elif path in self.head_files and not _git(self.root, "status", "--porcelain", "--", path, check=False):
                blob = self.head_files[path]  # a change that is committed, as in a pull request's CI run
            content = _git_bytes(self.root, "cat-file", "blob", blob) if blob else None
            if content is not None:
                return content
        try:
            return (self.root / path).read_bytes()
        except OSError:
            return b""

    def _converted(self) -> set[str]:
        """The files of the default branch and of HEAD that git converts between the work tree and the repository."""
        paths = sorted(set(self.base_blobs) | set(self.head_files))
        if not paths:
            return set()
        out = _git_bytes(self.root, "check-attr", "-z", "--stdin", "filter", "working-tree-encoding",
                         stdin="\0".join(paths).encode("utf-8", "surrogateescape") + b"\0")
        fields = (out or b"").decode("utf-8", "surrogateescape").split("\0")
        return {fields[k] for k in range(0, len(fields) - 2, 3)  # path, attribute, value
                if fields[k + 2] not in ("unspecified", "unset")}

    def line_origins(self, path: str, writers: bool = False) -> list[tuple]:
        """Where each line of a file comes from: ("landed", ...) as in _base_origins, or ("pending", the commit of the change that wrote it, or None) for a line
        that isn't on the default branch."""
        if (self.root / path).is_symlink():  # one unit, as git sees it (never read what it points to)
            return [self._unit_origin(path)]
        data = self._stored(path)
        if not data or b"\x00" in data[:BINARY_PROBE]:
            return [self._unit_origin(path)]
        lines = data.count(b"\n") + (not data.endswith(b"\n"))
        old, removed, added = self.changes.get(path, (path if path in self.base_blobs else None, [], []))
        if old is None:  # a new file: every line is the change's
            return self._pending_origins(path, lines, [None] * lines)
        attestations = self._of_file(path)
        base = self._base_origins(old, writers or any(a.commit for a in attestations))
        new, gone = set(added), set(removed)
        out: list[tuple | None] = []
        at = 1  # the line of the default branch's file that the next unchanged line is
        for n in range(1, lines + 1):
            if n in new:
                out.append(None)
                continue
            while at in gone:
                at += 1
            out.append(base[at - 1] if at <= len(base) else None)
            at += 1
        if None in out:
            out = self._pending_origins(path, lines, out)
        return out

    def _pending_origins(self, path: str, lines: int, out: list) -> list[tuple]:
        """The origins of the lines (None in out) that aren't on the default branch: ("pending",
        the commit of the change that wrote it)."""
        writers = self._writers(path, lines)
        return [o if o is not None else ("pending", writers[n]) for n, o in enumerate(out)]

    # ------------------------------------------------------------ resolution
    def resolve_lines(self, path: str, fallback: Declaration) -> list[Part]:
        """The parts of a file: runs of lines that share one combined declaration."""
        fb = {i: Piece(fallback.get(level), fallback.get(names), fallback.source, "file", tuple(fallback.problems))
              for i, (level, names) in enumerate(AXES) if fallback.get(level) is not None}
        if 2 in fb and fallback.findings:
            fb[2] = replace(fb[2], findings=fallback.findings)
        attestations = self._of_file(path)
        keys: list[tuple] = []
        memo: dict[tuple, tuple] = {}
        origins = self.line_origins(path)
        self.origins[path] = set(origins)  # which records cover a line: see dead_records
        late = self.newest
        # the AI reviews that the change under check adds (record files that haven't landed)
        fresh = [a for a in attestations if a.at >= late and 2 in a.pieces]
        for origin in origins:
            if origin not in memo:
                pieces, advisory = self._line_pieces(origin, attestations, fb, path)
                # new declarations are checked as at the gate. "all": the line is new; "review": only reviews of it
                # are new (record files of landed lines), each checked on its own, whether or not it gives the line's
                # highest level; the rest of the line's declaration is history, which the gate doesn't judge
                reviews = tuple(a.pieces[2] for a in fresh if self._covers(a, origin))
                gate = "all" if origin[0] == "pending" else "review" if reviews else False
                memo[origin] = (pieces, advisory, gate, reviews)
            keys.append(memo[origin])

        parts: dict[tuple, Part] = {}
        checked: dict[tuple, tuple] = {}  # (pieces, advisory, gate) -> the key of its part
        previous = None
        for n, origin_key in enumerate(keys, start=1):
            key = checked.get(origin_key)
            if key is None:
                pieces, advisory, gate, reviews = origin_key
                d = combine(pieces)
                rules = self.gate_rules() if gate and not advisory else None
                errors = judge(d, rules, path) if gate == "all" else validate(d, words=rules is None or not rules.models)
                for review in reviews if gate == "review" else ():
                    # the new review as the line's AI review: its reviewer judged as at the gate, against the writers
                    new = replace(d, ai=review.level, ai_reviewed_by=tuple(review.names), findings=review.findings)
                    errors += [e for e in judge(new, rules, path, "review") if e not in errors]
                missing = {f"missing {level}" for (level, _), p in zip(AXES, pieces) if p is not None and p.kind == "required"}
                errors = [e for e in errors if e not in missing]
                # lines of the same declaration and the same errors are one part, gate or not
                key = checked[origin_key] = (pieces, advisory, tuple(errors))
                if key not in parts:
                    parts[key] = Part(d, errors, 0, [], tuple(p.kind if p else None for p in pieces), advisory)
            part = parts[key]
            part.lines += 1
            if key == previous:
                part.runs[-1][1] = n
            else:
                part.runs.append([n, n])
            previous = key
        return sorted(parts.values(), key=lambda p: p.runs[0][0])

    def _line_pieces(self, origin: tuple, attestations: list, fb: dict[int, Piece], path: str = "") -> tuple[tuple, bool]:
        """One piece per axis for the lines of one origin, and whether they are advisory."""
        # in the order they were recorded (the ordinal of the commit that recorded each: 0 for an entry of SIGNOFF.toml
        # that has landed but can't be told apart, one past the newest for one that hasn't), the later one counts
        aged = sorted(((a.at, a.seq, a.pieces) for a in attestations if self._covers(a, origin)), key=lambda t: t[:2])
        attested = [t[2] for t in aged]
        kind = origin[0]
        if kind == "landed":
            sha = origin[1]
            if sha is None:
                return self._combine({}, attested, fb, None, ""), False
            owner = self.commit_pieces(sha)
            before = 0
            if 2 in owner and aged:
                # for findings, the owner's review was recorded by the owner: the reviews recorded before it count
                # before it, the later ones after it
                at = self.order.get(sha, self.newest)
                before = sum(1 for t in aged if t[0] < at)
            required = None
            if self.config.history.undeclared == "error":
                required = 'required by [history] undeclared = "error"'
            elif self.since is not None and self.order.get(sha, self.since + 1) > self.since:
                required = "required by [history] require-trailers-since"
            self._note_owner(sha, bool(owner), required is not None)
            who, advice = self.describe(sha), ""
            if owner and len(owner) < len(AXES) and sha in self.corrections and not self._trailers.get(sha):
                # the commit says nothing: the entry is all there is, and it doesn't declare the commit
                who = f"the [[commits]] entry for {who}"
                advice = ("; give all three levels there, or raise a review on its own with 'aisignoff attest', "
                          "which needs no declaration of the rest")
            return self._combine(owner, attested, fb, required, who, advice=advice, before=before), False
        # a line that isn't on the default branch yet
        writer = origin[1]
        own = self.commit_pieces(writer) if writer and len(self.parents.get(writer, [])) <= 1 else {}
        if self.declared is not None:
            # the pull request's description will be the message of the commit that lands it, and declares
            # all its lines: a commit of its branch that says a higher generation is an error of the change
            who = "the declaration of this change"
            required = "required for a pull request into the default branch"
            # its AI review will be recorded by the commit that lands it: after every review that has landed
            before = sum(1 for t in aged if t[0] < self.newest) if 2 in self.declared else 0
            return self._combine(self.declared, attested, fb, required, who, before=before), False
        # nothing declares the change yet: what its commits say is shown, and fails nothing: their generation only, the
        # reviews are what the pull request will declare
        own = {i: replace(p, kind="branch") for i, p in own.items() if i == 0}
        return self._combine(own, attested, fb, None, self.describe(writer) if writer else "this change",
                             waiting=True), True  # waiting for its pull request: shown, failing nothing (5.7)

    def _combine(self, owner: dict[int, Piece], attested: list[dict[int, Piece]],
                 fb: dict[int, Piece], required: str | None, who: str, waiting: bool = False, advice: str = "",
                 before: int = 0) -> tuple:
        """One piece per axis from a line's owner (the commit that landed it, whose declaration is the only
        one of its lines: the commits of a merged branch declare nothing) and the attestations that cover it
        (reviews only). Generation: the owner's. Reviews: the highest of the owner's (or, when the file level
        declares the line, the file level's) and the attestations', the later one on a tie; TODO is below
        every level. An axis that nothing gives is missing when the owner declares another one, an error
        when a declaration is required, and the file-level declaration's otherwise."""
        problems = tuple(dict.fromkeys(x for p in owner.values() for x in p.problems))
        out: list[Piece | None] = []
        for i, (level, _) in enumerate(AXES):
            best = None
            given = [(n, pieces[i]) for n, pieces in enumerate(attested) if i in pieces]
            if i == 0:
                if i in owner:
                    best = owner[i]
            else:
                mine = owner.get(i)
                if i == 2 and given and mine is not None and mine.level in FINDINGS_REVIEWS \
                        and not [n for n in mine.names if n != TODO]:
                    # the owner's AI review names no reviewer (a template box ticked without a model): it breaks a
                    # hard rule, and SIGNOFF.toml can't correct an AI review (0.31.0), so an AI review recorded for
                    # the line replaces it
                    mine = None
                found = ([("owner", mine)] if mine is not None else []) + given
                if given and not owner and not required and i in fb:
                    # the file level declares the line: an attestation raises its review, never lowers it
                    found = [("file", fb[i])] + found
                if found:
                    best = max(enumerate(found), key=lambda t: (_level_value(t[1][1].level), t[0]))[1][1]
            if best is not None:
                best = replace(best, problems=tuple(dict.fromkeys(best.problems + problems)))
            elif owner:
                text = (f"{who} leaves {level} to the pull request" if waiting else
                        f"{who} declares levels, but no {level} (nor does an attestation){advice}")
                best = Piece(None, (), who, "required", problems + (text,))
            elif required:
                best = Piece(None, (), who, "required", (f"{who} declares no {level} ({required})",))
            else:
                best = fb.get(i)
            out.append(best)
        if out[2] is not None and out[2].level is not None:
            # the findings level: what the last independent AI review (A1-A3) of the line found. The
            # attestations that cover it, each a review of content that already had the line, oldest
            # first, with the owner's review among them (BEFORE of them count before it), or the file
            # level's first, where that declares the line. A review without findings leaves them as they
            # are; an owner without one leaves the line at F-
            reviews = [pieces.get(2) for pieces in attested]
            reviews.insert(before, owner.get(2) if owner or required else fb.get(2))
            findings = None
            for p in reviews:
                if p is not None and p.level in FINDINGS_REVIEWS and p.findings:
                    findings = p.findings
            if findings != out[2].findings:
                out[2] = replace(out[2], findings=findings)
        return tuple(out)


def _level_value(level: str | None) -> int:
    """For comparing review levels: TODO (or nothing) below any level."""
    return int(level[1]) if level and len(level) == 2 and level[1].isdigit() else -1
