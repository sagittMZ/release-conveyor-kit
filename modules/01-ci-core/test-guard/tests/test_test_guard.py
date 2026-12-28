#!/usr/bin/env python3
"""Tests of test-guard.py on throwaway repositories. No network."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "test-guard.py")
A = "import { it } from 'vitest';\nit('adds', () => { expect(1).toBe(1); });\nit('subtracts', () => {});\n"
PY = "import pytest\n\ndef test_one():\n    assert True\n\ndef test_two():\n    assert True\n"


class Guard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.git("init", "-q")
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        self.base = self.commit({"src/a.test.ts": A, "tests/test_a.py": PY, "src/a.ts": "x"})

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(
            ("git", "-c", "user.name=t", "-c", "user.email=t@example.com",
             "-c", "commit.gpgsign=false") + args,
            cwd=self.dir, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        ).stdout.decode().strip()

    def commit(self, files, message="change"):
        for name, text in files.items():
            path = os.path.join(self.dir, name)
            if text is None:
                os.remove(path)
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as fh:
                fh.write(text)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def run_guard(self, *args, event=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GITHUB_")}
        if event is not None:
            path = os.path.join(self.dir, ".git", "event.json")
            with open(path, "w") as fh:
                json.dump(event, fh)
            env["GITHUB_EVENT_PATH"] = path
        p = subprocess.run((sys.executable, GUARD) + args, cwd=self.dir, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return p.returncode, p.stdout.decode() + p.stderr.decode()

    def check(self, *found, base=None):
        code, out = self.run_guard("--base", base or self.base, "--strict")
        if not found:
            self.assertEqual(code, 0, out)
            self.assertIn("nothing removed or switched off", out)
        else:
            self.assertEqual(code, 1, out)
            for text in found:
                self.assertIn(text, out)
        return out

    def js(self, extra):
        self.commit({"src/a.test.ts": A + extra})

    def py(self, text):
        self.commit({"tests/test_a.py": text})

    # --- removed ---

    def test_untouched(self):
        self.commit({"src/a.ts": "y"})
        self.check()

    def test_more_tests(self):
        self.js("it('multiplies', () => {});\n")
        self.check()

    def test_deleted_file(self):
        self.commit({"src/a.test.ts": None})
        self.check("test file removed: src/a.test.ts", "2 fewer tests")

    def test_deleted_file_hidden_behind_new_tests(self):
        self.commit({"src/a.test.ts": None,
                     "src/b.test.ts": "it('x', f); it('y', f); it('z', f);"})
        self.assertNotIn("fewer", self.check("test file removed: src/a.test.ts"))

    def test_moved_file(self):
        self.commit({"src/a.test.ts": None, "src/deep/b.test.ts": "// moved\n" * 40 + A})
        self.check()

    def test_tests_moved_between_files(self):
        self.commit({"src/a.test.ts": "it('adds', f);", "src/b.test.ts": "it('subtracts', f);"})
        self.check()

    def test_one_test_removed(self):
        self.commit({"src/a.test.ts": "it('adds', () => {});\n"})
        self.check("1 fewer tests", "src/a.test.ts: 2 -> 1")

    def test_commented_out_counts_as_removed(self):
        self.commit({"src/a.test.ts": A.replace("it('sub", "// it('sub")})
        self.check("1 fewer tests")

    def test_deleted_non_test_file(self):
        self.commit({"src/a.ts": None})
        self.check()

    def test_python_removed(self):
        self.py("def test_one():\n    assert True\n")
        self.check("1 fewer tests", "tests/test_a.py: 2 -> 1")

    # --- switched off, JavaScript ---

    def test_js_off(self):
        for code, kind in (
                ("it.skip('n', f);", "skip"), ("test.only('n', f);", "only"),
                ("test.fixme('n', f);", "fixme"), ("describe.skip('n', f);", "skip"),
                ("test.describe.only('n', f);", "only"), ("xit('n', f);", "skip"),
                ("fit('n', f);", "only"),
                ("it.concurrent.skip('n', f);", "skip"), ("it.skip.each([1, 2])('n', f);", "skip"),
                ("test('n', () => { test.skip(); });", "skip"),
                ("test('n', () => { test.fixme(true, 'broken'); });", "fixme"),
                ("it\n  .skip(\n  'n', f);", "skip"),
                ("it('n', { skip: true }, f);", "skip"), ("it('n', { timeout: 5, only: true }, f);", "only"),
                ("test('n', { skip: 'broken' }, f);", "skip"), ("it.skipIf(true)('n', f);", "skip"),
                ("it.runIf(false)('n', f);", "skip"),
                ("const r = /`/;\nit.skip('n', f);", "skip"),
                ("const w = s.split(/\\s+/); it.skip('n', f); // later", "skip"),
                ("const w = /a?/.test(s) && /[,(]/; it.skip('n', f); // x", "skip"),
                ("fit(title, () => {});", "only"), ("xdescribe(NAME, function () {});", "skip"), ("const r = s.split(/['\"`]/);\nit.skip('n', f);", "skip")):
            with self.subTest(code):
                self.js(code + "\n")
                self.check("test switched off (%s)" % kind)

    def test_js_not_off(self):
        for code in (
                "test('n', ({ browserName }) => { test.skip(browserName !== 'chromium', 'only there'); });",
                "test.skip(({ browserName }) => browserName !== 'chromium', 'only there');",
                "it.skipIf(process.env.CI)('n', f);", "// it.skip('n', f)", "/* test.only('n') */",
                "it('talks about it.skip(\"x\") in its name', f);", "const s = `it.only('n')`;",
                "it('n', { skip: process.env.CI }, f);", "it('n', { timeout: 5 }, () => { x({ skip: true }); });",
                "it.skipIf(false)('n', f);", "it.runIf(true)('n', f);", "fit(model, data);", "it.todo('later');",
                "const half = a / 2; it('n', f); const b = c / 2;",
                "queue.test.skip('n');", "page.skip('n');", "submit('n'); audit.only('n');"):
            with self.subTest(code):
                self.js(code + "\n")
                self.check()

    def test_js_switching_an_existing_test_off(self):
        self.commit({"src/a.test.ts": A.replace("it('adds'", "it.skip('adds'")})
        self.assertNotIn("fewer", self.check("test switched off (skip)", "adds"))

    def test_js_turning_a_test_into_a_todo(self):
        self.commit({"src/a.test.ts": A.replace("it('adds', () => { expect(1).toBe(1); })", "it.todo('adds')")})
        self.check("test switched off (todo)", "adds")

    def test_js_already_off_is_not_news(self):
        base = self.commit({"src/a.test.ts": A + "it.skip('old', f);\n"})
        self.commit({"src/a.test.ts": "// a comment\n" + A + "it.skip('old', f);\n"})
        self.check(base=base)

    def test_a_quote_inside_a_regex_does_not_swallow_the_file(self):
        self.js("const r = /it's/;\nit.skip('n', f);\n")
        self.check("test switched off (skip)")

    # --- switched off, Python ---

    def test_py_off(self):
        for text, kind in (
                (PY.replace("def test_two", "@pytest.mark.skip\ndef test_two"), "skip"),
                (PY.replace("def test_two", "@pytest.mark.skip(reason='x')\ndef test_two"), "skip"),
                (PY.replace("def test_two", "@pytest.mark.xfail(reason='x')\ndef test_two"), "xfail"),
                (PY + "    pytest.skip('later')\n", "skip"),
                (PY + "\npytestmark = pytest.mark.skip\n", "skip"),
                (PY.replace("def test_two", "@pytest.mark.skipif(True, reason='x')\ndef test_two"), "skip"),
                (PY.replace("def test_two", "@pytest.mark.xfail(True, reason='x')\ndef test_two"), "xfail"),
                (PY + "    raise unittest.SkipTest('x')\n", "skip"),
                ("\ufeff" + PY + "    pytest.skip('later')\n", "skip"),
                (PY + "\n@unittest.skip('x')\nclass TestX:\n    def test_three(self):\n        pass\n", "skip")):
            with self.subTest(text):
                self.py(text)
                self.check("test switched off (%s)" % kind)

    def test_py_not_off(self):
        for text in (
                PY.replace("def test_two", "@pytest.mark.skipif(WIN, reason='x')\ndef test_two"),
                PY.replace("def test_two", "@pytest.mark.xfail(WIN, reason='x')\ndef test_two"),
                PY + "    if not DB:\n        pytest.skip('no database')\n",
                PY + "    # pytest.skip('x')\n    s = '@pytest.mark.skip'\n"):
            with self.subTest(text):
                self.py(text)
                self.check()

    # --- explained, and the exit codes ---

    def test_explained(self):
        self.commit({"src/a.test.ts": None}, "drop it\n\nTests-changed: the feature is gone")
        code, out = self.run_guard("--base", self.base, "--strict")
        self.assertEqual(code, 0, out)
        self.assertIn("test file removed", out)
        self.assertIn("the feature is gone", out)

    def test_a_later_commit_can_explain(self):
        self.commit({"src/a.test.ts": None})
        self.commit({"src/a.ts": "z"}, "docs\n\nTests-changed: the feature is gone")
        code, out = self.run_guard("--base", self.base, "--strict")
        self.assertEqual(code, 0, out)

    def test_a_reason_does_not_cover_what_comes_later(self):
        self.commit({"src/a.test.ts": None}, "drop it\n\nTests-changed: the feature is gone")
        self.commit({"tests/test_a.py": None}, "and this quietly")
        out = self.check("test file removed: tests/test_a.py", "came after the last explanation")
        self.assertNotIn("::error title=test-guard::test file removed: src/a.test.ts", out)

    def test_a_reason_on_a_merged_branch(self):
        self.commit({"src/b.test.ts": "it('b', f);"})
        self.git("checkout", "-q", "-b", "side", self.base)
        self.commit({"src/a.test.ts": None}, "drop it\n\nTests-changed: gone")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "merge", "side")
        code, out = self.run_guard("--base", self.base, "--strict")
        self.assertEqual(code, 0, out)

    def test_an_empty_reason_explains_nothing(self):
        self.commit({"src/a.test.ts": None}, "drop it\n\nTests-changed:\nmore text")
        self.check("test file removed")

    def test_neither_does_the_placeholder(self):
        self.commit({"src/a.test.ts": None}, "drop it\n\nTests-changed: <why>")
        self.check("test file removed")

    def test_only_warns_by_default(self):
        self.commit({"src/a.test.ts": None})
        code, out = self.run_guard("--base", self.base)
        self.assertEqual(code, 0, out)
        self.assertIn("::warning title=test-guard::test file removed", out)

    def test_names_cannot_start_a_workflow_command(self):
        self.js("it.skip(`x\n::error::fooled`, f);\n")
        out = self.check("test switched off")
        self.assertFalse([l for l in out.splitlines() if l.strip().startswith("::error::")], out)

    def test_names_cannot_carry_old_commands_or_links(self):
        self.js("it.skip('x ##[error]forged [ok](https://e.example) ![i](https://e.example/i)', f);\n")
        out = self.check("test switched off")
        for bad in ("##[", "](", "https://"):
            self.assertNotIn(bad, out)

    def test_bad_usage_and_bad_commit(self):
        self.assertEqual(self.run_guard()[0], 2)
        self.assertEqual(self.run_guard("--base", "nope")[0], 2)

    # --- the range on GitHub ---

    def push(self, before, *args, ref=None):
        ref = ref or self.git("symbolic-ref", "HEAD")
        return self.run_guard("--ci", *args, event={
            "ref": ref, "before": before, "repository": {"default_branch": "main"}})

    def test_push(self):
        self.commit({"src/a.test.ts": None})
        self.commit({"src/a.ts": "z"})
        code, out = self.push(self.base, "--strict")
        self.assertEqual(code, 1, out)

    def test_push_of_a_new_branch(self):
        self.git("update-ref", "refs/remotes/origin/main", self.base)
        self.git("checkout", "-q", "-b", "work")
        self.commit({"src/a.test.ts": None})
        code, out = self.push("0" * 40, "--strict")
        self.assertEqual(code, 1, out)

    def test_force_push(self):
        self.git("update-ref", "refs/remotes/origin/main", self.base)
        self.git("checkout", "-q", "-b", "work")
        old = self.commit({"src/a.ts": "old"})
        self.git("reset", "-q", "--hard", self.base)
        self.commit({"src/a.test.ts": None})
        for before in (old, "1" * 40):  # still around, and already collected
            code, out = self.push(before, "--strict")
            self.assertEqual(code, 1, out)

    def test_a_finding_on_a_branch_survives_the_next_push(self):
        self.git("update-ref", "refs/remotes/origin/main", self.base)
        self.git("checkout", "-q", "-b", "work")
        first = self.commit({"src/a.test.ts": None})
        self.git("update-ref", "refs/remotes/origin/work", first)
        self.commit({"src/a.ts": "something else"})
        code, out = self.push(first, "--strict")
        self.assertEqual(code, 1, out)

    def test_an_explanation_on_develop_does_not_cover_a_branch(self):
        self.git("update-ref", "refs/remotes/origin/main", self.base)
        self.git("checkout", "-q", "-b", "develop")
        dev = self.commit({"tests/test_a.py": None}, "x\n\nTests-changed: python is gone")
        self.git("update-ref", "refs/remotes/origin/develop", dev)
        self.git("checkout", "-q", "-b", "work")
        self.commit({"src/a.test.ts": None})
        code, out = self.push("0" * 40, "--strict", "--main", "develop, main")
        self.assertEqual(code, 1, out)
        self.assertNotIn("test_a.py", out)

    def test_push_to_develop_starts_where_it_was(self):
        self.git("update-ref", "refs/remotes/origin/main", self.base)
        self.git("checkout", "-q", "-b", "develop")
        old = self.commit({"tests/test_a.py": None})
        self.commit({"src/a.ts": "more"})
        code, out = self.push(old, "--strict", "--main", "develop,main")
        self.assertEqual(code, 0, out)

    def test_a_new_branch_with_no_commits(self):
        self.git("update-ref", "refs/remotes/origin/main", self.base)
        self.git("checkout", "-q", "-b", "work")
        code, out = self.push("0" * 40, "--strict")
        self.assertEqual(code, 0, out)
        self.assertNotIn("::warning", out)

    def test_force_push_to_main(self):
        old = self.commit({"src/a.ts": "old"})
        self.git("reset", "-q", "--hard", self.base)
        self.commit({"src/a.test.ts": None})
        code, out = self.push(old, "--strict")
        self.assertEqual(code, 1, out)

    def test_nothing_to_compare_with_is_said_aloud(self):
        code, out = self.push("0" * 40)
        self.assertEqual(code, 0)
        self.assertIn("nothing was checked", out)

    def test_pull_request(self):
        self.git("checkout", "-q", "-b", "work")
        head = self.commit({"src/a.test.ts": "it('adds', f);"})
        self.git("checkout", "-q", "main")
        main = self.commit({"src/new.test.ts": "it('unrelated', f); it('more', f);"})
        code, out = self.run_guard("--ci", "--strict", event={
            "pull_request": {"base": {"sha": main}, "head": {"sha": head}}})
        self.assertEqual(code, 1, out)
        self.assertIn("1 fewer tests", out)


if __name__ == "__main__":
    unittest.main()
