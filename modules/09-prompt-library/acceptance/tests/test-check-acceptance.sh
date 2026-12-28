#!/bin/bash
# Tests of check-acceptance.sh. No network, no model, temporary files only.
set -euo pipefail
SUT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/check-acceptance.sh"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
OK=0; BAD=0

# want <name> <exit code> <text the output must contain, or -> <args...>
want() {
  local name="$1" code="$2" text="$3" out rc=0; shift 3
  out="$(cd "$T" && bash "$SUT" "$@" 2>&1)" || rc=$?
  if [ "$rc" -eq "$code" ] && { [ "$text" = "-" ] || printf '%s' "$out" | grep -qF -- "$text"; }; then
    OK=$((OK+1))
  else
    BAD=$((BAD+1)); printf 'FAIL %s: exit %s, wanted %s and "%s"\n%s\n' "$name" "$rc" "$code" "$text" "$out"
  fi
}
file() { # file <name>; the criteria come on stdin
  { printf '# Acceptance: x\n\nBase: 1234abc\nAgreed: 2027-01-01, the owner\n\n'; cat; } > "$T/$1"
}

file open.md <<'X'
### AC-1 [pass] An invited adult sees the group
- check: npm test -- invites
- evidence: exit 0 on 1234abc

### AC-2 [fail] The push opens the task
- check: manual - iPhone, tap the push
- evidence: none
X
want "an open criterion" 1 "first open: AC-2" open.md

file done.md <<'X'
### AC-1 [pass] Command
- check: npm test
- evidence: `npm test`, exit code 0, commit 1234abcdef
### AC-2 [pass] Manual
- check: manual - iPhone
- evidence: 2027-01-02 14:10, iPhone 11, build 15, shots/push.png
### AC-3 [waived] Offline
- check: npm test -- offline
- waived: "ship it without offline" 2027-01-02
X
want "everything closed" 0 "2 pass, 0 fail, 1 waived" done.md

file noev.md <<'X'
### AC-1 [pass] Command
- check: npm test
- evidence: none
X
want "pass with no evidence" 2 "AC-1 is pass with no evidence" noev.md
file noev2.md <<'X'
### AC-1 [pass] Command
- check: npm test
X
want "pass with the evidence line missing" 2 "AC-1 is pass with no evidence" noev2.md
file words.md <<'X'
### AC-1 [pass] Command
- check: npm test
- evidence: looks good to me
X
want "words are not evidence" 2 "needs its exit code" words.md
file red.md <<'X'
### AC-1 [pass] Command
- check: npm test
- evidence: exit 1 on 1234abc
X
want "a red run is not evidence" 2 "it has to be 0" red.md
file nocommit.md <<'X'
### AC-1 [pass] Command
- check: npm test
- evidence: exit 0
X
want "a run on no commit" 2 "needs the commit" nocommit.md
file undated.md <<'X'
### AC-1 [pass] Manual
- check: manual - iPhone
- evidence: checked, works
X
want "a manual check with no date" 2 "needs its date" undated.md
file waived.md <<'X'
### AC-1 [waived] Offline
- check: npm test
- waived: no time
X
want "a waiver with no quote" 2 "without the user's words" waived.md
file quotes.md <<'X'
### AC-1 [waived] Offline
- check: npm test
- waived: «без офлайна» 2027-01-02
X
want "a waiver quoted in other quotation marks" 0 "1 waived" quotes.md
file state.md <<'X'
### AC-1 [done] Command
- check: npm test
X
want "an unknown state" 2 "unknown state [done]" state.md
file nocheck.md <<'X'
### AC-1 [fail] Command
- evidence: none
X
want "a criterion with no check" 2 "AC-1 has no check" nocheck.md
file twice.md <<'X'
### AC-1 [fail] One
- check: a
### AC-1 [fail] Two
- check: b
X
want "one number used twice" 2 "AC-1 is used twice" twice.md
file heading.md <<'X'
### AC-1 One
- check: a
X
want "a heading with no state" 2 "not a criterion heading" heading.md
file none.md <<'X'
Some text.
X
want "a file with no criteria" 2 "no criteria" none.md
: > "$T/empty.md"
want "an empty file" 2 "no criteria" empty.md
want "a missing file" 2 "no such file" absent.md
want "an unknown flag" 2 "unknown flag" --nope
file fenced.md <<'X'
```markdown
### AC-9 [pass] An example inside a fence
```
<!-- ### AC-8 [pass] and one inside a comment -->
### AC-1 [fail] Real
- check: a
X
want "examples in fences and comments do not count" 1 "0 pass, 1 fail" fenced.md
sed 's/$/\r/' "$T/done.md" > "$T/crlf.md"
want "windows line ends" 0 "2 pass, 0 fail, 1 waived" crlf.md
printf '# A\r\nBase: 1234abc\r\nAgreed: x\r\n## AC-1 [fail] One\r\n- check: none\r\n' > "$T/crlf2.md"
want "an empty check behind windows line ends" 2 "AC-1 has no check" crlf2.md
file levels.md <<'X'
## AC-1 [fail] Second level heading

- check: a

## Notes

Free text.
X
want "second level headings and other sections" 1 "0 pass, 1 fail" levels.md
file typo.md <<'X'
## AC-1 [fail] One
- check: a
## Criterion 2 [fail] Lost
- check: b
X
want "a criterion that would drop out of the count" 2 "not a criterion heading: ## Criterion 2" typo.md
want "the worst file wins" 2 "first open: AC-2" done.md open.md noev.md
want "the template is not a filled file" 2 "Base" "$(dirname "$SUT")/acceptance.template.md"
want "no acceptance directory" 3 "no acceptance files"
mkdir -p "$T/docs/acceptance"; cp "$T/open.md" "$T/docs/acceptance/"
want "the default directory" 1 "first open: AC-2"

# wording against the first committed version
g() { git -C "$T" -c user.name=t -c user.email=t@example.com -c commit.gpgsign=false "$@"; }
g init -q; cp "$T/open.md" "$T/w.md"
want "never committed" 1 "wording not compared" --wording w.md
g add w.md; g commit -qm one
want "unchanged wording" 1 "first open: AC-2" --wording w.md
sed -i.bak 's/The push opens the task/The push arrives/' "$T/w.md"; g commit -qam two
want "a weakened criterion" 2 "AC-2 was reworded since" --wording w.md
want "and the old text is shown" 2 "was: The push opens the task" --wording w.md
want "without the flag it is not compared" 1 - w.md
printf -- '- amended: "arriving is enough" 2027-01-02\n' >> "$T/w.md"
want "reworded on the user's word" 1 "on the user's word" --wording w.md
sed -i.bak '/AC-2/,$d' "$T/w.md"
want "a deleted criterion" 2 "AC-2 was agreed in" --wording w.md
cp "$T/open.md" "$T/w.md"; sed -i.bak 's/^- check: npm test -- invites/- check: true/' "$T/w.md"
want "a weakened check" 2 "AC-1 was reworded since" --wording w.md

# --state: the same twice, different after any kind of write
S="$(mktemp -d)"; trap 'rm -rf "$T" "$S"' EXIT
gs() { git -C "$S" -c user.name=t -c user.email=t@example.com -c commit.gpgsign=false "$@"; }
state() { (cd "$S" && bash "$SUT" --state a.md 2>&1) || true; }
gs init -q; printf 'a.md\nbuild/\n' > "$S/.gitignore"; echo x > "$S/code"; cp "$T/open.md" "$S/a.md"
gs add .gitignore code; gs commit -qm one
is() { if [ "$2" = "$3" ]; then OK=$((OK+1)); else BAD=$((BAD+1)); echo "FAIL $1: $2, wanted $3"; fi; }
differs() { if [ "$(state)" != "$before" ]; then echo yes; else echo no; fi; }
before="$(state)"
is "nothing happened" "$(differs)" no
is "a clean tree is exit 0" "$(cd "$S" && bash "$SUT" --state a.md >/dev/null 2>&1; echo $?)" 0
mkdir "$S/build"; echo x > "$S/build/out"; is "ignored build output" "$(differs)" no
echo y >> "$S/code"; is "an edited file" "$(differs)" yes
is "a dirty tree is exit 1" "$(cd "$S" && bash "$SUT" --state a.md >/dev/null 2>&1; echo $?)" 1
gs checkout -q code; echo n > "$S/new"; is "a new file" "$(differs)" yes; rm "$S/new"
echo >> "$S/a.md"; is "the acceptance file outside git" "$(differs)" yes; cp "$T/open.md" "$S/a.md"
is "everything put back" "$(differs)" no
gs branch other; is "a new branch" "$(differs)" yes; gs branch -q -D other
echo y >> "$S/code"; gs stash -q; is "a stash" "$(differs)" yes; gs stash drop -q
gs commit -q --allow-empty -m two; is "a commit" "$(differs)" yes

echo "$OK passed, $BAD failed"; [ "$BAD" -eq 0 ]
