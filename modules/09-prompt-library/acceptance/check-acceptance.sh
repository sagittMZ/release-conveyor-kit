#!/bin/bash
# check-acceptance.sh - is this task done, going by its acceptance file?
#
# Reads the file and nothing else: no model, no network, no command from the
# file is run. It answers whether the file CLAIMS completion consistently.
# Whether the claims are true is the job of /evaluate.
#
# Usage:
#   check-acceptance.sh [--wording] [FILE...]
#   check-acceptance.sh --state [FILE...]
#     FILE        acceptance files; default: every *.md in
#                 ${ACCEPTANCE_DIR:-docs/acceptance} of the project
#     --wording   also compare every criterion with the first committed version
#                 of the file: a reworded or removed criterion with no
#                 "amended:" line counts as invalid
#     --state     print what an evaluation must not change: HEAD, branches,
#                 stash, index, working tree and the files themselves. Run it
#                 before and after and compare. Exit 1 when something is
#                 uncommitted. Files git ignores are not covered, except FILE.
#
# Exit codes (the worst file wins):
#   0  every criterion is pass or waived
#   1  at least one criterion is still fail
#   2  the file is invalid: broken format, a pass with no evidence, a waiver
#      with no quote, wording changed without a word from the user
#   3  nothing to check: no acceptance file found
set -euo pipefail

usage() { sed -n '2,/^set -euo/p' "$0" | sed -n 's/^# \{0,1\}//p'; }

WORDING=0; STATE=0; FILES=()
while [ $# -gt 0 ]; do
  case "$1" in
    --wording) WORDING=1; shift ;;
    --state) STATE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    --) shift; FILES+=("$@"); break ;;
    -*) echo "unknown flag: $1" >&2; exit 2 ;;
    *) FILES+=("$1"); shift ;;
  esac
done

if [ "${#FILES[@]}" -eq 0 ]; then
  ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
  DIR="${ACCEPTANCE_DIR:-$ROOT/docs/acceptance}"
  for f in "$DIR"/*.md; do [ -f "$f" ] && FILES+=("$f"); done
  if [ "${#FILES[@]}" -eq 0 ]; then echo "no acceptance files in $DIR"; exit 3; fi
fi

if [ "$STATE" -eq 1 ]; then
  git rev-parse -q --verify HEAD >/dev/null || { echo "no commit to evaluate" >&2; exit 2; }
  dirty="$(git status --porcelain --untracked-files=all)"
  echo "head      $(git rev-parse HEAD)"
  echo "branches  $(git for-each-ref refs/heads | git hash-object --stdin)"
  echo "stash     $(git stash list | git hash-object --stdin)"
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
# HTML comments and fenced blocks are skipped. "!" lines are format errors.
parse() {
  tr -d '\r' < "$1" | awk '
    function flush() {
      if (id != "") printf "%s\037%s\037%s\037%s\037%s\037%s\037%s\n", id, st, title, chk, ev, wv, am
      id = st = title = chk = ev = wv = am = ""
    }
    function rest(s) { sub(/^- [a-z]+:[ \t]*/, "", s); sub(/[ \t]+$/, "", s); return s }
    /^(```|~~~)/ { fence = !fence; next }
    fence { next }
    /<!--/ { if ($0 !~ /-->/) comment = 1; next }
    comment { if ($0 ~ /-->/) comment = 0; next }
    /^#/ {
      flush()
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
      next
    }
    /^- (check|evidence|waived|amended):/ {
      if (id == "") { print "!line " NR ": belongs to no criterion: " $0; next }
      if ($0 ~ /^- check:/) chk = rest($0)
      else if ($0 ~ /^- evidence:/) ev = rest($0)
      else if ($0 ~ /^- waived:/) wv = rest($0)
      else am = rest($0)
    }
    END {
      flush()
      if (fence) print "!a fenced block is never closed"
      if (comment) print "!a comment is never closed"
    }'
}

blank() {  # blank <value> -> 0 when the field says nothing
  local v
  v="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  case "$v" in ''|none|none.|todo|tbd|n/a|-|\?|'<'*'>') return 0 ;; *) return 1 ;; esac
}

quoted() {  # quoted <value> -> 0 when it carries somebody's words in quotes
  printf '%s' "$1" | grep -qE '"[^"]{2,}"|«[^»]{2,}»|“[^”]{2,}”'
}

US=$'\037'
WORST=0
raise() { if [ "$1" -gt "$WORST" ]; then WORST="$1"; fi; }

check_file() {
  local f="$1" rows line id st title chk ev wv am bad="" first="" seen=" "
  local pass=0 fail=0 waived=0 total=0
  echo "== $f"
  if [ ! -f "$f" ]; then echo "  INVALID: no such file"; raise 2; return; fi
  rows="$(parse "$f")"
  note() { echo "  INVALID: $1"; bad=1; }

  tr -d '\r' < "$f" | grep -qE '^Base: *[0-9a-f]{7,40}( |$)' || note "no \"Base: <commit>\" line"
  if tr -d '\r' < "$f" | grep -qE '^Agreed: *(pending)? *$'; then
    echo "  note: not agreed with the user yet"
  elif ! grep -q '^Agreed:' "$f"; then note "no \"Agreed:\" line"; fi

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
        elif printf '%s' "$chk" | grep -qiE '^manual( |$|-|:)'; then
          printf '%s' "$ev" | grep -qE '[0-9]{4}-[0-9]{2}-[0-9]{2}' \
            || note "$id: evidence of a manual check needs its date"
        else
          printf '%s' "$ev" | grep -qiE 'exit( code)?:? *0([^0-9]|$)' \
            || note "$id: evidence of a command needs its exit code, and it has to be 0"
          printf '%s' "$ev" | grep -qE '(^|[^0-9a-f])[0-9a-f]{7,40}([^0-9a-f]|$)' \
            || note "$id: evidence of a command needs the commit it ran on"
        fi ;;
      waived)
        waived=$((waived+1))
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

# Runs inside check_file: note() and bad are the caller's.
check_wording() {
  local f="$1" rows="$2" dir base sha old line id st title chk ev wv am now
  dir="$(dirname "$f")"; base="$(basename "$f")"
  sha="$(git -C "$dir" log --diff-filter=A --format=%H -- "$base" 2>/dev/null | tail -n 1)" || sha=""
  if [ -z "$sha" ]; then echo "  note: the file was never committed, wording not compared"; return; fi
  old="$(mktemp)"
  git -C "$dir" show "$sha:./$base" > "$old"
  while IFS= read -r line; do
    [ -n "$line" ] && [ "${line#!}" = "$line" ] || continue
    IFS="$US" read -r id st title chk ev wv am <<< "$line"
    now="$(printf '%s\n' "$rows" | awk -F"$US" -v id="$id" '$1 == id { print; exit }')"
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
