"""Shared fixture: a throwaway repository, a one-turn transcript, and a call to the real hook."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

HOOKS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD = time.time() - 3 * 86400


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")


def text(role, s, t, **extra):
    return dict({"type": role, "timestamp": iso(t), "message": {"content": [{"type": "text", "text": s}]}}, **extra)


def tool(inp, t):
    return {"type": "assistant", "timestamp": iso(t),
            "message": {"content": [{"type": "tool_use", "name": "Bash", "input": inp}]}}


class HookCase(unittest.TestCase):
    hook = None      # file name of the hook under test
    section = None   # its section in stop-hooks.json

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="stop-hooks-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.start = time.time() - 60
        self.repo = self.make_repo("work/project")

    def git(self, repo, *args, when=None):
        env = dict(os.environ, HOME=self.tmp, GIT_CONFIG_NOSYSTEM="1")
        if when:
            env.update(GIT_AUTHOR_DATE=iso(when), GIT_COMMITTER_DATE=iso(when))
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                              cwd=repo, env=env, capture_output=True, text=True, check=True).stdout.strip()

    def make_repo(self, rel):
        repo = os.path.join(self.tmp, rel)
        os.makedirs(repo)
        self.git(repo, "init", "-q")
        self.write(repo, "docs/old.md", "old\n", OLD)
        self.commit(repo, OLD)
        return repo

    def commit(self, repo, when=None):
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", "change", when=when)
        return self.git(repo, "rev-parse", "--short", "HEAD")

    def write(self, root, rel, content="x\n", mtime=None):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        if mtime:
            os.utime(path, (mtime, mtime))
        return path

    def run_hook(self, answer, config=None, config_path=None, middle=(), **payload):
        """Raw JSON output of the hook ({} when it is silent). config overrides section keys."""
        transcript = os.path.join(self.tmp, "transcript.jsonl")
        entries = [text("user", "do it", self.start), *middle, text("assistant", answer, time.time())]
        with open(transcript, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(e) + "\n" for e in entries)
        env = dict(os.environ, HOME=self.tmp, TMPDIR=self.tmp)
        env.pop("STOP_HOOKS_CONFIG", None)
        if config:
            with open(os.path.join(HOOKS, "stop-hooks.json"), encoding="utf-8") as f:
                full = json.load(f)
            full[self.section].update(config)
            config_path = self.write(self.tmp, "config.json", json.dumps(full))
        if config_path:
            env["STOP_HOOKS_CONFIG"] = config_path
        data = dict({"transcript_path": transcript, "cwd": self.repo, "session_id": "s-1",
                     "stop_hook_active": False}, **payload)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, self.hook)], input=json.dumps(data),
                           env=env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def assertBlocks(self, answer, *fragments, **kw):
        out = self.run_hook(answer, **kw)
        self.assertEqual(out.get("decision"), "block", "expected a block: %r" % answer)
        for fragment in fragments:
            self.assertIn(fragment, out["reason"])

    def assertPasses(self, answer, **kw):
        self.assertEqual(self.run_hook(answer, **kw), {}, "expected a pass: %r" % answer)
