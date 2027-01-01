#!/usr/bin/env bash
# Commit new append-only snapshots from a monthly refresh back to the branch.
#
# Usage: persist-snapshots.sh <dir>
#   <dir> holds one sub-directory per pipeline, named snapshots-<pipeline>/.
#
# Snapshots (issue #78: snowpack's dated basin %-of-normal; issue #96: the daily
# archive of DWR's active administrative calls) are the one output that cannot be
# rebuilt later, so they are committed to git. Append-only:
# a file new to the repo is added; a file already committed is never overwritten,
# and if the refresh produced a different copy of it the script fails loudly
# after committing the new files.
#
# Optional: SNAPSHOT_REASON names the job in the commit message (default: the
# monthly data refresh).
set -euo pipefail

reason="${SNAPSHOT_REASON:-the monthly data refresh (issue #78)}"
src="${1:?usage: persist-snapshots.sh <artifact-dir>}"
branch="${GITHUB_REF_NAME:-main}"
if [ ! -d "$src" ]; then
  echo "No snapshot artifacts in this run; nothing to persist."
  exit 0
fi

# A loose file has no pipeline to go to: fail rather than report "nothing new".
if compgen -G "$src/*.csv" >/dev/null; then
  echo "::error::snapshot files outside a snapshots-<pipeline>/ folder in $src; nothing was persisted."
  exit 1
fi

added=()
conflicts=()
for dir in "$src"/snapshots-*/; do
  [ -d "$dir" ] || continue
  name="$(basename "$dir")"
  pipeline="${name#snapshots-}"
  if [ ! -d "pipelines/$pipeline" ]; then
    echo "::warning::artifact $name does not match a pipeline directory; skipped."
    continue
  fi
  dest="pipelines/$pipeline/data/processed/snapshots"
  mkdir -p "$dest"
  for f in "$dir"*.csv; do
    [ -f "$f" ] || continue
    target="$dest/$(basename "$f")"
    if [ -e "$target" ]; then
      cmp -s "$f" "$target" || conflicts+=("$target")
    else
      cp "$f" "$target"
      added+=("$target")
    fi
  done
done

if [ "${#added[@]}" -gt 0 ]; then
  git config user.name "github-actions[bot]"
  git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
  git add -- "${added[@]}"
  git commit -q -m "Add refresh snapshots ($(date -u +%Y-%m-%d))" \
    -m "Append-only snapshots written by ${reason}:" \
    -m "$(printf '%s\n' "${added[@]}")"
  pushed=0
  for attempt in 1 2 3 4; do
    if git pull -q --rebase origin "$branch" && git push -q origin "HEAD:$branch"; then
      pushed=1
      break
    fi
    sleep $((attempt * 15))
  done
  [ "$pushed" -eq 1 ] || { echo "::error::could not push the new snapshots."; exit 1; }
  printf 'Committed %s new snapshot file(s):\n' "${#added[@]}"
  printf '  %s\n' "${added[@]}"
else
  echo "No new snapshot files."
fi

if [ "${#conflicts[@]}" -gt 0 ]; then
  for t in "${conflicts[@]}"; do
    echo "::error::$t differs from the committed copy. Snapshots are append-only; the committed file was kept."
  done
  exit 1
fi
