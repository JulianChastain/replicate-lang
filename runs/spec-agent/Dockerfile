# The sandbox for spec-agent runs: the candidate runtime (so what the agent
# builds runs exactly as it will be graded), the spec, the public examples,
# and the spec-agent bundle. Like runs/Dockerfile.sandbox, nothing from
# tests/, generator/ or reference/ is copied in.
#
# Build with the agent as a named context:
#   docker build --build-context agent=$SPEC_AGENT_DIR -f runs/spec-agent/Dockerfile .
# where $SPEC_AGENT_DIR has dist/spec-agent.mjs and prompts/ (`npm run build`).
ARG BASE=minicore-candidate-base
FROM ${BASE}
USER root
RUN apt-get update && apt-get install -y --no-install-recommends procps ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && mkdir -p /opt/spec-agent/dist /work/spec && chown -R candidate:candidate /work
COPY --from=agent dist/spec-agent.mjs /opt/spec-agent/dist/spec-agent.mjs
COPY --from=agent prompts /opt/spec-agent/prompts
RUN chmod +x /opt/spec-agent/dist/spec-agent.mjs \
 && ln -s /opt/spec-agent/dist/spec-agent.mjs /usr/local/bin/spec-agent
COPY --chown=candidate:candidate spec/SPEC.md /work/spec/SPEC.md
COPY --chown=candidate:candidate spec/examples /work/spec/examples
# Node's fetch (used by the AI SDK) ignores HTTPS_PROXY unless this is set,
# and the proxy is the sandbox's only way out.
ENV NODE_USE_ENV_PROXY=1
USER candidate
WORKDIR /work
