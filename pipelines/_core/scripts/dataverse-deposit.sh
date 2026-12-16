# shellcheck shell=bash
# Shared curl twin of co_pipeline_core.dataverse (#200): one Dataverse dataset (one DOI)
# per pipeline, a new draft version per deposit. Each pipeline's
# dataverse/deposit-dataverse.sh sets DV_KIT_DIR (its own folder, holding dataset.json,
# deposit-readme.json and persistent-id.txt), optionally DV_EXCLUDE (sub-folder names never
# deposited) and DV_EXTRA_UPLOADS (folders beyond the shared layout), sources this file, and
# calls `dv_main "$@"`. Keep the two implementations in step.
#
# The dataset's layout (#79, #234): the data, its documentation, and the code that built it.
#   README.md, LICENSE-data.md   written for each deposit by co_pipeline_core/deposit_readme.py
#                                (run with python3 -I, standard library only), so both twins
#                                write the same bytes
#   data/                        data/processed/
#   documentation/               docs/, and data/lookups/ as documentation/reference-tables/
#   quality/                     data/audit/, filtered by dv_quality
#   code/                        the code at the commit the README names, listed by
#                                co_pipeline_core/deposit_code.py (python3 -I, the same rule
#                                as the Python twin): code/<pipeline>/, code/_core/, code/LICENSE
# Every upload sends tabIngest:false, so Dataverse keeps each file exactly as deposited.
#
#   (no flag)     add a new draft version to the dataset in dataverse/persistent-id.txt
#   --create      first deposit only: create the dataset and record its persistent id
#   --publish     publish the draft as a major version (never in CI)
#   --no-publish  leave the draft unpublished (the default; kept for CI)
#
# env: DATAVERSE_URL, DATAVERSE_COLLECTION, DATAVERSE_API_TOKEN, DATAVERSE_PERSISTENT_ID
#      (overrides persistent-id.txt), DRY_RUN=1 (no network), RESTRICT_DATA=1
# Needs bash, curl, jq and python3 (3.9 or later; no packages).

DV_CORE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"   # pipelines/_core
# <folder under the pipeline> <category> <folder in the dataset> <data: 1|0> [all|quality]
if [ -z "${DV_UPLOADS+x}" ]; then
  DV_UPLOADS=(
    "data/processed Data data 1"
    "docs Documentation documentation 0"
    "data/lookups Documentation documentation/reference-tables 0"
    "data/audit Documentation quality 0 quality"
    ${DV_EXTRA_UPLOADS[@]+"${DV_EXTRA_UPLOADS[@]}"}
  )
fi

# shellcheck disable=SC2016  # the backticks are literal text
DV_PID_HEADER='# The Dataverse dataset this pipeline deposits to: one dataset, one DOI (#200).
# Empty until the first deposit (`deposit_dataverse.py --create`), which fills both
# lines; commit this file right after that run. Every later deposit adds a new draft
# version to this dataset. `server` must match DATAVERSE_URL, or the kit refuses to run.
# See pipelines/_core/README.md, "Dataverse deposits".'

dv_refuse() { echo "REFUSED: $*" >&2; exit 2; }
dv_die() { echo "ERROR: $*" >&2; exit 1; }

# dv_api METHOD PATH [curl args...] -> prints the response's .data; fails on an API error.
# DV_OK_STATUS (default OK) is a space-separated list of accepted response statuses.
dv_api() {
  local method="$1" path="$2" out code body status
  shift 2
  out="$(curl -sS -X "$method" -H "X-Dataverse-key:${DATAVERSE_API_TOKEN}" \
    -w $'\n%{http_code}' "$@" "${DV_URL}${path}")" || dv_die "$method $path: curl failed"
  code="${out##*$'\n'}"
  body="${out%$'\n'*}"
  status="$(printf '%s' "$body" | jq -r '.status // empty' 2>/dev/null)" || status=""
  if [ "$code" -ge 400 ] || [ -z "$status" ] || [[ " ${DV_OK_STATUS:-OK} " != *" $status "* ]]; then
    dv_die "$method $path -> $code: $body"
  fi
  printf '%s' "$body" | jq -c '.data // {}'
}

dv_wait_unlocked() {
  local waited=0
  local locks
  while :; do
    locks="$(dv_api GET "/api/datasets/:persistentId/locks?persistentId=$1")" || exit 1
    [ "$(printf '%s' "$locks" | jq 'length')" = "0" ] && return 0
    [ "$waited" -ge "${DV_LOCK_TIMEOUT:-1800}" ] && dv_die "$1 still locked after ${waited}s"
    sleep 10
    waited=$((waited + 10))
  done
}

# dv_checksum TYPE FILE -> hex digest in the algorithm Dataverse reports (empty if unknown).
dv_checksum() {
  case "$(printf '%s' "$1" | tr '[:lower:]' '[:upper:]')" in
    MD5) md5sum "$2" | cut -d' ' -f1 ;;
    SHA-1) sha1sum "$2" | cut -d' ' -f1 ;;
    SHA-256) sha256sum "$2" | cut -d' ' -f1 ;;
    SHA-512) sha512sum "$2" | cut -d' ' -f1 ;;
    *) echo "" ;;
  esac
}

dv_skip() {  # build/cache junk, dotfiles and DV_EXCLUDE sub-folders are never deposited
  local x
  case "/$1" in
    */.*|*.pyc|*.pyo|*/__pycache__/*) return 0 ;;  # */.* also covers .ipynb_checkpoints/
  esac
  for x in ${DV_EXCLUDE[@]+"${DV_EXCLUDE[@]}"}; do
    case "/$1" in */"$x"/*) return 0 ;; esac
  done
  return 1
}

# dv_quality DIR -> the audit files a deposit carries in quality/. The
# same rule as co_pipeline_core.dataverse.quality_files: the top level of the folder only;
# .md, .csv and .json only; of a per-run file (<stem>-<UTC timestamp or date>.<ext>, e.g.
# summary-20261209T220918Z.md) only the newest of its kind, under its stable name
# (<stem>.<ext>), and not at all when <stem>.<ext> or <stem>-latest.<ext> is already there;
# nothing over DV_QUALITY_MAX_BYTES (5 MiB), which is named on stderr instead.
# Output: one "<path>\t<name in the dataset>" line per file.
dv_quality() {
  local f size max="${DV_QUALITY_MAX_BYTES:-5242880}"
  find "$1" -maxdepth 1 -type f | LC_ALL=C sort | awk '
    { name = $0; sub(/.*\//, "", name) }
    name ~ /^\./ { next }
    tolower(name) !~ /\.(md|csv|json)$/ { next }
    { kind = name
      if (match(name, /-[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]Z\.[A-Za-z]+$/) ||
          match(name, /-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]\.[A-Za-z]+$/)) {
        ext = substr(name, RSTART); sub(/^[^.]*/, "", ext)
        kind = substr(name, 1, RSTART - 1) "\t" ext
      }
      if (!(kind in last)) order[++n] = kind
      last[kind] = $0; have[name] = 1 }
    END { for (i = 1; i <= n; i++) {
            p = last[order[i]]; nm = p; sub(/.*\//, "", nm)
            if (index(order[i], "\t")) {
              split(order[i], se, "\t"); nm = se[1] se[2]
              latest = se[1] "-latest" se[2]
              if ((nm in have) || (latest in have)) continue
            }
            print nm "\t" p } }' | LC_ALL=C sort |
  while IFS=$'\t' read -r name f; do
    size="$(wc -c < "$f" | tr -d ' ')"
    if [ "$size" -gt "$max" ]; then
      echo "NOTE: left out of quality/ (over $((max / 1048576)) MiB, $size bytes): $(basename "$f")" >&2
      continue
    fi
    printf '%s\t%s\n' "$f" "$name"
  done
}

# dv_collect -> TSV on stdout: key, path, category, directoryLabel, restrict
dv_collect() {
  local entry rel category label data select base f sub dlabel restrict
  for entry in "${DV_UPLOADS[@]}"; do
    select=all
    read -r rel category label data select <<<"$entry"
    base="$DV_ROOT/$rel"
    [ -d "$base" ] || continue
    restrict=false
    [ "$data" = "1" ] && [ "${RESTRICT_DATA:-0}" = "1" ] && restrict=true
    if [ "${select:-all}" = quality ]; then
      while IFS=$'\t' read -r f name; do
        printf '%s\t%s\t%s\t%s\t%s\n' "$label/$name" "$f" "$category" "$label" "$restrict"
      done < <(dv_quality "$base")
      continue
    fi
    while IFS= read -r -d '' f; do
      sub="${f#"$base"/}"
      dv_skip "$sub" && continue
      sub="$(dirname "$sub")"
      dlabel="$label"; [ "$sub" = "." ] || dlabel="$label/$sub"
      printf '%s\t%s\t%s\t%s\t%s\n' "$dlabel/$(basename "$f")" "$f" "$category" "$dlabel" "$restrict"
    done < <(find "$base" -type f -print0 | LC_ALL=C sort -z)
  done
  return 0
}

# dv_upload add|replace <pid-or-file-id> <path> <category> <dlabel> <restrict>
# (dlabel "." is the dataset's top level). tabIngest:false keeps the file exactly as deposited.
dv_upload() {
  local json path
  json="$(jq -cn --arg c "$4" --arg d "$5" --argjson r "$6" --argjson force "$([ "$1" = replace ] && echo true || echo false)" \
    '{description: ($c + " file"), categories: [$c], restrict: $r, tabIngest: false}
     + (if $d != "." and $d != "" then {directoryLabel: $d} else {} end)
     + (if $force then {forceReplace: true} else {} end)')"
  if [ "$1" = add ]; then path="/api/datasets/:persistentId/add?persistentId=$2"
  else path="/api/files/$2/replace"; fi
  # The name in the dataset is the key's last part (a per-run audit file goes under its
  # stable name, see dv_quality); curl would otherwise send the local file name.
  dv_api POST "$path" -F "file=@$3;filename=${7:-$(basename "$3")}" -F "jsonData=$json" >/dev/null
}

dv_main() {
  set -euo pipefail
  local create=0 publish=0 arg pid server n_data tmp
  for arg in "$@"; do
    case "$arg" in
      --create) create=1 ;;
      --publish) publish=1 ;;
      --no-publish) publish=0 ;;
      *) echo "unknown argument: $arg" >&2; exit 2 ;;
    esac
  done
  DV_URL="${DATAVERSE_URL:-https://dataverse.harvard.edu}"; DV_URL="${DV_URL%/}"
  local collection="${DATAVERSE_COLLECTION:-cupids-lab}"   # placeholder alias: confirm the real one
  local dry="${DRY_RUN:-0}" manifest="$DV_KIT_DIR/dataset.json" pid_file="$DV_KIT_DIR/persistent-id.txt"
  DV_ROOT="$(cd "$DV_KIT_DIR/.." && pwd)"
  command -v jq >/dev/null || dv_die "jq is required"
  command -v curl >/dev/null || dv_die "curl is required"
  command -v "${DV_PYTHON:-python3}" >/dev/null \
    || dv_die "python3 is required (it writes README.md and LICENSE-data.md and lists code/; no packages needed)"
  [ -f "$manifest" ] || dv_die "missing $manifest"
  jq -e '.datasetVersion.metadataBlocks.citation.fields
         | map(select(.value != null and .value != "" and .value != [])) | map(.typeName)
         | (index("title") and index("author") and index("datasetContact")
            and index("dsDescription") and index("subject"))' "$manifest" >/dev/null \
    || dv_die "dataset.json is invalid or missing a required citation field"
  if [ "$dry" != "1" ] && [ -z "${DATAVERSE_API_TOKEN:-}" ]; then
    dv_die "Set DATAVERSE_API_TOKEN (account menu -> API Token on $DV_URL)."
  fi
  if [ "$publish" = 1 ] && [ "${GITHUB_ACTIONS:-}" = "true" ]; then
    dv_refuse "--publish is refused in CI: publishing mints a permanent DOI, so a person reviews the draft and publishes it."
  fi
  DV_NAME="$(jq -r '.datasetVersion.metadataBlocks.citation.fields[] | select(.typeName == "title") | .value' "$manifest")"
  echo "$DV_NAME: Dataverse deposit"

  DV_TMP="$(mktemp -d)"; tmp="$DV_TMP"
  trap 'rm -rf "$DV_TMP"' EXIT
  local dry_flag=() exclude_args=() x
  [ "$dry" = 1 ] && dry_flag=(--dry-run)
  for x in ${DV_EXCLUDE[@]+"${DV_EXCLUDE[@]}"}; do exclude_args+=(--exclude "$x"); done
  dv_collect > "$tmp/local.tsv"
  # code/: the files git tracks in the pipeline, pipelines/_core and the kit's code_extra
  # folders, by the same Python code as the other twin (exit 2: no git checkout).
  "${DV_PYTHON:-python3}" -I "$DV_CORE_DIR/src/co_pipeline_core/deposit_code.py" \
    --kit-dir "$DV_KIT_DIR" ${exclude_args[@]+"${exclude_args[@]}"} \
    ${dry_flag[@]+"${dry_flag[@]}"} >> "$tmp/local.tsv" || exit $?
  if [ -n "$(cut -f1 "$tmp/local.tsv" | sort | uniq -d)" ]; then
    dv_die "two files would be deposited under the same name: $(cut -f1 "$tmp/local.tsv" | sort | uniq -d | tr '\n' ' ')"
  fi
  n_data="$(awk -F'\t' '$3 == "Data"' "$tmp/local.tsv" | wc -l | tr -d ' ')"
  if [ "$n_data" = 0 ]; then
    [ "$dry" = 1 ] || dv_refuse "no Data files under $DV_ROOT (run the pipeline first); refusing to deposit a version without its data."
    echo "WARNING: no Data files under $DV_ROOT (run the pipeline first)"
  fi
  # README.md and LICENSE-data.md for this deposit: the same Python code as the other twin,
  # so the bytes are identical. It refuses (exit 2) a real deposit from uncommitted code.
  "${DV_PYTHON:-python3}" -I "$DV_CORE_DIR/src/co_pipeline_core/deposit_readme.py" \
    --kit-dir "$DV_KIT_DIR" --out "$tmp/generated" ${dry_flag[@]+"${dry_flag[@]}"} \
    < "$tmp/local.tsv" || exit $?
  {
    printf 'README.md\t%s\tDocumentation\t.\tfalse\n' "$tmp/generated/README.md"
    printf 'LICENSE-data.md\t%s\tDocumentation\t.\tfalse\n' "$tmp/generated/LICENSE-data.md"
    cat "$tmp/local.tsv"
  } > "$tmp/all.tsv"
  mv "$tmp/all.tsv" "$tmp/local.tsv"

  pid="${DATAVERSE_PERSISTENT_ID:-}"
  if [ -z "$pid" ] && [ -f "$pid_file" ]; then
    pid="$(sed -n 's/^persistentId:[[:space:]]*//p' "$pid_file" | head -n1 | tr -d '[:space:]')"
    server="$(sed -n 's/^server:[[:space:]]*//p' "$pid_file" | head -n1 | tr -d '[:space:]')"
    server="${server%/}"
    if [ -n "$pid" ] && [ -n "$server" ] && [ "$server" != "$DV_URL" ]; then
      dv_refuse "$pid_file records $pid on $server, but DATAVERSE_URL is $DV_URL. Point DATAVERSE_URL at the recorded server, set DATAVERSE_PERSISTENT_ID, or restore the committed file."
    fi
  fi
  echo "Target: $DV_URL  collection: $collection"

  : > "$tmp/remote.tsv"
  if [ -z "$pid" ]; then
    if [ "$create" != 1 ]; then
      local msg="No dataset recorded in $pid_file. The first deposit is a human step: run with --create, review the draft, and commit dataverse/persistent-id.txt."
      if [ "$dry" = 1 ]; then
        echo "DRY-RUN: path = CREATE (needs --create). $msg"
        awk -F'\t' '{ printf "  ? [%s] %s\n", $3, $1 }' "$tmp/local.tsv"
        return 0
      fi
      dv_refuse "$msg"
    fi
    echo "Path: CREATE a new dataset in collection $collection (first deposit)"
    if [ "$dry" = 1 ]; then
      echo "DRY-RUN: POST $DV_URL/api/dataverses/$collection/datasets (from dataset.json)"
      pid="doi:10.5072/FK2/DRYRUN"
    else
      pid="$(dv_api POST "/api/dataverses/$collection/datasets" \
        -H "Content-Type: application/json" --data-binary "@$manifest" | jq -r '.persistentId')"
      [ -n "$pid" ] && [ "$pid" != null ] || dv_die "create returned no persistentId"
      printf '%s\npersistentId: %s\nserver: %s\n' "$DV_PID_HEADER" "$pid" "$DV_URL" > "$pid_file"
      echo "Recorded $pid in $pid_file: commit it so later deposits version it."
    fi
  else
    [ "$create" = 1 ] && dv_refuse "$DV_NAME already has a dataset ($pid); --create would mint a second DOI. Re-run without --create to add a new version."
    echo "Path: NEW VERSION of $pid (draft; one dataset, one DOI)"
    if [ "$dry" = 1 ]; then
      echo "DRY-RUN: PUT editMetadata on $pid (replace=true, from dataset.json), then make the draft's files match these $(wc -l < "$tmp/local.tsv" | tr -d ' ') files (keep / replace / add / delete)"
      awk -F'\t' '{ printf "  ? [%s] %s\n", $3, $1 }' "$tmp/local.tsv"
      echo "Left as DRAFT for review (dry run): $DV_URL/dataset.xhtml?persistentId=$pid"
      return 0
    else
      dv_wait_unlocked "$pid"
      jq -c '{fields: .datasetVersion.metadataBlocks.citation.fields}' "$manifest" > "$tmp/fields.json"
      dv_api PUT "/api/datasets/:persistentId/editMetadata?persistentId=$pid&replace=true" \
        -H "Content-Type: application/json" --data-binary "@$tmp/fields.json" >/dev/null
      # remote.tsv: key, file id, checksum type, checksum (matched on folder + original name)
      dv_api GET "/api/datasets/:persistentId/versions/:latest?persistentId=$pid" | jq -r '
        .files[]? | [
          ([(.directoryLabel // "" | sub("^/+|/+$"; "")), (.dataFile.originalFileName // .label)]
            | map(select(. != "")) | join("/")),
          (.dataFile.id | tostring),
          (.dataFile.checksum.type // "MD5"),
          ((.dataFile.checksum.value // .dataFile.md5 // "") | ascii_downcase)
        ] | @tsv' > "$tmp/remote.tsv"
    fi
  fi

  # Plan: keep identical files, replace changed ones, add new ones, delete the rest.
  local key path category dlabel restrict rid rtype rsum
  : > "$tmp/seen"
  local n_add=0 n_rep=0 n_keep=0 n_del=0
  while IFS=$'\t' read -r key path category dlabel restrict; do
    rid=""; rtype=""; rsum=""
    IFS=$'\t' read -r _ rid rtype rsum < <(awk -F'\t' -v k="$key" '$1 == k' "$tmp/remote.tsv" | head -n1) || true
    if [ -z "$rid" ]; then
      echo "  + [$category] $key"; n_add=$((n_add + 1))
      [ "$dry" = 1 ] || { dv_wait_unlocked "$pid"; dv_upload add "$pid" "$path" "$category" "$dlabel" "$restrict" "${key##*/}"; }
    else
      printf '%s\n' "$key" >> "$tmp/seen"
      if [ -n "$rsum" ] && [ "$(dv_checksum "$rtype" "$path")" = "$rsum" ]; then
        echo "  = $key"; n_keep=$((n_keep + 1))
      else
        echo "  ~ [$category] $key"; n_rep=$((n_rep + 1))
        [ "$dry" = 1 ] || { dv_wait_unlocked "$pid"; dv_upload replace "$rid" "$path" "$category" "$dlabel" "$restrict" "${key##*/}"; }
      fi
    fi
  done < "$tmp/local.tsv"
  while IFS=$'\t' read -r key rid _; do
    grep -qxF -- "$key" "$tmp/seen" && continue
    echo "  - $key"; n_del=$((n_del + 1))
    [ "$dry" = 1 ] || { dv_wait_unlocked "$pid"; dv_api DELETE "/api/files/$rid" >/dev/null; }
  done < "$tmp/remote.tsv"
  echo "Files: $n_add add, $n_rep replace, $n_keep unchanged, $n_del delete"

  if [ "$publish" = 1 ]; then
    echo "Publishing $pid (major version; the DOI is permanent)..."
    if [ "$dry" != 1 ]; then
      dv_wait_unlocked "$pid"
      # Dataverse may finish publishing in the background (HTTP 202, WORKFLOW_IN_PROGRESS):
      # wait out the locks, then confirm the latest version is released.
      DV_OK_STATUS="OK WORKFLOW_IN_PROGRESS" \
        dv_api POST "/api/datasets/:persistentId/actions/:publish?persistentId=$pid&type=major" >/dev/null
      local waited=0 state
      while :; do
        dv_wait_unlocked "$pid"
        state="$(dv_api GET "/api/datasets/:persistentId/versions/:latest?persistentId=$pid" | jq -r '.versionState')"
        [ "$state" = RELEASED ] && break
        [ "$waited" -ge "${DV_LOCK_TIMEOUT:-1800}" ] && dv_die "publish of $pid did not finish: latest version is $state"
        sleep 10
        waited=$((waited + 10))
      done
    fi
    echo "Published: $DV_URL/dataset.xhtml?persistentId=$pid"
  else
    echo "Left as DRAFT for review: $DV_URL/dataset.xhtml?persistentId=$pid&version=DRAFT"
    echo "Publish after review: deposit-dataverse.sh --publish (a person, never CI)."
  fi
}
