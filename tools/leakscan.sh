#!/usr/bin/env bash
# Refuse to ship identifying or secret material. Run before every push; CI runs it with --generic-only.
#
# Generic checks are shapes that never belong in this repository: real-format inverter serials, VRM
# portal and site identifiers, credential names, email addresses and well-known token formats.
#
# Private checks are the names this project must never publish (properties, buildings, people,
# companies, account identifiers). They are not written here, because this file is public. They are
# read from tools/leakscan.local, which is gitignored: one extended regular expression per line,
# matched case-insensitively; blank lines and lines starting with # are ignored. A linked git worktree
# without its own copy uses the main worktree's.
#
# A line starting with ! is an allowed phrase instead (an extended regular expression, also matched
# case-insensitively): text that a private term may appear inside, such as a public product name. A text
# hit is dropped when every private match on its line lies inside an allowed phrase. Allowed phrases
# never apply to fixture files or fixture paths. docs/PRACTICES.md says which phrases are allowed and why.
#
# Without a private list the scan fails rather than pass on the generic checks alone.
# --generic-only runs the generic checks alone, for CI and for contributors, who do not hold the list.
set -u
cd "$(dirname "$0")/.."

generic_only=0
case "${1:-}" in
  "") ;;
  --generic-only) generic_only=1 ;;
  *) echo "usage: tools/leakscan.sh [--generic-only]" >&2; exit 2 ;;
esac

serial='HQ[12][0-9]{3}[A-Z0-9]{5}'   # a real-format inverter serial; the fixtures carry pseudonymised ones
portal='c0619ab'                     # the start of a Victron GX device's VRM portal ID
shapes="$serial|$portal|idSite|VRM_TOKEN|VRM_PASSWORD|password="
shapes="$shapes|[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"     # an email address
shapes="$shapes|gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{22,}|sk-ant-[A-Za-z0-9_-]{20,}"
shapes="$shapes|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
hex64='[0-9a-f]{64}'   # a VRM access token; fixtures/manifest.json holds SHA-256 hashes of the same shape
generic="$shapes|$hex64"

list=tools/leakscan.local
if [ ! -f "$list" ]; then
  main=$(git worktree list --porcelain 2>/dev/null | sed -n '1s/^worktree //p')
  if [ -n "$main" ] && [ -f "$main/$list" ]; then list="$main/$list"; fi
fi

if [ -n "$(git ls-files -- tools/leakscan.local 2>/dev/null)" ]; then
  echo "LEAK SCAN FAILED: tools/leakscan.local is tracked by git. Remove it from the index (git rm --cached)." >&2
  exit 1
fi

private=""
allowed=""
nterms=0
if [ "$generic_only" = 0 ]; then
  if [ -f "$list" ]; then
    terms=$(awk 1 "$list" | tr -d '\r' | sed 's/[[:space:]]*$//' | grep -v -e '^[[:space:]]*#' -e '^[[:space:]]*$' || true)
    allowed=$(printf '%s\n' "$terms" | sed -n 's/^!//p' | paste -sd'|' - || true)
    terms=$(printf '%s\n' "$terms" | grep -v '^!' || true)
    nterms=$(printf '%s\n' "$terms" | grep -c . || true)
    private=$(printf '%s\n' "$terms" | grep . | paste -sd'|' - || true)
  fi
  if [ -z "$private" ]; then
    echo "LEAK SCAN NOT RUN: no private terms in tools/leakscan.local." >&2
    echo "Put the names this repository must never publish there, one per line, or run" >&2
    echo "tools/leakscan.sh --generic-only to run the generic checks alone (CI, contributors)." >&2
    exit 2
  fi
  for re in "$private" ${allowed:+"$allowed"}; do
    echo | grep -E -i -e "$re" >/dev/null 2>&1
    if [ $? -eq 2 ]; then echo "LEAK SCAN NOT RUN: a line in $list is not a valid extended regular expression." >&2; exit 2; fi
  done
fi

# Drop a text hit when every private match on its line lies inside an allowed phrase. Spans are compared on
# the original line: removing the allowed text first could cut a longer private match short and hide it.
# The patterns go through ENVIRON, not awk -v, which would turn \. into . before matching.
allow_filter() {
  if [ -z "$allowed" ]; then cat; return 0; fi
  LEAK_PRIVATE="$private" LEAK_ALLOWED="$allowed" awk '
    # every match of re in s, leftmost-longest from each start position: starts in st, ends in en
    function spans(s, re, st, en,    n, pos, off) {
      n = 0; pos = 1
      while (pos <= length(s) && match(substr(s, pos), re)) {
        off = pos + RSTART - 1
        if (RLENGTH > 0) { n++; st[n] = off; en[n] = off + RLENGTH - 1 }
        pos = off + 1
      }
      return n
    }
    NF {
      s = tolower($0)
      np = spans(s, tolower(ENVIRON["LEAK_PRIVATE"]), ps, pe)
      na = spans(s, tolower(ENVIRON["LEAK_ALLOWED"]), al, ae)
      for (i = 1; i <= np; i++) {
        inside = 0
        for (j = 1; j <= na; j++) if (al[j] <= ps[i] && pe[i] <= ae[j]) { inside = 1; break }
        if (!inside) { print; next }
      }
    }'
  return 0
}

skip=(--exclude-dir=.git --exclude-dir=.venv --exclude-dir=.pytest_cache --exclude-dir=__pycache__
      --exclude-dir=fixtures --exclude-dir="*.egg-info" --exclude=leakscan.local)
binaries=(fixtures/*/*.rvms fixtures/*/*.rvsc fixtures/*/*.vsc fixtures/*/*.vms)

# The script spells out the generic patterns, so it is left out of the generic text scan only.
# Text files under fixtures/ (the manifest) get every check but the 64-hex one, and no allowed phrases.
hits=$(grep -rIn -i -E "$generic" "${skip[@]}" --exclude=leakscan.sh . || true)
hits="$hits
$(grep -rIn -i -E "$shapes" fixtures || true)"
bin=$(grep -l -a -E "$portal|$serial" "${binaries[@]}" 2>/dev/null || true)
names=""
if [ -n "$private" ]; then
  hits="$hits
$(grep -rIn -i -E "$private" "${skip[@]}" . | allow_filter)
$(grep -rIn -i -E "$private" fixtures || true)"
  bin="$bin
$(grep -l -a -i -E "$private" "${binaries[@]}" 2>/dev/null || true)"
  names=$(find fixtures | grep -i -E "$private" || true)
fi

report=$(printf '%s\n%s\n%s\n' "$hits" "$bin" "$names" | grep -v '^$' || true)
if [ -n "$report" ]; then echo "LEAK SCAN FAILED:"; echo "$report"; exit 1; fi
if [ -n "$private" ]; then
  echo "leak scan clean (generic checks and $nterms private patterns)"
else
  echo "leak scan clean (generic checks only; the private names were not checked)"
fi
