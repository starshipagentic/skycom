#!/usr/bin/env bash
# Back up everything in this working tree to GitHub WITHOUT touching the working tree, the index or the current branch.
# It builds a commit from all tracked and untracked (not ignored) files and moves the branch `wip-backup` to it, then pushes `wip-backup` and the current branch.
# Each snapshot's first parent is the previous snapshot, so the push is always a fast-forward. Restore: git clone, then `git checkout wip-backup`.
# usage: backup_snapshot.sh [repo_dir]   (default: this repository). Run by hand or hourly from launchd (com.skycom.wip-backup).
# Prints one line per run; exits non-zero when the push fails.
set -euo pipefail
cd "${1:-$(dirname "$0")/..}"
BR=wip-backup; TMPI="$(mktemp -t skycom-backup-index)"; trap 'rm -f "$TMPI"' EXIT
cp "$(git rev-parse --git-dir)/index" "$TMPI" 2>/dev/null || true
GIT_INDEX_FILE="$TMPI" git -c advice.addEmbeddedRepo=false add -A >/dev/null 2>&1
TREE=$(GIT_INDEX_FILE="$TMPI" git write-tree); HEAD_C=$(git rev-parse HEAD)
PREV=$(git rev-parse -q --verify refs/heads/$BR || true)
if [ -n "$PREV" ] && [ "$(git rev-parse "$PREV^{tree}")" = "$TREE" ]; then NEW=$PREV; MSG="no change since last snapshot"
else
  PARENTS=(); [ -n "$PREV" ] && PARENTS+=(-p "$PREV"); PARENTS+=(-p "$HEAD_C")
  NEW=$(git commit-tree "$TREE" "${PARENTS[@]}" -m "Backup snapshot of the working tree, $(date '+%F %H:%M') (uncommitted work included; main is at ${HEAD_C:0:8})")
  git update-ref refs/heads/$BR "$NEW"; MSG="snapshot ${NEW:0:8}"
fi
RC=0
if git remote get-url origin >/dev/null 2>&1; then
  if git push -q origin "$BR" "$(git rev-parse --abbrev-ref HEAD)" 2>/tmp/skycom-backup-push.err; then MSG="$MSG, pushed"; else MSG="$MSG, PUSH FAILED: $(tail -1 /tmp/skycom-backup-push.err)"; RC=1; fi
else MSG="$MSG, NOT pushed (no origin remote)"; RC=1; fi
echo "$(date '+%F %T') $(basename "$PWD"): $MSG"; exit $RC
