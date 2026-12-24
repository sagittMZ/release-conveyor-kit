#!/usr/bin/env python3
"""Stop hook: do not end a turn on "did not look into it".

A failure is reported with its cause and the place where the cause was checked. "I haven't
looked into why, happy to take a look" is not a report: the agent could have looked. If the
final answer contains such a phrase, the stop is blocked once and the reason goes back to the
model. Phrases live in stop-hooks.json. Text in code, quotation marks and blockquotes is
ignored, so an answer that discusses the phrase passes. No model calls.
"""
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the project tree
import stop_hooks_common as common  # noqa: E402

REASON = (
    'The answer says "%s". A failure, and any side finding, is reported with its cause and where '
    "the cause was checked: it is X, verified in Y. Check the cause first, then rewrite the answer. "
    "If it cannot be established, list what was checked, what is ruled out, and what you decided. "
    "If the phrase itself is the subject (a quotation, a discussion of this rule), put it in "
    "quotation marks or backticks.")


def check(data, config):
    phrases = common.any_of(config, "patterns")
    if not phrases:
        return None
    text = common.strip_quoted("\n".join(common.visible_lines(common.read_turn(data)[0])))
    m = re.search(phrases, text, re.IGNORECASE)
    return REASON % " ".join(m.group(0).split()).lstrip(".,;:!?()-* ") if m else None


if __name__ == "__main__":
    sys.exit(common.run("unverified_cause", check))
