# Stop hooks - an answer is checked before the turn ends

Two optional Claude Code Stop hooks for the sessions that work in a project.
Both read the final answer of a turn, both can send it back once, neither calls
a model. They are the everyday counterpart of architecture record 17: done is
proven, not declared.

| Hook | Sends the answer back when |
|---|---|
| `stop-unverified-cause.py` | it says "I haven't looked into it" or "I can take a look" instead of naming the cause and where it was checked |
| `stop-claimed-state.py` | it says a file was created or a commit was made, and that file is missing or empty, or that commit does not exist |

An honest "not verified: there is no device here" passes. So does a phrase in
quotation marks, backticks, a code block or a blockquote.

## Files

| File | What |
|---|---|
| `stop-unverified-cause.py`, `stop-claimed-state.py` | the hooks |
| `stop_hooks_common.py` | shared code; both hooks need it next to them |
| `stop-hooks.json` | phrases and switches |
| `tests/` | two independent test files, run them in parallel if you like |

Requirements: Python 3.8+ (no packages) and git. Linux; macOS should work and
has not been tried; Windows is not supported.

## Turn on

1. Copy the four files from the first three rows to
   `tools/prompt-kit/stop-hooks/` in the project.
2. Merge this into the project's `.claude/settings.json`, keeping the hooks
   that are already there. Either hook works without the other.

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR/tools/prompt-kit/stop-hooks/stop-unverified-cause.py\"",
            "timeout": 10
          },
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR/tools/prompt-kit/stop-hooks/stop-claimed-state.py\"",
            "timeout": 15
          }
        ]
      }
    ]
  }
}
```

## Turn off

Set `"enabled": false` in that hook's section of `stop-hooks.json`, or remove
its entry from `.claude/settings.json`. Nothing else is left behind.

## Settings

`stop-hooks.json` next to the hooks, or the file named in the
`STOP_HOOKS_CONFIG` environment variable. Every list holds Python regular
expressions, matched without regard to case. The shipped lists are English. If
your agent answers in another language, add its phrases to the same lists.

| Key | Meaning |
|---|---|
| `unverified_cause.patterns` | phrases that send the answer back |
| `claimed_state.done_words` | words that turn a line into a claim |
| `claimed_state.negations` | what, right before such a word, cancels the claim ("not", "will be") |
| `claimed_state.commit_words` | a hash is checked only on a line with one of these |
| `claimed_state.min_bytes` | a smaller file counts as empty |
| `claimed_state.check_touched` | also require that the file changed during this turn; off, see below |
| `claimed_state.log` | a path for a JSON Lines log of every checked answer; `null` writes nothing. The log holds session ids and paths, so keep it out of git |

A missing or broken config does not trap the session: the stop passes and the
user sees a warning.

## Limits

- One extra turn at most. The second stop in a row always passes, so an answer
  that is still wrong after the reminder gets through. This is a reminder, not
  a gate; CI is the gate.
- Only paths and hashes in backticks are read. A bare file name without a
  directory is skipped.
- A file that exists only on another branch, or a commit that exists only on
  the remote, is reported as missing. The agent then has to say so.
- Every backticked path on a line with a completion word is checked. A file the
  same line calls deleted, renamed or still to come is reported as missing, and
  so is a sentence about what the code does ("logs are saved to
  `logs/app.log`"). Put such a path on its own line.
- A list of paths under a line such as "Created:" is not checked: the
  completion word has to be on the same line as the path.
- A token with a slash and an ending like a file extension is taken for a path,
  for example the module name `gopkg.in/yaml.v3`; so is a site route that
  starts like a real directory, for example `/home/feed`.
- Digits alone are not taken for a commit, and an ending that starts with a
  digit (`logs/app.log.1`) is not taken for a file. Any other string of 7 to 40
  hexadecimal characters on a line with "commit" is taken for a commit.
- The phrase list is short on purpose. "I'm not sure why" or "this needs
  further investigation" passes; add it if your agent hides behind it.
- It proves that a file is there, not that its content is right.
- `stop-claimed-state.py` looks for short paths by walking the repository, the
  scratchpad and the repositories the turn worked in. It only reads. On
  ordinary repositories that is a fraction of a second. In a very large tree,
  or in a huge directory outside git, it can reach the timeout above; the stop
  then passes unchecked. The home and temp directories are never walked; in a
  session started right there, a short path that is not found is not reported.

## Origin

Added by the kit, no donor. **Proven in part.** Both hooks come from versions
that ran on the owner's machine from October 2026, with phrase lists in another
language; on 24 December 2026 this packaged version went into use there. What
the transcripts and the log showed, counted on 24 December 2026:

- `stop-unverified-cause`: 68 blocks between 23 November and 24 December 2026,
  in the transcripts that survive. After 53 of them the agent went back to its
  tools before it answered again; after 15 it only reworded. Whether each block
  was justified was not judged: going back to the tools shows that the reminder
  was acted on, not that it was needed.
- `stop-claimed-state`, 22 October to 24 December 2026: 310 answers with a
  claim, 32 blocked. 19 of the 32 were blocked only because the file had not
  changed in this turn. The transcripts of 14 of those survive. After 13 the
  agent edited nothing: usually the file came from an earlier turn or a
  background agent. After 1 it went on to write a different file. That is why
  `check_touched` is off here.
- The other 13 named a file or a commit that was not found. **None of them is a
  confirmed catch.** The transcripts of 12 are gone. In the remaining one the
  answer said the report would be built later: nothing false was claimed, and
  the hook misread the line. An earlier version of this section counted that
  case as right.

So there is no evidence yet from real work that `stop-claimed-state` catches
false claims. The tests and the session described below show only that it can.

**Not verified:** this packaged version in live sessions beyond its first ten
hours there (5 blocks by `stop-unverified-cause`, none by
`stop-claimed-state`), the English phrase lists on real answers, and a rollout
into a target project.
What has run: the tests in `tests/`, and a replay of 1316 real answers in which
the packaged `stop-unverified-cause` with the original phrase list agreed with
the earlier version every time; and one headless session in a throwaway project
wired as above, where a false "I created" came back once and the corrected
answer passed.
