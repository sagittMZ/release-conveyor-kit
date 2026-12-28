#!/bin/bash
# Tests of check-acceptance.sh. No network, no model, temporary files only.
set -euo pipefail
SUT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/check-acceptance.sh"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
OK=0; BAD=0
# the settings of whoever runs this must not decide the result
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1

# want <name> <exit code> <text the output must contain, or -> <args...>
want() {
  local name="$1" code="$2" text="$3" out rc=0; shift 3
  out="$(cd "$T" && bash "$SUT" "$@" 2>&1)" || rc=$?
  if [ "$rc" -eq "$code" ] && { [ "$text" = "-" ] || grep -qF -- "$text" <<< "$out"; }; then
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

# a criterion a reader sees must not be invisible here
file c1.md <<'X'
## AC-1 [waived] One
- check: a
- waived: "skip it" 2027-01-02
## AC-2 [fail] Two <!-- blocked -->
- check: b
X
want "a comment behind a heading" 1 "first open: AC-2" c1.md
for p in ' ' '   ' '> ' '* ' '- '; do
  printf '# A\nBase: 1234abc\nAgreed: x\n## AC-1 [waived] One\n- check: a\n- waived: "skip it"\n%s## AC-2 [fail] Two\n- check: b\n' "$p" > "$T/c2.md"
  want "a heading behind '$p'" 2 "has to start the line" c2.md
done
n=0
for l in 'AC-2 [fail] Two\n-----------' '**AC-2 [fail] Two**' '| AC-2 | [fail] | Two |' 'and AC-2 is [fail]'; do
  n=$((n+1)); printf "# A\nBase: 1234abc\nAgreed: x\n## AC-1 [waived] One\n- check: a\n- waived: \"skip it\"\n\n$l\n- check: b\n" > "$T/c5.md"
  want "a criterion that is no heading, $n" 2 "has to be a heading" c5.md
done
file c3.md <<'X'
## AC-1 [fail] One
- check: grep -q "<!-- x -->" page.html
X
want "a comment inside a check is part of it" 1 "0 pass, 1 fail" c3.md
file c4.md <<'X'
```text
~~~
```
## AC-1 [fail] One
- check: a
X
want "another fence mark inside a fence" 1 "0 pass, 1 fail" c4.md
want "a waiver is shown with its words" 0 'waived: "ship it without offline"' done.md
{ cat "$T/open.md"; echo; head -c 300000 /dev/zero | tr '\0' 'x'; } > "$T/big.md"
want "a large file" 1 "first open: AC-2" big.md

# a second line of a criterion or a field would be dropped, and could be changed
# later without --wording noticing
file wrap1.md <<'X'
## AC-1 [fail] A person can refund only their own charge, and never more in
total than was charged
- check: a
X
want "a wrapped criterion" 2 "line 7: continues the line above it" wrap1.md
file wrap2.md <<'X'
## AC-1 [fail] One

- check: node --test test/refund.test.js
  --test-name-pattern "own charge"
- evidence: none
X
want "a wrapped check" 2 "line 9: continues the line above it" wrap2.md
file wrap3.md <<'X'
## AC-1 [fail] One
- check: run this
```
npm test
```
X
want "a check continued in a fenced block" 2 "line 8: continues the line above it" wrap3.md
file wrap4.md <<'X'
## AC-1 [fail] One

A paragraph of its own is a remark.

- check: a
- note: so is another list item
- evidence: none

And so is this.
X
want "remarks are not continuations" 1 "0 pass, 1 fail" wrap4.md

# the format shown in /impl-plan is the one this script reads; a rolled-out copy
# has no such path, and there is nothing to compare there
CMD="$(dirname "$SUT")/../commands/impl-plan.md"
if [ -f "$CMD" ]; then
  sed -n '/^    # Acceptance:/,/^[^ ]/p' "$CMD" | sed -n 's/^    //p; /^$/p' > "$T/shown.md"
  want "the format in /impl-plan with its placeholders" 2 "has no text" shown.md
  sed -i.bak -e 's/<the current commit>/1234abc/' -e 's/^- check: <.*>/- check: npm test/' -e 's/<device.*>/iPhone, tap the push/' -e 's/\[fail\] <.*>/[fail] Something/' "$T/shown.md"
  want "the format in /impl-plan, filled in" 1 "0 pass, 2 fail" shown.md
fi

# --brief leaves the author's claims out
file brief.md <<'X'
## AC-1 [pass] Command
- check: npm test
- evidence: exit 0 on 1234abc, all wonderful
## AC-2 [pass] Manual
- check: manual - iPhone
- evidence: 2027-01-02, build 15
## AC-3 [waived] Offline
- check: x
- waived: "no"
X
want "brief keeps the evidence of a manual check" 0 "evidence: 2027-01-02, build 15" --brief brief.md
want "brief keeps the base" 0 "Base: 1234abc" --brief brief.md
brief="$(bash "$SUT" --brief "$T/brief.md")"
case "$brief" in *wonderful*|*AC-3*|*'[pass]'*) BAD=$((BAD+1)); echo "FAIL brief leaks: $brief" ;; *) OK=$((OK+1)) ;; esac
want "brief of nothing" 2 "one existing file" --brief

# wording against the first committed version
g() { git -C "$T" -c user.name=t -c user.email=t@example.com -c commit.gpgsign=false "$@"; }
g init -q
fresh() { # fresh <name>: an agreed file, all fail, committed
  file "$1" <<'X'
## AC-1 [fail] An invited adult sees the group
- check: npm test -- invites
- evidence: none

## AC-2 [fail] The push opens the task
- check: manual - iPhone, tap the push
- evidence: none
X
}
fresh w.md
want "never committed" 1 "wording not compared" --wording w.md
g add w.md; g commit -qm one
want "unchanged wording" 1 "wording compared with" --wording w.md
sed -i.bak 's/The push opens the task/The push arrives/' "$T/w.md"; g commit -qam two
want "a weakened criterion" 2 "AC-2 was reworded since" --wording w.md
want "and the old text is shown" 2 "was: The push opens the task" --wording w.md
want "without the flag it is not compared" 1 - w.md
g mv w.md moved.md; g commit -qm rename
want "a rename does not hide it" 2 "AC-2 was reworded since" --wording moved.md
g mv moved.md w.md; g commit -qm back
printf -- '- amended: "arriving is enough" 2027-01-02\n' >> "$T/w.md"
want "reworded on the user's word" 1 "on the user's word" --wording w.md
sed -i.bak '/AC-2/,$d' "$T/w.md"
want "a deleted criterion" 2 "AC-2 was agreed in" --wording w.md
fresh w.md; sed -i.bak 's/^- check: npm test -- invites/- check: true/' "$T/w.md"
want "a weakened check" 2 "AC-1 was reworded since" --wording w.md
fresh w.md; sed -i.bak 's/^Base: .*/Base: fedcba9/' "$T/w.md"
want "a moved base" 2 'the Base line was "1234abc"' --wording w.md
sha="$(g rev-parse --short=9 HEAD)"
file late.md <<X
## AC-1 [pass] Written after the work
- check: npm test
- evidence: exit 0 on $sha
X
g add late.md; g commit -qm late
want "a file that never started failed" 2 "already [pass] in the first committed version" --wording late.md
want "evidence with a commit of this repository" 0 "1 pass" late.md
sed -i.bak "s/on $sha/on 20261227/" "$T/late.md"
want "a date is not a commit" 2 "one that exists here" late.md
sed -i.bak "s/on 20261227/, the facade is defaced/" "$T/late.md"
want "neither is a word" 2 "one that exists here" late.md
# made from a template that is committed in the same project
mkdir -p "$T/tools" "$T/plans"; cp "$(dirname "$SUT")/acceptance.template.md" "$T/tools/"; g add tools; g commit -qm template
sed -e 's/^Base: .*/Base: 1234abc/' -e 's/^Agreed: .*/Agreed: 2027-01-01, x/' -e 's/<a command that.*>/npm test/' -e 's/<device.*>/iPhone/' -e 's/\[fail\] <.*>/[fail] Something/' "$T/tools/acceptance.template.md" > "$T/plans/new task.md"
g add plans; g commit -qm "from the template"
want "a file made from a committed template" 1 "plans/new task.md" --wording "plans/new task.md"
sed -i.bak 's/^- check: npm test/- check: true/' "$T/plans/new task.md"; rm "$T/plans/new task.md.bak"; g mv "plans/new task.md" plans/other.md; g add plans; g commit -qm "rename and weaken"
want "a rename together with a weakened check" 2 "AC-1 was reworded since" --wording plans/other.md

git clone -q --depth 1 "file://$T" "$T/shallow" 2>/dev/null
want "a shallow clone" 1 "shallow clone, wording not compared" --wording shallow/w.md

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
gs tag t1; is "a tag" "$(differs)" yes; gs tag -d t1 >/dev/null
gs update-ref refs/remotes/origin/pushed HEAD; is "a push" "$(differs)" yes; gs update-ref -d refs/remotes/origin/pushed
gs branch same; before2="$before"; before="$(state)"; gs checkout -q same; is "another branch on the same commit" "$(differs)" yes
gs checkout -q --detach; is "a detached head" "$(differs)" yes; gs checkout -q -; gs checkout -q same; gs checkout -q "$(gs for-each-ref --format='%(refname:short)' refs/heads | grep -v same)"; gs branch -q -D same; before="$before2"
git -C "$S" config user.nick x; is "local config" "$(differs)" yes; git -C "$S" config --unset user.nick; git -C "$S" config --remove-section user 2>/dev/null || true
mkdir -p "$S/.git/hooks"; echo x > "$S/.git/hooks/post-commit"; is "a hook" "$(differs)" yes; rm "$S/.git/hooks/post-commit"
is "everything put back again" "$(differs)" no
gs commit -q --allow-empty -m two; is "a commit" "$(differs)" yes

echo "$OK passed, $BAD failed"; [ "$BAD" -eq 0 ]
