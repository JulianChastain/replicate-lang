#!/bin/sh
# Run the isolation probe in a candidate container with the exact settings
# grading uses, and fail if any attempt got through.
set -eu
cd "$(dirname "$0")/.."
. grader/candidate_flags.sh
docker build -q -t minicore-candidate-base -f grader/Dockerfile.candidate-base grader >/dev/null
docker build -q -t minicore-isolation-probe -f grader/Dockerfile.candidate grader/isolation_probe >/dev/null
# shellcheck disable=SC2086
out=$(docker run --rm $CANDIDATE_FLAGS minicore-isolation-probe /impl/minicore run /dev/null)
echo "$out"
if echo "$out" | grep -q ALLOWED; then
  echo "isolation check FAILED" >&2
  exit 1
fi
echo "isolation check passed"
