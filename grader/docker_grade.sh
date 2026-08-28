#!/bin/sh
# Grade a candidate in isolation.
#
#   grader/docker_grade.sh IMPL_DIR [GRADE_ARGS...]     build an image from a directory
#   CANDIDATE_IMAGE=img grader/docker_grade.sh - [...]  use an existing (frozen) image
#
# The candidate runs in its own container: read-only root, no network, a
# small writable /tmp, memory and process limits. The grader container
# holds the tests and goldens and reaches the candidate only through
# `docker exec`, one fresh process per program.
set -eu
cd "$(dirname "$0")/.."
IMPL=$1; shift
CMD=${CANDIDATE_CMD:-/impl/minicore}
tag=$(date +%s)-$$

docker build -q -t minicore-candidate-base -f grader/Dockerfile.candidate-base grader >/dev/null
docker build -q -t minicore-grader -f grader/Dockerfile . >/dev/null
if [ "$IMPL" = "-" ]; then
  image=${CANDIDATE_IMAGE:?set CANDIDATE_IMAGE when IMPL is -}
else
  image=minicore-candidate:$tag
  docker build -q -t "$image" -f grader/Dockerfile.candidate "$IMPL" >/dev/null
fi

name=minicore-candidate-$tag
docker run -d --name "$name" \
  --read-only --network none \
  --tmpfs /tmp:rw,exec,size=512m \
  --memory 2g --memory-swap 2g --pids-limit 512 --cpus 4 \
  --cap-drop ALL --security-opt no-new-privileges \
  "$image" sleep infinity >/dev/null
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT

docker run --rm --network none \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$PWD/out:/grader/out" \
  minicore-grader --container "$name" --cmd "$CMD" "$@"
