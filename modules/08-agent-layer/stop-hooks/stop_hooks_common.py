"""Shared parts of the two Stop hooks: config, transcript, output. Standard library only."""
import json
import os
import re
import sys
from datetime import datetime

CONFIG = os.environ.get("STOP_HOOKS_CONFIG") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "stop-hooks.json")


def run(section, check):
    """Read the Stop payload, call check(data, config) and block the stop if it returns a reason.

    The second stop in a row (stop_hook_active) always passes, so a hook can cost one extra
    turn and never a loop. A broken config must not trap the session either: the stop passes,
    and the user sees a warning instead of a guard that died silently.
    """
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    if not isinstance(data, dict) or data.get("stop_hook_active"):
        return 0
    try:
        with open(CONFIG, encoding="utf-8") as f:
            config = json.load(f)[section]
        reason = check(data, config) if config.get("enabled", True) else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, re.error) as e:
        print(json.dumps({"systemMessage": "stop hook %s did not run: %s: %s (config: %s)"
                                           % (section, type(e).__name__, e, CONFIG)}))
        return 0
    if reason:
        print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
    return 0


def any_of(config, key):
    """The config list as one regular expression, or None when it is empty."""
    items = config[key]
    if not isinstance(items, list):
        raise TypeError("%s must be a list" % key)
    return "|".join("(?:%s)" % i for i in items) or None


def parse_ts(ts):
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def user_text(entry):
    """Text of a message that opens a turn, or None for tool results and machine messages."""
    if entry.get("type") != "user":
        return None
    content = (entry.get("message") or {}).get("content")
    if not isinstance(content, str):
        content = next((c.get("text") or "" for c in content or []
                        if isinstance(c, dict) and c.get("type") == "text"), None)
    if content is None or "<cross-session-message" in content[:300]:
        return content  # another session's request opens a turn, though it is marked isMeta
    # A reminder or a finished background task continues the turn, it does not open a new one.
    return None if entry.get("isMeta") or content.lstrip().startswith("<task-notification>") else content


def read_turn(data):
    """(final answer text, turn start epoch or None, inputs of the turn's tool calls)."""
    texts, start, inputs = [], None, []
    try:
        with open(data["transcript_path"], encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict) or not isinstance(entry.get("message") or {}, dict):
                    continue
                if user_text(entry) is not None:
                    texts, start, inputs = [], parse_ts(entry.get("timestamp")), []
                elif entry.get("type") == "assistant":
                    for c in (entry.get("message") or {}).get("content") or []:
                        if isinstance(c, dict) and c.get("type") == "text":
                            texts.append(c.get("text") or "")
                        elif isinstance(c, dict) and c.get("type") == "tool_use":
                            inputs.append(c.get("input"))
    except (OSError, KeyError, TypeError):
        pass
    final = data.get("last_assistant_message")
    if not isinstance(final, str) or not final:
        # Only the last text block is the answer; earlier ones are progress notes.
        final = texts[-1] if texts else ""
    return final, start, inputs


QUOTED_RX = re.compile(r"`[^`\n]*`|«[^»]*»|\"[^\"\n]*\"|“[^”\n]*”")


def visible_lines(text):
    """Lines of the answer outside fenced code and blockquotes."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    return [line for line in text.splitlines() if not line.lstrip().startswith(">")]


def strip_quoted(text):
    """Inline code and quotations become a placeholder word: quoting a phrase is not saying it."""
    return QUOTED_RX.sub(" _ ", text)
