#!/usr/bin/env python3
"""Cases for stop-unverified-cause.py. Run: python3 test_unverified_cause.py"""
import os
import subprocess
import sys
import unittest

sys.dont_write_bytecode = True
from hook_fixture import HOOKS, HookCase, text  # noqa: E402


class UnverifiedCause(HookCase):
    hook, section = "stop-unverified-cause.py", "unverified_cause"

    def test_blocks_unchecked_cause(self):
        for answer in (
                "The nightly run failed. I haven't looked into why.",
                "The nightly run failed. I haven’t checked the log.",
                "Two tests are red, did not investigate.",
                "CI is red. I can take a look if you want.",
                "One flake on the side. Happy to dig into it.",
                "I have not yet\nlooked at the second failure.",
                "The nightly run failed; have not checked why.",
                "I've not looked into it.",
                "The second failure has not been investigated.",
                "I haven't looked closely.",
                "Results:\n\n- two tests are red\n- did not investigate the second",
                "- did not investigate the flake",
                "* fixed the parser\n* did not investigate the flake",
                "I also didn't check the second failure.",
                "I honestly did not look into it.",
                "We can take a look tomorrow.",
                "Can take a look if needed.",
                "Two flakes. Want me to take a look?",
                "Let me know if you'd like me to investigate."):
            with self.subTest(answer):
                self.assertBlocks(answer)

    def test_reason_names_the_phrase(self):
        self.assertBlocks("It failed, I didn't look into it.", '"I didn\'t look into"')

    def test_passes_reported_cause(self):
        for answer in (
                "The run failed: the token expired, verified in the job log.",
                "Not verified on iOS: there is no device here.",
                "You can take a look at the pull request.",
                "The log is attached and you\ncan take a look at it.",
                "The old linter\ndid not check this rule.",
                "The linter, however, did not check generated files. Fixed in the config.",
                "The cache, it turned out, did not check the TTL.",
                "Cause found: the workflow did not check out the submodule.",
                "The cause: `parse()` didn't check for an empty list, verified with a failing test.",
                "Root cause: the handler hasn't checked the token since the refactor.",
                "The linter did not check generated files. Fixed in the config.",
                "The old test didn't look at the exit code. The new one does.",
                "You haven't checked in the lockfile, so CI installs other versions.",
                "I didn't check in the lockfile, it is ignored on purpose.",
                "I checked the log and looked into the retry."):
            with self.subTest(answer):
                self.assertPasses(answer)

    def test_passes_quoted_phrase(self):
        for answer in (
                "The hook catches `haven't looked into`.",
                'The hook catches "haven\'t looked into".',
                "The hook catches «haven't looked into».",
                "> I haven't looked into it\n\nThat is the old answer.",
                "```\nI haven't looked into it\n```\nThat is the sample."):
            with self.subTest(answer):
                self.assertPasses(answer)

    def test_second_stop_passes(self):
        self.assertPasses("I haven't looked into it.", stop_hook_active=True)

    def test_only_the_final_answer_counts(self):
        self.assertPasses("The token expired.", middle=[text("assistant", "I haven't checked yet.", self.start)])

    def test_payload_answer_wins_over_transcript(self):
        self.assertBlocks("Fine.", last_assistant_message="I haven't looked into it.")

    def test_own_phrases_replace_the_shipped_ones(self):
        own = {"patterns": [r"\bno lo he mirado\b"]}
        self.assertBlocks("Falló, no lo he mirado.", config=own)
        self.assertPasses("I haven't looked into it.", config=own)

    def test_switched_off(self):
        self.assertPasses("I haven't looked into it.", config={"enabled": False})
        self.assertPasses("I haven't looked into it.", config={"patterns": []})

    def test_broken_config_warns_and_passes(self):
        for path in (self.write(self.tmp, "bad.json", "{"), self.write(self.tmp, "empty.json", "{}"),
                     self.tmp + "/none.json"):
            with self.subTest(path):
                out = self.run_hook("I haven't looked into it.", config_path=path)
                self.assertEqual(list(out), ["systemMessage"])
        for patterns in (["("], "a string, not a list"):
            self.assertIn("systemMessage", self.run_hook("x", config={"patterns": patterns}))

    def test_odd_input_does_not_switch_the_hook_off(self):
        path = os.path.join(self.tmp, "odd.jsonl")
        with open(path, "wb") as f:
            f.write(b'[]\nnull\n{"type": "user", "message": null}\n{"type": "user", "message": "hi"}\n\xff\xfe\n{"type": "assis')
        self.assertBlocks("x", transcript_path=path, last_assistant_message="I haven't looked into it.")
        for raw in ("[]", "null", "{"):
            r = subprocess.run([sys.executable, os.path.join(HOOKS, self.hook)], input=raw,
                               capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
