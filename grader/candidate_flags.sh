# `docker run` flags for a candidate container. Sourced by docker_grade.sh
# and check_isolation.sh, so the isolation check tests the real settings.
CANDIDATE_FLAGS="--read-only --network none
  --tmpfs /tmp:rw,exec,size=512m
  --memory 2g --memory-swap 2g --pids-limit 512 --cpus 4
  --cap-drop ALL --security-opt no-new-privileges"
