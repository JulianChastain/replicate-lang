# The grader: tests, goldens, the reference and the harness. It never runs
# candidate code itself; it drives a separate, locked-down candidate
# container over the Docker socket.
FROM docker:27.5.1-cli AS docker

FROM python:3.13.9-slim-bookworm
COPY --from=docker /usr/local/bin/docker /usr/local/bin/docker
WORKDIR /grader
COPY reference reference
COPY grader grader
COPY generator generator
COPY tests tests
COPY spec spec
ENTRYPOINT ["python3", "grader/grade.py"]
