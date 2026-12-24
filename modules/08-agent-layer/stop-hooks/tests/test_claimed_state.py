#!/usr/bin/env python3
"""Cases for stop-claimed-state.py. Run: python3 test_claimed_state.py"""
import json
import os
import sys
import time
import unittest

sys.dont_write_bytecode = True
from hook_fixture import OLD, HookCase, text, tool  # noqa: E402

TOUCHED = {"check_touched": True}
PAD = "claude-%d" % os.getuid()


class ClaimedPaths(HookCase):
    hook, section = "stop-claimed-state.py", "claimed_state"

    def test_existing_file_passes(self):
        self.write(self.repo, "docs/new.md")
        for answer in ("Created `docs/new.md`.", "Fixed `docs/new.md:12`.", "Updated `docs/new.md#usage`.",
                       "Saved `./docs/new.md`.", "Wrote `%s/docs/new.md`." % self.repo,
                       "Saved `~/work/project/docs/new.md`."):
            with self.subTest(answer):
                self.assertPasses(answer)

    def test_missing_file_blocks(self):
        self.assertBlocks("Wrote the plan to `docs/plan.md`.", "`docs/plan.md` - not on disk")

    def test_empty_file_blocks(self):
        self.write(self.repo, "docs/empty.md", "")
        self.assertBlocks("Created `docs/empty.md`.", "empty file")

    def test_min_bytes(self):
        self.write(self.repo, "docs/stub.md", "x\n")
        self.assertBlocks("Created `docs/stub.md`.", config={"min_bytes": 10})

    def test_not_a_claim(self):
        for answer in ("The plan goes to `docs/plan.md`.", "`docs/plan.md` was not created.",
                       "`docs/plan.md` hasn't been created.", "`docs/plan.md` is not yet written.",
                       "`docs/plan.md` will be created next.",
                       "`docs/plan.md` can't be created here: the directory is read-only.",
                       "`docs/plan.md` won't be created until the build runs.",
                       "`docs/plan.md` will not be created by this script.",
                       "`docs/plan.md` cannot be created without the token.",
                       "`docs/plan.md` shouldn't be committed.", "> created `docs/plan.md`",
                       "```\ncreated `docs/plan.md`\n```", 'What "done" means: `docs/plan.md`.'):
            with self.subTest(answer):
                self.assertPasses(answer)

    def test_not_a_checkable_path(self):
        for answer in ("Committed on `feat/login`.", "Added a line to `MEMORY.md`.", "Added `/release-notes`.",
                       "Fixed `docs/{en,es}.md`.", "Updated `docs/*.md`.", "Added `https://example.com/a.md`.",
                       "Updated `docs/.../plan.md`.", "Updated `origin/release-1.2`.",
                       "Added `ghcr.io/org/app:1.2`.", "Added the route `/no-such-root/members`.",
                       "Committed the migration `20261223`.", "Built and pushed image `3f2a9c1b7d4e`."):
            with self.subTest(answer):
                self.assertPasses(answer)

    def test_negation_applies_to_its_own_word_only(self):
        self.assertBlocks("Not committed, but created `docs/plan.md`.")
        self.assertBlocks("I could not be sure, so I created `docs/plan.md`.")

    def test_broken_symlink_is_missing(self):
        os.symlink("nowhere", os.path.join(self.repo, "docs", "link.md"))
        self.assertBlocks("Created `docs/link.md`.", "not on disk")
        self.assertBlocks("Created `./docs/link.md`.", "not on disk")

    def test_short_path_is_found_deeper(self):
        self.write(self.repo, "docs/guides/setup/plan.md")
        self.assertPasses("Wrote `setup/plan.md`.")

    def test_sibling_and_enclosing_repo(self):
        self.write(self.make_repo("work/other"), "src/a.py")
        self.write(self.repo, "tools/b.py")
        inner = self.make_repo("work/project/vendor/inner")
        self.assertPasses("Fixed `src/a.py`.")
        self.assertPasses("Fixed `tools/b.py`.", cwd=inner)

    def test_siblings_past_many_plain_directories(self):
        for i in range(60):
            os.makedirs(os.path.join(self.tmp, "work", "a%02d" % i))
        self.write(self.make_repo("work/z"), "src/a.py")
        self.assertPasses("Fixed `src/a.py`.")

    def test_neighbours_in_the_temp_directory_are_ignored(self):
        self.write(self.make_repo("leftover"), "src/a.py")  # TMPDIR is self.tmp in the fixture
        self.assertBlocks("Fixed `src/a.py`.", cwd=self.make_repo("mine"))

    def test_home_that_is_a_repository_is_not_walked(self):
        self.git(self.tmp, "init", "-q")  # HOME is self.tmp in the fixture
        self.write(self.tmp, "deep/notes/docs/plan.md")
        self.write(self.tmp, "dotfiles/a.md")
        self.assertBlocks("Created `docs/plan.md`.")
        self.assertPasses("Created `dotfiles/a.md`.")

    def test_repo_the_turn_worked_in(self):
        other = self.make_repo("elsewhere/clone")
        self.write(other, "tests/run.sh")
        self.assertBlocks("Fixed `tests/run.sh`.")
        for inp in ({"command": "cd %s && bash tests/run.sh" % other}, {"file_path": other + "/tests/run.sh"}):
            with self.subTest(inp):
                self.assertPasses("Fixed `tests/run.sh`.", middle=[tool(inp, self.start + 1)])

    def test_scratchpad(self):
        self.write(self.tmp, PAD + "/s-1/scratchpad/out/report.md")
        self.write(self.tmp, PAD + "/slug/s-2/scratchpad/out/report.md")
        for sid in ("s-1", "s-2"):
            self.assertPasses("Saved `out/report.md`.", session_id=sid)
        self.assertBlocks("Saved `out/report.md`.", session_id="s-3")

    def test_scratchpad_without_a_session_id_in_its_path(self):
        path = self.write(self.tmp, PAD + "/s/403706149956/scratchpad/out/deep/report.md")
        self.assertBlocks("Saved `out/deep/report.md`.")
        self.assertPasses("Saved `out/deep/report.md`.", middle=[tool({"file_path": path}, self.start + 1)])

    def test_latest_repos_win_when_there_are_many(self):
        repos = [self.make_repo("many/%d/clone" % i) for i in range(12)]
        self.write(repos[-1], "tests/run.sh")
        self.assertPasses("Fixed `tests/run.sh`.", middle=[tool({"command": "cd " + r}, self.start) for r in repos])

    def test_second_stop_passes(self):
        self.assertPasses("Wrote `docs/plan.md`.", stop_hook_active=True)

    def test_outside_git(self):
        self.write(self.tmp, "plain/docs/a.md")
        self.assertPasses("Wrote `docs/a.md`, committed `deadbee`.", cwd=self.tmp + "/plain")
        self.assertBlocks("Wrote `docs/b.md`.", cwd=self.tmp + "/plain")

    def test_home_is_not_searched(self):
        self.write(self.tmp, "deep/docs/a.md")  # HOME is self.tmp in the fixture
        for repo in (False, True):
            if repo:
                self.git(self.tmp, "init", "-q")
            # Not searched means not known: a short path passes, an explicit one is still checked.
            self.assertPasses("Wrote `docs/nope.md`.", cwd=self.tmp)
            self.assertBlocks("Wrote `./docs/a.md`.", cwd=self.tmp)
            self.assertPasses("Wrote `./deep/docs/a.md`.", cwd=self.tmp)

    def test_switched_off(self):
        for config in ({"enabled": False}, {"done_words": []}):
            self.assertPasses("Wrote `docs/plan.md`.", config=config)

    def test_own_words(self):
        own = {"done_words": [r"cread\w*"], "negations": [r"\bno"]}
        self.assertBlocks("Plan creado: `docs/plan.md`.", config=own)
        self.assertPasses("Plan no creado: `docs/plan.md`.", config=own)


class ClaimedCommits(HookCase):
    hook, section = "stop-claimed-state.py", "claimed_state"

    def test_commits(self):
        commit = self.git(self.repo, "rev-parse", "--short", "HEAD")
        self.assertPasses("Committed `%s`." % commit)
        self.assertBlocks("Committed `deadbee`.", "no such commit")
        self.assertPasses("Done, the branch is at `deadbee`.")
        self.assertPasses("Committed `deadbee`.", config={"commit_words": []})

    def test_commit_in_other_repos(self):
        sibling, nested = self.make_repo("work/other"), self.make_repo("work/project/apps/api")
        pad = self.make_repo(PAD + "/s-1/scratchpad/clone")
        for i, repo in enumerate((sibling, nested, pad)):
            self.write(repo, "f.txt", "%d\n" % i)
            with self.subTest(repo):
                self.assertPasses("Committed `%s`." % self.commit(repo))


class Touched(HookCase):
    hook, section = "stop-claimed-state.py", "claimed_state"

    def test_off_by_default(self):
        self.assertPasses("Updated `docs/old.md`.")

    def test_untouched_blocks(self):
        self.assertBlocks("Updated `docs/old.md`.", "not changed in this turn", config=TOUCHED)

    def test_mtime_uncommitted_and_commit_count(self):
        self.write(self.repo, "docs/new.md")
        self.assertPasses("Created `docs/new.md`.", config=TOUCHED)
        self.write(self.repo, "docs/old.md", "changed\n", OLD)
        self.assertPasses("Updated `docs/old.md`.", config=TOUCHED)
        self.commit(self.repo)
        self.assertPasses("Updated `docs/old.md`.", config=TOUCHED)

    def test_the_index_is_left_alone(self):
        path = self.write(self.repo, "docs/old.md", "old\n", self.start - 60)  # same content, stale index entry
        index = os.path.join(self.repo, ".git", "index")
        with open(index, "rb") as f:
            before = f.read()
        self.assertBlocks("Updated `%s`." % path, config=TOUCHED)
        with open(index, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_machine_message_does_not_open_a_turn(self):
        self.write(self.repo, "docs/new.md", mtime=self.start + 5)
        self.commit(self.repo, self.start + 5)
        late = self.start + 40
        for entry in (text("user", "<task-notification>done</task-notification>", late),
                      text("user", "reminder", late, isMeta=True)):
            self.assertPasses("Created `docs/new.md`.", config=TOUCHED, middle=[entry])
        peer = "Another session sent a message:\n<cross-session-message from=\"a\">next</cross-session-message>"
        for entry in (text("user", "next", late), text("user", peer, late, isMeta=True)):
            self.assertBlocks("Created `docs/new.md`.", config=TOUCHED, middle=[entry])


class Log(HookCase):
    hook, section = "stop-claimed-state.py", "claimed_state"

    def test_log(self):
        path = os.path.join(self.tmp, "logs", "claims.jsonl")
        self.assertPasses("Nothing to report.", config={"log": path})
        self.assertFalse(os.path.exists(path))
        self.assertBlocks("Wrote `docs/plan.md`.", config={"log": path})
        with open(path, encoding="utf-8") as f:
            entry = json.loads(f.read())
        self.assertEqual((entry["claims"], entry["blocked"]), (1, True))
        self.assertLess(abs(time.time() - os.path.getmtime(path)), 60)


if __name__ == "__main__":
    unittest.main()
