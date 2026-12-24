#!/usr/bin/env python3
"""Stop hook: what the answer claims as done must exist on disk and in git.

On every line of the final answer that carries a completion word ("created", "committed", ...)
the backticked paths must exist and not be empty, and on a line about a commit the backticked
hashes must exist in a repository. A mismatch blocks the stop once and the list goes back to
the model. Words and switches live in stop-hooks.json. No model calls, nothing leaves the
machine; the hook only reads (its optional log aside).

Where it looks: the session's repository and the ones enclosing it, clones nested in it,
sibling repositories, the session scratchpad, and the repositories the turn's tool calls
worked in. An agent often reports work done in a throwaway clone.

check_touched (off by default) also requires the file to have changed during the turn. See the
README for why it is off.
"""
import glob
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime

sys.dont_write_bytecode = True  # no __pycache__ in the project tree
import stop_hooks_common as common  # noqa: E402

REASON = (
    "The answer claims finished work that does not match the state: %s. Done is checked against "
    "the disk and git, not against words. Do the missing part, or rewrite the answer honestly: "
    "what is done and what is not. If a path or hash is only a reference (planned, someone "
    "else's, an example), move it to a line without a completion word.")

SLACK = 5  # seconds, for clock and timestamp rounding in the touched check
TICK_RX = re.compile(r"`([^`\n]+)`")
HASH_RX = re.compile(r"^(?=.*[a-f])[0-9a-f]{7,40}$")  # digits alone are a date or an id
EXT_RX = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,5}$")  # a letter first: release-1.2 is not a file
SUFFIX_RX = re.compile(r"(?::\d+(?:-\d+)?|#[^/]*)$")
ANCHORS = ("/", "~/", "./", "../")  # a path that names its place, as opposed to a short one
CD_RX = re.compile(r"(?<![\w-])(?:cd|git\s+-C)\s+(\"[^\"\n]+\"|'[^'\n]+'|[^\s;&|()]+)")
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next"}


# --- what the answer claims ---

def has_claim(line, done_rx, neg_rx):
    """A completion word outside quotes and backticks that is not negated or still planned."""
    line = common.strip_quoted(line)
    return any(not (neg_rx and neg_rx.search(line[:m.start()])) for m in done_rx.finditer(line))


def path_candidate(tok):
    """A backticked token that looks like a file path, or None."""
    tok = SUFFIX_RX.sub("", tok.strip())
    if not tok or any(c in tok for c in " *?<>|${}…") or "..." in tok or "://" in tok or tok.startswith("-"):
        return None
    if tok.startswith("/") and not os.path.isdir("/" + tok.split("/")[1]):
        return None  # slash commands and site routes, not files
    if not tok.startswith(ANCHORS) and ("/" not in tok or not EXT_RX.search(tok.rstrip("/").rsplit("/", 1)[-1])):
        return None  # bare names, and slash words without an extension such as branches
    return tok


# --- where to look ---

TEMP_DIRS = ("/tmp", os.environ.get("TMPDIR") or "/tmp")
TOO_BROAD = ("~", "/") + TEMP_DIRS  # walking these takes a minute


def is_one_of(d, dirs):
    return os.path.realpath(d) in {os.path.realpath(os.path.expanduser(x)) for x in dirs}


def git(cwd, *args):
    try:
        r = subprocess.run(["git", "--no-optional-locks", "-C", cwd, *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def repo_root(path):
    d = path if os.path.isdir(path) else os.path.dirname(path)
    out = git(d or ".", "rev-parse", "--show-toplevel")
    return out.strip() if out else None


def enclosing_repos(cwd):
    """The repository of cwd, then the ones around it, innermost first."""
    roots, root = [], repo_root(cwd)
    while root and root not in roots:
        roots.append(root)
        root = repo_root(os.path.dirname(root))
    return roots


def sibling_repos(outer, limit=40):
    base = os.path.dirname(outer)
    if is_one_of(base, TEMP_DIRS):
        return []  # what lies next to a repository in /tmp is leftovers, and there can be a lot of it
    try:
        dirs = [os.path.join(base, n) for n in sorted(os.listdir(base))[:1000]]
    except OSError:
        return []
    return [d for d in dirs if d != outer and os.path.exists(os.path.join(d, ".git"))][:limit]


def walk(root, depth):
    """os.walk that skips dependency and build directories and stops at a depth."""
    base = root.rstrip(os.sep).count(os.sep)
    for d, dirs, files in os.walk(root):
        yield d, dirs, files
        dirs[:] = [] if d.count(os.sep) - base >= depth else [x for x in dirs if x not in SKIP_DIRS]


def repos_below(root, depth, limit=40):
    """Git clones inside root, not counting root itself and not looking inside a found clone."""
    found = []
    for d, dirs, files in walk(root, depth):
        if d != root and ".git" in dirs + files:
            found.append(d)
            dirs[:] = []
            if len(found) >= limit:
                break
    return found


# The exact name, not a claude-* glob: listing a crowded /tmp takes most of a second.
USER_TMP = "claude-%d" % os.getuid() if hasattr(os, "getuid") else None


def scratchpads(session_id):
    """Scratchpads that carry the session id: <tmp>/claude-<uid>/[<project>/]<session id>/scratchpad."""
    if not session_id or "/" in session_id or not USER_TMP:
        return []
    found = []
    for tmp in sorted(set(TEMP_DIRS)):
        for middle in ("", "*"):
            found += glob.glob(os.path.join(glob.escape(tmp), USER_TMP, middle, glob.escape(session_id), "scratchpad"))
    return found


def scratchpad_of(d):
    """The scratchpad a directory lies in, or None. Newer Claude Code versions put it in
    <tmp>/claude-<uid>/s/<number>/scratchpad: no session id, so only a tool call reveals it."""
    parts = d.split(os.sep)
    if USER_TMP in parts and "scratchpad" in parts[parts.index(USER_TMP):]:
        return os.sep.join(parts[:parts.index("scratchpad", parts.index(USER_TMP)) + 1])
    return None


def tool_dirs(inputs):
    """Directories the tool calls worked in: cd and git -C targets, file path arguments."""
    dirs = []
    for inp in inputs:
        if not isinstance(inp, dict):
            continue
        dirs += [m.group(1).strip("\"'") for m in CD_RX.finditer(str(inp.get("command") or ""))]
        dirs += [os.path.dirname(inp[k]) for k in ("file_path", "notebook_path", "path")
                 if isinstance(inp.get(k), str)]
    return [os.path.expanduser(d) for d in dirs if d and "$" not in d]


def work_roots(cwd, inputs, session_id, limit=10):
    """The scratchpad and the repositories the turn worked in, outside the session's own.
    Latest first: after a long turn the limit must drop the oldest ones."""
    own, roots, seen = repo_root(cwd), [], set()
    for d in scratchpads(session_id) + tool_dirs(inputs)[::-1]:
        d = os.path.normpath(os.path.join(cwd, d))
        if d in seen or not os.path.isdir(d):
            continue
        seen.add(d)
        r = repo_root(d) or scratchpad_of(d)
        if r and r != own and r not in roots and not is_one_of(r, TOO_BROAD):
            roots.append(r)
        if len(roots) >= limit:
            break
    return roots


# --- checks ---

def ends_with(root, tail, depth):
    return [os.path.join(d, n) for d, dirs, files in walk(root, depth)
            for n in dirs + files if os.path.join(d, n).endswith(tail) and os.path.exists(os.path.join(d, n))]


def resolve(cwd, p, extra):
    """Existing paths a claimed token can mean. A short relative path is also looked up as a
    suffix: in the enclosing repositories, in the extra roots, and as is in the siblings."""
    full = os.path.normpath(os.path.join(cwd, os.path.expanduser(p)))
    found = [full] if os.path.exists(full) else []
    if p.startswith(ANCHORS):
        return found
    tail, repos = os.sep + p.strip("/"), enclosing_repos(cwd)
    for root in repos or [cwd]:
        if found:
            break
        if is_one_of(root, TOO_BROAD):  # a home directory can be a repository too
            found = [c for c in [os.path.join(root, p)] if os.path.exists(c)]
        else:
            found = ends_with(root, tail, depth=64 if repos else 8)
    for root in extra:
        found += ends_with(root, tail, depth=8)
    if repos:
        found += [c for c in (os.path.join(s, p) for s in sibling_repos(repos[-1])) if os.path.exists(c)]
    return found


def commit_missing(cwd, commit, extra):
    """True if there is a repository to ask and none of them has the commit."""
    enclosing = enclosing_repos(cwd)
    repos = enclosing + extra
    if enclosing:
        repos += sibling_repos(enclosing[-1]) + repos_below(enclosing[-1], depth=3)
    for root in extra:
        if not os.path.exists(os.path.join(root, ".git")):
            repos += repos_below(root, depth=2)
    return bool(repos) and all(git(r, "cat-file", "-e", commit + "^{commit}") is None for r in repos)


def touched(path, start):
    """True if the file changed since start: mtime, uncommitted change, or a commit."""
    if start is None or os.path.getmtime(path) >= start - SLACK:
        return True
    root = repo_root(path)
    if not root:
        return False
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(root))
    since = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(start - SLACK))
    return bool(git(root, "status", "--porcelain", "--", rel)
                or git(root, "log", "--since=" + since, "--format=%H", "--", rel))


def path_problem(cwd, p, extra, start, config):
    """What is wrong with a claimed path, or None. One good match is enough."""
    found = resolve(cwd, p, extra)
    if not found:
        own = (enclosing_repos(cwd) or [cwd])[0]
        if not p.startswith(ANCHORS) and is_one_of(own, TOO_BROAD):
            return None  # the session's own directory was not searched, so nothing is known
        return "not on disk"
    if any(os.path.isdir(f) for f in found):
        return None
    full = [f for f in found if os.path.getsize(f) >= config["min_bytes"]]
    if not full:
        return "empty file"
    if config["check_touched"] and not any(touched(f, start) for f in full):
        return "not changed in this turn"
    return None


def find_claims(final, config):
    """[(token, path)] claimed as done in the answer; path is None for a commit hash."""
    done, neg = common.any_of(config, "done_words"), common.any_of(config, "negations")
    if not done:
        return []
    done_rx = re.compile(r"(?<![\w-])(?:%s)(?![\w-])" % done, re.IGNORECASE)
    neg_rx = re.compile(r"(?:%s)\s+$" % neg, re.IGNORECASE) if neg else None
    commit_rx = re.compile(common.any_of(config, "commit_words") or r"(?!)", re.IGNORECASE)
    claims = []
    for line in common.visible_lines(final):
        if not has_claim(line, done_rx, neg_rx):
            continue
        for tok in (t.strip() for t in TICK_RX.findall(line)):
            if HASH_RX.match(tok):
                if commit_rx.search(line):
                    claims.append((tok, None))
            elif path_candidate(tok):
                claims.append((tok, path_candidate(tok)))
    return claims


def log(path, entry):
    try:
        path = os.path.expanduser(path)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def check(data, config):
    final, start, inputs = common.read_turn(data)
    claims = find_claims(final, config)
    if not claims:
        return None
    cwd = data.get("cwd") or os.getcwd()
    extra, problems = work_roots(cwd, inputs, data.get("session_id")), []
    for tok, p in claims:
        if p:
            problem = path_problem(cwd, p, extra, start, config)
        else:
            problem = "no such commit in any repository checked" if commit_missing(cwd, tok, extra) else None
        if problem:
            problems.append((tok, problem))
    if config.get("log"):
        log(config["log"], {"ts": datetime.now().isoformat(timespec="seconds"),
                            "session": data.get("session_id"), "cwd": cwd, "claims": len(claims),
                            "problems": problems, "blocked": bool(problems)})
    return REASON % "; ".join("`%s` - %s" % p for p in problems) if problems else None


if __name__ == "__main__":
    sys.exit(common.run("claimed_state", check))
