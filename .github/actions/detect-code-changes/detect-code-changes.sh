#!/usr/bin/env bash
#
# Skip code tests only when there are changes and every changed file matches a non-code path pattern.
# Unknown files, deleted files, empty diffs, unavailable diffs and unsupported events require code tests.
#
# Pull requests are compared from the merge base, i.e. the whole pull request is checked.
#
# Pushes to a branch are compared against the commit of the last successful push run of the calling
# workflow on this branch, not only against the commit before the push. Otherwise, a push with non-code
# changes only would hide code changes of an earlier push whose run failed or was cancelled by the
# concurrency handling. A run in which the code tests were skipped counts as successful as well, as its
# code was the same as in the successful run before. If there is no successful run yet or if the runs are
# not readable, the code tests are required.
#
# Expected environment variables:
#   ENABLED         Whether non-code changes may skip the code tests at all ("true" or "false")
#   PLUGIN_DIR      The path to the plugin directory, relative to the workspace root
#   NON_CODE_PATHS  Newline-separated patterns of files which do not require code tests (see EXCLUDES below)
#   EVENT_NAME      The GitHub event name
#   REF_TYPE        The type of the pushed ref ("branch" or "tag")
#   REF_NAME        The name of the pushed branch
#   REPOSITORY      The repository in the form owner/name
#   WORKFLOW_REF    The ref path of the calling workflow, e.g. owner/name/.github/workflows/ci.yml@refs/heads/main
#   BASE_SHA        The pull request's base commit (only for pull requests)
#   HEAD_SHA        The push's head commit or the pull request's source commit
#   GH_TOKEN        The token to read the workflow runs with

set -e -o pipefail

# Turn the patterns in NON_CODE_PATHS into git pathspecs which exclude the matching files from a diff.
# The glob magic of git pathspecs already behaves like .gitignore patterns: * and ? never match a slash,
# **/ matches zero or more directories, a trailing /** matches everything below a directory, a trailing
# slash matches a whole directory and character classes like [ab] are supported. The top magic makes the
# patterns relative to the repository root. Only the .gitignore rule that a pattern without a slash matches
# files in all directories has to be added here by prefixing such a pattern with **/.
EXCLUDES=()
while IFS= read -r PATTERN; do
  [ -z "$PATTERN" ] && continue
  if [[ "$PATTERN" == */* ]]; then
    PATTERN="${PATTERN#/}"
  else
    PATTERN="**/$PATTERN"
  fi
  EXCLUDES+=(":(top,glob,exclude)$PATTERN")
done <<< "$NON_CODE_PATHS"

# If the skipping of non-code changes is disabled, the code tests are always needed.
if [ "$ENABLED" != "true" ]; then
  echo "The skipping of non-code changes is disabled."
  echo "Code changes detected: true"
  echo "code-changes=true" >> "$GITHUB_OUTPUT"
  exit 0
fi

# Determine the range to compare, an empty range requires the code tests.
RANGE=''
if [ "$EVENT_NAME" = "pull_request" ]; then
  if [ -n "$BASE_SHA" ] && [ -n "$HEAD_SHA" ]; then
    echo "Pull request: Comparing the pull request from the merge base of $BASE_SHA and $HEAD_SHA."
    RANGE="$BASE_SHA...$HEAD_SHA"
  else
    echo "Pull request: The base or head commit is unknown."
  fi
elif [ "$EVENT_NAME" = "push" ] && [ "$REF_TYPE" = "branch" ]; then
  WORKFLOW_FILE="${WORKFLOW_REF%@*}"
  WORKFLOW_FILE="${WORKFLOW_FILE##*/}"
  if LAST_SUCCESS_SHA=$(gh api -X GET "repos/$REPOSITORY/actions/workflows/$WORKFLOW_FILE/runs" \
      -f branch="$REF_NAME" -f event=push -f status=success -f per_page=1 \
      --jq '.workflow_runs[0].head_sha // empty'); then
    if [ -n "$LAST_SUCCESS_SHA" ]; then
      echo "Push: Comparing $HEAD_SHA against $LAST_SUCCESS_SHA of the last successful run of $WORKFLOW_FILE on $REF_NAME."
      RANGE="$LAST_SUCCESS_SHA..$HEAD_SHA"
    else
      echo "Push: There is no successful run of $WORKFLOW_FILE on $REF_NAME yet."
    fi
  else
    echo "Push: The runs of $WORKFLOW_FILE on $REF_NAME are not readable."
  fi
else
  echo "Neither a pull request nor a push to a branch ($EVENT_NAME, $REF_TYPE)."
fi

CODE=true
if [ -n "$RANGE" ]; then
  # Renames are listed as deleted and added files, so that the old path is checked as well.
  if ! CHANGED=$(git -C "$PLUGIN_DIR" diff --no-renames --name-status "$RANGE"); then
    echo "The diff of $RANGE is not available."
  elif [ -z "$CHANGED" ]; then
    # An empty diff is often pushed on purpose to run the code tests again, e.g. after a Moodle core change.
    echo "The diff of $RANGE is empty."
  elif DELETED=$(awk -F '\t' '$1 == "D" { print $2; exit }' <<< "$CHANGED") && [ -n "$DELETED" ]; then
    # A deleted file always requires code tests, as the plugin might require it, e.g. README.md in the
    # extended Plugin Codebase Completeness Checker.
    echo "Deleted file which requires code tests: $DELETED"
  elif ! CODE_FILES=$(git -C "$PLUGIN_DIR" diff --no-renames --name-only "$RANGE" -- "${EXCLUDES[@]}"); then
    echo "The diff of $RANGE is not available."
  elif [ -n "$CODE_FILES" ]; then
    echo "Changed file which requires code tests: ${CODE_FILES%%$'\n'*}"
  else
    echo "Every changed file matches a non-code path pattern."
    CODE=false
  fi
fi
echo "Code changes detected: $CODE"
echo "code-changes=$CODE" >> "$GITHUB_OUTPUT"
