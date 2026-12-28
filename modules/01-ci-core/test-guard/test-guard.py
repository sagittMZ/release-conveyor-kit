#!/usr/bin/env python3
"""test-guard - make removed and switched off tests visible in CI.

A failing test can be made green by deleting it or by skipping it. Nothing in a
green run shows that. This compares two commits and reports three things:

  1. a test file is gone and its tests did not turn up anywhere else
  2. there are fewer tests than before over the whole range
  3. a test was switched off, or narrowed down to one, unconditionally:
     skip, only, fixme, xfail and their spellings

No model, no network, nothing from the repository is executed. JavaScript and
TypeScript (vitest, jest, Playwright, node:test) and Python (pytest, unittest).

A deliberate change passes with a line in a commit message:
  Tests-changed: <why>
It covers that commit and what came before it in the range, not what is removed
later.
It makes the change visible, it does not stop anybody determined. NOT detected:
a loosened assertion, a test replaced by a weaker one, tests excluded in a
config file or in the test script, t.skip() and this.skip() inside a test, and
conditions that are always true but not written as the literal true.

Usage:
  test-guard.py --base <sha> [--head <sha>] [--strict]
  test-guard.py --ci [--strict] [--main develop,main]
                                    take the range from the GitHub event

--main names the branches others start from (default: the default branch). A
push to one of them is compared with what was there before. Any other branch is
compared with the point where it left the nearest of them, so a finding stays
until it is explained instead of vanishing with the next push.

Exit codes: 0 nothing found, or found without --strict, or explained;
1 found with --strict; 2 bad usage or git failed.
"""
import argparse
import ast
import json
import os
import re
import subprocess
import sys
from collections import Counter

JS_FILE = re.compile(r"(\.(test|spec)\.[cm]?[jt]sx?$)|((^|/)__tests__/.*\.[cm]?[jt]sx?$)")
PY_FILE = re.compile(r"(^|/)(test_[^/]*|[^/]*_test)\.py$")
TRAILER = re.compile(r"^Tests-changed:[ \t]*([^\s<].*)$", re.M | re.I)

JS_CALL = re.compile(
    r"(?<![\w$.])(?P<root>it|test|describe|suite|xit|xtest|xdescribe|fit|fdescribe)"
    r"(?P<mods>(?:\s*\.\s*(?:describe|only|skip|fixme|fail|fails|failing|todo|concurrent"
    r"|sequential|serial|parallel|each|for|skipIf|runIf|todoIf)\b)*)\s*(?=[(`])")
OPTION = re.compile(r"\b(skip|todo|only|fails)\s*:\s*(?:true\b|['\"`])")
NAMED = re.compile(r"[\w$.]+\s*,\s*(async\b|function\b|\()")  # title, () => ...
REGEX_AFTER = re.compile(r"(^|[(,=:\[!&|?{};+\n]|\breturn|\btypeof|=>)\s*$")
OFF = ("skip", "fixme", "only", "todo", "fail", "fails", "failing")


def git(*args, check=True):
    p = subprocess.run(("git",) + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode and check:
        raise RuntimeError("git %s: %s" % (args[0], p.stderr.decode("utf-8", "replace").strip()))
    return p.stdout.decode("utf-8", "replace") if not p.returncode else None


def blank_js(src):
    """Comments, string and regex contents become spaces, offsets stay the same."""
    out, i, n = list(src), 0, len(src)
    while i < n:
        c, two = src[i], src[i:i + 2]
        if two == "//":
            j = src.find("\n", i)
            j = n if j < 0 else j
        elif two == "/*":
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
        elif c == "/" and REGEX_AFTER.search(src[max(0, i - 40):i]):
            j, cls = i + 1, False
            while j < n and src[j] != "\n" and (cls or src[j] != "/"):
                cls = src[j] == "[" or (cls and src[j] != "]")
                j += 2 if src[j] == "\\" else 1
            if j >= n or src[j] == "\n":
                i += 1  # a division after all
                continue
            for k in range(i + 1, j):
                out[k] = " "
            i = j + 1  # past the closing slash, or it would open the next one
            continue
        elif c in "'\"`":
            j = i + 1
            while j < n and src[j] != c:
                if c != "`" and src[j] == "\n":
                    break  # not a string after all, a quote inside a regex
                j += 2 if src[j] == "\\" else 1
            for k in range(i + 1, min(j, n)):
                if src[k] != "\n":
                    out[k] = " "
            i = j + 1
            continue
        else:
            i += 1
            continue
        for k in range(i, j):
            if src[k] != "\n":
                out[k] = " "
        i = j
    return "".join(out)


def closing(code, i):
    """Offset just past the bracket that closes the one at i, or past a template."""
    if code[i] == "`":
        j = code.find("`", i + 1)
        return len(code) if j < 0 else j + 1
    depth = 0
    for j in range(i, len(code)):
        if code[j] in "([{":
            depth += 1
        elif code[j] in ")]}":
            depth -= 1
            if depth == 0:
                return j + 1
    return len(code)


def scan_js(src):
    """-> (test names, switched off [(kind, what)])"""
    code, names, off = blank_js(src), [], []
    for m in JS_CALL.finditer(code):
        root = m.group("root")
        mods = re.findall(r"\w+", m.group("mods"))
        i = m.end()
        always = None
        if mods and mods[-1] in ("skipIf", "runIf", "todoIf"):
            literal = re.match(r"\(\s*(true|false)\s*\)", code[i:])
            if literal and (literal.group(1) == "true") == (mods[-1] != "runIf"):
                always = "todo" if mods[-1] == "todoIf" else "skip"
        # each(...)("name") and skipIf(cond)("name"): the name is one call later
        if mods and mods[-1] in ("each", "for", "skipIf", "runIf", "todoIf"):
            i = closing(code, i)
            while i < len(code) and code[i].isspace():
                i += 1
            if i >= len(code) or code[i] not in "(`":
                continue
        j = i + 1 if code[i] == "(" else i
        while j < len(code) and code[j].isspace():
            j += 1
        first = code[j] if j < len(code) else ""
        name, option = None, None
        if first and first in "'\"`":
            end = code.find(first, j + 1)
            name = src[j + 1:end if end > 0 else None]
            opts = re.match(r"\s*,\s*(?={)", code[end + 1:]) if end > 0 else None
            if opts:  # node:test and vitest: it("name", { skip: true }, fn)
                at = end + 1 + opts.end()
                option = OPTION.search(code[at:closing(code, at)])
        elif root in ("fit", "xit", "xtest", "fdescribe", "xdescribe") and not NAMED.match(code[j:]):
            continue  # fit(model, data) is somebody's own function
        group = root in ("describe", "suite", "xdescribe", "fdescribe") or "describe" in mods
        kind = next((x for x in mods if x in OFF), None) or always or (option and option.group(1))
        if root in ("xit", "xtest", "xdescribe"):
            kind = "skip"
        elif root in ("fit", "fdescribe"):
            kind = "only"
        if kind and name is None and root in ("test", "it") and not group and kind != "only":
            # inside a test: test.skip() always applies, test.skip(cond) does not
            arg = re.match(r"\s*(\)|true\s*[,)])", code[j:])
            if arg:
                line = src[src.rfind("\n", 0, m.start()) + 1:].split("\n", 1)[0].strip()
                off.append((kind, line))
                continue
            if not NAMED.match(code[j:]):
                continue  # conditional, neither a test nor a switch
        if kind:
            off.append((kind, name if name is not None else "(unnamed)"))
        if not group:
            names.append(name)
    return names, off


def dotted(node):
    if isinstance(node, ast.Call):
        node = node.func
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def py_mark(node):
    """The kind when a decorator or a mark switches a test off for good."""
    name = dotted(node)
    always = isinstance(node, ast.Call) and node.args \
        and isinstance(node.args[0], ast.Constant) and node.args[0].value is True
    if always and name.split(".")[-1] in ("skipif", "skipIf"):
        return "skip"
    if name in ("pytest.mark.skip", "mark.skip", "unittest.skip", "skip"):
        return "skip"
    if name in ("unittest.expectedFailure", "expectedFailure"):
        return "xfail"
    if name in ("pytest.mark.xfail", "mark.xfail"):
        conditional = isinstance(node, ast.Call) and (
            node.args or any(k.arg == "condition" for k in node.keywords))
        return "xfail" if always or not conditional else None
    return None


def scan_py(src):
    try:
        tree = ast.parse(src.lstrip("\ufeff"))
    except (SyntaxError, ValueError):
        return re.findall(r"^\s*(?:async\s+)?def\s+(test\w*)", src, re.M), []
    names, off = [], []

    def calls(body, where):
        for st in body:
            if isinstance(st, ast.Raise) and st.exc is not None \
                    and dotted(st.exc) in ("unittest.SkipTest", "SkipTest"):
                off.append(("skip", where))
            if isinstance(st, ast.Expr) and isinstance(st.value, ast.Call):
                called = dotted(st.value)
                if called in ("pytest.skip", "pytest.xfail", "self.skipTest"):
                    off.append(("xfail" if called.endswith("xfail") else "skip", where))

    def walk(body, prefix):
        calls(body, prefix or "(module)")
        for st in body:
            if isinstance(st, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "pytestmark" for t in st.targets):
                marks = st.value.elts if isinstance(st.value, (ast.List, ast.Tuple)) else [st.value]
                off.extend((k, prefix or "(module)") for k in map(py_mark, marks) if k)
            elif isinstance(st, ast.ClassDef):
                off.extend((k, st.name) for k in map(py_mark, st.decorator_list) if k)
                walk(st.body, st.name)
            elif isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)) and st.name.startswith("test"):
                full = (prefix + "." if prefix else "") + st.name
                names.append(full)
                off.extend((k, full) for k in map(py_mark, st.decorator_list) if k)
                calls(st.body, full)

    walk(tree.body, "")
    return names, off


def is_test(path):
    return bool(JS_FILE.search(path) or PY_FILE.search(path)) and "node_modules/" not in path


def scan(rev, path):
    src = git("show", "%s:%s" % (rev, path), check=False)
    if src is None:
        return [], []
    return scan_py(src) if path.endswith(".py") else scan_js(src)


def changes(base, head):
    """-> what happened to the tests between two commits"""
    raw = git("diff", "--name-status", "--no-renames", "-z", base, head).split("\0")
    files = [(raw[i], raw[i + 1]) for i in range(0, len(raw) - 1, 2) if is_test(raw[i + 1])]
    before, after = Counter(), Counter()
    off_before, off_after = Counter(), Counter()
    per_file, deleted = [], []
    for status, path in files:
        n0, o0 = scan(base, path) if status != "A" else ([], [])
        n1, o1 = scan(head, path) if status != "D" else ([], [])
        before.update(n0)
        after.update(n1)
        off_before.update(o0)
        off_after.update(o1)
        per_file.append((path, len(n0), len(n1)))
        if status == "D" and n0:
            deleted.append((path, n0))
    gone = before - after
    off = Counter({(kind, what): n for (kind, what), n in (off_after - off_before).items()
                   if kind != "todo" or before[what]})  # a todo for a new test is a plan
    return {
        "deleted": {path: (sum(n is None or gone[n] > 0 for n in names), len(names)) for path, names in deleted},
        "fewer": sum(before.values()) - sum(after.values()),
        "files": [x for x in per_file if x[2] < x[1]],
        "off": off,
    }


def compare(base, head, since=None):
    """-> findings, a list of (title, details). With since only those that also
    show between that commit and head, which is what came after it."""
    now = changes(base, head)
    late = changes(since, head) if since else now
    findings = []
    for path, (lost, total) in now["deleted"].items():
        if lost and late["deleted"].get(path, (0, 0))[0]:
            findings.append(("test file removed: %s" % path,
                             ["%d of its %d tests are nowhere else" % (lost, total)]))
    if min(now["fewer"], late["fewer"]) > 0:
        findings.append(("%d fewer tests in the files of this range" % now["fewer"],
                         ["%s: %d -> %d" % x for x in now["files"]]))
    for (kind, what), n in sorted((now["off"] & late["off"]).items(), key=str):
        findings.append(("test switched off (%s)%s" % (kind, " x%d" % n if n > 1 else ""), [what]))
    return findings


def exists(sha):
    return bool(sha) and set(sha) != {"0"} and git("cat-file", "-t", sha, check=False) is not None


def merge_base(a, b):
    out = git("merge-base", a, b, check=False)
    return out.strip() if out else None


def ci_range(mains):
    """-> (base, head) of the GitHub event, base None when it cannot be told."""
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as fh:
        ev = json.load(fh)
    if "pull_request" in ev:
        head = ev["pull_request"]["head"]["sha"]
        return merge_base(ev["pull_request"]["base"]["sha"], head), head
    head = git("rev-parse", "HEAD").strip()
    old = ev.get("before") or ""
    known = exists(old)
    mains = mains or [(ev.get("repository") or {}).get("default_branch") or "main"]
    branch = re.sub(r"^refs/heads/", "", ev.get("ref") or "")
    if branch not in mains:
        # from where it left the nearest of the main branches, on every push
        forks = [f for f in (merge_base("origin/" + m, head) for m in mains) if f]
        if forks:
            return min(forks, key=lambda f: int(git("rev-list", "--count", f + ".." + head))), head
    if not branch and not known:
        return None, head
    # a main branch: what was there before, after a force-push the common ancestor
    return (merge_base(old, head) if known else None), head


def clean(s):
    """Names and messages come from the repository, from a fork even: one line,
    no ##[command] for the runner, no link, picture or tag for the summary."""
    s = re.sub(r"[\x00-\x1f\x7f]+", " ", str(s)).replace("`", "'").replace("<", "&lt;")
    s = s.replace("[", "(").replace("]", ")").replace("://", ": //").replace("www.", "www .")
    return s if len(s) <= 160 else s[:157] + "..."


def main():
    ap = argparse.ArgumentParser(description="Report removed and switched off tests.")
    ap.add_argument("--base")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--ci", action="store_true")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--main", default="", help="comma separated, with --ci")
    a = ap.parse_args()
    if a.ci == bool(a.base):
        ap.error("give either --base or --ci")
    if a.ci:
        base, head = ci_range([m.strip() for m in a.main.split(",") if m.strip()])
    else:
        base, head = a.base, a.head
    lines, code = [], 0
    if base is None:
        lines.append("test-guard: no earlier commit to compare with, nothing was checked")
        print("::warning title=test-guard::no earlier commit to compare with, nothing was checked")
    else:
        found = compare(base, head)
        reasons, last = [], None
        for entry in git("log", "--format=%H%n%B%x00", "%s..%s" % (base, head)).split("\0"):
            sha, _, body = entry.strip().partition("\n")
            why = TRAILER.findall(body)
            if why:
                last = last or sha
                reasons.extend(why)
        # a reason covers its own commit and the ones before it
        unexplained = compare(base, head, since=last) if found and last else found
        lines.append("test-guard: %s..%s, %s" % (
            git("rev-parse", "--short", base).strip(), git("rev-parse", "--short", head).strip(),
            "%d finding(s)" % len(found) if found else "nothing removed or switched off"))
        for title, details in found:
            lines.append("- " + clean(title))
            lines.extend("  - " + clean(d) for d in details)
        if found and reasons:
            lines.append("Explained in a commit message:" if not unexplained
                         else "Explained in part, these came after the last explanation:")
            lines.extend("- " + clean(t) for t, _ in unexplained)
            lines.extend("- reason: " + clean(r) for r in reasons)
        if unexplained:
            lines.append("If this is intended, say why in a commit message: Tests-changed: <why>")
            level = "error" if a.strict else "warning"
            for title, _ in unexplained:
                print("::%s title=test-guard::%s" % (level, clean(title).replace("%", "%25")))
            code = 1 if a.strict else 0
    print("\n".join(lines))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, OSError, KeyError, ValueError) as e:
        print("test-guard: %s" % e, file=sys.stderr)
        sys.exit(2)
