# An HTTPS egress proxy that allows only the model API hosts. The sandbox
# sits on an internal Docker network whose only way out is this proxy.
FROM debian:bookworm-20250929-slim
RUN apt-get update && apt-get install -y --no-install-recommends tinyproxy \
 && rm -rf /var/lib/apt/lists/*
COPY tinyproxy.conf /etc/tinyproxy/tinyproxy.conf
COPY allowlist /etc/tinyproxy/allowlist
EXPOSE 8888
CMD ["tinyproxy", "-d", "-c", "/etc/tinyproxy/tinyproxy.conf"]
