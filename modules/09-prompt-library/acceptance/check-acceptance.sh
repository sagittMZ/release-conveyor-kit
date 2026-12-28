#!/bin/bash
# check-acceptance.sh - is this task done, going by its acceptance file?
#
# Reads the file and nothing else: no model, no network, no command from the
# file is run. It answers whether the file CLAIMS completion consistently.
# Whether the claims are true is the job of /evaluate.
#
# Usage:
#   check-acceptance.sh [--wording] [FILE...]
#   check-acceptance.sh --brief FILE
#   check-acceptance.sh --state [FILE...]
#     FILE        acceptance files; default: every *.md in
#                 ${ACCEPTANCE_DIR:-docs/acceptance} of the project
#     --wording   also compare the criteria and the Base line with the first
#                 committed version of the file, traced through renames. A
#                 reworded or removed criterion with no "amended:" line counts
#                 as invalid, and so does a first version that was not all fail:
#                 it was written after the work. When there is nothing to
#                 compare with, a note says so
#     --brief     print the criteria for an evaluator: no states and no evidence
#                 of commands, because those are the author's account
#     --state     print what an evaluation must not change: HEAD, refs, stash,
#                 worktrees, local config, hooks, index, working tree and the
#                 files themselves. Run it before and after and compare. Exit 1
#                 when something is uncommitted. Files git ignores are not
#                 covered, except FILE.
#
# Exit codes (the worst file wins):
#   0  every criterion is pass or waived
#   1  at least one criterion is still fail
#   2  the file is invalid: broken format, a pass with no evidence, a waiver
#      with no quote, wording changed without a word from the user
#   3  nothing to check: no acceptance file found
set -euo pipefail

usage() { sed -n '2,/^set -euo/p' "$0" | sed -n 's/^# \{0,1\}//p'; }

WORDING=0; STATE=0; BRIEF=0; FILES=()
while [ $# -gt 0 ]; do
  case "$1" in
    --wording) WORDING=1; shift ;;
    --state) STATE=1; shift ;;
    --brief) BRIEF=1; shift ;;
    -h|--help) usage; exit 0 ;;
    --) shift; FILES+=("$@"); break ;;
    -*) echo "unknown flag: $1" >&2; exit 2 ;;
    *) FILES+=("$1"); shift ;;
  esac
done

if [ "${#FILES[@]}" -eq 0 ] && [ "$BRIEF" -eq 0 ]; then
  ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
  DIR="${ACCEPTANCE_DIR:-$ROOT/docs/acceptance}"
  for f in "$DIR"/*.md; do [ -f "$f" ] && FILES+=("$f"); done
  if [ "${#FILES[@]}" -eq 0 ]; then echo "no acceptance files in $DIR"; exit 3; fi
fi

if [ "$STATE" -eq 1 ]; then
  git rev-parse -q --verify HEAD >/dev/null || { echo "no commit to evaluate" >&2; exit 2; }
  dirty="$(git status --porcelain --untracked-files=all)"
  echo "head      $(git rev-parse HEAD)"
  echo "on        $(git symbolic-ref -q HEAD || echo detached)"
  for r in heads remotes tags; do
    printf '%-9s %s\n' "$r" "$(git for-each-ref "refs/$r" | git hash-object --stdin)"
  done
  echo "all refs  $(git for-each-ref | git hash-object --stdin)"
  echo "stash     $(git stash list --format=%H | git hash-object --stdin)"
  echo "worktrees $(git worktree list --porcelain | sed -n 's/^worktree //p' | git hash-object --stdin)"
  echo "config    $(git config --local --list | git hash-object --stdin)"
  hooks="$(git rev-parse --git-path hooks)"
  echo "hooks     $({ [ ! -d "$hooks" ] || find "$hooks" -type f -exec git hash-object {} + -print; } | git hash-object --stdin)"
  echo "changes   $({ git diff --binary HEAD; git ls-files -o --exclude-standard -z | xargs -0 -r git hash-object --; } | git hash-object --stdin)"
  for f in "${FILES[@]}"; do
    [ -f "$f" ] || { echo "no such file: $f" >&2; exit 2; }
    echo "file      $(git hash-object -- "$f") $f"
  done
  [ -z "$dirty" ] || { echo "uncommitted changes:"; printf '%s\n' "$dirty"; exit 1; }
  exit 0
fi

# One line per criterion: id, state, title, check, evidence, waived, amended,
# separated by \037 (a tab would let read swallow the empty fields).
# Fenced blocks and HTML comments are skipped; a comment is cut out of its line,
# not the line with it. "!" lines are format errors: a criterion a reader sees and
# this parser would not must never pass in silence.
parse() {
  tr -d '\r' < "$1" | awk '
    function flush() {
      if (id != "") printf "%s\037%s\037%s\037%s\037%s\037%s\037%s\n", id, st, title, chk, ev, wv, am
      id = st = title = chk = ev = wv = am = ""
    }
    function rest(s) { sub(/^- [a-z]+:[ \t]*/, "", s); sub(/[ \t]+$/, "", s); return s }
    function wrapped() {
      print "!line " NR ": continues the line above it; a criterion and each field take one line: " $0
      last = ""
    }
    comment { if ($0 ~ /-->/) comment = 0; last = ""; next }
    /^ ? ? ?(```|~~~)/ {
      if (fence == "" && last != "") wrapped()
      mark = $0; sub(/^ */, "", mark); mark = substr(mark, 1, 3)
      if (fence == "") fence = mark; else if (fence == mark) fence = ""
      next
    }
    fence != "" { next }
    /<!--/ && !/^- (check|evidence):/ {
      while (match($0, /<!--/)) {
        head = substr($0, 1, RSTART - 1); tail = substr($0, RSTART + 4)
        if (match(tail, /-->/)) $0 = head substr(tail, RSTART + 3)
        else { $0 = head; comment = 1 }
      }
      sub(/[ \t]+$/, "")
    }
    /^[ \t>*+-]+#+ *[Aa][Cc][-0-9 ]/ || /^[ \t>*+-]+#+.*\[(fail|pass|waived)\]/ {
      print "!line " NR ": a criterion heading has to start the line: " $0; next
    }
    # bold, underlined with dashes, a table row, prose: whatever carries a number
    # and a state and is neither a heading below nor a field is not counted
    !/^#/ && !/^- (check|evidence|waived|amended):/ && /[Aa][Cc]-?[0-9]+.*\[(fail|pass|waived)\]/ {
      print "!line " NR ": a criterion has to be a heading: " $0; next
    }
    /^#/ {
      flush(); last = ""
      if ($0 !~ /^###? AC-[0-9]+ \[[^]]*\] *[^ ]/) {
        # any other heading only ends the criterion above it, unless it was
        # meant to be one and would silently drop out of the count
        if ($0 ~ /^#+ *[Aa][Cc][-0-9 ]/ || $0 ~ /\[(fail|pass|waived)\]/)
          print "!line " NR ": not a criterion heading: " $0
        next
      }
      id = $2
      st = $0; sub(/^###? AC-[0-9]+ \[/, "", st); sub(/\].*$/, "", st)
      title = $0; sub(/^###? AC-[0-9]+ \[[^]]*\][ \t]*/, "", title); sub(/[ \t]+$/, "", title)
      last = "head"
      next
    }
    /^- (check|evidence|waived|amended):/ {
      if (id == "") { print "!line " NR ": belongs to no criterion: " $0; next }
      if ($0 ~ /^- check:/) chk = rest($0)
      else if ($0 ~ /^- evidence:/) ev = rest($0)
      else if ($0 ~ /^- waived:/) wv = rest($0)
      else am = rest($0)
      last = "field"
      next
    }
    /^[ \t]*$/ { last = ""; next }
    # another list item is its own line to a reader; anything else right under a
    # criterion or a field reads as its continuation, and would be dropped here
    last != "" { if ($0 ~ /^[-*+] /) last = ""; else wrapped() }
    END {
      flush()
      if (fence != "") print "!a fenced block is never closed"
      if (comment) print "!a comment is never closed"
    }'
}

blank() {  # blank <value> -> 0 when the field says nothing
  local v
  v="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  case "$v" in ''|none|none.|todo|tbd|n/a|-|\?|'<'*'>') return 0 ;; *) return 1 ;; esac
}

quoted() {  # quoted <value> -> 0 when it carries somebody's words in quotes
  grep -qE '"[^"]{2,}"|«[^»]{2,}»|“[^”]{2,}”' <<< "$1"
}

US=$'\037'

if [ "$BRIEF" -eq 1 ]; then
  [ "${#FILES[@]}" -eq 1 ] && [ -f "${FILES[0]}" ] || { echo "--brief takes one existing file" >&2; exit 2; }
  tr -d '\r' < "${FILES[0]}" | sed -n '/^Base:/p'
  while IFS="$US" read -r id st title chk ev wv am; do
    case "$id" in ''|!*) continue ;; esac
    if [ "$st" = waived ]; then continue; fi
    printf '\n%s: %s\ncheck: %s\n' "$id" "$title" "$chk"
    if grep -qiE '^manual( |$|-|:)' <<< "$chk"; then printf 'evidence: %s\n' "$ev"; fi
  done <<< "$(parse "${FILES[0]}")"
  exit 0
fi

# known_commit <evidence> <dir> -> 0 when it names a commit of this repository.
# Outside a repository, or in a shallow clone, anything shaped like one will do.
known_commit() {
  local c cands
  cands="$(printf '%s' "$1" | grep -oE '(^|[^0-9a-zA-Z])[0-9a-f]{7,40}([^0-9a-zA-Z]|$)' | grep -oE '[0-9a-f]{7,40}')" || return 1
  if ! git -C "$2" rev-parse -q --verify HEAD >/dev/null 2>&1; then return 0; fi
  if [ "$(git -C "$2" rev-parse --is-shallow-repository)" = true ]; then return 0; fi
  for c in $cands; do
    if git -C "$2" rev-parse -q --verify "$c^{commit}" >/dev/null 2>&1; then return 0; fi
  done
  return 1
}
WORST=0
raise() { if [ "$1" -gt "$WORST" ]; then WORST="$1"; fi; }

check_file() {
  local f="$1" text rows line id st title chk ev wv am bad="" first="" seen=" "
  local pass=0 fail=0 waived=0 total=0
  echo "== $f"
  if [ ! -f "$f" ]; then echo "  INVALID: no such file"; raise 2; return; fi
  text="$(tr -d '\r' < "$f")"; rows="$(parse "$f")"
  note() { echo "  INVALID: $1"; bad=1; }

  grep -qE '^Base: *[0-9a-f]{7,40}( |$)' <<< "$text" || note "no \"Base: <commit>\" line"
  if grep -qE '^Agreed: *(pending)? *$' <<< "$text"; then
    echo "  note: not agreed with the user yet"
  elif ! grep -q '^Agreed:' <<< "$text"; then note "no \"Agreed:\" line"; fi

  while IFS= read -r line; do
    [ -n "$line" ] || continue
    if [ "${line#!}" != "$line" ]; then note "${line#!}"; continue; fi
    IFS="$US" read -r id st title chk ev wv am <<< "$line"
    total=$((total+1))
    case "$seen" in *" $id "*) note "$id is used twice" ;; esac
    seen="$seen$id "
    printf '  %-6s %-7s %s\n' "$id" "$st" "$title"
    if blank "$title"; then note "$id has no text"; fi
    if blank "$chk"; then note "$id has no check"; fi
    case "$st" in
      fail) fail=$((fail+1)); [ -n "$first" ] || first="$id" ;;
      pass)
        pass=$((pass+1))
        if blank "$ev"; then note "$id is pass with no evidence"
        elif grep -qiE '^manual( |$|-|:)' <<< "$chk"; then
          grep -qE '[0-9]{4}-[0-9]{2}-[0-9]{2}' <<< "$ev" \
            || note "$id: evidence of a manual check needs its date"
        else
          grep -qiE 'exit( code)?:? *0([^0-9]|$)' <<< "$ev" \
            || note "$id: evidence of a command needs its exit code, and it has to be 0"
          known_commit "$ev" "$(dirname "$f")" \
            || note "$id: evidence of a command needs the commit it ran on, one that exists here"
        fi ;;
      waived)
        waived=$((waived+1))
        echo "         waived: $wv"
        quoted "$wv" || note "$id is waived without the user's words in quotes" ;;
      *) note "$id has an unknown state [$st]: fail, pass or waived" ;;
    esac
  done <<< "$rows"

  [ "$total" -gt 0 ] || note "no criteria"
  [ "$total" -le 9 ] || echo "  note: $total criteria, more than nine is a sign of two tasks"
  if [ "$WORDING" -eq 1 ]; then check_wording "$f" "$rows"; fi

  echo "  $pass pass, $fail fail, $waived waived${first:+; first open: $first}"
  if [ -n "$bad" ]; then raise 2; elif [ "$fail" -gt 0 ]; then raise 1; fi
}

# Runs inside check_file: note(), bad and text are the caller's.
check_wording() {
  local f="$1" rows="$2" dir base root was log sha path old line id st title chk ev wv am now b0 b1
  dir="$(dirname "$f")"; base="$(basename "$f")"
  if [ "$(git -C "$dir" rev-parse --is-shallow-repository 2>/dev/null)" = true ]; then
    echo "  note: shallow clone, wording not compared"; return
  fi
  # The commit that added the file, under the name it had then. Not --follow: it
  # follows copies too, and a file made from a committed template would be
  # compared with the template. A copy leaves its source in place, a rename does not.
  root="$(git -C "$dir" rev-parse --show-toplevel 2>/dev/null)" || root=""
  path="$(git -C "$dir" rev-parse --show-prefix 2>/dev/null)$base"; sha=""
  while [ -n "$root" ]; do
    log="$(git -C "$root" log --no-renames --diff-filter=A --format=%H -- ":(literal)$path" 2>/dev/null | tail -n 1)" || log=""
    if [ -z "$log" ] || [ "$log" = "$sha" ]; then break; fi
    sha="$log"
    was="$(git -C "$root" -c core.quotePath=false diff-tree -r -M --root --no-commit-id --diff-filter=R --name-status "$sha" | awk -F'\t' -v p="$path" '$3 == p { print $2 }')"
    if [ -z "$was" ]; then break; fi
    path="$was"
  done
  if [ -z "$sha" ]; then echo "  note: the file was never committed, wording not compared"; return; fi
  echo "  wording compared with ${sha:0:7}:$path"
  old="$(mktemp)"
  git -C "$root" show "$sha:$path" > "$old"
  b0="$(tr -d '\r' < "$old" | sed -n 's/^Base: *//p' | sed -n 1p)"; b1="$(sed -n 's/^Base: *//p' <<< "$text" | sed -n 1p)"
  [ "$b0" = "$b1" ] || note "the Base line was \"$b0\" in ${sha:0:7}"
  while IFS= read -r line; do
    [ -n "$line" ] && [ "${line#!}" = "$line" ] || continue
    IFS="$US" read -r id st title chk ev wv am <<< "$line"
    [ "$st" = fail ] || note "$id was already [$st] in the first committed version, so nothing shows it was agreed before the work"
    now="$(awk -F"$US" -v id="$id" '$1 == id && !n++' <<< "$rows")"
    if [ -z "$now" ]; then
      note "$id was agreed in ${sha:0:7} and is gone now; waive it instead of deleting"
      continue
    fi
    local o_title="$title" o_chk="$chk"
    IFS="$US" read -r id st title chk ev wv am <<< "$now"
    if [ "$o_title" != "$title" ] || [ "$o_chk" != "$chk" ]; then
      if quoted "$am"; then echo "  note: $id was reworded on the user's word: $am"
      else
        note "$id was reworded since ${sha:0:7} with no \"amended:\" line"
        echo "      was: $o_title | $o_chk"
      fi
    fi
  done <<< "$(parse "$old")"
  rm -f "$old"
}

for f in "${FILES[@]}"; do check_file "$f"; done
exit "$WORST"
